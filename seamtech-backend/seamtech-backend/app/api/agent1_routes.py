"""
Agent 1 — Modélisation Produit/Process
- Multi-fichiers (plusieurs formats)
- Formulaire complet
- Enrichissement de modélisation existante
- Sauvegarde PostgreSQL + indexation ChromaDB RAG
- SSE streaming
"""
import json, logging, tempfile, os
from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional
from app.db.database import get_db
from app.models.all_models import ProduitProcess, NonConformite
from app.services.file_parser import extract_text_and_ncs
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent1", tags=["Agent1"])
settings = get_settings()

SYSTEM = """Tu es un expert AMDEC ISO 9001:2015 en modélisation Produit-Process.
Analyse TOUTES les données fournies et extrais exhaustivement :
- Produit, famille, description, variantes, fonctions
- Exigences client, normatives, réglementaires, sécurité
- CTQ (Caractéristiques Critiques pour la Qualité) : id, désignation, spécification, unité, critique
- Opérations du process : id, nom, description, équipements, paramètres clés,
  contrôles préventifs, contrôles détectifs, CTQ impactées, documents,
  causes connues, effets observés, fréquence pannes, temps retour panne,
  actions correctives, actions préventives, réclamations clients
- Historique : audits, incidents, NC récurrentes, tendances
- Matrice Opération ↔ CTQ
- Zones à risque identifiées
- Synthèse globale

Retourne UNIQUEMENT un JSON valide et exhaustif."""

JSON_FORMAT = """{
  "produit": {
    "nom": "string",
    "famille": "string",
    "description": "Description générale complète",
    "variantes": ["v1"],
    "fonctions": ["f1"]
  },
  "exigences": {
    "client": ["exigence client"],
    "normatives": ["ISO 9001:2015"],
    "reglementaires": ["réglementation"],
    "securite": ["SST"]
  },
  "ctq": [
    {
      "id": "CTQ-01",
      "designation": "Nom CTQ",
      "specification": "valeur ± tolérance",
      "unite": "unité",
      "critique": true
    }
  ],
  "process": {
    "operations": [
      {
        "id": "OP-01",
        "nom": "Nom opération",
        "description": "Description détaillée",
        "equipements": ["équipement"],
        "parametres_cles": ["paramètre : valeur ± tolérance"],
        "controles_preventifs": ["contrôle préventif"],
        "controles_detectifs": ["contrôle détectif"],
        "ctq_impactees": ["CTQ-01"],
        "documents": ["instruction OP-01"],
        "causes_connues": ["cause identifiée"],
        "effets_observes": ["effet observé"],
        "frequence_panne": "2 fois/mois",
        "temps_retour_panne": "4 heures",
        "actions_correctives": ["action mise en place"],
        "actions_preventives": ["action préventive"],
        "reclamations_clients": ["réclamation si mentionnée"]
      }
    ]
  },
  "historique": {
    "audits": ["audit 1 : date, résultat"],
    "incidents": ["incident 1"],
    "nc_historiques": ["NC récurrente"],
    "tendances": ["tendance identifiée"]
  },
  "matrice_op_ctq": {"OP-01": ["CTQ-01", "CTQ-02"]},
  "zones_risque": ["zone à risque"],
  "synthese": "Résumé complet 3-5 phrases"
}"""


def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


def _parse(raw: str) -> dict:
    c = raw.strip()
    for tag in ["```json", "```"]:
        if tag in c:
            parts = c.split(tag)
            c = parts[1].split("```")[0].strip() if len(parts) > 1 else c
            break
    try:
        return json.loads(c)
    except Exception:
        try:
            s, e = c.find("{"), c.rfind("}") + 1
            if s >= 0 and e > s:
                return json.loads(c[s:e])
        except Exception:
            pass
    return {}


def _safe_str(val) -> str:
    """Convertit n'importe quelle valeur en string JSON-safe"""
    if val is None:
        return ""
    if isinstance(val, (list, dict)):
        try:
            return json.dumps(val, ensure_ascii=False)
        except Exception:
            return str(val)
    return str(val)


async def _index_rag(texte: str, nom: str, pp_id: int):
    try:
        from app.rag.rag_service import index_chunks
        chunks = [texte[i:i+700] for i in range(0, min(len(texte), 7000), 600)]
        if chunks:
            index_chunks(chunks, nom, pp_id)
            logger.info(f"RAG : {len(chunks)} chunks indexés pour '{nom}'")
    except Exception as e:
        logger.warning(f"RAG indexation : {e}")


async def _run_agent1(
    db: AsyncSession,
    contexte: str,
    nom_produit: str,
    fichiers_noms: list,
    textes_bruts: list,
    enrichir_id: Optional[int] = None,
):
    yield _sse("progress", step=1, total=5, message="Collecte données terrain (NC historiques)...")

    # NC en base pour contexte
    try:
        ncs = (await db.execute(select(NonConformite).limit(6))).scalars().all()
        if ncs:
            nc_txt = "\n".join(f"- [{n.reference}] {n.nc}" for n in ncs)
            contexte += f"\n\nNC HISTORIQUES BASE:\n{nc_txt}"
    except Exception:
        pass

    # Mode enrichissement
    modele_existant = {}
    if enrichir_id:
        try:
            r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == enrichir_id))
            pp_old = r.scalar_one_or_none()
            if pp_old and pp_old.analyse_ia:
                modele_existant = json.loads(pp_old.analyse_ia)
                existant_str = json.dumps(modele_existant, ensure_ascii=False)[:2000]
                contexte = (
                    f"MODÉLISATION EXISTANTE (à enrichir) :\n{existant_str}\n\n"
                    f"NOUVELLES DONNÉES À FUSIONNER :\n{contexte}"
                )
        except Exception:
            pass

    yield _sse("progress", step=2, total=5, message="Extraction intelligente llama3.2...")

    prompt = f"""Analyse ces données et génère la modélisation Produit-Process AMDEC complète et exhaustive.
Extrais TOUT ce qui est mentionné : pannes, audits, réclamations, actions correctives/préventives, fréquences.
Pour les champs manquants : propose des valeurs typiques du secteur.

DONNÉES :
{contexte[:7000]}

FORMAT JSON :
{JSON_FORMAT}

UNIQUEMENT le JSON valide."""

    full = ""
    try:
        async with httpx.AsyncClient(timeout=300) as client:
            async with client.stream(
                "POST", f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM},
                        {"role": "user",   "content": prompt}
                    ],
                    "stream": True,
                    "options": {"temperature": 0.1, "num_predict": 4000}
                }
            ) as resp:
                count = 0
                async for line in resp.aiter_lines():
                    if not line: continue
                    try:
                        chunk = json.loads(line)
                        full += chunk.get("message", {}).get("content", "")
                        count += 1
                        if count % 200 == 0:
                            yield _sse("progress", step=3, total=5,
                                       message=f"Extraction... ({len(full)} car.)")
                        if chunk.get("done"): break
                    except Exception: continue
    except Exception as e:
        yield _sse("error", message=f"Erreur llama3.2 : {e}")
        return

    yield _sse("progress", step=4, total=5, message="Sauvegarde PostgreSQL + indexation RAG...")

    modele = _parse(full)
    if not modele:
        yield _sse("error", message="Réponse IA non structurée. Essayez avec plus de données.")
        return

    produit = modele.get("produit", {})

    # Prépare les données avec valeurs safe
    data = {
        "nom_produit":          nom_produit or _safe_str(produit.get("nom")) or "Sans nom",
        "famille":              _safe_str(produit.get("famille")),
        "description":          _safe_str(produit.get("description")),
        "variantes":            json.dumps(produit.get("variantes", []), ensure_ascii=False),
        "fonctions":            json.dumps(produit.get("fonctions", []), ensure_ascii=False),
        "exigences_client":     json.dumps(modele.get("exigences", {}).get("client", []), ensure_ascii=False),
        "exigences_normatives": json.dumps(modele.get("exigences", {}).get("normatives", []), ensure_ascii=False),
        "ctq_liste":            json.dumps(modele.get("ctq", []), ensure_ascii=False),
        "operations":           json.dumps(modele.get("process", {}).get("operations", []), ensure_ascii=False),
        "matrice_op_ctq":       json.dumps(modele.get("matrice_op_ctq", {}), ensure_ascii=False),
        "analyse_ia":           json.dumps(modele, ensure_ascii=False),
        "source_fichier":       ", ".join(fichiers_noms) if fichiers_noms else "formulaire",
        "statut":               "brouillon",
    }

    pp_id = None
    try:
        if enrichir_id and modele_existant:
            # Mise à jour
            r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == enrichir_id))
            pp = r.scalar_one_or_none()
            if pp:
                for k, v in data.items():
                    setattr(pp, k, v)
                await db.commit()
                await db.refresh(pp)
                pp_id = pp.id
        if pp_id is None:
            pp = ProduitProcess(**data)
            db.add(pp)
            await db.commit()
            await db.refresh(pp)
            pp_id = pp.id

        modele["_id"] = pp_id

        # Indexation RAG de toutes les sources
        for i, texte in enumerate(textes_bruts):
            if texte and texte.strip():
                nom_src = fichiers_noms[i] if i < len(fichiers_noms) else f"source_{i}"
                await _index_rag(texte, nom_src, pp_id)

        # Indexer aussi la modélisation structurée
        rag_modele = (
            f"Produit: {data['nom_produit']} | Famille: {data['famille']}\n"
            f"CTQ: {data['ctq_liste'][:500]}\n"
            f"Opérations: {data['operations'][:500]}"
        )
        await _index_rag(rag_modele, f"Agent1-{data['nom_produit']}", pp_id)

    except Exception as e:
        logger.error(f"Sauvegarde Agent1 : {e}")
        yield _sse("error", message=f"Erreur sauvegarde : {e}")
        return

    yield _sse("progress", step=5, total=5, message="Terminé !")
    yield _sse("done", modele=modele)


@router.post("/stream-fichier")
async def stream_fichier(
    files: List[UploadFile] = File(...),
    nom_produit: str = Form(""),
    operations:  str = Form(""),
    equipements: str = Form(""),
    controles:   str = Form(""),
    exigences:   str = Form(""),
    nc_observees:str = Form(""),
    enrichir_id: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    textes, noms = [], []
    for f in files:
        content = await f.read()
        ext = Path(f.filename).suffix.lstrip(".")
        with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
            tmp.write(content); tmp_path = tmp.name
        try:
            texte, _ = extract_text_and_ncs(tmp_path, ext, f.filename)
        except Exception as e:
            texte = f"[Erreur extraction {f.filename}: {e}]"
        finally:
            try: os.unlink(tmp_path)
            except Exception: pass
        textes.append(texte); noms.append(f.filename)

    parties = [f"FICHIER(S) : {', '.join(noms)}\n\n" + "\n\n---\n\n".join(t[:3000] for t in textes)]
    if operations:   parties.append(f"Opérations : {operations}")
    if equipements:  parties.append(f"Équipements : {equipements}")
    if controles:    parties.append(f"Contrôles : {controles}")
    if exigences:    parties.append(f"Exigences : {exigences}")
    if nc_observees: parties.append(f"NC observées : {nc_observees}")

    eid = int(enrichir_id) if enrichir_id and enrichir_id.isdigit() else None

    async def gen():
        async for chunk in _run_agent1(db, "\n\n".join(parties), nom_produit, noms, textes, eid):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/stream-formulaire")
async def stream_formulaire(
    nom_produit:         str = Form(""),
    famille:             str = Form(""),
    variantes:           str = Form(""),
    fonctions:           str = Form(""),
    exigences_client:    str = Form(""),
    exigences_normatives:str = Form(""),
    operations:          str = Form(""),
    equipements:         str = Form(""),
    parametres:          str = Form(""),
    controles:           str = Form(""),
    nc_observees:        str = Form(""),
    causes_connues:      str = Form(""),
    effets:              str = Form(""),
    source_nc:           str = Form(""),
    enrichir_id:         str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    parties = []
    if nom_produit:          parties.append(f"Produit : {nom_produit}" + (f" | Famille : {famille}" if famille else ""))
    if variantes:            parties.append(f"Variantes : {variantes}")
    if fonctions:            parties.append(f"Fonctions : {fonctions}")
    if exigences_client:     parties.append(f"Exigences client : {exigences_client}")
    if exigences_normatives: parties.append(f"Normes : {exigences_normatives}")
    if operations:           parties.append(f"Opérations : {operations}")
    if equipements:          parties.append(f"Équipements : {equipements}")
    if parametres:           parties.append(f"Paramètres : {parametres}")
    if controles:            parties.append(f"Contrôles : {controles}")
    if nc_observees:
        p = f"NC observées : {nc_observees}"
        if causes_connues: p += f"\nCauses : {causes_connues}"
        if effets:         p += f"\nEffets : {effets}"
        if source_nc:      p += f"\nSource : {source_nc}"
        parties.append(p)

    if not parties:
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "Aucune donnée saisie"}, status_code=400)

    eid = int(enrichir_id) if enrichir_id and enrichir_id.isdigit() else None

    async def gen():
        async for chunk in _run_agent1(db, "\n\n".join(parties), nom_produit, [], [], eid):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/enrichir/{pp_id}")
async def enrichir(
    pp_id: int,
    files:       List[UploadFile] = File(None),
    operations:  str = Form(""),
    equipements: str = Form(""),
    controles:   str = Form(""),
    nc_observees:str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Introuvable")

    textes, noms = [], []
    if files:
        for f in files:
            content = await f.read()
            ext = Path(f.filename).suffix.lstrip(".")
            with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
                tmp.write(content); tmp_path = tmp.name
            try:
                texte, _ = extract_text_and_ncs(tmp_path, ext, f.filename)
            except Exception: texte = ""
            finally:
                try: os.unlink(tmp_path)
                except Exception: pass
            textes.append(texte); noms.append(f.filename)

    parties = []
    if textes: parties.append("\n\n---\n\n".join(t[:3000] for t in textes))
    if operations:   parties.append(f"Nouvelles opérations : {operations}")
    if equipements:  parties.append(f"Nouveaux équipements : {equipements}")
    if controles:    parties.append(f"Nouveaux contrôles : {controles}")
    if nc_observees: parties.append(f"Nouvelles NC : {nc_observees}")

    async def gen():
        async for chunk in _run_agent1(db, "\n\n".join(parties), pp.nom_produit, noms, textes, pp_id):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/")
async def list_all(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).order_by(ProduitProcess.created_at.desc()))
    result = []
    for pp in r.scalars().all():
        ops, ctqs = [], []
        try: ops  = [o.get("nom", "") for o in json.loads(pp.operations or "[]")]
        except Exception: pass
        try: ctqs = [c.get("designation", "") for c in json.loads(pp.ctq_liste or "[]")]
        except Exception: pass
        result.append({
            "id": pp.id, "nom_produit": pp.nom_produit,
            "famille": pp.famille, "description": pp.description,
            "statut": pp.statut, "source": pp.source_fichier,
            "nb_operations": len(ops), "nb_ctq": len(ctqs),
            "operations_noms": ops[:8], "ctq_noms": ctqs[:6],
            "created_at": pp.created_at.isoformat() if pp.created_at else None,
        })
    return result


@router.get("/{pp_id}")
async def get_one(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Introuvable")
    return {
        "id": pp.id, "nom_produit": pp.nom_produit,
        "famille": pp.famille, "statut": pp.statut, "source": pp.source_fichier,
        "modele": json.loads(pp.analyse_ia) if pp.analyse_ia else {},
        "created_at": pp.created_at.isoformat() if pp.created_at else None,
    }


@router.delete("/{pp_id}")
async def delete_one(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Introuvable")
    await db.delete(pp); await db.commit()
    return {"ok": True}

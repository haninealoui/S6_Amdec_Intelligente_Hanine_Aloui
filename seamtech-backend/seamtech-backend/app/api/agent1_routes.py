"""
Agent 1 — Modélisation Produit/Process
POST /api/agent1/stream-fichier  SSE streaming depuis fichier + champs
GET  /api/agent1/                liste
GET  /api/agent1/{id}            détail
DELETE /api/agent1/{id}
"""
import json, logging, tempfile, os
from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.produit_process import ProduitProcess
from app.models.nc import NonConformite
from app.services.file_parser import extract_text_and_ncs
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent1", tags=["Agent1"])
settings = get_settings()

SYSTEM = """Tu es un expert AMDEC ISO 9001:2015 spécialisé en modélisation Produit-Process.
Analyse les données fournies et retourne UNIQUEMENT un JSON valide structurant :
- Le produit, ses variantes et ses fonctions
- Les CTQ (Caractéristiques Critiques pour la Qualité)
- Les opérations du process avec équipements, paramètres et contrôles
- La matrice Opération ↔ CTQ
- Les zones à risque identifiées
Sois exhaustif. Pour les champs manquants propose des valeurs typiques du secteur."""

JSON_FORMAT = {
    "produit": {
        "nom": "string",
        "famille": "string",
        "variantes": ["string"],
        "fonctions": ["string"],
        "description": "string"
    },
    "exigences": {
        "client": ["string"],
        "normatives": ["ISO 9001:2015"],
        "reglementaires": ["string"],
        "securite": ["string"]
    },
    "ctq": [
        {"id": "CTQ-01", "designation": "string", "specification": "string", "unite": "string", "critique": True}
    ],
    "process": {
        "operations": [
            {
                "id": "OP-01",
                "nom": "string",
                "description": "string",
                "equipements": ["string"],
                "parametres_cles": ["string"],
                "controles_preventifs": ["string"],
                "controles_detectifs": ["string"],
                "ctq_impactees": ["CTQ-01"],
                "documents": ["string"]
            }
        ]
    },
    "matrice_op_ctq": {"OP-01": ["CTQ-01"]},
    "zones_risque": ["string"],
    "synthese": "string"
}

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


async def _run_agent1(db: AsyncSession, contexte: str, fichier_nom: str, nom_produit: str, niveau: str):
    yield _sse("progress", step=1, total=4, message="Collecte des données...")

    try:
        ncs = (await db.execute(select(NonConformite).limit(10))).scalars().all()
        if ncs:
            nc_str = "\n".join(
                f"- [{n.reference}] {n.nc} | Processus: {n.processus} | Cause: {n.cause or 'NC'}"
                for n in ncs
            )
            contexte += f"\n\nNC HISTORIQUES BASE:\n{nc_str}"
    except Exception:
        pass

    niveau_txt = "exhaustive" if niveau == "approfondi" else "complète"
    prompt = f"""Génère une modélisation Produit-Process AMDEC {niveau_txt} à partir de ces données.

DONNÉES:
{contexte}

FORMAT JSON ATTENDU:
{json.dumps(JSON_FORMAT, ensure_ascii=False, indent=2)}

Retourne UNIQUEMENT le JSON valide, sans texte avant ni après."""

    yield _sse("progress", step=2, total=4, message="Analyse llama3.2 en cours...")

    full = ""
    try:
        async with httpx.AsyncClient(timeout=360) as client:
            async with client.stream(
                "POST", f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM},
                        {"role": "user", "content": prompt}
                    ],
                    "stream": True,
                    "options": {"temperature": 0.15}
                }
            ) as resp:
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        full += chunk.get("message", {}).get("content", "")
                        if chunk.get("done"):
                            break
                    except Exception:
                        continue
    except Exception as e:
        yield _sse("error", message=f"Erreur llama3.2: {e}")
        return

    yield _sse("progress", step=3, total=4, message="Structuration des données...")

    modele = _parse(full)
    if not modele:
        yield _sse("error", message="Impossible de structurer la réponse. Réessayez avec plus de données.")
        return

    yield _sse("progress", step=4, total=4, message="Sauvegarde en base...")

    try:
        pp = ProduitProcess(
            nom_produit=nom_produit or modele.get("produit", {}).get("nom", "Sans nom"),
            famille=modele.get("produit", {}).get("famille", ""),
            variantes=json.dumps(modele.get("produit", {}).get("variantes", []), ensure_ascii=False),
            fonctions=json.dumps(modele.get("produit", {}).get("fonctions", []), ensure_ascii=False),
            exigences_client=json.dumps(modele.get("exigences", {}).get("client", []), ensure_ascii=False),
            exigences_normatives=json.dumps(modele.get("exigences", {}).get("normatives", []), ensure_ascii=False),
            ctq_liste=json.dumps(modele.get("ctq", []), ensure_ascii=False),
            operations=json.dumps(modele.get("process", {}).get("operations", []), ensure_ascii=False),
            matrice_op_ctq=json.dumps(modele.get("matrice_op_ctq", {}), ensure_ascii=False),
            analyse_ia=json.dumps(modele, ensure_ascii=False),
            source_fichier=fichier_nom or "formulaire",
            statut="brouillon",
        )
        db.add(pp)
        await db.commit()
        await db.refresh(pp)
        modele["_id"] = pp.id
    except Exception as e:
        logger.error(f"Sauvegarde Agent1: {e}")

    yield _sse("done", modele=modele)


@router.post("/stream-fichier")
async def stream_fichier(
    file: UploadFile = File(...),
    nom_produit: str = Form(""),
    operations: str = Form(""),
    equipements: str = Form(""),
    controles: str = Form(""),
    exigences: str = Form(""),
    nc_observees: str = Form(""),
    niveau: str = Form("standard"),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    ext = Path(file.filename).suffix.lstrip(".")
    with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    try:
        texte, _ = extract_text_and_ncs(tmp_path, ext, file.filename)
    finally:
        os.unlink(tmp_path)

    parties = [f"FICHIER ({file.filename}):\n{texte[:5000]}"]
    if nom_produit:  parties.append(f"Produit: {nom_produit}")
    if operations:   parties.append(f"Opérations: {operations}")
    if equipements:  parties.append(f"Équipements: {equipements}")
    if controles:    parties.append(f"Contrôles: {controles}")
    if exigences:    parties.append(f"Exigences: {exigences}")
    if nc_observees: parties.append(f"NC observées: {nc_observees}")
    contexte = "\n\n".join(parties)

    async def gen():
        async for chunk in _run_agent1(db, contexte, file.filename, nom_produit, niveau):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/stream-formulaire")
async def stream_formulaire(
    nom_produit: str = Form(""),
    famille: str = Form(""),
    variantes: str = Form(""),
    fonctions: str = Form(""),
    exigences_client: str = Form(""),
    exigences_normatives: str = Form(""),
    operations: str = Form(""),
    equipements: str = Form(""),
    parametres: str = Form(""),
    controles: str = Form(""),
    nc_observees: str = Form(""),
    causes_connues: str = Form(""),
    effets: str = Form(""),
    source_nc: str = Form(""),
    niveau: str = Form("standard"),
    db: AsyncSession = Depends(get_db),
):
    parties = []
    if nom_produit:         parties.append(f"Produit: {nom_produit}" + (f" | Famille: {famille}" if famille else ""))
    if variantes:           parties.append(f"Variantes: {variantes}")
    if fonctions:           parties.append(f"Fonctions: {fonctions}")
    if exigences_client:    parties.append(f"Exigences client: {exigences_client}")
    if exigences_normatives:parties.append(f"Normes: {exigences_normatives}")
    if operations:          parties.append(f"Opérations: {operations}")
    if equipements:         parties.append(f"Équipements: {equipements}")
    if parametres:          parties.append(f"Paramètres clés: {parametres}")
    if controles:           parties.append(f"Contrôles: {controles}")
    if nc_observees:
        nc_part = f"NC observées: {nc_observees}"
        if causes_connues: nc_part += f"\nCauses: {causes_connues}"
        if effets:         nc_part += f"\nEffets: {effets}"
        if source_nc:      nc_part += f"\nSource: {source_nc}"
        parties.append(nc_part)
    contexte = "\n\n".join(parties)

    if not contexte.strip():
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "Aucune donnée saisie"}, status_code=400)

    async def gen():
        async for chunk in _run_agent1(db, contexte, "", nom_produit, niveau):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/")
async def list_all(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).order_by(ProduitProcess.created_at.desc()))
    items = r.scalars().all()
    result = []
    for pp in items:
        ops = []
        if pp.operations:
            try:
                ops = [o.get("nom", "") for o in json.loads(pp.operations)]
            except Exception:
                pass
        ctqs = []
        if pp.ctq_liste:
            try:
                ctqs = [c.get("designation", "") for c in json.loads(pp.ctq_liste)]
            except Exception:
                pass
        result.append({
            "id": pp.id,
            "nom_produit": pp.nom_produit,
            "famille": pp.famille,
            "statut": pp.statut,
            "source": pp.source_fichier,
            "nb_operations": len(ops),
            "nb_ctq": len(ctqs),
            "operations_noms": ops,
            "ctq_noms": ctqs,
            "created_at": pp.created_at.isoformat() if pp.created_at else None,
        })
    return result


@router.get("/{pp_id}")
async def get_one(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, "Introuvable")
    return {
        "id": pp.id,
        "nom_produit": pp.nom_produit,
        "famille": pp.famille,
        "statut": pp.statut,
        "source": pp.source_fichier,
        "modele": json.loads(pp.analyse_ia) if pp.analyse_ia else {},
        "created_at": pp.created_at.isoformat() if pp.created_at else None,
    }


@router.delete("/{pp_id}")
async def delete_one(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, "Introuvable")
    await db.delete(pp)
    await db.commit()
    return {"ok": True}


@router.post("/enrichir/{pp_id}")
async def enrichir_modelisation(
    pp_id: int,
    file: UploadFile = File(None),
    nom_produit: str = Form(""),
    operations: str = Form(""),
    equipements: str = Form(""),
    controles: str = Form(""),
    exigences: str = Form(""),
    nc_observees: str = Form(""),
    niveau: str = Form("standard"),
    db: AsyncSession = Depends(get_db),
):
    """Enrichit une modélisation existante avec de nouvelles données"""
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, "Modélisation introuvable")

    modele_existant = json.loads(pp.analyse_ia) if pp.analyse_ia else {}
    parties = [f"MODÉLISATION EXISTANTE:\n{json.dumps(modele_existant, ensure_ascii=False)[:2000]}"]

    if file:
        content = await file.read()
        ext = Path(file.filename).suffix.lstrip(".")
        with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
            tmp.write(content); tmp_path = tmp.name
        try:
            texte, _ = extract_text_and_ncs(tmp_path, ext, file.filename)
        finally:
            os.unlink(tmp_path)
        parties.append(f"NOUVEAU FICHIER ({file.filename}):\n{texte[:4000]}")

    if operations:   parties.append(f"Nouvelles opérations: {operations}")
    if equipements:  parties.append(f"Nouveaux équipements: {equipements}")
    if controles:    parties.append(f"Nouveaux contrôles: {controles}")
    if nc_observees: parties.append(f"Nouvelles NC: {nc_observees}")

    contexte = "\n\n".join(parties)

    async def gen():
        async for chunk in _run_agent1(db, contexte, file.filename if file else "", pp.nom_produit, niveau):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

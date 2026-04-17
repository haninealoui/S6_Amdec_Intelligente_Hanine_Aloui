"""
Routes Agent 2 — Défauts/Causes/Effets avec SSE streaming
Connecté aux données terrain réelles (NC base, audits)
Validation assistée + audit trail
"""
import json, logging, tempfile, os
from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from pydantic import BaseModel
from typing import Optional
from app.db.database import get_db
from app.models.analyse_defauts import AnalyseDefauts
from app.models.produit_process import ProduitProcess
from app.models.nc import NonConformite
from app.services.agent2_service import AGENT2_SYSTEM, AGENT2_JSON_FORMAT, _compute_ipr
from app.services.file_parser import extract_text_and_ncs
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent2", tags=["Agent 2 - Défauts/Causes/Effets"])
settings = get_settings()


def _sse(t: str, d: dict) -> str:
    return f"data: {json.dumps({'type': t, **d}, ensure_ascii=False)}\n\n"


def _parse_json(raw: str) -> dict:
    clean = raw.strip()
    for tag in ["```json", "```"]:
        if tag in clean:
            parts = clean.split(tag)
            clean = parts[1].split("```")[0].strip() if len(parts) > 1 else clean
            break
    try:
        return json.loads(clean)
    except Exception:
        try:
            s, e = clean.find("{"), clean.rfind("}") + 1
            if s >= 0 and e > s:
                return json.loads(clean[s:e])
        except Exception:
            pass
    return {"defauts": [], "synthese": {}, "erreur": "Parsing partiel"}


async def _stream_agent2(
    db: AsyncSession,
    modele_agent1: dict = None,
    contexte_texte: str = "",
    fichier_texte: str = "",
    fichier_nom: str = "",
    utiliser_nc_base: bool = True,
    niveau: str = "standard",
    focalisation: str = "equilibre",
):
    """Générateur SSE Agent 2"""

    yield _sse("progress", {"step": 1, "total": 6, "message": "Collecte des données terrain..."})

    contexte_parts = []

    # Source 1 : Modèle Agent 1
    if modele_agent1 and modele_agent1.get("process"):
        ops = modele_agent1.get("process", {}).get("operations", [])
        ctqs = modele_agent1.get("ctq", [])
        matrice = modele_agent1.get("matrice_op_ctq", {})
        contexte_parts.append(
            f"MODÈLE PRODUIT-PROCESS (Agent 1) :\n"
            f"Opérations: {json.dumps(ops, ensure_ascii=False)}\n"
            f"CTQ: {json.dumps(ctqs, ensure_ascii=False)}\n"
            f"Matrice Op↔CTQ: {json.dumps(matrice, ensure_ascii=False)}"
        )

    # Source 2 : NC en base PostgreSQL (données terrain réelles)
    if utiliser_nc_base:
        try:
            ncs = (await db.execute(
                select(NonConformite).order_by(desc(NonConformite.ipr)).limit(15)
            )).scalars().all()
            if ncs:
                ncs_str = "\n".join([
                    f"- [{n.reference}] Processus:{n.processus} | NC:{n.nc} | "
                    f"Cause:{n.cause or 'NC'} | Effet:{n.effet or 'NC'} | "
                    f"IPR:{n.ipr} | Etat:{n.etat}"
                    for n in ncs
                ])
                contexte_parts.append(f"NC HISTORIQUES EN BASE (données terrain réelles) :\n{ncs_str}")
                yield _sse("info", {"message": f"{len(ncs)} NC récupérées depuis PostgreSQL"})
        except Exception as e:
            logger.warning(f"Erreur récupération NC: {e}")

    # Source 3 : Fichier uploadé
    if fichier_texte:
        contexte_parts.append(f"DOCUMENT QUALITÉ ({fichier_nom}) :\n{fichier_texte[:4000]}")

    # Source 4 : Contexte texte additionnel
    if contexte_texte:
        contexte_parts.append(f"INFORMATIONS COMPLÉMENTAIRES :\n{contexte_texte}")

    if not contexte_parts:
        yield _sse("error", {"message": "Aucune source de données fournie"})
        return

    yield _sse("progress", {"step": 2, "total": 6, "message": "Construction du contexte AMDEC..."})

    contexte_complet = "\n\n".join(contexte_parts)

    niveau_txt = "exhaustive (tous les défauts possibles)" if niveau == "approfondi" else "complète et structurée"
    focc_txt = {
        "produit": "focalisée sur les défauts produit (dimensions, esthétique, performance, sécurité)",
        "process": "focalisée sur les défauts process (réglage, séquence, paramètres, oublis)",
    }.get(focalisation, "équilibrée produit et process")

    prompt = f"""Analyse AMDEC {niveau_txt}, {focc_txt}.

DONNÉES DISPONIBLES :
{contexte_complet}

INSTRUCTIONS OBLIGATOIRES :
1. Pour CHAQUE opération identifiée, génère TOUS les défauts potentiels
2. Pour chaque défaut, classe les causes selon les 6M (sois précis — pas de cause vague)
3. Évalue les effets sur 4 niveaux : produit, client, entreprise, conformité ISO
4. Vérifie la couverture des contrôles (OK/partielle/absente)
5. Évalue G/O/D et calcule l'IPR
6. Intègre les NC historiques comme défauts avérés (pas seulement potentiels)
7. Marque les incertitudes avec "À confirmer terrain"
8. Aucun défaut sans CTQ ou opération associée
9. Aucune cause vague (ex: "erreur humaine" → préciser "opérateur non formé sur le réglage X")

FORMAT JSON ATTENDU :
{AGENT2_JSON_FORMAT}

Retourne UNIQUEMENT le JSON valide."""

    yield _sse("progress", {"step": 3, "total": 6, "message": "Analyse llama3.2 en cours — identification défauts..."})

    full_response = ""
    try:
        async with httpx.AsyncClient(timeout=360) as client:
            async with client.stream(
                "POST", f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": AGENT2_SYSTEM},
                        {"role": "user", "content": prompt}
                    ],
                    "stream": True,
                    "options": {"temperature": 0.15}
                }
            ) as response:
                token_count = 0
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        token = chunk.get("message", {}).get("content", "")
                        full_response += token
                        token_count += len(token)
                        # Envoyer progression tous les 500 tokens
                        if token_count % 500 < 5:
                            yield _sse("progress", {
                                "step": 3, "total": 6,
                                "message": f"Génération en cours... ({len(full_response)} caractères)"
                            })
                        if chunk.get("done"):
                            break
                    except Exception:
                        continue
    except Exception as e:
        yield _sse("error", {"message": f"Erreur llama3.2: {str(e)}"})
        return

    yield _sse("progress", {"step": 4, "total": 6, "message": "Structuration et validation des données..."})

    resultat = _parse_json(full_response)
    defauts = resultat.get("defauts", [])

    yield _sse("progress", {"step": 5, "total": 6, "message": f"Sauvegarde de {len(defauts)} défauts en PostgreSQL..."})

    # Sauvegarde en BD
    saved_ids = []
    audit_trail = {
        "sources": [],
        "nb_defauts": len(defauts),
        "timestamp": __import__("datetime").datetime.now().isoformat(),
        "modele": settings.ollama_model,
        "niveau": niveau,
    }
    if modele_agent1: audit_trail["sources"].append("Agent 1")
    if utiliser_nc_base: audit_trail["sources"].append("NC PostgreSQL")
    if fichier_nom: audit_trail["sources"].append(fichier_nom)
    if contexte_texte: audit_trail["sources"].append("Texte utilisateur")

    for d in defauts:
        try:
            causes = d.get("causes", {})
            effets = d.get("effets", {})
            scores = d.get("scores", {})
            ctrl = d.get("controles_existants", {})
            g = max(1, min(10, int(scores.get("gravite", 5))))
            o = max(1, min(10, int(scores.get("occurrence", 4))))
            det = max(1, min(10, int(scores.get("detection", 6))))
            calc = _compute_ipr(g, o, det)

            obj = AnalyseDefauts(
                operation=d.get("operation", ""),
                ctq=d.get("ctq", ""),
                defaut=d.get("defaut", ""),
                type_defaut=d.get("type_defaut", "Process"),
                formulation_std=d.get("formulation_std", d.get("defaut", "")[:100]),
                cause_main_oeuvre=causes.get("main_oeuvre", ""),
                cause_machine=causes.get("machine", ""),
                cause_methode=causes.get("methode", ""),
                cause_matiere=causes.get("matiere", ""),
                cause_milieu=causes.get("milieu", ""),
                cause_mesure=causes.get("mesure", ""),
                causes_json=json.dumps(causes, ensure_ascii=False),
                effet_produit=effets.get("produit", ""),
                effet_client=effets.get("client", ""),
                effet_entreprise=effets.get("entreprise", ""),
                effet_conformite=effets.get("conformite", ""),
                effets_json=json.dumps(effets, ensure_ascii=False),
                controles_preventifs=json.dumps(ctrl.get("preventifs", []), ensure_ascii=False),
                controles_detectifs=json.dumps(ctrl.get("detectifs", []), ensure_ascii=False),
                couverture_controle=ctrl.get("couverture", "absente"),
                gravite=calc["gravite"], occurrence=calc["occurrence"],
                detection=calc["detection"], ipr=calc["ipr"], priorite=calc["priorite"],
                incertitudes=d.get("incertitudes", ""),
                statut_validation="à_valider",
                source_donnees=", ".join(audit_trail["sources"]),
                commentaire_ia=json.dumps(audit_trail, ensure_ascii=False),
            )
            db.add(obj)
            saved_ids.append(obj)
        except Exception as e:
            logger.error(f"Erreur sauvegarde défaut: {e}")

    try:
        await db.commit()
    except Exception as e:
        logger.error(f"Erreur commit: {e}")

    yield _sse("progress", {"step": 6, "total": 6, "message": "Terminé !"})
    yield _sse("done", {
        "defauts": defauts,
        "synthese": resultat.get("synthese", {}),
        "audit_trail": audit_trail,
        "message": f"Agent 2 : {len(defauts)} défauts analysés et sauvegardés"
    })


@router.post("/stream")
async def agent2_stream(
    db: AsyncSession = Depends(get_db),
    agent1_id: Optional[int] = None,
    contexte_texte: str = Form(""),
    utiliser_nc_base: bool = Form(True),
    niveau: str = Form("standard"),
    focalisation: str = Form("equilibre"),
):
    """Agent 2 — SSE depuis formulaire"""
    modele_agent1 = {}
    if agent1_id:
        r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == agent1_id))
        pp = r.scalar_one_or_none()
        if pp and pp.analyse_ia:
            modele_agent1 = json.loads(pp.analyse_ia)

    async def gen():
        async for chunk in _stream_agent2(
            db, modele_agent1, contexte_texte, "", "", utiliser_nc_base, niveau, focalisation
        ):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/stream-fichier")
async def agent2_stream_fichier(
    file: UploadFile = File(...),
    agent1_id: str = Form(""),
    utiliser_nc_base: str = Form("true"),
    niveau: str = Form("standard"),
    focalisation: str = Form("equilibre"),
    db: AsyncSession = Depends(get_db),
):
    """Agent 2 — SSE depuis fichier"""
    content = await file.read()
    ext = Path(file.filename).suffix.lstrip(".")
    with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    try:
        texte, _ = extract_text_and_ncs(tmp_path, ext, file.filename)
    finally:
        os.unlink(tmp_path)

    modele_a1 = {}
    if agent1_id and agent1_id.isdigit():
        r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == int(agent1_id)))
        pp = r.scalar_one_or_none()
        if pp and pp.analyse_ia:
            modele_a1 = json.loads(pp.analyse_ia)

    nc_base = utiliser_nc_base.lower() == "true"

    async def gen():
        async for chunk in _stream_agent2(
            db, modele_a1, "", texte, file.filename, nc_base, niveau, focalisation
        ):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/")
async def list_analyses(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(AnalyseDefauts).order_by(desc(AnalyseDefauts.ipr)).limit(300))
    return [
        {"id": i.id, "operation": i.operation, "ctq": i.ctq, "defaut": i.defaut,
         "type_defaut": i.type_defaut, "gravite": i.gravite, "occurrence": i.occurrence,
         "detection": i.detection, "ipr": i.ipr, "priorite": i.priorite,
         "couverture_controle": i.couverture_controle,
         "statut_validation": i.statut_validation, "source_donnees": i.source_donnees,
         "cause_machine": i.cause_machine, "cause_methode": i.cause_methode,
         "cause_main_oeuvre": i.cause_main_oeuvre, "cause_matiere": i.cause_matiere,
         "cause_milieu": i.cause_milieu, "cause_mesure": i.cause_mesure,
         "effet_produit": i.effet_produit, "effet_client": i.effet_client,
         "effet_entreprise": i.effet_entreprise, "effet_conformite": i.effet_conformite,
         "controles_preventifs": i.controles_preventifs, "controles_detectifs": i.controles_detectifs,
         "incertitudes": i.incertitudes,
         }
        for i in r.scalars().all()
    ]


@router.put("/{analyse_id}/valider")
async def valider_analyse(analyse_id: int, db: AsyncSession = Depends(get_db)):
    """Validation humaine d'un défaut avant scoring final"""
    r = await db.execute(select(AnalyseDefauts).where(AnalyseDefauts.id == analyse_id))
    a = r.scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Analyse introuvable")
    a.statut_validation = "validé"
    await db.commit()
    return {"message": "Défaut validé", "id": analyse_id}


@router.put("/{analyse_id}")
async def update_analyse(analyse_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    """Mise à jour manuelle d'un défaut (ajustement utilisateur)"""
    r = await db.execute(select(AnalyseDefauts).where(AnalyseDefauts.id == analyse_id))
    a = r.scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Analyse introuvable")
    for k, v in data.items():
        if hasattr(a, k):
            setattr(a, k, v)
    if any(k in data for k in ["gravite", "occurrence", "detection"]):
        calc = _compute_ipr(a.gravite or 5, a.occurrence or 4, a.detection or 6)
        a.ipr = calc["ipr"]
        a.priorite = calc["priorite"]
    await db.commit()
    return {"message": "Mis à jour"}


@router.delete("/{analyse_id}")
async def delete_analyse(analyse_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(AnalyseDefauts).where(AnalyseDefauts.id == analyse_id))
    a = r.scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Introuvable")
    await db.delete(a)
    await db.commit()
    return {"message": "Supprimé"}

"""
Routes API — Agent 2 : Défauts-Causes-Effets
POST /api/agent2/depuis-agent1/{id}  → analyse depuis modèle Agent 1
POST /api/agent2/texte               → analyse depuis texte
POST /api/agent2/fichier             → analyse depuis fichier
POST /api/agent2/nc-existantes       → analyse NC en base
GET  /api/agent2/                    → liste analyses
GET  /api/agent2/{id}                → détail analyse
"""
import json
import logging
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from pydantic import BaseModel
from typing import Optional
from app.db.database import get_db
from app.models.analyse_defauts import AnalyseDefauts
from app.models.produit_process import ProduitProcess
from app.models.nc import NonConformite
from app.services.agent2_service import (
    analyser_depuis_modele_agent1,
    analyser_depuis_texte,
    analyser_depuis_fichier,
    analyser_nc_existantes,
    _compute_ipr,
)
from app.services.file_parser import extract_text_and_ncs

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent2", tags=["Agent 2 - Défauts/Causes/Effets"])


class TexteAgent2Request(BaseModel):
    description_produit: str
    description_process: str
    donnees_terrain: Optional[str] = ""
    produit_process_id: Optional[int] = None


def _sauvegarder_defauts(defauts: list, pp_id: int = None, source: str = "agent2") -> list:
    """Convertit la liste de défauts IA en objets AnalyseDefauts"""
    objets = []
    for d in defauts:
        causes = d.get("causes", {})
        effets = d.get("effets", {})
        scores = d.get("scores", {})
        ctrl = d.get("controles_existants", {})

        g = scores.get("gravite", 5)
        o = scores.get("occurrence", 4)
        det = scores.get("detection", 6)
        calc = _compute_ipr(g, o, det)

        obj = AnalyseDefauts(
            produit_process_id=pp_id,
            operation=d.get("operation", ""),
            ctq=d.get("ctq", ""),
            defaut=d.get("defaut", ""),
            type_defaut=d.get("type_defaut", "Process"),
            formulation_std=d.get("formulation_std", ""),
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
            gravite=calc["gravite"],
            occurrence=calc["occurrence"],
            detection=calc["detection"],
            ipr=calc["ipr"],
            priorite=calc["priorite"],
            incertitudes=d.get("incertitudes", ""),
            statut_validation=d.get("statut_validation", "à_valider"),
            source_donnees=source,
        )
        objets.append(obj)
    return objets


@router.post("/depuis-agent1/{pp_id}")
async def analyser_depuis_agent1(pp_id: int, db: AsyncSession = Depends(get_db)):
    """Agent 2 depuis modèle Agent 1 existant"""
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, "Modélisation Agent 1 introuvable")

    modele = json.loads(pp.analyse_ia) if pp.analyse_ia else {}
    logger.info(f"Agent 2 depuis Agent 1 id={pp_id}: {pp.nom_produit}")

    try:
        resultat = analyser_depuis_modele_agent1(modele)
        defauts = resultat.get("defauts", [])
        objets = _sauvegarder_defauts(defauts, pp_id, f"Agent1-{pp.nom_produit}")
        for obj in objets:
            db.add(obj)
        await db.commit()
        return {
            "produit": pp.nom_produit,
            "nb_defauts": len(defauts),
            "synthese": resultat.get("synthese", {}),
            "defauts": defauts,
            "message": f"Agent 2 : {len(defauts)} défauts analysés"
        }
    except Exception as e:
        raise HTTPException(500, f"Erreur Agent 2: {str(e)}")


@router.post("/texte")
async def analyser_texte(req: TexteAgent2Request, db: AsyncSession = Depends(get_db)):
    """Agent 2 depuis description textuelle"""
    logger.info("Agent 2 — texte")
    try:
        resultat = analyser_depuis_texte(
            req.description_produit, req.description_process, req.donnees_terrain
        )
        defauts = resultat.get("defauts", [])
        objets = _sauvegarder_defauts(defauts, req.produit_process_id, "texte_libre")
        for obj in objets:
            db.add(obj)
        await db.commit()
        return {
            "nb_defauts": len(defauts),
            "synthese": resultat.get("synthese", {}),
            "defauts": defauts,
            "message": f"Agent 2 : {len(defauts)} défauts analysés"
        }
    except Exception as e:
        raise HTTPException(500, f"Erreur Agent 2: {str(e)}")


@router.post("/fichier")
async def analyser_fichier(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    """Agent 2 depuis fichier uploadé (rapport qualité, NC, audit...)"""
    logger.info(f"Agent 2 — fichier: {file.filename}")
    try:
        content = await file.read()
        import tempfile, os
        from pathlib import Path
        ext = Path(file.filename).suffix.lstrip(".")
        with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        texte, _ = extract_text_and_ncs(tmp_path, ext, file.filename)
        os.unlink(tmp_path)

        resultat = analyser_depuis_fichier(texte, file.filename)
        defauts = resultat.get("defauts", [])
        objets = _sauvegarder_defauts(defauts, None, file.filename)
        for obj in objets:
            db.add(obj)
        await db.commit()
        return {
            "fichier": file.filename,
            "nb_defauts": len(defauts),
            "synthese": resultat.get("synthese", {}),
            "defauts": defauts,
            "message": f"Agent 2 : {len(defauts)} défauts extraits et analysés"
        }
    except Exception as e:
        raise HTTPException(500, f"Erreur Agent 2: {str(e)}")


@router.post("/nc-existantes")
async def analyser_ncs_base(db: AsyncSession = Depends(get_db)):
    """Agent 2 sur les NC existantes en PostgreSQL"""
    ncs = (await db.execute(
        select(NonConformite).order_by(desc(NonConformite.ipr)).limit(20)
    )).scalars().all()
    if not ncs:
        raise HTTPException(404, "Aucune NC en base de données")

    ncs_dict = [
        {"reference": n.reference, "processus": n.processus, "nc": n.nc,
         "cause": n.cause, "effet": n.effet, "etat": n.etat, "ipr": n.ipr}
        for n in ncs
    ]
    try:
        resultat = analyser_nc_existantes(ncs_dict)
        defauts = resultat.get("defauts", [])
        objets = _sauvegarder_defauts(defauts, None, "NC_base_PostgreSQL")
        for obj in objets:
            db.add(obj)
        await db.commit()
        return {
            "nb_nc_analysees": len(ncs),
            "nb_defauts": len(defauts),
            "synthese": resultat.get("synthese", {}),
            "defauts": defauts,
        }
    except Exception as e:
        raise HTTPException(500, f"Erreur Agent 2: {str(e)}")


@router.get("/")
async def list_analyses(db: AsyncSession = Depends(get_db)):
    """Liste toutes les analyses défauts"""
    r = await db.execute(
        select(AnalyseDefauts).order_by(desc(AnalyseDefauts.ipr)).limit(200)
    )
    items = r.scalars().all()
    return [
        {
            "id": i.id, "operation": i.operation, "ctq": i.ctq,
            "defaut": i.defaut, "type_defaut": i.type_defaut,
            "gravite": i.gravite, "occurrence": i.occurrence,
            "detection": i.detection, "ipr": i.ipr, "priorite": i.priorite,
            "couverture_controle": i.couverture_controle,
            "statut_validation": i.statut_validation,
            "source_donnees": i.source_donnees,
        }
        for i in items
    ]


@router.get("/{analyse_id}")
async def get_analyse(analyse_id: int, db: AsyncSession = Depends(get_db)):
    """Détail complet d'une analyse défaut"""
    r = await db.execute(select(AnalyseDefauts).where(AnalyseDefauts.id == analyse_id))
    a = r.scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Analyse introuvable")
    return {
        "id": a.id, "operation": a.operation, "ctq": a.ctq,
        "defaut": a.defaut, "type_defaut": a.type_defaut, "formulation_std": a.formulation_std,
        "causes": {
            "main_oeuvre": a.cause_main_oeuvre, "machine": a.cause_machine,
            "methode": a.cause_methode, "matiere": a.cause_matiere,
            "milieu": a.cause_milieu, "mesure": a.cause_mesure,
        },
        "effets": {
            "produit": a.effet_produit, "client": a.effet_client,
            "entreprise": a.effet_entreprise, "conformite": a.effet_conformite,
        },
        "controles": {
            "preventifs": json.loads(a.controles_preventifs or "[]"),
            "detectifs": json.loads(a.controles_detectifs or "[]"),
            "couverture": a.couverture_controle,
        },
        "scores": {"gravite": a.gravite, "occurrence": a.occurrence,
                   "detection": a.detection, "ipr": a.ipr, "priorite": a.priorite},
        "incertitudes": a.incertitudes,
        "statut_validation": a.statut_validation,
        "source_donnees": a.source_donnees,
    }

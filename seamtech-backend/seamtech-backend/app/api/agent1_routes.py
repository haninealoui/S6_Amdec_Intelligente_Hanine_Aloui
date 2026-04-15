"""
Routes API — Agent 1 : Modélisation Produit-Process
POST /api/agent1/texte          → depuis description texte libre
POST /api/agent1/formulaire     → depuis formulaire manuel
POST /api/agent1/fichier        → depuis fichier uploadé
GET  /api/agent1/               → liste des modélisations
GET  /api/agent1/{id}           → détail d'une modélisation
DELETE /api/agent1/{id}         → suppression
"""
import json
import logging
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import Optional
from app.db.database import get_db
from app.models.produit_process import ProduitProcess
from app.services.agent1_service import (
    modeliser_depuis_texte,
    modeliser_depuis_fichier,
    modeliser_depuis_formulaire
)
from app.services.file_parser import extract_text_and_ncs

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent1", tags=["Agent 1 - Produit-Process"])


class TexteRequest(BaseModel):
    description: str
    nom_produit: Optional[str] = None


class FormulaireRequest(BaseModel):
    nom_produit: str
    fonctions: str
    operations: str
    equipements: str
    controles: str
    exigences: str
    variantes: Optional[str] = ""


def _sauvegarder_modele(modele: dict, source: str = "manuel") -> dict:
    """Prépare les données pour la sauvegarde en BD"""
    produit = modele.get("produit", {})
    return {
        "nom_produit": produit.get("nom", "Sans nom"),
        "variantes": json.dumps(produit.get("variantes", []), ensure_ascii=False),
        "fonctions": produit.get("fonctions_principales", []),
        "famille": produit.get("famille", ""),
        "exigences_client": json.dumps(
            modele.get("exigences", {}).get("client", []), ensure_ascii=False),
        "exigences_normatives": json.dumps(
            modele.get("exigences", {}).get("normatives", []), ensure_ascii=False),
        "ctq_liste": json.dumps(modele.get("ctq", []), ensure_ascii=False),
        "operations": json.dumps(
            modele.get("process", {}).get("operations", []), ensure_ascii=False),
        "equipements": json.dumps([], ensure_ascii=False),
        "controles": json.dumps([], ensure_ascii=False),
        "parametres_cles": json.dumps([], ensure_ascii=False),
        "matrice_op_ctq": json.dumps(modele.get("matrice_op_ctq", {}), ensure_ascii=False),
        "analyse_ia": json.dumps(modele, ensure_ascii=False),
        "source_fichier": source,
        "statut": "brouillon",
    }


@router.post("/texte")
async def modeliser_texte(req: TexteRequest, db: AsyncSession = Depends(get_db)):
    """Modélisation depuis description texte libre"""
    logger.info(f"Agent 1 — texte libre: {req.description[:80]}...")
    try:
        modele = modeliser_depuis_texte(req.description)
        if req.nom_produit and "produit" in modele:
            modele["produit"]["nom"] = req.nom_produit

        data = _sauvegarder_modele(modele, "texte_libre")
        pp = ProduitProcess(**data)
        db.add(pp)
        await db.commit()
        await db.refresh(pp)

        return {"id": pp.id, "modele": modele, "message": "Modélisation Agent 1 réussie"}
    except Exception as e:
        logger.error(f"Erreur Agent 1 texte: {e}")
        raise HTTPException(500, f"Erreur Agent 1: {str(e)}")


@router.post("/formulaire")
async def modeliser_formulaire(req: FormulaireRequest, db: AsyncSession = Depends(get_db)):
    """Modélisation depuis formulaire manuel"""
    logger.info(f"Agent 1 — formulaire: {req.nom_produit}")
    try:
        modele = modeliser_depuis_formulaire(
            nom_produit=req.nom_produit,
            fonctions=req.fonctions,
            operations=req.operations,
            equipements=req.equipements,
            controles=req.controles,
            exigences=req.exigences,
            variantes=req.variantes,
        )
        data = _sauvegarder_modele(modele, "formulaire")
        pp = ProduitProcess(**data)
        db.add(pp)
        await db.commit()
        await db.refresh(pp)

        return {"id": pp.id, "modele": modele, "message": "Modélisation Agent 1 réussie"}
    except Exception as e:
        logger.error(f"Erreur Agent 1 formulaire: {e}")
        raise HTTPException(500, f"Erreur Agent 1: {str(e)}")


@router.post("/fichier")
async def modeliser_fichier(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    """Modélisation depuis fichier uploadé"""
    logger.info(f"Agent 1 — fichier: {file.filename}")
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

        modele = modeliser_depuis_fichier(texte[:6000], file.filename)
        data = _sauvegarder_modele(modele, file.filename)
        pp = ProduitProcess(**data)
        db.add(pp)
        await db.commit()
        await db.refresh(pp)

        return {"id": pp.id, "modele": modele, "message": "Modélisation Agent 1 réussie"}
    except Exception as e:
        logger.error(f"Erreur Agent 1 fichier: {e}")
        raise HTTPException(500, f"Erreur Agent 1: {str(e)}")


@router.get("/")
async def list_modelisations(db: AsyncSession = Depends(get_db)):
    """Liste toutes les modélisations Produit-Process"""
    result = await db.execute(select(ProduitProcess).order_by(ProduitProcess.created_at.desc()))
    items = result.scalars().all()
    return [
        {
            "id": pp.id,
            "nom_produit": pp.nom_produit,
            "famille": pp.famille,
            "statut": pp.statut,
            "source_fichier": pp.source_fichier,
            "created_at": pp.created_at,
        }
        for pp in items
    ]


@router.get("/{pp_id}")
async def get_modelisation(pp_id: int, db: AsyncSession = Depends(get_db)):
    """Détail d'une modélisation"""
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, "Modélisation introuvable")
    modele = json.loads(pp.analyse_ia) if pp.analyse_ia else {}
    return {"id": pp.id, "nom_produit": pp.nom_produit, "statut": pp.statut, "modele": modele}


@router.delete("/{pp_id}")
async def delete_modelisation(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, "Modélisation introuvable")
    await db.delete(pp)
    await db.commit()
    return {"message": f"Modélisation {pp_id} supprimée"}

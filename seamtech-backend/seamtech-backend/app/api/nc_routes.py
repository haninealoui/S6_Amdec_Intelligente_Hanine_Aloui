from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.services.nc_service import get_all_ncs, get_dashboard_stats
from app.services.amdec_service import compute_amdec
from app.rag.rag_service import generate_nc_effet
from app.schemas.schemas import NCResponse, NCListResponse, DashboardStats, ManualNCRequest
from app.models.all_models import NonConformite
import time, logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/nc", tags=["Non-Conformités"])


@router.get("/dashboard", response_model=DashboardStats)
async def dashboard(db: AsyncSession = Depends(get_db)):
    return await get_dashboard_stats(db)


@router.get("/", response_model=NCListResponse)
async def list_ncs(
    processus: str = Query(None), etat: str = Query(None),
    ipr_min: int = Query(None), ipr_max: int = Query(None),
    skip: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    items, total = await get_all_ncs(db, processus=processus, etat=etat,
                                     ipr_min=ipr_min, ipr_max=ipr_max,
                                     skip=skip, limit=limit)
    return {"total": total, "items": items}


@router.post("/manual", response_model=NCResponse)
async def create_manual_nc(req: ManualNCRequest, db: AsyncSession = Depends(get_db)):
    amdec = compute_amdec(req.intensite, req.frequence, req.etat)
    effet = generate_nc_effet(req.nc, req.processus)
    ref   = f"NCR/MAN/{str(int(time.time()))[-6:]}"
    nc = NonConformite(
        reference=ref, processus=req.processus, service=req.service,
        operation=req.operation, nc=req.nc, description=req.description,
        type_nc=req.type_nc, source=req.source, intensite=req.intensite,
        frequence=req.frequence, etat=req.etat, cause=req.cause,
        responsable=req.responsable, delai_action=req.delai_action,
        effet=effet,
        commentaire_ia=f"IPR={amdec['ipr']} [{amdec['priorite']}] — Saisie manuelle",
        **amdec,
    )
    db.add(nc)
    await db.commit()
    await db.refresh(nc)
    return nc


@router.get("/{nc_id}", response_model=NCResponse)
async def get_nc(nc_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(NonConformite).where(NonConformite.id == nc_id))
    nc = r.scalar_one_or_none()
    if not nc:
        raise HTTPException(404, "NC introuvable")
    return nc


@router.put("/{nc_id}", response_model=NCResponse)
async def update_nc(nc_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(NonConformite).where(NonConformite.id == nc_id))
    nc = r.scalar_one_or_none()
    if not nc:
        raise HTTPException(404, "NC introuvable")
    for k, v in data.items():
        if hasattr(nc, k):
            setattr(nc, k, v)
    if any(k in data for k in ["intensite", "frequence", "etat", "gravite", "occurrence", "detection"]):
        amdec = compute_amdec(nc.intensite or "", nc.frequence or "", nc.etat or "",
                              nc.gravite, nc.occurrence, nc.detection)
        for k, v in amdec.items():
            setattr(nc, k, v)
    await db.commit()
    await db.refresh(nc)
    return nc


@router.delete("/{nc_id}")
async def delete_nc(nc_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(NonConformite).where(NonConformite.id == nc_id))
    nc = r.scalar_one_or_none()
    if not nc:
        raise HTTPException(404, "NC introuvable")
    await db.delete(nc)
    await db.commit()
    return {"message": f"NC {nc_id} supprimée"}

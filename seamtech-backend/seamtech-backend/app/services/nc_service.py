from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from app.models.all_models import NonConformite
from app.services.amdec_service import compute_amdec
import logging

logger = logging.getLogger(__name__)


async def get_all_ncs(db, processus=None, etat=None,
                      ipr_min=None, ipr_max=None,
                      skip=0, limit=200):
    q = select(NonConformite)
    cq = select(func.count(NonConformite.id))
    if processus:
        q = q.where(NonConformite.processus == processus)
        cq = cq.where(NonConformite.processus == processus)
    if etat:
        q = q.where(NonConformite.etat == etat)
        cq = cq.where(NonConformite.etat == etat)
    if ipr_min is not None:
        q = q.where(NonConformite.ipr >= ipr_min)
        cq = cq.where(NonConformite.ipr >= ipr_min)
    if ipr_max is not None:
        q = q.where(NonConformite.ipr <= ipr_max)
        cq = cq.where(NonConformite.ipr <= ipr_max)
    q = q.order_by(desc(NonConformite.ipr)).offset(skip).limit(limit)
    items = (await db.execute(q)).scalars().all()
    total = (await db.execute(cq)).scalar()
    return items, total


async def get_dashboard_stats(db):
    ncs = (await db.execute(select(NonConformite))).scalars().all()
    total = len(ncs)
    critiques  = sum(1 for n in ncs if (n.ipr or 0) > 200)
    en_cours   = sum(1 for n in ncs if n.etat and "cours" in n.etat)
    cloturees  = sum(1 for n in ncs if n.etat and ("Clôtur" in n.etat or "Réalisé" in n.etat))
    ipr_moyen  = round(sum(n.ipr or 0 for n in ncs) / total, 1) if total else 0.0
    par_proc   = {}
    for n in ncs:
        p = (n.processus or "Autre").replace("PROCESSUS ", "")
        par_proc[p] = par_proc.get(p, 0) + 1
    top10 = (await db.execute(
        select(NonConformite).order_by(desc(NonConformite.ipr)).limit(10)
    )).scalars().all()
    return dict(total_nc=total, nc_critiques=critiques, nc_en_cours=en_cours,
                nc_cloturees=cloturees, ipr_moyen=ipr_moyen,
                par_processus=par_proc, top10=top10)

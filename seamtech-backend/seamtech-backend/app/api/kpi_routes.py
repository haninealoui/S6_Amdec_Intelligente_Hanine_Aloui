from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.all_models import KPI
from app.schemas.schemas import KPIResponse

router = APIRouter(prefix="/api/kpis", tags=["KPIs"])


@router.get("/", response_model=list[KPIResponse])
async def list_kpis(processus: str = Query(None), db: AsyncSession = Depends(get_db)):
    q = select(KPI).order_by(KPI.processus)
    if processus:
        q = q.where(KPI.processus == processus)
    r = await db.execute(q)
    return r.scalars().all()

from sqlalchemy import Column, Integer, String, Float, DateTime
from sqlalchemy.sql import func
from app.db.database import Base


class KPI(Base):
    __tablename__ = "kpis"

    id          = Column(Integer, primary_key=True, index=True)
    processus   = Column(String(300), nullable=False, index=True)
    indicateur  = Column(String(500), nullable=False)
    periode     = Column(String(20))
    cible_min   = Column(Float)
    cible_max   = Column(Float)
    resultat    = Column(Float)
    statut      = Column(String(20))   # OK / ALERTE / KO
    impact_f    = Column(String(50))   # impact sur F AMDEC

    created_at  = Column(DateTime(timezone=True), server_default=func.now())
    updated_at  = Column(DateTime(timezone=True), onupdate=func.now())

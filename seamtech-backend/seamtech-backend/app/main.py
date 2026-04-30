"""
AMDEC Intelligent — Backend FastAPI v4.0
Agents 1, 2, 3 | PostgreSQL + ChromaDB RAG | Sans QALITAS
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings
from app.db.database import create_tables

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Démarrage AMDEC Intelligent Backend v4.0")
    await create_tables()
    logger.info("Tables PostgreSQL OK")
    await _seed_kpis()
    logger.info(f"Ollama : {settings.ollama_base_url} | Modèle : {settings.ollama_model}")
    yield
    logger.info("Arrêt")


app = FastAPI(
    title="AMDEC Intelligent API",
    description="Gestion des Risques Produit/Process — Agents 1, 2, 3",
    version="4.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routes ────────────────────────────────────────────────────
from app.api import (
    nc_routes, file_routes, chat_routes,
    kpi_routes, agent1_routes, agent2_routes, agent3_routes
)

app.include_router(nc_routes.router)
app.include_router(file_routes.router)
app.include_router(chat_routes.router)
app.include_router(kpi_routes.router)
app.include_router(agent1_routes.router)
app.include_router(agent2_routes.router)
app.include_router(agent3_routes.router)


@app.get("/")
async def root():
    return {"message": "AMDEC Intelligent API v4.0", "status": "running"}


@app.get("/health")
async def health():
    return {"status": "ok", "model": settings.ollama_model}


# ── Seed KPIs ─────────────────────────────────────────────────
async def _seed_kpis():
    from app.db.database import AsyncSessionLocal
    from app.models.all_models import KPI
    from sqlalchemy import select, func

    KPIS = [
        ("PROCESSUS PRODUCTION", "TAUX DE NON CONFORMITES SELLERIE AERONAUTIQUE", "2025", 0, 0.5, 0),
        ("PROCESSUS PRODUCTION", "TAUX DE NON CONFORMITES SELLERIES NAUTIQUE", "2025", 1, 3, 1.955),
        ("PROCESSUS PRODUCTION", "TAUX DE NC DECATHLON", "2025", 0, 2, 0.417),
        ("PROCESSUS PRODUCTION", "TAUX DE NON CONFORMITES VOILERIES", "2025", 5, 8, 3.968),
        ("PROCESSUS PRODUCTION", "NOMBRE DE RECLAMATIONS CLIENTS DECATHLON", "2025", 0, 1, 1),
        ("PROCESSUS MAINTENANCE ET SÉCURITÉ", "DURÉE INDISPONIBILITÉ MACHINES SELLERIE NAUTIQUE", "2025", 0, 7, 0.607),
        ("PROCESSUS MAINTENANCE ET SÉCURITÉ", "DURÉE INDISPONIBILITÉ MACHINES VOILERIE", "2025", 0, 40, 13.905),
        ("PROCESSUS SUPPLY CHAIN", "TAUX DE MAITRISE DES FOURNISSEURS", "2025", 80, 80, 81.58),
        ("PROCESSUS RESSOURCES HUMAINES", "TAUX D'ABSENTEISME GENERAL", "2025", 0, 2, 0.438),
        ("PROCESSUS RESSOURCES HUMAINES", "TAUX DE COMPETENCE GENERAL", "2025", 70, 70, 88.2),
        ("PROCESSUS METHODES ET INDUSTRIALISATION", "TAUX D'EFFICIENCE JEHIER", "2025", 75, 75, 80.86),
        ("PROCESSUS METHODES ET INDUSTRIALISATION", "TAUX D'EFFICIENCE SELLERIE NAUTIQUE", "2025", 79, 79, 84.80),
        ("PROCESSUS DEVELOPPEMENT COMMERCIAL", "TAUX DE SATISFACTION CLIENTS GLOBAL", "2025", 85, 100, 91.76),
        ("PROCESSUS PILOTAGE", "TAUX CONCRETISATION ACTIONS AMELIORATION", "2025", 75, 80, 94.44),
    ]

    def kpi_statut(cmin, cmax, res):
        if cmin == 0 and res <= cmax: return "OK"
        if cmin > 0 and cmin <= res <= cmax: return "OK"
        if res > cmax * 1.1: return "KO"
        return "ALERTE"

    def kpi_impact(statut):
        if statut == "OK":    return "F faible (1-4)"
        if statut == "ALERTE":return "F moyenne (4-7)"
        return "F élevée (7-10)"

    async with AsyncSessionLocal() as db:
        count = (await db.execute(select(func.count(KPI.id)))).scalar()
        if count == 0:
            for proc, ind, per, cmin, cmax, res in KPIS:
                st = kpi_statut(cmin, cmax, res)
                db.add(KPI(
                    processus=proc, indicateur=ind, periode=per,
                    cible_min=cmin, cible_max=cmax, resultat=res,
                    statut=st, impact_f=kpi_impact(st)
                ))
            await db.commit()
            logger.info(f"{len(KPIS)} KPIs insérés")

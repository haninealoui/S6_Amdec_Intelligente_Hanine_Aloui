"""
SEAMTECH AMDEC — Backend FastAPI
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings
from app.db.database import create_tables
from app.api import nc_routes, file_routes, chat_routes, kpi_routes, agent1_routes, agent2_routes

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Démarrage SEAMTECH Backend...")
    await create_tables()
    logger.info("✅ Tables PostgreSQL OK")
    # Seed KPIs initiaux si table vide
    await seed_kpis()
    logger.info(f"✅ Ollama: {settings.ollama_base_url} | Modèle: {settings.ollama_model}")
    yield
    logger.info("🛑 Arrêt du serveur")


app = FastAPI(
    title="SEAMTECH AMDEC API",
    description="Backend RAG + AMDEC pour SEAMTECH — Ollama llama3 + PostgreSQL + ChromaDB",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(nc_routes.router)
app.include_router(file_routes.router)
app.include_router(chat_routes.router)
app.include_router(kpi_routes.router)
app.include_router(agent1_routes.router)
app.include_router(agent2_routes.router)


@app.get("/")
async def root():
    return {"message": "SEAMTECH AMDEC API", "version": "2.0.0", "status": "running"}

@app.get("/health")
async def health():
    return {"status": "ok", "model": settings.ollama_model}


async def seed_kpis():
    """Insère les KPIs SEAMTECH réels si la table est vide"""
    from app.db.database import AsyncSessionLocal
    from app.models.kpi import KPI
    from app.services.amdec_service import get_kpi_status, get_kpi_impact_f
    from sqlalchemy import select, func

    KPIS_DATA = [
        ("PROCESSUS PRODUCTION", "TAUX DE NON CONFORMITES SELLERIE AERONAUTIQUE", "2025", 0, 0.5, 0),
        ("PROCESSUS PRODUCTION", "TAUX DE NON CONFORMITES SELLERIES NAUTIQUE", "2025", 1, 3, 1.955),
        ("PROCESSUS PRODUCTION", "TAUX DE NC DECATHLON", "2025", 0, 2, 0.417),
        ("PROCESSUS PRODUCTION", "TAUX DE NON CONFORMITES VOILERIES", "2025", 5, 8, 3.968),
        ("PROCESSUS PRODUCTION", "TOTAL DES RECOUPES A CAUSE DE LA PRODUCTION", "2025", 0, 5, 5.787),
        ("PROCESSUS PRODUCTION", "NOMBRE DE RECLAMATION CLIENTS VOILERIE", "2025", 0, 3, 0.333),
        ("PROCESSUS PRODUCTION", "NOMBRE DE RECLAMATIONS CLIENTS SELLERIE NAUTIQUE", "2025", 0, 2, 0.917),
        ("PROCESSUS PRODUCTION", "NOMBRE DE RECLAMATIONS CLIENTS SELLERIE AERONAUTIQUE", "2025", 0, 1, 0),
        ("PROCESSUS PRODUCTION", "NOMBRE DE RECLAMATIONS CLIENTS DECATHLON", "2025", 0, 1, 1),
        ("PROCESSUS MAINTENANCE ET SÉCURITÉ", "DURÉE INDISPONIBILITÉ MACHINES SELLERIE NAUTIQUE", "2025", 0, 7, 0.607),
        ("PROCESSUS MAINTENANCE ET SÉCURITÉ", "DURÉE INDISPONIBILITÉ MACHINES SELLERIE AERONAUTIQUE", "2025", 0, 7, 0.555),
        ("PROCESSUS MAINTENANCE ET SÉCURITÉ", "DURÉE INDISPONIBILITÉ MACHINES DECATHLON", "2025", 0, 7, 1.85),
        ("PROCESSUS MAINTENANCE ET SÉCURITÉ", "DURÉE INDISPONIBILITÉ MACHINES VOILERIE", "2025", 0, 40, 13.905),
        ("PROCESSUS MAINTENANCE ET SÉCURITÉ", "DURÉE INDISPONIBILITÉ DU COMPRESSEUR", "2025", 0, 5, 0.3125),
        ("PROCESSUS SUPPLY CHAIN", "NOMBRE COMMANDES PLANIFIÉES PUIS DÉCALÉES", "2025", 0, 5, 2.25),
        ("PROCESSUS SUPPLY CHAIN", "TAUX DE MAITRISE DES FOURNISSEURS", "2025", 80, 80, 81.58),
        ("PROCESSUS SUPPLY CHAIN", "TAUX DE RECEPTION NC DECATHLON", "2025", 0, 10, 1.064),
        ("PROCESSUS RESSOURCES HUMAINES", "TAUX D'ABSENTEISME GENERAL", "2025", 0, 2, 0.438),
        ("PROCESSUS RESSOURCES HUMAINES", "TAUX DE COMPETENCE GENERAL", "2025", 70, 70, 88.2),
        ("PROCESSUS RESSOURCES HUMAINES", "TAUX DE POLYVALENCE GENERAL", "2025", 70, 70, 99.67),
        ("PROCESSUS METHODES ET INDUSTRIALISATION", "TAUX D'EFFICIENCE JEHIER", "2025", 75, 75, 80.86),
        ("PROCESSUS METHODES ET INDUSTRIALISATION", "TAUX D'EFFICIENCE SELLERIE NAUTIQUE", "2025", 79, 79, 84.80),
        ("PROCESSUS METHODES ET INDUSTRIALISATION", "TAUX EFFICIENCE VOILES GAMME OCEAN", "2025", 90, 90, 92.76),
        ("PROCESSUS DEVELOPPEMENT COMMERCIAL ET RELATIONS CLIENTS", "TAUX DE SATISFACTION CLIENTS GLOBAL", "2025", 85, 100, 91.76),
        ("PROCESSUS DEVELOPPEMENT COMMERCIAL ET RELATIONS CLIENTS", "TAUX EVOLUTION CA EXPORT", "2025", 5, 5, -5),
        ("PROCESSUS PILOTAGE, SURVEILLANCE ET AMÉLIORATION CONTINUE", "TAUX CONCRETISATION ACTIONS AMELIORATION", "2025", 75, 80, 94.44),
    ]

    async with AsyncSessionLocal() as db:
        count = (await db.execute(select(func.count(KPI.id)))).scalar()
        if count == 0:
            for proc, ind, per, cmin, cmax, res in KPIS_DATA:
                statut = get_kpi_status(cmin, cmax, res)
                db.add(KPI(
                    processus=proc, indicateur=ind, periode=per,
                    cible_min=cmin, cible_max=cmax, resultat=res,
                    statut=statut, impact_f=get_kpi_impact_f(statut),
                ))
            await db.commit()
            logger.info(f"✅ {len(KPIS_DATA)} KPIs SEAMTECH insérés")

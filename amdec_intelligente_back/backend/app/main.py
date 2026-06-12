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
    logger.info("AMDEC Intelligente v4.0 — Demarrage")
    await create_tables()
    logger.info("Tables PostgreSQL initialisees")
    await _seed()
    yield
    logger.info("Arret du serveur")


app = FastAPI(
    title="AMDEC Intelligente API",
    description="Gestion des Risques Produit/Process — Agents 1, 2, 3, 4",
    version="4.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# ── Routers principaux
from app.api import (
    agent1_routes, agent2_routes, agent3_routes,
    agent4_routes, chat_routes, auth_routes
)

app.include_router(auth_routes.router)
app.include_router(agent1_routes.router)
app.include_router(agent2_routes.router)
app.include_router(agent3_routes.router)
app.include_router(agent4_routes.router)
app.include_router(chat_routes.router)

# ── Router export AMDEC (XLSX, email, alertes)
try:
    from app.api.amdec_export_routes import router as amdec_export_router
    app.include_router(amdec_export_router)
    logger.info("Router AMDEC export charge (XLSX, email, alertes)")
except Exception as e:
    logger.warning(f"Router AMDEC export non charge: {e}")

# ── Routers optionnels
try:
    from app.api import nc_routes, file_routes, kpi_routes
    app.include_router(nc_routes.router)
    app.include_router(file_routes.router)
    app.include_router(kpi_routes.router)
except Exception as e:
    logger.warning(f"Routes optionnelles non chargees: {e}")


@app.get("/")
async def root():
    return {"message": "AMDEC Intelligente API v4.0", "status": "running"}


@app.get("/health")
async def health():
    return {"status": "ok", "model": settings.ollama_model}


async def _seed():
    """Seed minimal : crée uniquement l'utilisateur admin si absent."""
    from app.db.database import AsyncSessionLocal
    from app.models.all_models import Utilisateur
    from sqlalchemy import select, func

    async with AsyncSessionLocal() as db:
        nb_users = (await db.execute(select(func.count(Utilisateur.id)))).scalar()
        if nb_users == 0:
            try:
                import bcrypt
                pw = bcrypt.hashpw(b"admin123", bcrypt.gensalt(12)).decode()
            except Exception:
                import hashlib, os
                salt = os.urandom(32).hex()
                pw = f"sha256${salt}${hashlib.sha256((salt + 'admin123').encode()).hexdigest()}"

            db.add(Utilisateur(
                nom="Admin",
                prenom="Systeme",
                email="admin@amdec.local",
                password_hash=pw,
                role="admin",
                entreprise="AMDEC Intelligente",
                poste="Administrateur",
            ))
            await db.commit()
            logger.info("Utilisateur admin cree: admin@amdec.local / admin123")
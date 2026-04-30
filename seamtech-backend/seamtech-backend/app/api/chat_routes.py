"""
Chat IA — Accès complet à toute la base de données
Agent 1 (produit_process) + Agent 2 (modes_defaillance) + Agent 3 (evaluations_risque) + RAG
"""
import json, logging
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from pydantic import BaseModel
from typing import Optional, List
from app.db.database import get_db
from app.models.all_models import (
    NonConformite, ProduitProcess, ModeDefaillance, EvaluationRisque
)
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["Chat"])
settings = get_settings()


class ChatRequest(BaseModel):
    question: str
    historique: Optional[List[dict]] = []


def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


async def _build_context(db: AsyncSession) -> str:
    parts = []

    # Agent 1 — Modélisations
    try:
        r = await db.execute(
            select(ProduitProcess).order_by(ProduitProcess.created_at.desc()).limit(5)
        )
        mods = r.scalars().all()
        if mods:
            parts.append("=== MODÉLISATIONS PRODUIT/PROCESS (Agent 1) ===")
            for pp in mods:
                ops, ctqs = [], []
                try: ops  = [o.get("nom","") for o in json.loads(pp.operations or "[]")]
                except Exception: pass
                try: ctqs = [c.get("designation","") for c in json.loads(pp.ctq_liste or "[]")]
                except Exception: pass
                parts.append(
                    f"#{pp.id} {pp.nom_produit} | Famille: {pp.famille or '?'} | "
                    f"Opérations: {', '.join(ops[:4])} | CTQ: {', '.join(ctqs[:4])}"
                )
    except Exception as e:
        logger.warning(f"Context Agent1: {e}")

    # Agent 2 — Modes de défaillance
    try:
        r = await db.execute(
            select(ModeDefaillance).order_by(desc(ModeDefaillance.criticite)).limit(15)
        )
        modes = r.scalars().all()
        if modes:
            parts.append("\n=== MODES DE DÉFAILLANCE AMDEC (Agent 2) ===")
            for m in modes:
                parts.append(
                    f"[{m.niveau_criticite}] {m.mode_defaillance} | "
                    f"Op: {m.operation} | F={m.frequence} G={m.gravite} C={m.criticite} | "
                    f"Catégorie: {m.categorie_defaillance} | Couverture: {m.couverture_controle}"
                )
    except Exception as e:
        logger.warning(f"Context Agent2: {e}")

    # Agent 3 — Évaluations
    try:
        r = await db.execute(
            select(EvaluationRisque).order_by(desc(EvaluationRisque.risque_residuel)).limit(10)
        )
        evals = r.scalars().all()
        if evals:
            parts.append("\n=== ÉVALUATIONS RISQUES (Agent 3) ===")
            for e in evals:
                parts.append(
                    f"[{e.niveau_risque_residuel}] {e.mode_defaillance} | "
                    f"Méthode: {e.methode_calcul} | Brut: {e.risque_brut} | "
                    f"Résiduel: {e.risque_residuel} | Statut: {e.statut_priorite}"
                )
    except Exception as e:
        logger.warning(f"Context Agent3: {e}")

    # NC historiques
    try:
        r = await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(8)
        )
        ncs = r.scalars().all()
        if ncs:
            parts.append("\n=== NC HISTORIQUES ===")
            for n in ncs:
                parts.append(f"[{n.reference}] {n.nc} | IPR={n.ipr} | {n.etat}")
    except Exception as e:
        logger.warning(f"Context NC: {e}")

    # Stats globales
    try:
        total_modes  = (await db.execute(select(func.count(ModeDefaillance.id)))).scalar()
        nb_critiques = (await db.execute(
            select(func.count(ModeDefaillance.id)).where(ModeDefaillance.criticite > 50)
        )).scalar()
        nb_immediatement = (await db.execute(
            select(func.count(EvaluationRisque.id))
            .where(EvaluationRisque.statut_priorite == "À traiter immédiatement")
        )).scalar()
        parts.append(
            f"\n=== STATISTIQUES ===\n"
            f"Modes analysés: {total_modes} | Critiques (C>50): {nb_critiques} | "
            f"À traiter immédiatement: {nb_immediatement}"
        )
    except Exception:
        pass

    return "\n".join(parts) if parts else "Base de données vide — lancez les agents."


async def _stream_response(question: str, context: str, historique: list):
    rag_context = ""
    try:
        from app.rag.rag_service import search_similar
        chunks = search_similar(question, n_results=4)
        if chunks:
            rag_context = "\n".join(
                f"[{c['source']}] {c['contenu']}" for c in chunks
            )
    except Exception:
        pass

    system = (
        "Tu es l'assistant IA de la plateforme AMDEC Intelligent — Gestion des Risques Produit/Process.\n"
        "Tu as accès à toute la base de données : Agent 1 (modélisations), "
        "Agent 2 (modes de défaillance), Agent 3 (évaluations risques), NC historiques.\n"
        "Réponds en français, de façon précise et opérationnelle.\n"
        "Barèmes : C = F×G | Vert≤15 | Jaune 16-30 | Orange 31-50 | Rouge>50\n"
        "Agent 3 méthode adaptive : F×G ou F×G×D selon données disponibles."
    )

    messages = [{"role": "system", "content": system}]
    for msg in (historique or [])[-6:]:
        if isinstance(msg, dict) and "role" in msg and "content" in msg:
            messages.append(msg)

    user_content = f"CONTEXTE BASE DE DONNÉES :\n{context}"
    if rag_context:
        user_content += f"\n\nDOCUMENTS RAG :\n{rag_context}"
    user_content += f"\n\nQUESTION : {question}"
    messages.append({"role": "user", "content": user_content})

    yield _sse("sources",
               sources=["BD PostgreSQL", "ChromaDB RAG"] if rag_context else ["BD PostgreSQL"],
               chunks=len(rag_context.split("\n")) if rag_context else 0)

    try:
        async with httpx.AsyncClient(timeout=180) as client:
            async with client.stream(
                "POST", f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": messages,
                    "stream": True,
                    "options": {"temperature": 0.3}
                }
            ) as resp:
                async for line in resp.aiter_lines():
                    if not line: continue
                    try:
                        data = json.loads(line)
                        token = data.get("message", {}).get("content", "")
                        if token:
                            yield _sse("token", content=token)
                        if data.get("done"):
                            yield _sse("done")
                            return
                    except Exception: continue
    except Exception as e:
        yield _sse("error", content=str(e))


@router.post("/stream")
async def chat_stream(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    context = await _build_context(db)

    async def gen():
        async for chunk in _stream_response(req.question, context, req.historique):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/status")
async def status():
    result = {"ollama": False, "model": settings.ollama_model, "chunks": 0}
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(f"{settings.ollama_base_url}/api/tags")
            result["ollama"] = r.status_code == 200
    except Exception:
        pass
    try:
        from app.rag.rag_service import get_chroma
        _, col = get_chroma()
        result["chunks"] = col.count()
    except Exception:
        pass
    return result

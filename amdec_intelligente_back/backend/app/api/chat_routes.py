import json
import logging
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from pydantic import BaseModel
from typing import Optional, List
from app.db.database import get_db
from app.models.all_models import (
    NonConformite, ProduitProcess, ModeDefaillance,
    EvaluationRisque, PlanActionAMDEC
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

    try:
        r = await db.execute(
            select(ProduitProcess).order_by(ProduitProcess.created_at.desc()).limit(5)
        )
        mods = r.scalars().all()
        if mods:
            parts.append("=== PRODUITS ANALYSÉS (Agent 1) ===")
            for pp in mods:
                ops, ctqs = [], []
                try:
                    ops = [o.get("nom", "") for o in json.loads(pp.operations or "[]")]
                except Exception:
                    pass
                try:
                    ctqs = [c.get("designation", "") for c in json.loads(pp.ctq_liste or "[]")]
                except Exception:
                    pass
                parts.append(
                    f"#{pp.id} {pp.nom_produit} | {len(ops)} opérations | CTQ: {', '.join(ctqs[:3])}"
                )
    except Exception as e:
        logger.warning(f"Context A1: {e}")

    try:
        r = await db.execute(
            select(ModeDefaillance).order_by(desc(ModeDefaillance.criticite)).limit(10)
        )
        modes = r.scalars().all()
        if modes:
            parts.append("\n=== MODES DE DÉFAILLANCE (Agent 2) ===")
            for m in modes:
                parts.append(
                    f"[{m.niveau_criticite}] {m.mode_defaillance} | "
                    f"Op:{m.operation} | C={m.criticite} | Couverture:{m.couverture_controle}"
                )
    except Exception as e:
        logger.warning(f"Context A2: {e}")

    try:
        r = await db.execute(
            select(EvaluationRisque).order_by(desc(EvaluationRisque.risque_residuel)).limit(8)
        )
        evals = r.scalars().all()
        if evals:
            parts.append("\n=== ÉVALUATIONS RISQUES (Agent 3) ===")
            for e in evals:
                parts.append(
                    f"[{e.niveau_risque_residuel}] {e.mode_defaillance} | "
                    f"{e.methode_calcul} | Brut:{e.risque_brut} | Résiduel:{e.risque_residuel} | {e.statut_priorite}"
                )
    except Exception as e:
        logger.warning(f"Context A3: {e}")

    try:
        r = await db.execute(
            select(PlanActionAMDEC).order_by(PlanActionAMDEC.priorite).limit(8)
        )
        acts = r.scalars().all()
        if acts:
            parts.append("\n=== PLAN D'ACTIONS (Agent 4) ===")
            for a in acts:
                parts.append(
                    f"[{a.type_action}] {a.description_action} | "
                    f"Resp:{a.responsable} | Statut:{a.statut} ({a.avancement}%)"
                )
    except Exception as e:
        logger.warning(f"Context A4: {e}")

    try:
        total_modes  = (await db.execute(select(func.count(ModeDefaillance.id)))).scalar()
        nb_critiques = (await db.execute(
            select(func.count(ModeDefaillance.id)).where(ModeDefaillance.criticite > 50)
        )).scalar()
        nb_imm = (await db.execute(
            select(func.count(EvaluationRisque.id)).where(
                EvaluationRisque.statut_priorite == "À traiter immédiatement"
            )
        )).scalar()
        nb_produits = (await db.execute(select(func.count(ProduitProcess.id)))).scalar()
        nb_actions  = (await db.execute(select(func.count(PlanActionAMDEC.id)))).scalar()
        parts.append(
            f"\n=== STATISTIQUES ===\n"
            f"Produits:{nb_produits} | Modes:{total_modes} | Critiques(C>50):{nb_critiques} | "
            f"A traiter immédiatement:{nb_imm} | Actions:{nb_actions}"
        )
    except Exception:
        pass

    return "\n".join(parts) if parts else "Base de données vide — lancez les agents."


async def _stream_response(question: str, context: str, historique: list):
    rag_context = ""
    try:
        from app.rag.rag_service import search_similar
        chunks = search_similar(question, n_results=3)
        if chunks:
            rag_context = "\n".join(f"[{c['source']}] {c['contenu']}" for c in chunks)
    except Exception:
        pass

    system_prompt = (
        "Tu es l'assistant IA de la plateforme AMDEC Intelligente — Gestion des Risques Produit/Process.\n"
        "Tu as accès à toute la base de données en temps réel via le contexte fourni.\n"
        "Réponds en français, de façon précise et opérationnelle.\n"
        "Barèmes criticité: C=F×G | Vert≤15 | Jaune 16-30 | Orange 31-50 | Rouge>50\n"
        "Risque résiduel Agent 3: G×Or (ou G×Or×Dr si détection disponible).\n"
        "Si une information n'est pas dans le contexte, dis-le clairement.\n"
        "Sois concis et direct — 2-4 phrases maximum sauf si synthèse demandée."
    )

    messages = [{"role": "system", "content": system_prompt}]
    for msg in (historique or [])[-4:]:
        if isinstance(msg, dict) and "role" in msg and "content" in msg:
            messages.append(msg)

    user_content = f"CONTEXTE:\n{context}"
    if rag_context:
        user_content += f"\n\nDOCUMENTS RAG:\n{rag_context}"
    user_content += f"\n\nQUESTION: {question}"
    messages.append({"role": "user", "content": user_content})

    sources = ["BD PostgreSQL", "ChromaDB RAG"] if rag_context else ["BD PostgreSQL"]
    yield _sse("sources", sources=sources)

    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                async with client.stream(
                    "POST",
                    f"{settings.ollama_base_url}/api/chat",
                    json={
                        "model": settings.ollama_model,
                        "messages": messages,
                        "stream": True,
                        "options": {"temperature": 0.3, "num_predict": 800}
                    }
                ) as resp:
                    if resp.status_code != 200:
                        if attempt == 0:
                            continue
                        yield _sse("error", content=f"Ollama retourne {resp.status_code}. Vérifiez: ollama serve")
                        return

                    got_content = False
                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                            token = data.get("message", {}).get("content", "")
                            if token:
                                got_content = True
                                yield _sse("token", content=token)
                            if data.get("done"):
                                yield _sse("done")
                                return
                        except Exception:
                            continue

                    if got_content:
                        yield _sse("done")
                        return

        except httpx.ConnectError:
            if attempt == 0:
                continue
            yield _sse("error", content="Ollama non disponible. Démarrez Ollama: tapez 'ollama serve' dans un terminal.")
            return
        except httpx.TimeoutException:
            if attempt == 0:
                continue
            yield _sse("error", content="Délai dépassé (120s). Ollama est peut-être occupé par un autre agent. Réessayez dans quelques secondes.")
            return
        except Exception as e:
            if attempt == 0:
                continue
            yield _sse("error", content=f"Erreur: {str(e)}")
            return


@router.post("/stream")
async def chat_stream(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    context = await _build_context(db)

    async def gen():
        async for chunk in _stream_response(req.question, context, req.historique):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.get("/status")
async def status():
    result = {"ollama": False, "model": settings.ollama_model, "chunks": 0, "error": None}
    try:
        async with httpx.AsyncClient(timeout=4) as c:
            r = await c.get(f"{settings.ollama_base_url}/api/tags")
            result["ollama"] = r.status_code == 200
    except httpx.ConnectError:
        result["error"] = "Ollama non disponible — lancez: ollama serve"
    except Exception as e:
        result["error"] = str(e)
    try:
        from app.rag.rag_service import get_chroma
        _, col = get_chroma()
        result["chunks"] = col.count()
    except Exception:
        pass
    return result

"""
Routes Chat avec SSE (Server-Sent Events) — streaming temps réel
GET  /api/chat/status     → statut Ollama + ChromaDB
POST /api/chat/           → réponse RAG classique (JSON)
GET  /api/chat/stream     → réponse RAG en SSE streaming (paramètre ?q=...)
POST /api/chat/stream     → réponse RAG en SSE streaming (body JSON)
"""
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.nc import NonConformite
from app.schemas.schemas import ChatRequest, ChatResponse
from app.rag.rag_service import generate_rag_answer, stream_rag_answer, search_similar
from app.core.config import get_settings
import httpx, json, logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["Chat IA"])
settings = get_settings()


def _build_nc_context(ncs: list) -> str:
    if not ncs:
        return ""
    lines = [
        f"[{n.reference}] {(n.processus or '').replace('PROCESSUS ', '')} | "
        f'"{n.nc}" | G={n.gravite} O={n.occurrence} D={n.detection} IPR={n.ipr} | {n.etat}'
        for n in ncs[:30]
    ]
    return f"NC EN BASE ({len(ncs)} entrées, max 30 affichées) :\n" + "\n".join(lines)


# ── Statut Ollama + ChromaDB ──────────────────────────────────
@router.get("/status")
async def chat_status():
    status = {"ollama": False, "model": settings.ollama_model,
               "embed_model": settings.ollama_embed_model,
               "chromadb": False, "chunks_indexes": 0}
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(f"{settings.ollama_base_url}/api/tags")
            if r.status_code == 200:
                status["ollama"] = True
                status["models_disponibles"] = [m["name"] for m in r.json().get("models", [])]
    except Exception:
        pass
    try:
        from app.rag.rag_service import get_chroma
        _, col = get_chroma()
        status["chromadb"] = True
        status["chunks_indexes"] = col.count()
    except Exception:
        pass
    return status


# ── Chat classique (JSON) ─────────────────────────────────────
@router.post("/", response_model=ChatResponse)
async def chat(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    ncs = (await db.execute(select(NonConformite).limit(50))).scalars().all()
    nc_ctx = _build_nc_context(ncs)
    reponse, sources, n_chunks = generate_rag_answer(req.question, nc_ctx, req.historique)
    return {"reponse": reponse, "sources": sources, "chunks_utilises": n_chunks}


# ── Chat SSE streaming (POST avec body JSON) ──────────────────
@router.post("/stream")
async def chat_stream_post(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    """
    SSE Streaming via POST.
    Le frontend lit l'EventSource via fetch + ReadableStream.
    Chaque event SSE :
      data: {"type": "sources", "sources": [...], "chunks": N}
      data: {"type": "token",   "content": "..."}
      data: {"type": "done"}
      data: {"type": "error",   "content": "..."}
    """
    ncs = (await db.execute(select(NonConformite).limit(50))).scalars().all()
    nc_ctx = _build_nc_context(ncs)

    def generate():
        yield from stream_rag_answer(req.question, nc_ctx, req.historique)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


# ── Chat SSE streaming (GET avec ?q= pour EventSource natif) ──
@router.get("/stream")
async def chat_stream_get(
    q: str = Query(..., description="La question"),
    db: AsyncSession = Depends(get_db),
):
    """
    SSE via GET — compatible avec new EventSource('/api/chat/stream?q=...')
    """
    ncs = (await db.execute(select(NonConformite).limit(50))).scalars().all()
    nc_ctx = _build_nc_context(ncs)

    def generate():
        yield from stream_rag_answer(q, nc_ctx, [])

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── KPI route ─────────────────────────────────────────────────
@router.get("/kpis")
async def get_kpis(db: AsyncSession = Depends(get_db)):
    from app.models.kpi import KPI
    r = await db.execute(select(KPI).order_by(KPI.processus))
    return r.scalars().all()

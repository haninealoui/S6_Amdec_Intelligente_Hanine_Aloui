"""RAG Service — ChromaDB + nomic-embed-text"""
import logging, uuid
from app.core.config import get_settings
logger = logging.getLogger(__name__)
settings = get_settings()

def get_chroma():
    import chromadb
    client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
    collection = client.get_or_create_collection("seamtech_docs", metadata={"hnsw:space":"cosine"})
    return client, collection

def index_chunks(chunks: list, source: str, pp_id: int = None):
    try:
        _, col = get_chroma()
        import httpx
        for i, chunk in enumerate(chunks):
            if not chunk.strip(): continue
            try:
                r = httpx.post(f"{settings.ollama_base_url}/api/embeddings",
                               json={"model": settings.ollama_embed_model, "prompt": chunk}, timeout=30)
                if r.status_code == 200:
                    emb = r.json().get("embedding", [])
                    if emb:
                        col.add(ids=[str(uuid.uuid4())], embeddings=[emb],
                                documents=[chunk], metadatas=[{"source": source, "pp_id": pp_id or 0}])
            except Exception as e:
                logger.warning(f"Embedding chunk {i}: {e}")
    except Exception as e:
        logger.warning(f"index_chunks: {e}")

def search_similar(query: str, n_results: int = 4) -> list:
    try:
        _, col = get_chroma()
        if col.count() == 0: return []
        import httpx
        r = httpx.post(f"{settings.ollama_base_url}/api/embeddings",
                       json={"model": settings.ollama_embed_model, "prompt": query}, timeout=30)
        if r.status_code != 200: return []
        emb = r.json().get("embedding", [])
        if not emb: return []
        res = col.query(query_embeddings=[emb], n_results=min(n_results, col.count()))
        return [{"contenu": doc, "source": meta.get("source", "?")}
                for doc, meta in zip(res["documents"][0], res["metadatas"][0])]
    except Exception as e:
        logger.warning(f"search_similar: {e}")
        return []

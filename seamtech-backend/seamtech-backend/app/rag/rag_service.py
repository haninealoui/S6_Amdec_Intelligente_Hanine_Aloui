"""
Service RAG : ChromaDB (vecteurs) + Ollama llama3
Embedding : nomic-embed-text via Ollama
"""
import logging
import uuid
import json
import httpx
from typing import Optional, Generator
import chromadb
from chromadb.config import Settings as ChromaSettings
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# ── Client ChromaDB ──────────────────────────────────────────
_chroma_client = None
_collection    = None


def get_chroma():
    global _chroma_client, _collection
    if _chroma_client is None:
        _chroma_client = chromadb.PersistentClient(
            path=settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        _collection = _chroma_client.get_or_create_collection(
            name="seamtech_docs",
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(f"ChromaDB prêt → {settings.chroma_persist_dir} ({_collection.count()} chunks)")
    return _chroma_client, _collection


# ── Embeddings via Ollama ─────────────────────────────────────
def embed_texts(texts: list[str]) -> list[list[float]]:
    embeddings = []
    for text in texts:
        try:
            resp = httpx.post(
                f"{settings.ollama_base_url}/api/embeddings",
                json={"model": settings.ollama_embed_model, "prompt": text},
                timeout=60,
            )
            resp.raise_for_status()
            embeddings.append(resp.json()["embedding"])
        except Exception as e:
            logger.error(f"Embedding échoué: {e}")
            embeddings.append([0.0] * 768)
    return embeddings


# ── Indexation ────────────────────────────────────────────────
def index_chunks(chunks: list[str], source_name: str, fichier_id: int) -> list[str]:
    if not chunks:
        return []
    _, col = get_chroma()
    ids = [f"f{fichier_id}_c{i}_{uuid.uuid4().hex[:6]}" for i in range(len(chunks))]
    embeddings = embed_texts(chunks)
    metadatas = [{"source": source_name, "fichier_id": fichier_id, "chunk_index": i}
                 for i in range(len(chunks))]
    col.add(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)
    logger.info(f"{len(chunks)} chunks indexés pour '{source_name}'")
    return ids


# ── Recherche sémantique ──────────────────────────────────────
def search_similar(question: str, n_results: int = 5) -> list[dict]:
    _, col = get_chroma()
    count = col.count()
    if count == 0:
        return []
    q_emb = embed_texts([question])[0]
    res = col.query(
        query_embeddings=[q_emb],
        n_results=min(n_results, count),
        include=["documents", "metadatas", "distances"],
    )
    return [
        {"contenu": doc, "source": meta.get("source", "?"), "distance": dist}
        for doc, meta, dist in zip(
            res["documents"][0], res["metadatas"][0], res["distances"][0]
        )
    ]


# ── Prompt système SEAMTECH ───────────────────────────────────
SYSTEM_PROMPT = """Tu es un expert AMDEC Process pour l'entreprise TIM Tunisie à Tunis, Tunisie.
TIM Tunisie est certifiée ISO 9001:2015 par VERITAS. Produits : voiles, sellerie nautique/aéronautique, Decathlon.
Clients : Decathlon, Jehier (aéro), Janneau, Benetau, Star. Systèmes : Qalitas, GMAO, ERP Navision.

Barèmes AMDEC TIM Tunisie :
- G (Gravité) : Mineure=2, Majeure=5, Grave=7, Catastrophique=10
- O (Occurrence/Fréquence) : Ponctuelle=4, Répétitive=7, Très fréquente=10
- D (Détection) : Clôturée=2, Programmée=5, En cours=7
- IPR = G × O × D → Critique >200, Élevé 100-200, Moyen 50-100, Faible <50

Réponds TOUJOURS en français, de façon précise, structurée et opérationnelle.
Appuie-toi sur le contexte fourni. Si une information manque, dis-le clairement."""


def _build_messages(question: str, context_str: str, historique: list) -> list[dict]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for msg in (historique or [])[-6:]:
        if isinstance(msg, dict) and "role" in msg and "content" in msg:
            messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({
        "role": "user",
        "content": f"Contexte disponible :\n{context_str}\n\nQuestion : {question}"
    })
    return messages


# ── Réponse RAG (HTTP classique) ──────────────────────────────
def generate_rag_answer(question: str, nc_context: str = "",
                        historique: list = None) -> tuple[str, list[str], int]:
    chunks = search_similar(question, n_results=5)
    sources = list({c["source"] for c in chunks})
    ctx_parts = []
    if chunks:
        ctx_parts.append("=== DOCUMENTS INTERNES ===\n" +
                         "\n\n".join(f"[{c['source']}]\n{c['contenu']}" for c in chunks))
    if nc_context:
        ctx_parts.append(f"=== NC EN BASE ===\n{nc_context}")
    context_str = "\n\n".join(ctx_parts) or "Aucun contexte chargé."

    messages = _build_messages(question, context_str, historique or [])
    try:
        resp = httpx.post(
            f"{settings.ollama_base_url}/api/chat",
            json={"model": settings.ollama_model, "messages": messages,
                  "stream": False, "options": {"temperature": 0.3, "top_p": 0.9}},
            timeout=120,
        )
        resp.raise_for_status()
        reponse = resp.json().get("message", {}).get("content", "Pas de réponse.")
    except Exception as e:
        reponse = f"Erreur Ollama ({settings.ollama_model}) : {e}"

    return reponse, sources, len(chunks)


# ── SSE Streaming Generator ───────────────────────────────────
def stream_rag_answer(question: str, nc_context: str = "",
                      historique: list = None) -> Generator[str, None, None]:
    """
    Générateur SSE : yield chaque token au fur et à mesure.
    Format SSE : 'data: <json>\\n\\n'
    Événements : token | sources | done | error
    """
    # Recherche RAG
    chunks = search_similar(question, n_results=5)
    sources = list({c["source"] for c in chunks})
    ctx_parts = []
    if chunks:
        ctx_parts.append("=== DOCUMENTS INTERNES ===\n" +
                         "\n\n".join(f"[{c['source']}]\n{c['contenu']}" for c in chunks))
    if nc_context:
        ctx_parts.append(f"=== NC EN BASE ===\n{nc_context}")
    context_str = "\n\n".join(ctx_parts) or "Aucun contexte chargé."

    # Envoyer les sources en premier
    yield f"data: {json.dumps({'type': 'sources', 'sources': sources, 'chunks': len(chunks)})}\n\n"

    messages = _build_messages(question, context_str, historique or [])

    try:
        with httpx.stream(
            "POST",
            f"{settings.ollama_base_url}/api/chat",
            json={"model": settings.ollama_model, "messages": messages,
                  "stream": True, "options": {"temperature": 0.3, "top_p": 0.9}},
            timeout=120,
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    token = data.get("message", {}).get("content", "")
                    done = data.get("done", False)
                    if token:
                        yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"
                    if done:
                        yield f"data: {json.dumps({'type': 'done'})}\n\n"
                        return
                except json.JSONDecodeError:
                    continue
    except Exception as e:
        yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"


# ── Extraction NC via Ollama (pour PDF) ───────────────────────
def extract_ncs_via_llm(text: str) -> list[dict]:
    """Utilise llama3 pour extraire les NC d'un texte libre (PDF)"""
    prompt = f"""Analyse ce document SEAMTECH. Extrais TOUTES les Non-Conformités (NC) trouvées.
Retourne UNIQUEMENT un JSON valide, sans texte avant ni après.

Format :
{{"ncs": [{{
  "reference": "NCR/XX/001/2025",
  "processus": "PROCESSUS PRODUCTION",
  "service": "SERVICE QUALITE",
  "operation": "Soudure haute fréquence",
  "nc": "Description exacte de la NC",
  "description": "Détails supplémentaires",
  "type_nc": "Process",
  "source": "Audit Interne",
  "cause": "Cause identifiée",
  "cause_racine": "Cause racine",
  "effet": "Effet sur client/processus",
  "intensite": "Grave",
  "frequence": "FRQ-002 : Ponctuelle",
  "etat": "En cours",
  "action_corrective": "Action mise en place",
  "action_preventive": "Action préventive",
  "responsable": "Nom",
  "date_detection": "2025-09-18",
  "date_echeance": "2025-12-31"
}}]}}

Valeurs autorisées :
- intensite: Mineure | Majeure | Grave | Catastrophique
- frequence: FRQ-002 : Ponctuelle | FRQ-001 : Répétitive | FRQ-003 : Très fréquente
- etat: En cours | Clôturée | Programmé(e)

Document :
{text[:5000]}"""

    try:
        resp = httpx.post(
            f"{settings.ollama_base_url}/api/chat",
            json={"model": settings.ollama_model, "prompt": prompt,
                  "stream": False, "options": {"temperature": 0.1}},
            timeout=180,
        )
        raw = resp.json().get("response", "")
        clean = raw.replace("```json", "").replace("```", "").strip()
        return json.loads(clean).get("ncs", [])
    except Exception as e:
        logger.error(f"Extraction NC LLM échouée: {e}")
        return []


def generate_nc_effet(nc_text: str, processus: str) -> str:
    """Génère l'effet d'une NC en 1 phrase via llama3"""
    try:
        resp = httpx.post(
            f"{settings.ollama_base_url}/api/chat",
            json={"model": settings.ollama_model,
                  "prompt": f"NC  — réponds en 1 phrase l'effet sur le client/processus.\nNC: {nc_text}\nProcessus: {processus}\nRéponds UNIQUEMENT avec la phrase.",
                  "stream": False, "options": {"temperature": 0.2}},
            timeout=30,
        )
        return resp.json().get("response", "Impact sur la qualité produit").strip()
    except Exception:
        return "Impact sur la qualité du produit final"


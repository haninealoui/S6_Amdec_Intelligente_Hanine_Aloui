"""
Chat IA — Assistant AMDEC Intelligente
Optimisations :
  - Intent detection : contexte ciblé selon la question → moins de tokens → plus rapide
  - Config produit dynamique par produit (formule, params, niveaux depuis amdec_config_json)
  - Filtre optionnel par produit_id
  - System prompt dynamique depuis config réelle
  - Ollama options optimisées (temperature=0.2, num_predict=600, num_ctx=4096)
  - RAG ChromaDB avec fallback gracieux
  - Historique limité à 6 messages (3 échanges) pour performances
  - Aucune valeur statique — tout vient des données réelles BD
"""

import json
import logging
import re
from datetime import date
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


# ─────────────────────────────────────────────────────────────────────────────
# MODÈLES
# ─────────────────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    question:   str
    historique: Optional[List[dict]] = []
    produit_id: Optional[int] = None  # filtre par produit — dynamique


def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


# ─────────────────────────────────────────────────────────────────────────────
# INTENT DETECTION — charge uniquement les données pertinentes
# ─────────────────────────────────────────────────────────────────────────────

def _detect_intent(question: str) -> set:
    """
    Identifie les thèmes de la question pour ne charger que
    les données BD nécessaires → réduit tokens → réponse plus rapide.
    """
    q = question.lower()
    intents = set()

    if any(k in q for k in [
        "produit","process","modèle","famille","agent 1","ctq","opération",
        "nb_op","nombre d'opération"
    ]):
        intents.add("produit")

    if any(k in q for k in [
        "mode","défaillance","cause","6m","criticité","criticite","c=","fxg","f*g",
        "agent 2","machine","méthode","matière","milieu","mesure","couverture"
    ]):
        intents.add("mode")

    if any(k in q for k in [
        "risque","résiduel","brut","évaluation","agent 3","priorité","surveiller",
        "immédiat","gravité","occurrence","détection","tendance","f*g*d"
    ]):
        intents.add("eval")

    if any(k in q for k in [
        "action","plan","responsable","échéance","retard","avancement",
        "agent 4","préventive","corrective","détection","clôtur","réalis"
    ]):
        intents.add("action")

    if any(k in q for k in [
        "stat","combien","total","nombre","résumé","synthèse","bilan","rapport",
        "global","récap","tout"
    ]):
        intents.add("stats")

    if any(k in q for k in ["nc","non-conformité","non conformité","conformité"]):
        intents.add("nc")

    # Question vague → tout charger
    if not intents:
        intents = {"produit", "mode", "eval", "action", "stats"}

    return intents


# ─────────────────────────────────────────────────────────────────────────────
# CONSTRUCTION DU CONTEXTE — 100% dynamique depuis BD
# ─────────────────────────────────────────────────────────────────────────────

async def _build_context(
    db: AsyncSession,
    question: str,
    produit_id: Optional[int] = None
) -> str:
    """
    Construit le contexte depuis la BD selon les intents détectés.
    Si produit_id fourni : filtre toutes les requêtes sur ce produit.
    Config AMDEC (formule, paramètres, niveaux) lue depuis amdec_config_json.
    """
    intents = _detect_intent(question)
    parts   = []
    limit   = 30 if produit_id else 12  # plus de données si produit ciblé

    # ── Agent 1 — Produits + config AMDEC par produit
    if "produit" in intents or "stats" in intents:
        try:
            q_pp = select(ProduitProcess).order_by(desc(ProduitProcess.created_at)).limit(8)
            if produit_id:
                q_pp = select(ProduitProcess).where(ProduitProcess.id == produit_id)
            pps = (await db.execute(q_pp)).scalars().all()
            if pps:
                parts.append("=== PRODUITS / PROCESS (Agent 1) ===")
                for pp in pps:
                    ops, ctqs, config = [], [], {}
                    try:
                        ops = [o.get("nom","") for o in json.loads(pp.operations or "[]")]
                    except Exception:
                        pass
                    try:
                        ctqs = [c.get("designation","") for c in json.loads(pp.ctq_liste or "[]")]
                    except Exception:
                        pass
                    try:
                        if pp.amdec_config_json:
                            config = json.loads(pp.amdec_config_json) or {}
                    except Exception:
                        pass
                    # Extraire config AMDEC réelle du produit
                    formule    = config.get("formule") or "Non définie"
                    params     = config.get("parametres") or []
                    niveaux    = config.get("niveaux_criticite") or []
                    params_txt = ", ".join(
                        f"{p.get('nom_court','?')}[{p.get('min',1)}-{p.get('max',10)}]"
                        for p in params
                    ) if params else "Non configuré"
                    niveaux_txt = " | ".join(
                        f"{n.get('label','')}(seuil>={n.get('seuil_min',0)})"
                        for n in sorted(niveaux, key=lambda x: x.get("seuil_min", 0))
                    ) if niveaux else "Non configuré"
                    parts.append(
                        f"  #{pp.id} {pp.nom_produit} | Famille:{pp.famille or 'N/A'} | "
                        f"{len(ops)} opérations | CTQ:{', '.join(ctqs[:4]) or 'N/A'} | "
                        f"Formule:C={formule} | Params:{params_txt} | Niveaux:{niveaux_txt}"
                    )
        except Exception as e:
            logger.warning(f"Context A1: {e}")

    # ── Agent 2 — Modes de défaillance avec causes 6M
    if "mode" in intents or "stats" in intents:
        try:
            q_m = select(ModeDefaillance).order_by(desc(ModeDefaillance.criticite)).limit(limit)
            if produit_id:
                q_m = q_m.where(ModeDefaillance.produit_process_id == produit_id)
            modes = (await db.execute(q_m)).scalars().all()
            if modes:
                parts.append("\n=== MODES DE DÉFAILLANCE (Agent 2) ===")
                for m in modes:
                    causes = " | ".join(filter(None, [
                        m.cause_machine     and f"Machine:{m.cause_machine[:50]}",
                        m.cause_methode     and f"Méthode:{m.cause_methode[:50]}",
                        m.cause_main_oeuvre and f"MO:{m.cause_main_oeuvre[:50]}",
                        m.cause_matiere     and f"Matière:{m.cause_matiere[:40]}",
                    ]))
                    parts.append(
                        f"  [{m.niveau_criticite}] {m.mode_defaillance} | "
                        f"Op:{m.operation} | C={m.criticite} | G={m.gravite} | F={m.frequence} | "
                        f"Contrôles:{m.controles_detection or 'N/A'} | "
                        f"Couv:{m.couverture_controle or 'N/A'} | "
                        f"Causes:{causes or 'N/A'}"
                    )
        except Exception as e:
            logger.warning(f"Context A2: {e}")

    # ── Agent 3 — Évaluations des risques
    if "eval" in intents or "stats" in intents:
        try:
            q_e = select(EvaluationRisque).order_by(desc(EvaluationRisque.risque_residuel)).limit(limit)
            if produit_id:
                q_e = q_e.where(EvaluationRisque.produit_process_id == produit_id)
            evals = (await db.execute(q_e)).scalars().all()
            if evals:
                parts.append("\n=== ÉVALUATIONS RISQUES (Agent 3) ===")
                for e in evals:
                    parts.append(
                        f"  [{e.niveau_risque_residuel}] {e.mode_defaillance} | "
                        f"Op:{e.operation} | Méthode:{e.methode_calcul} | "
                        f"G={e.gravite} Ob={e.occurrence_brut} Or={e.occurrence_residuel} | "
                        f"Brut:{e.risque_brut}({e.niveau_risque_brut}) "
                        f"→ Résiduel:{e.risque_residuel} | "
                        f"Statut:{e.statut_priorite} | Tendance:{e.tendance or 'Stable'} | "
                        f"Just:{(e.justification_priorite or '')[:80]}"
                    )
        except Exception as e:
            logger.warning(f"Context A3: {e}")

    # ── Agent 4 — Plan d'actions
    if "action" in intents or "stats" in intents:
        try:
            q_a = (select(PlanActionAMDEC)
                   .order_by(PlanActionAMDEC.priorite, PlanActionAMDEC.echeance)
                   .limit(limit))
            if produit_id:
                q_a = q_a.where(PlanActionAMDEC.produit_process_id == produit_id)
            acts = (await db.execute(q_a)).scalars().all()
            if acts:
                parts.append("\n=== PLAN D'ACTIONS (Agent 4) ===")
                today = date.today()
                for a in acts:
                    audit = {}
                    try:
                        audit = json.loads(a.audit_trail or "{}") if a.audit_trail else {}
                    except Exception:
                        pass
                    retard = (
                        a.echeance and a.echeance < today
                        and a.statut not in ("Clôturée", "Vérifiée")
                    )
                    parts.append(
                        f"  [P{a.priorite}|{a.type_action}] {a.description_action[:80]} | "
                        f"Op:{a.operation} | Resp:{a.responsable} | "
                        f"Échéance:{a.echeance}{' [RETARD]' if retard else ''} | "
                        f"Statut:{a.statut}({a.avancement}%) | "
                        f"Stratégie:{a.strategie or 'N/A'} | "
                        f"Norme:{audit.get('norme_applicable','N/A')} | "
                        f"Risque avant:{audit.get('risque_residuel_avant','?')} "
                        f"→ Cible:{a.risque_residuel_apres or '?'}"
                    )
        except Exception as e:
            logger.warning(f"Context A4: {e}")

    # ── Statistiques globales ou par produit
    if "stats" in intents:
        try:
            async def _count(model, where=None):
                q = select(func.count(model.id))
                if where is not None:
                    q = q.where(where)
                return (await db.execute(q)).scalar() or 0

            nb_pp   = await _count(ProduitProcess)
            nb_m    = await _count(ModeDefaillance,
                                   ModeDefaillance.produit_process_id == produit_id if produit_id else None)
            nb_e    = await _count(EvaluationRisque,
                                   EvaluationRisque.produit_process_id == produit_id if produit_id else None)
            nb_a    = await _count(PlanActionAMDEC,
                                   PlanActionAMDEC.produit_process_id == produit_id if produit_id else None)
            nb_imm  = (await db.execute(
                select(func.count(EvaluationRisque.id)).where(
                    EvaluationRisque.statut_priorite.in_([
                        "A_traiter_immediatement", "À traiter immédiatement"
                    ]),
                    *([EvaluationRisque.produit_process_id == produit_id] if produit_id else [])
                )
            )).scalar() or 0
            nb_ret  = (await db.execute(
                select(func.count(PlanActionAMDEC.id)).where(
                    PlanActionAMDEC.echeance < date.today(),
                    PlanActionAMDEC.statut.notin_(["Clôturée", "Vérifiée"]),
                    *([PlanActionAMDEC.produit_process_id == produit_id] if produit_id else [])
                )
            )).scalar() or 0
            scope = f"Produit #{produit_id}" if produit_id else "Global"
            parts.append(
                f"\n=== STATISTIQUES ({scope}) ===\n"
                f"  Produits:{nb_pp} | Modes:{nb_m} | Évaluations:{nb_e} | Actions:{nb_a}\n"
                f"  À traiter immédiatement:{nb_imm} | Actions en retard:{nb_ret}"
            )
        except Exception as e:
            logger.warning(f"Context stats: {e}")

    # ── Non-conformités
    if "nc" in intents:
        try:
            ncs = (await db.execute(
                select(NonConformite).order_by(desc(NonConformite.ipr)).limit(6)
            )).scalars().all()
            if ncs:
                parts.append("\n=== NON-CONFORMITÉS ===")
                for nc in ncs:
                    parts.append(
                        f"  {getattr(nc,'reference','?')} | "
                        f"{(nc.nc or getattr(nc,'description',''))[:60]} | "
                        f"IPR:{nc.ipr} | Cause:{nc.cause or 'N/A'}"
                    )
        except Exception as e:
            logger.warning(f"Context NC: {e}")

    return "\n".join(parts) if parts else (
        "Base de données vide. Lancez les agents pour analyser un produit."
    )


# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM PROMPT — dynamique depuis config réelle
# ─────────────────────────────────────────────────────────────────────────────

def _build_system_prompt(context: str) -> str:
    """
    Construit le system prompt en extrayant la config réelle du contexte.
    Les formules et niveaux affichés viennent des données BD, pas de valeurs en dur.
    """
    # Extraire les formules configurées réellement dans le système
    formules = list(set(re.findall(r"Formule:C=([^\s|]+)", context)))
    formule_info = (
        f"Formules configurées dans ce système : {', '.join(formules)}"
        if formules else
        "Formule : non encore configurée — suggérer à l'utilisateur de configurer dans Agent 1"
    )

    # Extraire les niveaux configurés
    niveaux_raw = re.findall(r"Niveaux:([^\n]+)", context)
    niveaux_info = (
        f"Niveaux de criticité : {niveaux_raw[0][:150] if niveaux_raw else 'voir config Agent 1'}"
    )

    return f"""Tu es l'assistant expert de la plateforme AMDEC Intelligente — TIM Tunisie.

RÔLE : Répondre précisément aux questions AMDEC en te basant EXCLUSIVEMENT sur les données du contexte.

RÈGLES STRICTES :
1. Cite toujours les valeurs réelles du contexte (G, Or, C, risques, modes, responsables, échéances...)
2. {formule_info}
3. {niveaux_info}
4. Distingue clairement : risque_brut (avant contrôles) vs risque_résiduel (après contrôles Agent 3) vs risque_cible (après actions Agent 4)
5. Si une donnée n'est pas dans le contexte → dis-le clairement et indique quel agent lancer
6. Réponds en français, concis et opérationnel (3-5 phrases sauf synthèse demandée)
7. Pour les priorités : P1=urgent/30j, P2=important/60j, P3=normal/90j
8. Ne jamais inventer de valeurs — uniquement celles présentes dans le contexte fourni"""


# ─────────────────────────────────────────────────────────────────────────────
# STREAMING OLLAMA
# ─────────────────────────────────────────────────────────────────────────────

async def _stream_response(question: str, context: str, historique: list):
    """
    Stream la réponse depuis Ollama.
    Options optimisées : temperature=0.2, num_predict=600, timeout=90s.
    """
    # RAG ChromaDB
    rag_context = ""
    try:
        from app.rag.rag_service import search_similar
        chunks = search_similar(question, n_results=4)
        if chunks:
            rag_context = "\n".join(
                f"[{c.get('source','RAG')}] {c.get('contenu','')[:200]}"
                for c in chunks if c.get("contenu")
            )
    except Exception:
        pass

    system_prompt = _build_system_prompt(context)

    # Historique limité à 3 échanges (6 messages) pour ne pas surcharger le contexte
    messages = [{"role": "system", "content": system_prompt}]
    for msg in (historique or [])[-6:]:
        if isinstance(msg, dict) and "role" in msg and "content" in msg:
            messages.append({"role": msg["role"], "content": msg["content"]})

    # Construire le message utilisateur
    user_content = f"DONNÉES BD (temps réel):\n{context}"
    if rag_context:
        user_content += f"\n\nDOCUMENTS RAG INDEXÉS:\n{rag_context}"
    user_content += f"\n\nQUESTION: {question}"
    messages.append({"role": "user", "content": user_content})

    sources = ["BD PostgreSQL"]
    if rag_context:
        sources.append("ChromaDB RAG")
    yield _sse("sources", sources=sources)

    # Options Ollama optimisées pour rapidité + qualité
    ollama_options = {
        "temperature":    0.2,   # Factuel — peu de variance
        "num_predict":    600,   # Réponse concise — pas de longueur inutile
        "num_ctx":        4096,  # Fenêtre de contexte suffisante
        "top_p":          0.9,
        "repeat_penalty": 1.1,
        "stop":           ["</s>", "Human:", "Assistant:"],
    }

    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=90) as client:
                async with client.stream(
                    "POST",
                    f"{settings.ollama_base_url}/api/chat",
                    json={
                        "model":    settings.ollama_model,
                        "messages": messages,
                        "stream":   True,
                        "options":  ollama_options,
                    }
                ) as resp:
                    if resp.status_code != 200:
                        if attempt == 0:
                            continue
                        yield _sse("error", content=f"Ollama HTTP {resp.status_code} — vérifiez: ollama serve")
                        return

                    got_content = False
                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        try:
                            data  = json.loads(line)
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
            yield _sse("error", content="Ollama non disponible. Lancez : ollama serve")
            return
        except httpx.TimeoutException:
            if attempt == 0:
                continue
            yield _sse("error", content="Délai 90s dépassé. Ollama est occupé — réessayez dans quelques secondes.")
            return
        except Exception as e:
            if attempt == 0:
                continue
            yield _sse("error", content=f"Erreur inattendue : {str(e)}")
            return


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/stream")
async def chat_stream(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    """
    Stream la réponse du chat.
    - Contexte dynamique depuis BD (filtré par produit si produit_id fourni)
    - Config AMDEC réelle par produit
    - RAG ChromaDB
    """
    context = await _build_context(db, req.question, req.produit_id)

    async def gen():
        async for chunk in _stream_response(req.question, context, req.historique):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.get("/status")
async def chat_status():
    """Vérifie la disponibilité d'Ollama et du RAG ChromaDB."""
    result = {
        "ollama": False,
        "model":  settings.ollama_model,
        "chunks": 0,
        "error":  None,
    }
    try:
        async with httpx.AsyncClient(timeout=4) as c:
            r = await c.get(f"{settings.ollama_base_url}/api/tags")
            result["ollama"] = r.status_code == 200
    except httpx.ConnectError:
        result["error"] = "Ollama non disponible — lancez : ollama serve"
    except Exception as e:
        result["error"] = str(e)
    try:
        from app.rag.rag_service import get_chroma
        _, col = get_chroma()
        result["chunks"] = col.count()
    except Exception:
        pass
    return result
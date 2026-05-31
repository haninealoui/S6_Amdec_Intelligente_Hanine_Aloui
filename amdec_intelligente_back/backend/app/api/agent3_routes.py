"""
Agent 3 — Évaluation des Risques AMDEC — v3
Conforme cahier des charges QALITAS :
  - Suppression d'une évaluation
  - Actualisation forcée (recalcul depuis Agent 2)
  - Réévaluation automatique après enrichissement Agent 1
  - Vues décisionnelles : top risques, fort G, fortement contrôlés
  - Justifications complètes dans chaque évaluation
  - Propagation inter-agents avec traçabilité
"""

import json
import logging
import datetime
from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, delete
from app.db.database import get_db
from app.models.all_models import (
    EvaluationRisque, ModeDefaillance, ProduitProcess, NonConformite
)
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent3", tags=["Agent3"])
settings = get_settings()

# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM PROMPT
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """Tu es un expert AMDEC ISO 9001:2015 — évaluateur de risques industriels senior.

MISSION : Produire une évaluation AMDEC rigoureuse, contextuelle et 100% basée sur les données
réelles du produit/process fourni. Zéro réponse générique.

BARÈMES (1 à 10) :

G — Gravité (IDENTIQUE brut et résiduel) :
  10 : Danger sécurité sans avertissement / arrêt total / rappel produit
  8-9 : Non-conformité réglementaire majeure / client sans recours
  6-7 : Dégradation performance / réclamation formelle
  4-5 : Non-conformité mineure / retouche
  2-3 : Défaut esthétique / légère gêne
  1   : Impact négligeable

Ob — Occurrence brute (SANS contrôles préventifs) :
  10 : Quasi-certaine (>1/2) | 8-9 : Très fréquente (1/10) | 6-7 : Fréquente (1/50)
  4-5 : Occasionnelle (1/500) | 2-3 : Rare (1/10000) | 1 : Improbable

Db — Détection brute (SANS contrôles détectifs — 1=parfaite, 10=nulle) :
  10 : Aucun contrôle | 8-9 : Contrôle subjectif | 6-7 : Visuel standard
  4-5 : Instrumenté partiel | 2-3 : Automatique fiable | 1 : Poka-yoke certain

Or — Occurrence résiduelle : TOUJOURS Or <= Ob. Réduit si contrôles préventifs efficaces.
Dr — Détection résiduelle : TOUJOURS Dr <= Db si contrôles détectifs existent.

CALCULS :
  Risque Brut     = G × Ob × Db  (F*G*D)  |  G × Ob  (F*G)
  Risque Résiduel = G × Or × Dr  (F*G*D)  |  G × Or  (F*G)

STATUTS (risque RÉSIDUEL) — F*G*D :
  > 200 : A_traiter_immediatement | > 100 : A_traiter_planifie
  > 50  : A_surveiller            | sinon : Acceptable

STATUTS (risque RÉSIDUEL) — F*G :
  > 50 : A_traiter_immediatement | > 30 : A_traiter_planifie
  > 15 : A_surveiller            | sinon : Acceptable

TENDANCE :
  résiduel < brut → Amelioration | résiduel = brut → Stable | résiduel > brut → Aggravation

RÈGLES ABSOLUES :
1. G identique brut et résiduel — TOUJOURS
2. Or TOUJOURS <= Ob
3. Dr TOUJOURS <= Db si contrôles détectifs existent
4. Chaque justification cite des éléments CONCRETS du produit/process réel fourni
5. Si F*G : detection_brut = null, detection_residuel = null
6. Si F*G*D : detection_brut et detection_residuel OBLIGATOIREMENT entiers 1-10
7. efficacite_controles : explication factuelle de la réduction brut→résiduel

Retourne UNIQUEMENT un JSON valide."""

JSON_FORMAT = """{
  "evaluations": [
    {
      "mode_defaillance": "Description exacte",
      "operation": "OP-01 — Nom opération",
      "ctq_liee": "CTQ-01 — Désignation + spec",
      "methode_calcul": "F*G*D",
      "gravite": 8,
      "justification_g": "Justification factuelle basée sur les effets réels du produit",
      "occurrence_brut": 6,
      "justification_o_brut": "Justification basée sur fréquence panne Agent 1 + historique NC",
      "detection_brut": 8,
      "justification_d_brut": "Justification basée sur absence/présence contrôles Agent 1",
      "risque_brut": 384,
      "niveau_risque_brut": "Rouge",
      "occurrence_residuel": 3,
      "justification_o_res": "Réduction grâce aux contrôles préventifs identifiés — détail précis",
      "detection_residuel": 6,
      "justification_d_res": "Amélioration détection grâce aux contrôles détectifs identifiés",
      "risque_residuel": 144,
      "niveau_risque_residuel": "Orange",
      "statut_priorite": "A_traiter_planifie",
      "justification_priorite": "Risque résiduel 144 — action planifiée dans le mois",
      "tendance": "Amelioration",
      "efficacite_controles": "Réduction de 62% — contrôles préventifs + détectifs efficaces"
    }
  ],
  "synthese": {
    "methode_utilisee": "F*G*D",
    "nb_immediatement": 1,
    "nb_planifie": 2,
    "nb_surveiller": 3,
    "nb_acceptable": 1,
    "risque_brut_max": 384,
    "risque_residuel_max": 144,
    "risque_residuel_moyen": 98.5,
    "reduction_globale_pct": 62,
    "operations_prioritaires": ["OP-02 — Surveillance patient — résiduel 144"],
    "top_risques_forts_g": ["Mode X — G=10 — risque vital"],
    "risques_fortement_controles": ["Mode Y — brut=384 résiduel=48 — contrôles très efficaces"],
    "recommandations": [
      "PRIORITÉ 1: Action urgente OP-02 — risque résiduel 144 (Orange)",
      "PRIORITÉ 2: Renforcer détection OP-01 — Dr=6 insuffisant"
    ]
  }
}"""


# ─────────────────────────────────────────────────────────────────────────────
# UTILITAIRES
# ─────────────────────────────────────────────────────────────────────────────

def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


def _parse_json(raw: str) -> dict:
    c = raw.strip()
    for tag in ["```json", "```"]:
        if tag in c:
            parts = c.split(tag)
            c = parts[1].split("```")[0].strip() if len(parts) > 1 else c
            break
    for attempt in [c, c[c.find("{"):c.rfind("}")+1] if "{" in c else ""]:
        if not attempt:
            continue
        try:
            return json.loads(attempt)
        except Exception:
            continue
    return {"evaluations": [], "synthese": {}}


def _safe_int(val, default=None):
    """Convertit en int [1,10] ou None — jamais string vide vers PostgreSQL INTEGER."""
    if val is None or val == "" or val is False:
        return default
    try:
        v = int(float(str(val).strip()))
        return max(1, min(10, v))
    except (ValueError, TypeError):
        return default


def _niveau_fg(score):
    if not score: return "Vert"
    if score > 50: return "Rouge"
    if score > 30: return "Orange"
    if score > 15: return "Jaune"
    return "Vert"


def _niveau_fgd(score):
    if not score: return "Vert"
    if score > 200: return "Rouge"
    if score > 100: return "Orange"
    if score > 50:  return "Jaune"
    return "Vert"


def _statut_from_score(score: int, methode: str) -> str:
    if methode == "F*G*D":
        if score > 200: return "A_traiter_immediatement"
        if score > 100: return "A_traiter_planifie"
        if score > 50:  return "A_surveiller"
        return "Acceptable"
    else:
        if score > 50: return "A_traiter_immediatement"
        if score > 30: return "A_traiter_planifie"
        if score > 15: return "A_surveiller"
        return "Acceptable"


def _statut_display(statut: str) -> str:
    return {
        "A_traiter_immediatement":   "À traiter immédiatement",
        "A_traiter_planifie":        "À traiter planifié",
        "A_surveiller":              "À surveiller",
        "Acceptable":                "Acceptable (justifié)",
        "À traiter immédiatement":   "À traiter immédiatement",
        "À traiter planifié":        "À traiter planifié",
        "À surveiller":              "À surveiller",
        "Acceptable (justifié)":     "Acceptable (justifié)",
    }.get(statut, statut or "À surveiller")


def _recalc(ev: dict, methode: str) -> dict:
    """Recalcule tous les scores depuis les valeurs brutes — cohérence garantie."""
    g   = _safe_int(ev.get("gravite"), 5)
    ob  = _safe_int(ev.get("occurrence_brut"), 5)
    or_ = _safe_int(ev.get("occurrence_residuel"), 3)
    if or_ and ob and or_ > ob:
        or_ = ob

    db_raw = ev.get("detection_brut")
    dr_raw = ev.get("detection_residuel")
    db = _safe_int(db_raw)
    dr = _safe_int(dr_raw)

    if methode == "F*G*D":
        if db is None: db = 8
        if dr is None: dr = max(1, db - 2)
        use_fgd = True
    elif methode == "F*G":
        db = dr = None
        use_fgd = False
    else:
        use_fgd = db is not None and dr is not None

    if use_fgd and dr and db and dr > db:
        dr = db

    if use_fgd:
        brut     = g * ob * db
        residuel = g * or_ * dr
        methode_used = "F*G*D"
        niv_fn = _niveau_fgd
    else:
        brut     = g * ob
        residuel = g * or_
        methode_used = "F*G"
        db = dr = None
        niv_fn = _niveau_fg

    tendance = (
        "Amelioration" if residuel < brut else
        "Aggravation"  if residuel > brut else
        "Stable"
    )
    statut_llm = ev.get("statut_priorite", "")
    if statut_llm in ("A_traiter_immediatement", "A_traiter_planifie", "A_surveiller", "Acceptable"):
        statut = statut_llm
    else:
        statut = _statut_from_score(residuel, methode_used)

    return {
        **ev,
        "gravite":                g,
        "occurrence_brut":        ob,
        "detection_brut":         db,
        "risque_brut":            brut,
        "niveau_risque_brut":     niv_fn(brut),
        "occurrence_residuel":    or_,
        "detection_residuel":     dr,
        "risque_residuel":        residuel,
        "niveau_risque_residuel": niv_fn(residuel),
        "statut_priorite":        statut,
        "tendance":               tendance,
        "methode_calcul":         methode_used,
        "detection_disponible":   use_fgd,
    }


def _compute_synthese(saved: list, methode: str) -> dict:
    """Synthèse cohérente calculée depuis les vrais scores — vues décisionnelles complètes."""
    if not saved:
        return {}

    nb_imm  = sum(1 for e in saved if e.get("statut_priorite") == "A_traiter_immediatement")
    nb_plan = sum(1 for e in saved if e.get("statut_priorite") == "A_traiter_planifie")
    nb_surv = sum(1 for e in saved if e.get("statut_priorite") == "A_surveiller")
    nb_acc  = sum(1 for e in saved if e.get("statut_priorite") == "Acceptable")

    bruts     = [e.get("risque_brut", 0) or 0     for e in saved]
    residuels = [e.get("risque_residuel", 0) or 0 for e in saved]
    r_b_max   = max(bruts)
    r_r_max   = max(residuels)
    r_r_moy   = round(sum(residuels) / len(residuels), 1) if residuels else 0
    reduction = round((1 - r_r_max / r_b_max) * 100) if r_b_max > 0 else 0

    # Opérations prioritaires
    ops_prio = sorted(
        [e for e in saved if e.get("statut_priorite") in ("A_traiter_immediatement", "A_traiter_planifie")],
        key=lambda x: x.get("risque_residuel", 0), reverse=True
    )
    ops_labels = [
        f"{e.get('operation','')} — résiduel {e.get('risque_residuel',0)}"
        for e in ops_prio[:5]
    ]

    # Vue : défauts à fort G (G >= 8)
    forts_g = [
        f"{e.get('mode_defaillance','')[:60]} — G={e.get('gravite',0)} ({e.get('operation','')})"
        for e in sorted(saved, key=lambda x: x.get("gravite", 0), reverse=True)
        if (e.get("gravite") or 0) >= 8
    ][:5]

    # Vue : risques fortement contrôlés (brut élevé / résiduel faible — réduction > 50%)
    fortement_controles = []
    for e in saved:
        b = e.get("risque_brut", 0) or 0
        r = e.get("risque_residuel", 0) or 0
        if b > 0 and r < b * 0.5:
            pct = round((1 - r / b) * 100)
            fortement_controles.append(
                f"{e.get('mode_defaillance','')[:60]} — brut={b} résiduel={r} (-{pct}%)"
            )
    fortement_controles = fortement_controles[:5]

    # Recommandations basées sur les vrais scores
    recommandations = []
    for i, e in enumerate(ops_prio[:3], 1):
        recommandations.append(
            f"PRIORITÉ {i}: {e.get('operation','')} — "
            f"{e.get('mode_defaillance','')[:60]} "
            f"(résiduel={e.get('risque_residuel',0)})"
        )
    if not recommandations:
        recommandations = ["Aucun défaut critique — surveillance continue recommandée"]

    return {
        "methode_utilisee":          methode,
        "nb_immediatement":          nb_imm,
        "nb_planifie":               nb_plan,
        "nb_surveiller":             nb_surv,
        "nb_acceptable":             nb_acc,
        "risque_brut_max":           r_b_max,
        "risque_residuel_max":       r_r_max,
        "risque_residuel_moyen":     r_r_moy,
        "reduction_globale_pct":     reduction,
        "operations_prioritaires":   ops_labels,
        "top_risques_forts_g":       forts_g,
        "risques_fortement_controles": fortement_controles,
        "recommandations":           recommandations,
    }


# ─────────────────────────────────────────────────────────────────────────────
# CONTEXTE RAG
# ─────────────────────────────────────────────────────────────────────────────

async def _get_rag_context(nom_produit: str, pp_id: int) -> str:
    try:
        from app.rag.rag_service import query_chunks
        results = query_chunks(
            query=f"AMDEC évaluation risques {nom_produit} contrôles occurrence gravité",
            n_results=5,
            filter_pp_id=pp_id,
        )
        if results:
            return "\n".join(str(r) for r in results[:5])
    except Exception as e:
        logger.warning(f"RAG query Agent3: {e}")
    return ""


# ─────────────────────────────────────────────────────────────────────────────
# CONSTRUCTION PROMPT CONTEXTUEL
# ─────────────────────────────────────────────────────────────────────────────

def _build_prompt(
    nom_produit: str, methode: str,
    modes: list, ops_a1: list, ctqs_a1: list,
    nc_context: str, rag_context: str,
    famille: str = "", exigences: dict = None,
    historique_evals: list = None,
) -> str:
    exigences = exigences or {}
    historique_evals = historique_evals or []

    produit_ctx = (
        f"\nPRODUIT : {nom_produit}\n"
        f"Famille : {famille or 'Non précisée'}\n"
        f"Normes : {', '.join(exigences.get('normatives', [])) or 'Non précisées'}\n"
        f"Exigences sécurité : {', '.join(exigences.get('securite', [])) or 'Non précisées'}\n"
    )

    ctq_ctx = "\nCTQ :\n"
    for c in ctqs_a1[:10]:
        flag = " ⚠ SÉCURITÉ CRITIQUE" if c.get('critique') in (True, 'true', 'Oui') else ""
        ctq_ctx += (
            f"  {c.get('id','?')} — {c.get('designation','?')} "
            f"| Spec: {c.get('specification','?')} {c.get('unite','')}{flag}\n"
        )

    ops_ctx = "\nOPÉRATIONS ET CONTRÔLES (Agent 1) :\n"
    for op in ops_a1[:10]:
        c_prev = op.get('controles_preventifs', [])
        c_det  = op.get('controles_detectifs', [])
        ops_ctx += (
            f"  {op.get('id','?')} — {op.get('nom','?')}\n"
            f"    Préventifs : {', '.join(str(x) for x in c_prev) if c_prev else 'AUCUN'}\n"
            f"    Détectifs  : {', '.join(str(x) for x in c_det)  if c_det  else 'AUCUN'}\n"
            f"    Fréquence panne : {op.get('frequence_panne','?')}\n"
            f"    Paramètres : {', '.join(str(x) for x in op.get('parametres_cles',[])) or '?'}\n"
        )

    modes_ctx = f"\nMODES DE DÉFAILLANCE À ÉVALUER ({len(modes)}) :\n"
    for i, m in enumerate(modes, 1):
        effets = {}
        try:
            effets = json.loads(m.get('effets', '{}') or '{}')
        except Exception:
            pass
        modes_ctx += (
            f"\n  [{i}] {m.get('operation','?')}\n"
            f"      Mode       : {m.get('mode_defaillance','?')}\n"
            f"      CTQ        : {m.get('ctq','?')}\n"
            f"      Type/Catég : {m.get('type_defaillance','?')} / {m.get('categorie_defaillance','?')}\n"
            f"      F_A2={m.get('frequence','?')} G_A2={m.get('gravite','?')} C_A2={m.get('criticite','?')}\n"
            f"      Cause machine  : {m.get('cause_machine','?')}\n"
            f"      Cause méthode  : {m.get('cause_methode','?')}\n"
            f"      Cause opérateur: {m.get('cause_main_oeuvre','?')}\n"
            f"      Effet produit  : {effets.get('produit', m.get('effet_produit','?'))}\n"
            f"      Effet client   : {effets.get('client',  m.get('effet_client','?'))}\n"
            f"      Couverture     : {m.get('couverture_controle','absente')}\n"
            f"      Détection exist: {m.get('controles_detection','AUCUN')}\n"
        )

    nc_ctx = f"\nNC HISTORIQUES :\n{nc_context}\n" if nc_context else ""
    rag_ctx = f"\nCONTEXTE RAG :\n{rag_context}\n" if rag_context else ""

    hist_ctx = ""
    if historique_evals:
        hist_ctx = "\nHISTORIQUE ÉVALUATIONS PRÉCÉDENTES (pour traçabilité) :\n"
        for h in historique_evals[:5]:
            hist_ctx += (
                f"  {h.get('mode_defaillance','?')[:60]} | "
                f"Brut={h.get('risque_brut','?')} Résiduel={h.get('risque_residuel','?')} | "
                f"Statut={h.get('statut_priorite','?')}\n"
            )

    instr = (
        f"\nMÉTHODE : {methode}\n"
        + ('=> Calculer G×Ob×Db et G×Or×Dr. detection_brut et detection_residuel OBLIGATOIRES.\n'
           if methode == 'F*G*D'
           else '=> Calculer G×Ob et G×Or. detection_brut = null, detection_residuel = null.\n')
        + "\nINSTRUCTIONS :\n"
        "1. G basé sur les effets réels (produit, client, conformité) de ce mode spécifique.\n"
        "2. Ob basé sur la cause, la complexité, la fréquence panne Agent 1 et les NC historiques.\n"
        "3. Or réduit si contrôles préventifs efficaces identifiés dans Agent 1.\n"
        + ("4. Db basé sur couverture Agent 2 et contrôles détectifs Agent 1.\n"
           if methode == 'F*G*D'
           else "4. Pas de détection pour cette méthode.\n")
        + "5. Chaque justification cite des éléments CONCRETS du produit/process fourni.\n"
        "6. efficacite_controles : expliquer précisément la réduction brut→résiduel.\n"
        "7. La synthèse doit refléter les vrais scores calculés + vues décisionnelles.\n\n"
        f"FORMAT :\n{JSON_FORMAT}\n\nJSON UNIQUEMENT."
    )

    return produit_ctx + ctq_ctx + ops_ctx + modes_ctx + nc_ctx + rag_ctx + hist_ctx + instr


# ─────────────────────────────────────────────────────────────────────────────
# PIPELINE AGENT 3
# ─────────────────────────────────────────────────────────────────────────────

async def _run_agent3(
    db: AsyncSession, modes: list,
    pp_id: int, nom_produit: str,
    methode: str, force_reeval: bool = False,
):
    TOTAL = 7

    yield _sse("progress", step=1, total=TOTAL,
               message="Étape 1/7 : Chargement modèle Agent 1 et CTQ...")

    ops_a1, ctqs_a1, famille, exigences = [], [], "", {}
    try:
        r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
        pp = r.scalar_one_or_none()
        if pp and pp.analyse_ia:
            model_a1  = json.loads(pp.analyse_ia)
            ops_a1    = model_a1.get("process", {}).get("operations", [])
            ctqs_a1   = model_a1.get("ctq", [])
            famille   = model_a1.get("produit", {}).get("famille", "")
            exigences = model_a1.get("exigences", {}) or {}
    except Exception as e:
        logger.warning(f"Agent1 context: {e}")

    yield _sse("progress", step=2, total=TOTAL,
               message="Étape 2/7 : Collecte NC historiques + RAG...")

    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(12)
        )).scalars().all()
        if ncs:
            nc_context = "\n".join(
                f"  NC {getattr(n,'reference','?')} | {n.nc} | Cause: {n.cause or 'N/A'} | G={n.gravite} O={n.occurrence}"
                for n in ncs
            )
    except Exception as e:
        logger.warning(f"NC fetch: {e}")

    rag_context = await _get_rag_context(nom_produit, pp_id)

    # Historique des évaluations précédentes pour traçabilité
    historique_evals = []
    if force_reeval:
        try:
            r_hist = await db.execute(
                select(EvaluationRisque)
                .where(EvaluationRisque.produit_process_id == pp_id)
                .order_by(desc(EvaluationRisque.id))
                .limit(10)
            )
            historique_evals = [_to_dict(e) for e in r_hist.scalars().all()]
        except Exception as e:
            logger.warning(f"Historique evals: {e}")

    # Méthode effective
    has_detection = any(
        m.get("controles_detection") and m.get("couverture_controle") in ("OK", "partielle")
        for m in modes
    ) or any(
        op.get("controles_detectifs") and len(op["controles_detectifs"]) > 0
        for op in ops_a1
    )

    methode_effective = methode
    if methode == "auto":
        methode_effective = "F*G*D" if has_detection else "F*G"

    yield _sse("info", methode=methode_effective, has_detection=has_detection,
               message=f"Méthode : {methode_effective} | Détection : {'Oui' if has_detection else 'Non'}")

    yield _sse("progress", step=3, total=TOTAL,
               message=f"Étape 3/7 : Interrogation RAG ChromaDB...")

    yield _sse("progress", step=4, total=TOTAL,
               message=f"Étape 4/7 : Évaluation IA — {len(modes)} modes ({methode_effective})...")

    prompt = _build_prompt(
        nom_produit=nom_produit, methode=methode_effective,
        modes=modes, ops_a1=ops_a1, ctqs_a1=ctqs_a1,
        nc_context=nc_context, rag_context=rag_context,
        famille=famille, exigences=exigences,
        historique_evals=historique_evals,
    )

    full_response = ""
    try:
        async with httpx.AsyncClient(timeout=480) as client:
            async with client.stream(
                "POST", f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user",   "content": prompt},
                    ],
                    "stream": True,
                    "options": {
                        "temperature": 0.1, "num_predict": 6000,
                        "num_ctx": 10000, "repeat_penalty": 1.1,
                    },
                },
            ) as resp:
                count = 0
                async for line in resp.aiter_lines():
                    if not line: continue
                    try:
                        chunk = json.loads(line)
                        full_response += chunk.get("message", {}).get("content", "")
                        count += 1
                        if count % 200 == 0:
                            yield _sse("progress", step=4, total=TOTAL,
                                       message=f"Génération... ({len(full_response)} car.)")
                        if chunk.get("done"): break
                    except Exception:
                        continue
    except Exception as e:
        yield _sse("error", message=f"Erreur LLM: {str(e)}")
        return

    if not full_response.strip():
        yield _sse("error", message="Réponse LLM vide. Vérifiez qu'Ollama est lancé.")
        return

    yield _sse("progress", step=5, total=TOTAL,
               message="Étape 5/7 : Recalcul cohérence G/O/D et validation scores...")

    result = _parse_json(full_response)
    evals_raw = result.get("evaluations", [])

    if not evals_raw:
        yield _sse("error", message=f"Aucune évaluation générée ({len(full_response)} chars).")
        return

    evals_recalc = [_recalc(e, methode_effective) for e in evals_raw]

    yield _sse("progress", step=6, total=TOTAL,
               message=f"Étape 6/7 : Sauvegarde {len(evals_recalc)} évaluations...")

    # Si réévaluation : supprimer les anciennes évaluations de ce produit
    if force_reeval:
        try:
            await db.execute(
                delete(EvaluationRisque).where(EvaluationRisque.produit_process_id == pp_id)
            )
            await db.flush()
            logger.info(f"Anciennes évaluations supprimées pour produit #{pp_id}")
        except Exception as e:
            logger.warning(f"Suppression anciennes évals: {e}")

    audit_meta = {
        "methode":              methode_effective,
        "detection_disponible": has_detection,
        "nb_modes_entree":      len(modes),
        "force_reeval":         force_reeval,
        "timestamp":            datetime.datetime.now().isoformat(),
        "sources":              ["Agent 2", "Agent 1", "NC PostgreSQL", "RAG ChromaDB"],
    }

    saved = []
    for i, ev in enumerate(evals_recalc):
        try:
            # Matching mode Agent 2
            mode_id = None
            ev_md   = str(ev.get("mode_defaillance", "")).lower()
            for m in modes:
                md = str(m.get("mode_defaillance") or "").lower()
                if len(md) > 10 and (md[:35] in ev_md or ev_md[:35] in md):
                    mode_id = m.get("id")
                    break

            g   = _safe_int(ev.get("gravite"), 5)
            ob  = _safe_int(ev.get("occurrence_brut"), 5)
            or_ = _safe_int(ev.get("occurrence_residuel"), 3)
            db_ = _safe_int(ev.get("detection_brut"))
            dr  = _safe_int(ev.get("detection_residuel"))

            obj = EvaluationRisque(
                mode_defaillance_id      = mode_id,
                produit_process_id       = pp_id,
                produit                  = nom_produit,
                operation                = str(ev.get("operation", "")),
                mode_defaillance         = str(ev.get("mode_defaillance", "")),
                methode_calcul           = str(ev.get("methode_calcul", methode_effective)),
                detection_disponible     = bool(ev.get("detection_disponible", False)),
                gravite                  = g,
                justification_g          = str(ev.get("justification_g", "") or ""),
                occurrence_brut          = ob,
                justification_o_brut     = str(ev.get("justification_o_brut", "") or ""),
                detection_brut           = db_,
                justification_d_brut     = str(ev.get("justification_d_brut", "") or ""),
                risque_brut              = ev.get("risque_brut"),
                niveau_risque_brut       = str(ev.get("niveau_risque_brut", "") or ""),
                occurrence_residuel      = or_,
                justification_o_res      = str(ev.get("justification_o_res", "") or ""),
                detection_residuel       = dr,
                justification_d_res      = str(ev.get("justification_d_res", "") or ""),
                risque_residuel          = ev.get("risque_residuel"),
                niveau_risque_residuel   = str(ev.get("niveau_risque_residuel", "") or ""),
                statut_priorite          = str(ev.get("statut_priorite", "A_surveiller")),
                justification_priorite   = str(ev.get("justification_priorite", "") or ""),
                tendance                 = str(ev.get("tendance", "Stable")),
                statut_validation        = "a_valider",
                source_donnees           = "Agent 2 + Agent 1 + NC BD + RAG",
                audit_trail              = json.dumps({
                    **audit_meta,
                    "efficacite_controles": str(ev.get("efficacite_controles", "") or ""),
                    "ctq_liee": str(ev.get("ctq_liee", "") or ""),
                }, ensure_ascii=False),
            )
            db.add(obj)

            saved.append({
                "operation":              obj.operation,
                "mode_defaillance":       obj.mode_defaillance,
                "ctq_liee":               str(ev.get("ctq_liee", "")),
                "methode_calcul":         obj.methode_calcul,
                "gravite":                obj.gravite,
                "justification_g":        obj.justification_g,
                "occurrence_brut":        obj.occurrence_brut,
                "justification_o_brut":   obj.justification_o_brut,
                "detection_brut":         obj.detection_brut,
                "justification_d_brut":   obj.justification_d_brut,
                "risque_brut":            obj.risque_brut,
                "niveau_risque_brut":     obj.niveau_risque_brut,
                "occurrence_residuel":    obj.occurrence_residuel,
                "justification_o_res":    obj.justification_o_res,
                "detection_residuel":     obj.detection_residuel,
                "justification_d_res":    obj.justification_d_res,
                "risque_residuel":        obj.risque_residuel,
                "niveau_risque_residuel": obj.niveau_risque_residuel,
                "statut_priorite":        obj.statut_priorite,
                "statut_priorite_label":  _statut_display(obj.statut_priorite),
                "justification_priorite": obj.justification_priorite,
                "tendance":               obj.tendance,
                "efficacite_controles":   str(ev.get("efficacite_controles", "")),
                "statut_validation":      "a_valider",
            })
        except Exception as e:
            logger.error(f"Sauvegarde eval [{i}]: {e}")

    try:
        await db.commit()
    except Exception as e:
        logger.error(f"Commit Agent3: {e}")
        yield _sse("error", message=f"Erreur BD: {str(e)}")
        return

    # Indexation RAG
    try:
        from app.rag.rag_service import index_chunks
        rag_lines = [f"Evaluations AMDEC Agent3 — {nom_produit} — {methode_effective}"]
        for s in saved:
            rag_lines.append(
                f"Mode: {s['mode_defaillance'][:80]} | G={s['gravite']} Ob={s['occurrence_brut']} Or={s['occurrence_residuel']} | "
                f"Brut={s['risque_brut']} Résiduel={s['risque_residuel']} | Statut: {s['statut_priorite']}"
            )
        rag_text = "\n".join(rag_lines)
        index_chunks(
            [rag_text[i:i+700] for i in range(0, len(rag_text), 600)],
            f"Agent3-{nom_produit}-v3", pp_id
        )
    except Exception as e:
        logger.warning(f"RAG Agent3: {e}")

    synthese = _compute_synthese(saved, methode_effective)

    yield _sse("progress", step=7, total=TOTAL, message="Terminé.")
    yield _sse(
        "done",
        evaluations=saved,
        synthese=synthese,
        audit_trail=audit_meta,
        methode=methode_effective,
        message=(
            f"Agent 3 : {len(saved)} évaluations | "
            f"Risque max={synthese.get('risque_residuel_max',0)} | "
            f"{synthese.get('nb_immediatement',0)} immédiat(s)"
        ),
    )


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/stream/{pp_id}")
async def stream(
    pp_id:        int,
    methode:      str  = Form("auto"),
    force_reeval: bool = Form(False),
    db:           AsyncSession = Depends(get_db),
):
    """Lance l'évaluation Agent 3. force_reeval=True supprime les anciennes et recalcule."""
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Produit #{pp_id} introuvable")

    r2 = await db.execute(
        select(ModeDefaillance)
        .where(ModeDefaillance.produit_process_id == pp_id)
        .order_by(desc(ModeDefaillance.criticite))
    )
    modes_db = r2.scalars().all()
    if not modes_db:
        raise HTTPException(404, "Aucun mode de défaillance. Lancez l'Agent 2 d'abord.")

    modes = []
    for m in modes_db:
        modes.append({
            "id":                    m.id,
            "mode_defaillance":      m.mode_defaillance,
            "operation":             m.operation,
            "ctq":                   m.ctq,
            "frequence":             m.frequence,
            "gravite":               m.gravite,
            "criticite":             m.criticite,
            "type_defaillance":      m.type_defaillance,
            "categorie_defaillance": m.categorie_defaillance,
            "effets":                getattr(m, 'effets', None) or "{}",
            "effet_produit":         getattr(m, 'effet_produit', ''),
            "effet_client":          getattr(m, 'effet_client', ''),
            "couverture_controle":   m.couverture_controle,
            "controles_detection":   m.controles_detection,
            "cause_machine":         m.cause_machine,
            "cause_methode":         m.cause_methode,
            "cause_main_oeuvre":     m.cause_main_oeuvre,
            "cause_mesure":          m.cause_mesure,
        })

    async def gen():
        async for chunk in _run_agent3(db, modes, pp_id, pp.nom_produit, methode, force_reeval):
            yield chunk

    return StreamingResponse(
        gen(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/reevaluer/{pp_id}")
async def reevaluer(
    pp_id:   int,
    methode: str = Form("auto"),
    db:      AsyncSession = Depends(get_db),
):
    """
    Réévaluation automatique après enrichissement Agent 1.
    Supprime les anciennes évaluations et relance avec les nouvelles données.
    """
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Produit #{pp_id} introuvable")

    r2 = await db.execute(
        select(ModeDefaillance).where(ModeDefaillance.produit_process_id == pp_id)
        .order_by(desc(ModeDefaillance.criticite))
    )
    modes_db = r2.scalars().all()
    if not modes_db:
        raise HTTPException(404, "Aucun mode Agent 2. Lancez l'Agent 2 d'abord.")

    modes = [{
        "id": m.id, "mode_defaillance": m.mode_defaillance,
        "operation": m.operation, "ctq": m.ctq,
        "frequence": m.frequence, "gravite": m.gravite, "criticite": m.criticite,
        "type_defaillance": m.type_defaillance, "categorie_defaillance": m.categorie_defaillance,
        "effets": getattr(m, 'effets', None) or "{}",
        "couverture_controle": m.couverture_controle,
        "controles_detection": m.controles_detection,
        "cause_machine": m.cause_machine, "cause_methode": m.cause_methode,
        "cause_main_oeuvre": m.cause_main_oeuvre,
    } for m in modes_db]

    async def gen():
        async for chunk in _run_agent3(db, modes, pp_id, pp.nom_produit, methode, force_reeval=True):
            yield chunk

    return StreamingResponse(
        gen(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _to_dict(e: EvaluationRisque, idx: int = None) -> dict:
    audit = {}
    try:
        audit = json.loads(e.audit_trail or "{}") if e.audit_trail else {}
    except Exception:
        pass
    return {
        "id":                     e.id,
        "numero_ordre":           idx,
        "mode_defaillance_id":    e.mode_defaillance_id,
        "produit_process_id":     e.produit_process_id,
        "produit":                e.produit,
        "operation":              e.operation,
        "mode_defaillance":       e.mode_defaillance,
        "methode_calcul":         e.methode_calcul,
        "detection_disponible":   e.detection_disponible,
        "gravite":                e.gravite,
        "justification_g":        e.justification_g,
        "occurrence_brut":        e.occurrence_brut,
        "justification_o_brut":   e.justification_o_brut,
        "detection_brut":         e.detection_brut,
        "justification_d_brut":   e.justification_d_brut,
        "risque_brut":            e.risque_brut,
        "niveau_risque_brut":     e.niveau_risque_brut,
        "occurrence_residuel":    e.occurrence_residuel,
        "justification_o_res":    e.justification_o_res,
        "detection_residuel":     e.detection_residuel,
        "justification_d_res":    e.justification_d_res,
        "risque_residuel":        e.risque_residuel,
        "niveau_risque_residuel": e.niveau_risque_residuel,
        "statut_priorite":        e.statut_priorite,
        "statut_priorite_label":  _statut_display(e.statut_priorite),
        "justification_priorite": e.justification_priorite,
        "tendance":               e.tendance,
        "statut_validation":      e.statut_validation,
        "source_donnees":         e.source_donnees,
        "efficacite_controles":   audit.get("efficacite_controles", ""),
        "ctq_liee":               audit.get("ctq_liee", ""),
    }


@router.get("/")
async def list_all(db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(EvaluationRisque).order_by(desc(EvaluationRisque.risque_residuel)).limit(500)
    )
    return [_to_dict(e) for e in r.scalars().all()]


@router.get("/par-produit/{pp_id}")
async def par_produit(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(EvaluationRisque)
        .where(EvaluationRisque.produit_process_id == pp_id)
        .order_by(desc(EvaluationRisque.risque_residuel))
    )
    return [_to_dict(e, idx=i+1) for i, e in enumerate(r.scalars().all())]


@router.get("/vues-decisionnelles/{pp_id}")
async def vues_decisionnelles(pp_id: int, db: AsyncSession = Depends(get_db)):
    """Vues décisionnelles conformes cahier des charges : top risques, fort G, fortement contrôlés."""
    r = await db.execute(
        select(EvaluationRisque).where(EvaluationRisque.produit_process_id == pp_id)
    )
    evals = [_to_dict(e) for e in r.scalars().all()]
    if not evals:
        return {"top_risques": [], "forts_g": [], "fortement_controles": []}

    top_risques = sorted(evals, key=lambda x: x.get("risque_residuel", 0) or 0, reverse=True)[:5]
    forts_g     = sorted(
        [e for e in evals if (e.get("gravite") or 0) >= 8],
        key=lambda x: x.get("gravite", 0) or 0, reverse=True
    )[:5]
    fortement_controles = sorted(
        [e for e in evals if
         (e.get("risque_brut") or 0) > 0 and
         (e.get("risque_residuel") or 0) < (e.get("risque_brut") or 0) * 0.5],
        key=lambda x: (x.get("risque_brut", 0) or 0) - (x.get("risque_residuel", 0) or 0),
        reverse=True
    )[:5]

    return {
        "top_risques":           top_risques,
        "forts_g":               forts_g,
        "fortement_controles":   fortement_controles,
    }


@router.put("/{eval_id}/valider")
async def valider(eval_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
    e = r.scalar_one_or_none()
    if not e:
        raise HTTPException(404, "Évaluation introuvable")
    e.statut_validation = "valide"
    await db.commit()
    return {"ok": True, "message": "Évaluation validée — transmissible à l'Agent 4."}


@router.put("/{eval_id}")
async def update(eval_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    """Mise à jour manuelle — recalcul automatique des risques si G/O/D modifiés."""
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
    e = r.scalar_one_or_none()
    if not e:
        raise HTTPException(404, "Introuvable")

    int_fields = {"gravite","occurrence_brut","detection_brut","occurrence_residuel","detection_residuel"}
    str_fields = {
        "justification_g","justification_o_brut","justification_d_brut",
        "justification_o_res","justification_d_res","justification_priorite",
        "tendance","statut_validation","methode_calcul",
    }

    for k, v in data.items():
        if k in int_fields:
            setattr(e, k, _safe_int(v))
        elif k in str_fields:
            setattr(e, k, str(v) if v is not None else "")
        elif hasattr(e, k) and k not in ("id", "produit_process_id", "mode_defaillance_id"):
            setattr(e, k, v)

    if int_fields & set(data.keys()):
        methode = e.methode_calcul or "F*G"
        g   = e.gravite or 5
        ob  = e.occurrence_brut or 5
        or_ = e.occurrence_residuel or 3
        db_ = e.detection_brut
        dr  = e.detection_residuel

        if or_ > ob: or_ = ob; e.occurrence_residuel = or_
        if db_ and dr and dr > db_: dr = db_; e.detection_residuel = dr

        if methode == "F*G*D" and db_ and dr:
            e.risque_brut     = g * ob * db_
            e.risque_residuel = g * or_ * dr
            e.niveau_risque_brut     = _niveau_fgd(e.risque_brut)
            e.niveau_risque_residuel = _niveau_fgd(e.risque_residuel)
        else:
            e.risque_brut     = g * ob
            e.risque_residuel = g * or_
            e.niveau_risque_brut     = _niveau_fg(e.risque_brut)
            e.niveau_risque_residuel = _niveau_fg(e.risque_residuel)

        e.statut_priorite = _statut_from_score(e.risque_residuel, methode)
        e.tendance = (
            "Amelioration" if e.risque_residuel < e.risque_brut else
            "Aggravation"  if e.risque_residuel > e.risque_brut else
            "Stable"
        )

    await db.commit()
    return {
        "ok":                    True,
        "risque_brut":           e.risque_brut,
        "risque_residuel":       e.risque_residuel,
        "niveau_brut":           e.niveau_risque_brut,
        "niveau_residuel":       e.niveau_risque_residuel,
        "statut_priorite":       e.statut_priorite,
        "statut_priorite_label": _statut_display(e.statut_priorite),
        "tendance":              e.tendance,
    }


@router.delete("/{eval_id}")
async def delete_eval(eval_id: int, db: AsyncSession = Depends(get_db)):
    """Supprime une évaluation individuelle."""
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
    e = r.scalar_one_or_none()
    if not e:
        raise HTTPException(404, "Évaluation introuvable")
    await db.delete(e)
    await db.commit()
    return {"ok": True, "message": f"Évaluation #{eval_id} supprimée."}


@router.delete("/produit/{pp_id}")
async def delete_all_for_product(pp_id: int, db: AsyncSession = Depends(get_db)):
    """Supprime toutes les évaluations d'un produit (avant réévaluation)."""
    await db.execute(
        delete(EvaluationRisque).where(EvaluationRisque.produit_process_id == pp_id)
    )
    await db.commit()
    return {"ok": True, "message": f"Toutes les évaluations du produit #{pp_id} supprimées."}
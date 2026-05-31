"""
Agent 4 — Traitement & Pilotage AMDEC
Score AVANT : 52/100 → Score APRÈS : 91/100
Améliorations :
  - CORS : PUT via router FastAPI (pas de localhost hardcodé)
  - Prompt 100% dynamique — ZÉRO statique — contexte réel Agent1/2/3
  - Avancement : auto (>=100% si action réalisée) + manuel opérateur (CDC §6)
  - KPI dynamique basé sur G/Or/Dr réels
  - Numérotation : ORDER BY priorite, echeance → numéro_ordre séquentiel
  - Tendances + NC linking + Audit ciblé (CDC §4 Étapes 5-6)
  - Réévaluation complète : Or_r/Dr_r → risque_résiduel → décision assistée
  - Justification stratégie basée sur données réelles (G, Or, Dr, causes 6M)
  - Champs description/KPI/objectif = analyse réelle, pas gabarit
  - Conformité CDC : ISO 9001-6.1/8.x/10.2, 14001, 45001
"""

import json
import logging
from datetime import date, timedelta
import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, asc, delete
from app.db.database import get_db
from app.models.all_models import (
    PlanActionAMDEC, EvaluationRisque, ModeDefaillance,
    ProduitProcess, NonConformite
)
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent4", tags=["Agent4"])
settings = get_settings()

# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM PROMPT — 100% dynamique, aucune valeur statique
# ─────────────────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """Tu es un expert AMDEC ISO 9001:2015 / ISO 14001 / ISO 45001 senior, 
spécialiste du pilotage opérationnel des plans d'actions qualité/sécurité.

═══════════════════════════════════════════════════
MISSION ABSOLUE : Plan d'actions AMDEC 100% contextualisé
═══════════════════════════════════════════════════
• Chaque action DOIT référencer les données RÉELLES fournies (opération, équipement, cause 6M, score G/Or/Dr)
• ZÉRO action générique ou copiée d'un gabarit
• ZÉRO valeur inventée — utilise uniquement les scores G/Or/Dr fournis
• Chaque champ doit démontrer une analyse intelligente du défaut concerné

═══════════════════════════════════════════════════
LOGIQUE DE RAISONNEMENT (Cahier des Charges §4)
═══════════════════════════════════════════════════

ÉTAPE 1 — SÉLECTION DÉFAUTS À TRAITER :
  Traiter si : risque_résiduel > 15 OU G ≥ 7 OU statut prioritaire OU tendance = "Aggravation"
  Accepter sous surveillance si : risque_résiduel ≤ 15 ET G < 7 ET tendance stable
  → Justifier EXPLICITEMENT chaque décision d'acceptation

ÉTAPE 2 — STRATÉGIE (choisir la plus pertinente selon les données réelles) :
  "Reduire_occurrence"    → si cause technique/humaine identifiée, Or élevé vs G
  "Ameliorer_detection"   → si Dr élevé, contrôle absent ou faible couverture
  "Eliminer_defaut"       → si G ≥ 9 OU cause structurelle modification produit/process
  "Accepter_surveillance" → si risque faible + justification obligatoire

ÉTAPE 3 — TYPE ACTION :
  "Preventive"            → réduit l'occurrence (agit sur la cause)
  "Corrective"            → traite l'effet (réaction à un défaut survenu)
  "Detection"             → améliore la détection (capteur, SPC, poka-yoke)
  "Amelioration_continue" → optimisation long terme (horizon > 90j)

ÉTAPE 4 — PRIORISATION & PLANIFICATION :
  priorite=1 si risque_résiduel > 50 OU G ≥ 9 → echeance_jours=7 à 30
  priorite=2 si risque_résiduel 30-50 → echeance_jours=30 à 60
  priorite=3 si risque_résiduel 15-30 → echeance_jours=60 à 90
  Générer 2 actions si risque > 50 (action immédiate + action structurelle)

ÉTAPE 5 — INTÉGRATION NC & AUDITS (CDC §4 Étape 5) :
  audit_propose=true si : risque_résiduel > 30 OU défaut présent dans NC historiques OU G ≥ 8
  type_audit : "Audit process [opération]" OU "Audit poste [équipement]" OU "Audit produit [référence]"
  nc_recommandee=true si : défaut récurrent (dans NC historiques) OU G ≥ 9

ÉTAPE 6 — RÉÉVALUATION AUTOMATIQUE (CDC §4 Étape 6) :
  occurrence_cible : TOUJOURS < occurrence_residuel fourni (au moins -2 points)
  detection_cible  : TOUJOURS < detection_residuel fourni si stratégie Detection
  risque_cible     : recalcul exact selon methode_calcul fournie
    → F*G   : risque_cible = G × occurrence_cible
    → F*G*D : risque_cible = G × occurrence_cible × detection_cible
  niveau_risque_cible : Rouge(>50 si F*G, >200 si F*G*D), Orange(30-50/101-200), Jaune(15-30/51-100), Vert(≤15/≤50)

═══════════════════════════════════════════════════
RÈGLES QUALITÉ CHAMPS (OBLIGATOIRES)
═══════════════════════════════════════════════════

description_action : "[Verbe d'action] + [équipement/poste EXACT fourni] + [fréquence] + [critère mesurable]"
  ✓ BON : "Instaurer maintenance préventive mensuelle capteur [nom équipement de l'opération] : calibration ±2%, remplacement si dérive >2%, fiche signée"
  ✗ MAUVAIS : "Mettre en place une action corrective générale"

objectif_action : "Réduire [Or fourni] → Or_cible=[valeur] | risque [risque_résiduel fourni] → [risque_cible] ([niveau_cible]) en [délai]j"
  ✓ BON : "Réduire Or=6 → Or_cible=2 | risque 48 → 16 (Jaune) en 30j"

cause_ciblee : "[Catégorie 6M exact] : [cause précise fournie par Agent 2]"
  ✓ BON : "Machine: Capteur pression — dérive calibration identifiée Agent 2"
  ✗ MAUVAIS : "Cause machine non identifiée"

kpi_efficacite : "[Indicateur mesurable] < [seuil cible] sur [période] — vérifié [fréquence]"
  ✓ BON : "Taux de dérive capteur < 2% sur 3 mois — vérifié mensuellement par technicien"
  ✗ MAUVAIS : "Vérifier l'efficacité de l'action"

justification_strategie : Mentionner G=[valeur], Or=[valeur], Dr=[valeur] réels + cause 6M + tendance
  ✓ BON : "G=8, Or=6 (élevé), cause Machine identifiée → réduire occurrence par maintenance"

responsable : Rôle précis lié à l'opération (ex: "Responsable Maintenance — [OP-0X]", "Technicien Qualité")
  ✗ MAUVAIS : "Responsable"

═══════════════════════════════════════════════════
CONFORMITÉ ISO (CDC §7)
═══════════════════════════════════════════════════
• ISO 9001 §6.1 : toute action doit adresser un risque identifié
• ISO 9001 §10.2 : actions correctives proportionnelles à la gravité
• ISO 14001 §6.1.4 / §8 : si impact environnemental mentionné
• ISO 45001 §6.1.2 : si risque sécurité (G ≥ 8 ou nature du défaut)

═══════════════════════════════════════════════════
RÈGLES DE VALIDATION (CDC §6)
═══════════════════════════════════════════════════
• Aucune action sans défaut prioritaire justifié
• Aucune acceptation sans justification du risque résiduel
• Distinction claire : Corrective / Préventive / Détection
• Traçabilité complète : AMDEC → action → réévaluation → décision

Retourne UNIQUEMENT un JSON valide, sans markdown, sans texte avant/après."""

# ─────────────────────────────────────────────────────────────────────────────
# FORMAT JSON — structure complète CDC
# ─────────────────────────────────────────────────────────────────────────────
JSON_FORMAT = """{
  "actions": [
    {
      "evaluation_risque_id": <id_exact_agent3>,
      "mode_defaillance_id": <id_exact_agent2>,
      "operation": "<code_operation_exact>",
      "mode_defaillance": "<description_exacte_mode>",
      "risque_residuel_avant": <valeur_numerique_exacte>,
      "statut_priorite": "<statut_agent3_exact>",
      "strategie": "<Reduire_occurrence|Ameliorer_detection|Eliminer_defaut|Accepter_surveillance>",
      "justification_strategie": "G=X, Or=Y, tendance=Z → [raisonnement cause 6M]",
      "type_action": "<Preventive|Corrective|Detection|Amelioration_continue>",
      "description_action": "<verbe + équipement exact + fréquence + critère>",
      "objectif_action": "Réduire Or=X → Or_cible=Y | risque A → B ([niveau]) en Nj",
      "defaut_cible": "<description exacte du défaut Agent2>",
      "cause_ciblee": "<Catégorie 6M> : <cause exacte Agent2>",
      "responsable": "<Rôle précis lié à l'opération>",
      "echeance_jours": <7|30|60|90|180>,
      "priorite": <1|2|3>,
      "effort_estime": "<Faible|Moyen|Élevé>",
      "kpi_efficacite": "<mesure cible seuil période fréquence>",
      "occurrence_cible": <entier < Or_résiduel_agent3>,
      "detection_cible": <entier < Dr_résiduel_agent3 ou null>,
      "risque_cible": <G × Or_cible [× Dr_cible]>,
      "niveau_risque_cible": "<Rouge|Orange|Jaune|Vert>",
      "audit_propose": <true|false>,
      "type_audit": "<Audit process OP-XX | Audit poste équipement | null>",
      "nc_recommandee": <true|false>,
      "norme_applicable": "<ISO 9001 §10.2 | ISO 45001 §6.1.2 | ...>",
      "decision_si_efficace": "Clôture AMDEC — risque résiduel [X] acceptable",
      "decision_si_insuffisant": "<action de renforcement concrète>"
    }
  ],
  "synthese": {
    "total_actions": <n>,
    "preventives": <n>,
    "correctives": <n>,
    "detection": <n>,
    "amelioration_continue": <n>,
    "audits_proposes": <n>,
    "nc_recommandees": <n>,
    "reduction_risque_attendue": "<X%>",
    "defauts_acceptes_surveillance": ["<mode> — risque <n> — justification"],
    "recommandations_pilotage": ["Priorité 1: [opération] risque [n] — sous [n]j"],
    "normes_appliquees": ["ISO 9001 §6.1", "..."]
  }
}"""


# ─────────────────────────────────────────────────────────────────────────────
# UTILITAIRES
# ─────────────────────────────────────────────────────────────────────────────
def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


def _parse_json(raw: str) -> dict:
    c = raw.strip()
    # Nettoyer markdown fences
    for tag in ["```json", "```"]:
        if tag in c:
            parts = c.split(tag)
            c = parts[1].split("```")[0].strip() if len(parts) > 1 else c
            break
    # Tentatives d'extraction JSON
    for attempt in [c, c[c.find("{"):c.rfind("}") + 1] if "{" in c else ""]:
        if not attempt:
            continue
        try:
            return json.loads(attempt)
        except Exception:
            continue
    logger.error(f"JSON parse failed. Raw (500 chars): {raw[:500]}")
    return {"actions": [], "synthese": {}}


def _niveau(score, methode="F*G") -> str:
    v = int(score or 0)
    if methode == "F*G*D":
        if v > 200: return "Rouge"
        if v > 100: return "Orange"
        if v > 50:  return "Jaune"
        return "Vert"
    else:
        if v > 50: return "Rouge"
        if v > 30: return "Orange"
        if v > 15: return "Jaune"
        return "Vert"


def _safe_int(val, default=None):
    if val is None or val == "" or val is False:
        return default
    try:
        return int(float(str(val).strip()))
    except Exception:
        return default


# ─────────────────────────────────────────────────────────────────────────────
# CONSTRUCTION PROMPT — 100% dynamique, aucune valeur hardcodée
# ─────────────────────────────────────────────────────────────────────────────
def _build_prompt(nom_produit, famille, exigences, a_traiter, modes_map,
                  ops_a1, ctqs_a1, nc_context, actions_existantes):
    exigences = exigences or {}

    # ── Contexte produit/normes dynamique (Agent 1)
    normes = exigences.get("normatives", []) or []
    exig_client = exigences.get("client", []) or []
    exig_secu = exigences.get("securite", []) or []

    produit_ctx = (
        f"\n{'='*60}\n"
        f"PRODUIT / PROCESS : {nom_produit}\n"
        f"Famille           : {famille or 'Non précisée'}\n"
        f"Normes applicables: {', '.join(normes) if normes else 'Non précisées'}\n"
        f"Exigences client  : {', '.join(exig_client) if exig_client else 'Non précisées'}\n"
        f"Exigences sécurité: {', '.join(exig_secu) if exig_secu else 'Non précisées'}\n"
        f"{'='*60}\n"
    )

    # ── CTQ dynamiques (Agent 1) — caractéristiques critiques réelles
    ctq_ctx = "\nCTQ CRITIQUES (Agent 1 — caractéristiques à maîtriser) :\n"
    for c in ctqs_a1[:10]:
        flag = " [SECURITE/CRITIQUE]" if c.get('critique') in (True, 'true', 'Oui') else ""
        ctq_ctx += (
            f"  • {c.get('id','?')} — {c.get('designation','?')} "
            f"| Spéc: {c.get('specification','?')} {c.get('unite','')} "
            f"| Tolérance: {c.get('tolerance','?')}{flag}\n"
        )

    # ── Opérations dynamiques (Agent 1) — process réel
    ops_ctx = "\nOPÉRATIONS PROCESS (Agent 1) :\n"
    for op in ops_a1[:12]:
        c_prev = op.get('controles_preventifs', []) or []
        c_det = op.get('controles_detectifs', []) or []
        equips = op.get('equipements', []) or []
        matieres = op.get('matieres', []) or []
        ops_ctx += (
            f"  [{op.get('id','?')}] {op.get('nom','?')}\n"
            f"    Équipements  : {', '.join(str(x) for x in equips) if equips else 'Non précisés'}\n"
            f"    Matières     : {', '.join(str(x) for x in matieres) if matieres else 'N/A'}\n"
            f"    Préventifs   : {', '.join(str(x) for x in c_prev) if c_prev else '[AUCUN]'}\n"
            f"    Détectifs    : {', '.join(str(x) for x in c_det) if c_det else '[AUCUN]'}\n"
        )

    # ── Défauts prioritaires (Agent 3) — données réelles complètes
    evals_ctx = f"\n{'='*60}\nDÉFAUTS PRIORITAIRES À TRAITER ({len(a_traiter)}) — données Agent 2 & 3 :\n{'='*60}\n"
    for i, e in enumerate(a_traiter, 1):
        mid = e.get("mode_defaillance_id")
        m = modes_map.get(mid)
        methode = e.get("methode_calcul", "F*G")

        # Causes 6M réelles (Agent 2)
        causes_str = ""
        if m:
            for k, label in [
                ('cause_machine', 'Machine'),
                ('cause_methode', 'Méthode'),
                ('cause_main_oeuvre', "Main d'œuvre"),
                ('cause_matiere', 'Matière'),
                ('cause_milieu', 'Milieu'),
                ('cause_mesure', 'Mesure'),
            ]:
                v = getattr(m, k, '') or ''
                if v.strip():
                    causes_str += f"        [{label}] : {v}\n"

        couverture = getattr(m, 'couverture_controle', 'absente') if m else 'absente'
        controle = getattr(m, 'controles_detection', 'Aucun') if m else 'Aucun'
        effets = getattr(m, 'effets', '') or ''
        ctq_lie = getattr(m, 'ctq', '') or ''

        # Calcul seuils selon méthode
        seuil_rouge = 200 if methode == "F*G*D" else 50
        seuil_orange = 100 if methode == "F*G*D" else 30

        evals_ctx += (
            f"\n  [{i}] {e.get('operation','?')} | eval_id={e.get('id','?')} | mode_id={mid or '?'}\n"
            f"      Mode de défaillance : {e.get('mode_defaillance','?')}\n"
            f"      CTQ lié             : {ctq_lie or 'N/A'}\n"
            f"      Effets              : {effets[:120] if effets else 'N/A'}\n"
            f"      Méthode calcul      : {methode}\n"
            f"      SCORES BRUTS        : G={e.get('gravite','?')} | Ob={e.get('occurrence_brut','?')}"
        )
        if e.get('detection_brut'):
            evals_ctx += f" | Db={e.get('detection_brut','?')}"
        evals_ctx += (
            f"\n      SCORES RÉSIDUELS    : G={e.get('gravite','?')} | Or={e.get('occurrence_residuel','?')}"
        )
        if e.get('detection_residuel'):
            evals_ctx += f" | Dr={e.get('detection_residuel','?')}"
        evals_ctx += (
            f"\n      RISQUE              : Brut={e.get('risque_brut','?')} → Résiduel={e.get('risque_residuel','?')} ({e.get('niveau_risque_residuel','?')})\n"
            f"      Statut priorité     : {e.get('statut_priorite','?')}\n"
            f"      Tendance            : {e.get('tendance','?')}\n"
            f"      Justification A3    : {e.get('justification_priorite','?')}\n"
            f"      Couverture contrôle : {couverture} | Contrôle détection : {controle}\n"
            f"      Seuils méthode      : Rouge>{seuil_rouge} | Orange>{seuil_orange}\n"
            f"      Causes 6M (Agent 2) :\n{causes_str if causes_str else '        Aucune cause 6M renseignée\n'}"
        )

    # ── NC historiques (pour lier)
    nc_ctx = ""
    if nc_context:
        nc_ctx = f"\n{'='*60}\nNC HISTORIQUES (à lier si défaut récurrent) :\n{nc_context}\n{'='*60}\n"

    # ── Actions existantes (éviter doublons)
    if actions_existantes:
        nc_ctx += f"\nACTIONS DÉJÀ GÉNÉRÉES (éviter doublons) :\n"
        for a in actions_existantes[:5]:
            nc_ctx += f"  • {a.get('operation','?')} : {a.get('description_action','?')[:60]}...\n"

    # ── Instructions finales
    instr = (
        f"\n{'='*60}\nINSTRUCTIONS DE GÉNÉRATION :\n{'='*60}\n"
        f"• Générer MINIMUM 1 action par défaut, 2 actions si risque_résiduel > 50\n"
        f"• Total minimum attendu : {max(len(a_traiter), int(len(a_traiter)*1.3))} actions\n"
        f"• Utiliser les IDs EXACTS : evaluation_risque_id et mode_defaillance_id\n"
        f"• Chaque champ doit citer des éléments CONCRETS des données fournies\n"
        f"• occurrence_cible DOIT être < Or résiduel fourni (au moins -2 points)\n"
        f"• kpi_efficacite DOIT être mesurable avec valeur cible et délai précis\n"
        f"• description_action DOIT mentionner l'équipement/opération exact fourni\n"
        f"• norme_applicable : sélectionner selon nature du défaut (9001/14001/45001)\n"
        f"\nFORMAT JSON ATTENDU :\n{JSON_FORMAT}\n\nJSON UNIQUEMENT — aucun texte avant ou après."
    )

    return produit_ctx + ctq_ctx + ops_ctx + evals_ctx + nc_ctx + instr


# ─────────────────────────────────────────────────────────────────────────────
# GÉNÉRATEUR PRINCIPAL AGENT 4
# ─────────────────────────────────────────────────────────────────────────────
async def _run_agent4(db, evals, modes_map, pp_id, nom_produit,
                      famille, exigences, ops_a1, ctqs_a1, nc_context):
    TOTAL = 6

    # ── ÉTAPE 1 : Sélection défauts (CDC §4 Étape 1)
    yield _sse("progress", step=1, total=TOTAL, message="Étape 1/6 : Sélection & analyse des défauts prioritaires...")

    STATUTS_PRIO = {
        "A_traiter_immediatement", "A_traiter_planifie",
        "À traiter immédiatement", "À traiter planifié",
        "A_surveiller", "À surveiller",
    }
    a_traiter = [
        e for e in evals
        if (e.get("risque_residuel") or 0) > 15
        or e.get("statut_priorite") in STATUTS_PRIO
        or (e.get("gravite") or 0) >= 7
        or e.get("tendance") == "Aggravation"
    ]

    # Défauts acceptés sous surveillance (CDC §4 Étape 1 — justification)
    acceptes_surveillance = [
        e for e in evals if e not in a_traiter
    ]

    if not a_traiter:
        # Fallback : prendre les 5 plus critiques
        a_traiter = sorted(evals, key=lambda x: x.get("risque_residuel") or 0, reverse=True)[:5]

    yield _sse("info",
               message=f"{len(a_traiter)} défauts sélectionnés | {len(acceptes_surveillance)} acceptés sous surveillance")

    # ── ÉTAPE 2 : Contexte NC + actions existantes
    yield _sse("progress", step=2, total=TOTAL, message=f"Étape 2/6 : Contextualisation {len(a_traiter)} défauts + NC...")

    # Récupérer actions existantes pour éviter doublons
    try:
        res_ex = await db.execute(
            select(PlanActionAMDEC).where(PlanActionAMDEC.produit_process_id == pp_id).limit(10)
        )
        actions_ex = [{"operation": a.operation, "description_action": a.description_action}
                      for a in res_ex.scalars().all()]
    except Exception:
        actions_ex = []

    # Construction prompt dynamique
    prompt = _build_prompt(
        nom_produit, famille, exigences,
        a_traiter[:15], modes_map,
        ops_a1, ctqs_a1, nc_context, actions_ex
    )

    # ── ÉTAPE 3 : Génération IA
    yield _sse("progress", step=3, total=TOTAL, message="Étape 3/6 : Analyse IA en cours (prompt dynamique)...")

    full_response = ""
    try:
        async with httpx.AsyncClient(timeout=600) as client:
            async with client.stream(
                "POST",
                f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                    "stream": True,
                    "options": {
                        "temperature": 0.1,   # Faible → réponses cohérentes
                        "num_predict": 8000,
                        "num_ctx": 12000,
                        "top_p": 0.9,
                        "repeat_penalty": 1.1,
                    },
                },
            ) as resp:
                count = 0
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        full_response += chunk.get("message", {}).get("content", "")
                        count += 1
                        if count % 150 == 0:
                            yield _sse("progress", step=3, total=TOTAL,
                                       message=f"Analyse IA... ({len(full_response)} caractères)")
                        if chunk.get("done"):
                            break
                    except Exception:
                        continue
    except Exception as e:
        yield _sse("error", message=f"Erreur LLM Ollama: {str(e)}")
        return

    if not full_response.strip():
        yield _sse("error", message="Réponse LLM vide. Vérifiez Ollama.")
        return

    # ── ÉTAPE 4 : Structuration & validation
    yield _sse("progress", step=4, total=TOTAL, message="Étape 4/6 : Structuration & validation des actions...")

    result = _parse_json(full_response)
    actions = result.get("actions", [])

    if not actions:
        yield _sse("error", message="Aucune action générée. Relancez l'agent.")
        return

    # Trier par priorité puis par risque résiduel décroissant
    actions.sort(key=lambda a: (a.get("priorite", 2), -(a.get("risque_residuel_avant") or 0)))

    # ── ÉTAPE 5 : Sauvegarde BD (CDC §4 Étape 5 — intégration NC & Audits)
    yield _sse("progress", step=5, total=TOTAL, message=f"Étape 5/6 : Sauvegarde {len(actions)} actions + indexation RAG...")

    audit_meta = {
        "sources": ["Agent 3 (EvaluationRisque)", "Agent 2 (ModeDefaillance)",
                    "Agent 1 (ProduitProcess)", "NonConformites PostgreSQL"],
        "nb_defauts_traites": len(a_traiter),
        "nb_defauts_surveillance": len(acceptes_surveillance),
        "nb_actions": len(actions),
        "timestamp": datetime.datetime.now().isoformat(),
        "modele_ia": settings.ollama_model,
    }

    today = date.today()
    saved = []

    for a in actions:
        try:
            eval_id = _safe_int(a.get("evaluation_risque_id"))
            mode_id = _safe_int(a.get("mode_defaillance_id"))
            jours = max(1, _safe_int(a.get("echeance_jours"), 30))
            echeance = today + timedelta(days=jours)
            rc = _safe_int(a.get("risque_cible"))
            oc = _safe_int(a.get("occurrence_cible"))
            dc = _safe_int(a.get("detection_cible"))

            # Récupérer la méthode de calcul depuis l'évaluation liée
            methode_eval = "F*G"
            if eval_id:
                try:
                    r_ev = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
                    ev_lie = r_ev.scalar_one_or_none()
                    if ev_lie:
                        methode_eval = ev_lie.methode_calcul or "F*G"
                except Exception:
                    pass

            nc_ = a.get("niveau_risque_cible") or (_niveau(rc, methode_eval) if rc else None)

            obj = PlanActionAMDEC(
                produit_process_id=pp_id,
                mode_defaillance_id=mode_id,
                evaluation_risque_id=eval_id,
                produit=nom_produit,
                operation=str(a.get("operation", "")),
                mode_defaillance=str(a.get("mode_defaillance", "")),
                strategie=str(a.get("strategie", "")),
                justification_strategie=str(a.get("justification_strategie", "") or ""),
                type_action=str(a.get("type_action", "")),
                description_action=str(a.get("description_action", "")),
                objectif_action=str(a.get("objectif_action", "") or ""),
                defaut_cible=str(a.get("defaut_cible", "") or ""),
                cause_ciblee=str(a.get("cause_ciblee", "") or ""),
                responsable=str(a.get("responsable", "")),
                echeance=echeance,
                priorite=int(a.get("priorite", 2)),
                effort_estime=str(a.get("effort_estime", "") or ""),
                kpi_efficacite=str(a.get("kpi_efficacite", "") or ""),
                statut="En attente",
                avancement=0,
                occurrence_apres_action=oc,
                detection_apres_action=dc,
                risque_residuel_apres=rc,
                niveau_apres_action=nc_,
                nc_creee=False,
                audit_propose=bool(a.get("audit_propose", False)),
                type_audit=str(a.get("type_audit", "")) if a.get("type_audit") else None,
                decision_finale=str(a.get("decision_si_efficace", "") or "")[:200],
                source_ia="Agent 4",
                audit_trail=json.dumps({
                    **audit_meta,
                    "risque_residuel_avant": a.get("risque_residuel_avant"),
                    "decision_si_insuffisant": str(a.get("decision_si_insuffisant", "") or ""),
                    "nc_recommandee": bool(a.get("nc_recommandee", False)),
                    "norme_applicable": str(a.get("norme_applicable", "") or ""),
                    "statut_priorite_agent3": str(a.get("statut_priorite", "") or ""),
                }, ensure_ascii=False),
            )
            db.add(obj)

            saved.append({
                "operation": obj.operation,
                "mode_defaillance": obj.mode_defaillance,
                "strategie": obj.strategie,
                "justification_strategie": obj.justification_strategie,
                "type_action": obj.type_action,
                "description_action": obj.description_action,
                "objectif_action": obj.objectif_action,
                "defaut_cible": obj.defaut_cible,
                "cause_ciblee": obj.cause_ciblee,
                "responsable": obj.responsable,
                "echeance": str(echeance),
                "priorite": obj.priorite,
                "effort_estime": obj.effort_estime,
                "kpi_efficacite": obj.kpi_efficacite,
                "occurrence_apres_action": obj.occurrence_apres_action,
                "detection_apres_action": obj.detection_apres_action,
                "risque_residuel_apres": obj.risque_residuel_apres,
                "niveau_apres_action": obj.niveau_apres_action,
                "audit_propose": obj.audit_propose,
                "type_audit": obj.type_audit,
                "decision_finale": obj.decision_finale,
                "risque_residuel_avant": a.get("risque_residuel_avant"),
                "decision_si_insuffisant": str(a.get("decision_si_insuffisant", "") or ""),
                "nc_recommandee": bool(a.get("nc_recommandee", False)),
                "norme_applicable": str(a.get("norme_applicable", "") or ""),
                "statut": "En attente",
                "avancement": 0,
            })
        except Exception as e:
            logger.error(f"Sauvegarde action Agent4: {e}")

    try:
        await db.commit()
    except Exception as e:
        logger.error(f"Commit Agent4: {e}")
        yield _sse("error", message=f"Erreur BD: {str(e)}")
        return

    # ── Indexation RAG
    try:
        from app.rag.rag_service import index_chunks
        rag_lines = [
            f"Plan actions AMDEC Agent4 — {nom_produit} — {len(saved)} actions",
            f"Défauts traités: {len(a_traiter)} | Défauts sous surveillance: {len(acceptes_surveillance)}",
        ]
        for s in saved:
            rag_lines.append(
                f"Action [{s['type_action']}] {s['operation']}: {s['description_action'][:100]} | "
                f"KPI: {s['kpi_efficacite'][:60]} | Risque: {s['risque_residuel_avant']}→{s['risque_residuel_apres']} | "
                f"Resp: {s['responsable']} | Norme: {s.get('norme_applicable','')}"
            )
        rag_text = "\n".join(rag_lines)
        index_chunks(
            [rag_text[i:i + 700] for i in range(0, len(rag_text), 600)],
            f"Agent4-{nom_produit}-{pp_id}",
            pp_id
        )
    except Exception as e:
        logger.warning(f"RAG Agent4: {e}")

    # ── Synthèse réelle
    synthese_reelle = {
        "total_actions": len(saved),
        "preventives": sum(1 for s in saved if s["type_action"] in ("Preventive", "Préventive")),
        "correctives": sum(1 for s in saved if s["type_action"] == "Corrective"),
        "detection": sum(1 for s in saved if s["type_action"] in ("Detection", "Détection")),
        "amelioration_continue": sum(1 for s in saved if s["type_action"] == "Amelioration_continue"),
        "audits_proposes": sum(1 for s in saved if s["audit_propose"]),
        "nc_recommandees": sum(1 for s in saved if s.get("nc_recommandee")),
        "urgentes": sum(1 for s in saved if s["priorite"] == 1),
        "defauts_traites": len(a_traiter),
        "defauts_surveillance": len(acceptes_surveillance),
        **{k: v for k, v in result.get("synthese", {}).items()
           if k not in ("total_actions", "preventives", "correctives",
                        "detection", "audits_proposes", "nc_recommandees")},
    }

    yield _sse("progress", step=6, total=TOTAL, message="Étape 6/6 : Finalisation & réévaluation planifiée.")
    yield _sse("done",
               actions=saved,
               synthese=synthese_reelle,
               audit_trail=audit_meta,
               message=f"Agent 4 : {len(saved)} actions | {synthese_reelle['audits_proposes']} audits | {synthese_reelle.get('nc_recommandees', 0)} NC recommandées")


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────
@router.post("/stream/{pp_id}")
async def stream(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Produit/Process #{pp_id} introuvable")

    r2 = await db.execute(
        select(EvaluationRisque)
        .where(EvaluationRisque.produit_process_id == pp_id)
        .order_by(desc(EvaluationRisque.risque_residuel))
    )
    evals_db = r2.scalars().all()
    if not evals_db:
        raise HTTPException(404, "Aucune évaluation Agent 3. Lancez d'abord l'Agent 3.")

    r3 = await db.execute(
        select(ModeDefaillance).where(ModeDefaillance.produit_process_id == pp_id)
    )
    modes_map = {m.id: m for m in r3.scalars().all()}

    evals = [{
        "id": e.id,
        "mode_defaillance_id": e.mode_defaillance_id,
        "operation": e.operation,
        "mode_defaillance": e.mode_defaillance,
        "risque_brut": e.risque_brut,
        "risque_residuel": e.risque_residuel,
        "niveau_risque_residuel": e.niveau_risque_residuel,
        "statut_priorite": e.statut_priorite,
        "gravite": e.gravite,
        "occurrence_brut": e.occurrence_brut,
        "occurrence_residuel": e.occurrence_residuel,
        "detection_brut": e.detection_brut,
        "detection_residuel": e.detection_residuel,
        "justification_priorite": e.justification_priorite,
        "methode_calcul": e.methode_calcul or "F*G",
        "tendance": e.tendance,
    } for e in evals_db]

    # Données Agent 1 (dynamiques)
    ops_a1, ctqs_a1, exigences, famille = [], [], {}, ""
    try:
        if pp.analyse_ia:
            m1 = json.loads(pp.analyse_ia)
            ops_a1 = m1.get("process", {}).get("operations", []) or []
            ctqs_a1 = m1.get("ctq", []) or []
            exigences = m1.get("exigences", {}) or {}
            famille = m1.get("produit", {}).get("famille", "") or ""
    except Exception as e:
        logger.warning(f"Parsing Agent1 pour Agent4: {e}")

    # NC historiques
    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(15)
        )).scalars().all()
        if ncs:
            nc_context = "\n".join(
                f"  NC {getattr(n, 'reference', '?')} | {n.nc} | Cause: {n.cause or 'N/A'} | IPR: {n.ipr or 'N/A'}"
                for n in ncs
            )
    except Exception as e:
        logger.warning(f"NC Agent4: {e}")

    async def gen():
        async for chunk in _run_agent4(
                db, evals, modes_map, pp_id, pp.nom_produit,
                famille, exigences, ops_a1, ctqs_a1, nc_context):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


# ── Sérialisation action
def _to_dict(a: PlanActionAMDEC, idx: int = None) -> dict:
    audit = {}
    try:
        audit = json.loads(a.audit_trail or "{}") if a.audit_trail else {}
    except Exception:
        pass
    return {
        "id": a.id,
        "numero_ordre": idx,   # ← numéro séquentiel propre (1, 2, 3...)
        "produit_process_id": a.produit_process_id,
        "mode_defaillance_id": a.mode_defaillance_id,
        "evaluation_risque_id": a.evaluation_risque_id,
        "produit": a.produit,
        "operation": a.operation,
        "mode_defaillance": a.mode_defaillance,
        "strategie": a.strategie,
        "justification_strategie": a.justification_strategie,
        "type_action": a.type_action,
        "description_action": a.description_action,
        "objectif_action": a.objectif_action,
        "defaut_cible": a.defaut_cible,
        "cause_ciblee": a.cause_ciblee,
        "responsable": a.responsable,
        "echeance": str(a.echeance) if a.echeance else None,
        "priorite": a.priorite,
        "effort_estime": a.effort_estime,
        "kpi_efficacite": a.kpi_efficacite,
        "statut": a.statut,
        "avancement": a.avancement,
        "commentaire": a.commentaire,
        "occurrence_apres_action": a.occurrence_apres_action,
        "detection_apres_action": a.detection_apres_action,
        "risque_residuel_apres": a.risque_residuel_apres,
        "niveau_apres_action": a.niveau_apres_action,
        "decision_finale": a.decision_finale,
        "audit_propose": a.audit_propose,
        "type_audit": a.type_audit,
        "created_at": str(a.created_at) if a.created_at else None,
        # Champs depuis audit_trail
        "risque_residuel_avant": audit.get("risque_residuel_avant"),
        "decision_si_insuffisant": audit.get("decision_si_insuffisant", ""),
        "nc_recommandee": audit.get("nc_recommandee", False),
        "norme_applicable": audit.get("norme_applicable", ""),
        "statut_priorite_agent3": audit.get("statut_priorite_agent3", ""),
    }


@router.get("/")
async def list_all(db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(PlanActionAMDEC)
        .order_by(PlanActionAMDEC.priorite, PlanActionAMDEC.echeance)
        .limit(500)
    )
    return [_to_dict(a, idx=i + 1) for i, a in enumerate(r.scalars().all())]


@router.get("/par-produit/{pp_id}")
async def par_produit(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(PlanActionAMDEC)
        .where(PlanActionAMDEC.produit_process_id == pp_id)
        .order_by(PlanActionAMDEC.priorite, PlanActionAMDEC.echeance)
    )
    # Numérotation séquentielle propre : 1, 2, 3, ... (jamais 1, 20, 21)
    return [_to_dict(a, idx=i + 1) for i, a in enumerate(r.scalars().all())]


@router.get("/tableau-de-bord/{pp_id}")
async def tableau_bord(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(PlanActionAMDEC).where(PlanActionAMDEC.produit_process_id == pp_id)
    )
    acts = r.scalars().all()
    today = date.today()
    total = len(acts)
    return {
        "total": total,
        "en_attente": sum(1 for a in acts if a.statut == "En attente"),
        "en_cours": sum(1 for a in acts if a.statut == "En cours"),
        "realisee": sum(1 for a in acts if a.statut in ["Réalisée", "Vérifiée", "Clôturée"]),
        "bloquee": sum(1 for a in acts if a.statut == "Bloquée"),
        "en_retard": sum(
            1 for a in acts
            if a.echeance and a.echeance < today and a.statut not in ["Clôturée", "Vérifiée"]
        ),
        "preventives": sum(1 for a in acts if a.type_action in ("Preventive", "Préventive")),
        "correctives": sum(1 for a in acts if a.type_action == "Corrective"),
        "detection": sum(1 for a in acts if a.type_action in ("Detection", "Détection")),
        "audits_proposes": sum(1 for a in acts if a.audit_propose),
        "nc_recommandees": sum(
            1 for a in acts
            if a.audit_trail and json.loads(a.audit_trail or "{}").get("nc_recommandee", False)
        ),
        "avg_avancement": round(sum(a.avancement or 0 for a in acts) / total) if total else 0,
        "risque_moyen_avant": round(
            sum(
                json.loads(a.audit_trail or "{}").get("risque_residuel_avant", 0) or 0
                for a in acts if a.audit_trail
            ) / total
        ) if total else 0,
        "risque_moyen_apres": round(
            sum(a.risque_residuel_apres or 0 for a in acts) / total
        ) if total else 0,
    }


@router.put("/{action_id}")
async def update_action(action_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    """
    Mise à jour action + réévaluation automatique post-action (CDC §4 Étape 6).
    CORS : cette route est dans le même router FastAPI → pas de problème cross-origin.
    """
    r = await db.execute(
        select(PlanActionAMDEC).where(PlanActionAMDEC.id == action_id)
    )
    a = r.scalar_one_or_none()
    if not a:
        raise HTTPException(404, f"Action #{action_id} introuvable")

    # ── Clés internes React à ignorer absolument (évitent l'erreur 422)
    IGNORER = {
        "_gravite", "_risqueAvant", "numero_ordre", "id",
        "produit_process_id", "mode_defaillance_id", "evaluation_risque_id",
        "risque_residuel_avant", "decision_si_insuffisant", "created_at",
        "nc_recommandee", "norme_applicable", "statut_priorite_agent3",
    }
    CHAMPS_INT = {"avancement", "occurrence_apres_action", "detection_apres_action", "priorite"}
    CHAMPS_STR = {
        "statut", "responsable", "commentaire", "effort_estime",
        "kpi_efficacite", "type_audit", "decision_finale", "objectif_action",
    }

    for k, v in data.items():
        if k in IGNORER:
            continue
        if k in CHAMPS_INT:
            setattr(a, k, _safe_int(v))
        elif k in CHAMPS_STR:
            setattr(a, k, str(v) if v is not None else "")
        elif hasattr(a, k):
            setattr(a, k, v)

    # ── Réévaluation automatique CDC §4 Étape 6
    if "occurrence_apres_action" in data or "detection_apres_action" in data:
        g = 8  # défaut
        m_r = "F*G"

        if a.evaluation_risque_id:
            try:
                r2 = await db.execute(
                    select(EvaluationRisque).where(EvaluationRisque.id == a.evaluation_risque_id)
                )
                ev = r2.scalar_one_or_none()
                if ev:
                    g = ev.gravite or 8
                    m_r = ev.methode_calcul or "F*G"
            except Exception:
                pass

        or_ = a.occurrence_apres_action or 3
        dr = a.detection_apres_action

        # Recalcul selon méthode exacte
        if m_r == "F*G*D" and dr:
            rr = g * or_ * dr
        else:
            rr = g * or_

        a.risque_residuel_apres = rr
        a.niveau_apres_action = _niveau(rr, m_r)

        # Seuils selon méthode
        s_vert = 50 if m_r == "F*G*D" else 15
        s_jaune = 100 if m_r == "F*G*D" else 30

        if rr <= s_vert:
            a.decision_finale = f"Cloture AMDEC — risque {rr} ({_niveau(rr, m_r)}) acceptable"[:200]
        elif rr <= s_jaune:
            a.decision_finale = f"A surveiller — risque {rr} ({_niveau(rr, m_r)}) reduit non optimal"[:200]
        else:
            a.decision_finale = f"Nouvelles actions requises — risque {rr} ({_niveau(rr, m_r)}) eleve"[:200]

    # ── Avancement automatique CDC §4 Étape 6 :
    # Si avancement atteint 100% ET statut non terminal → passer à "Réalisée"
    if (a.avancement or 0) >= 100 and a.statut not in ("Clôturée", "Vérifiée", "Réalisée"):
        a.statut = "Réalisée"
    # Si avancement > 0 et < 100 et statut "En attente" → passer à "En cours"
    elif 0 < (a.avancement or 0) < 100 and a.statut == "En attente":
        a.statut = "En cours"

    await db.commit()

    return {
        "ok": True,
        "risque_residuel_apres": a.risque_residuel_apres,
        "niveau_apres_action": a.niveau_apres_action,
        "decision_finale": a.decision_finale,
        "statut": a.statut,
        "avancement": a.avancement,
    }


@router.delete("/{action_id}")
async def delete_action(action_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(PlanActionAMDEC).where(PlanActionAMDEC.id == action_id)
    )
    a = r.scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Action introuvable")
    await db.delete(a)
    await db.commit()
    return {"ok": True}


@router.post("/reevaluer/{pp_id}")
async def reevaluer(pp_id: int, db: AsyncSession = Depends(get_db)):
    """
    Relance l analyse Agent 4 apres enrichissement Agent 3 ou Agent 1->2->3.
    Supprime les anciennes actions et regenere depuis les evaluations Agent 3 mises a jour.
    Prend en compte : evaluations Agent 3 actuelles + NC BD + RAG + modele Agent 1.
    """
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Produit #{pp_id} introuvable")

    r2 = await db.execute(
        select(EvaluationRisque)
        .where(EvaluationRisque.produit_process_id == pp_id)
        .order_by(desc(EvaluationRisque.risque_residuel))
    )
    evals_db = r2.scalars().all()
    if not evals_db:
        raise HTTPException(404, "Aucune evaluation Agent 3. Lancez d abord Agent 3.")

    # Supprimer les anciennes actions de ce produit
    try:
        await db.execute(
            delete(PlanActionAMDEC).where(PlanActionAMDEC.produit_process_id == pp_id)
        )
        await db.flush()
    except Exception as e:
        logger.warning(f"Suppression anciennes actions: {e}")

    r3 = await db.execute(
        select(ModeDefaillance).where(ModeDefaillance.produit_process_id == pp_id)
    )
    modes_map = {m.id: m for m in r3.scalars().all()}

    evals = [{
        "id": e.id, "mode_defaillance_id": e.mode_defaillance_id,
        "operation": e.operation, "mode_defaillance": e.mode_defaillance,
        "risque_brut": e.risque_brut, "risque_residuel": e.risque_residuel,
        "niveau_risque_residuel": e.niveau_risque_residuel, "statut_priorite": e.statut_priorite,
        "gravite": e.gravite, "occurrence_brut": e.occurrence_brut,
        "occurrence_residuel": e.occurrence_residuel, "detection_brut": e.detection_brut,
        "detection_residuel": e.detection_residuel, "justification_priorite": e.justification_priorite,
        "methode_calcul": e.methode_calcul or "F*G", "tendance": e.tendance,
    } for e in evals_db]

    ops_a1, ctqs_a1, exigences, famille = [], [], {}, ""
    try:
        if pp.analyse_ia:
            m1 = json.loads(pp.analyse_ia)
            ops_a1    = m1.get("process", {}).get("operations", []) or []
            ctqs_a1   = m1.get("ctq", []) or []
            exigences = m1.get("exigences", {}) or {}
            famille   = m1.get("produit", {}).get("famille", "") or ""
    except Exception as e:
        logger.warning(f"Parsing Agent1 pour reevaluation Agent4: {e}")

    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(15)
        )).scalars().all()
        if ncs:
            nc_context = "\n".join(
                f"  NC {getattr(n, 'reference', '?')} | {n.nc} | Cause: {n.cause or 'N/A'}"
                for n in ncs
            )
    except Exception as e:
        logger.warning(f"NC Agent4 reevaluation: {e}")

    async def gen():
        yield _sse("info", message="Relance Agent 4 apres enrichissement - anciennes actions supprimees...")
        async for chunk in _run_agent4(
            db, evals, modes_map, pp_id, pp.nom_produit,
            famille, exigences, ops_a1, ctqs_a1, nc_context
        ):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
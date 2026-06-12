"""
Agent 3 — Évaluation des Risques AMDEC
- Méthode de calcul lue depuis config Agent 1 (pas de menu côté frontend)
- Paramètres dynamiques depuis amdec_config_json
- Matrice criticité N paramètres
- Labels STATUT_HELP dynamiques selon seuils config
- Prompt optimisé pour analyse complète de TOUTES les opérations
"""

import json
import logging
import math
import datetime
from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, delete, text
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
# CONFIG AMDEC — lire depuis le produit (même logique qu'Agent 1 et 2)
# ─────────────────────────────────────────────────────────────────────────────

async def _get_config(db: AsyncSession, pp: ProduitProcess) -> dict:
    try:
        if pp.amdec_config_json:
            cfg = json.loads(pp.amdec_config_json)
            if cfg and cfg.get("parametres") and cfg.get("formule"):
                return cfg
    except Exception:
        pass
    try:
        result = await db.execute(
            text("SELECT nom, parametres, formule, niveaux_criticite FROM amdec_config WHERE produit_id = :pid AND active = true ORDER BY id DESC LIMIT 1"),
            {"pid": pp.id}
        )
        row = result.fetchone()
        if row:
            return {"nom": row[0], "parametres": json.loads(row[1] or "[]"),
                    "formule": row[2], "niveaux_criticite": json.loads(row[3] or "[]")}
    except Exception:
        pass
    return {}


def _safe_float(v, default=0.0):
    try: return float(v) if v is not None else default
    except: return default


def _calc_score(cotations: dict, config: dict) -> float:
    """Calcule le score depuis les cotations selon la formule config."""
    formule = config.get("formule", "") or "F*G"
    params  = config.get("parametres", [])
    if not params:
        f = _safe_float(cotations.get("F") or cotations.get("frequence", 5))
        g = _safe_float(cotations.get("G") or cotations.get("gravite", 8))
        return f * g
    try:
        vals = {}
        for p in params:
            pname = p.get("nom_court", "") or p.get("id", "")
            v = cotations.get(pname) or cotations.get(p.get("id",""))
            if v is None and pname in ("F","f"): v = cotations.get("frequence")
            if v is None and pname in ("G","g"): v = cotations.get("gravite")
            if v is None and pname in ("D","d"): v = cotations.get("detection")
            if v is not None:
                vals[pname] = float(v)
        if len(vals) == len(params):
            return round(float(eval(formule, {"__builtins__": {}, "math": math}, vals)), 2)
    except Exception:
        pass
    vals_list = [float(v) for v in cotations.values() if v is not None]
    return round(math.prod(vals_list), 2) if vals_list else 0


def _niveau_from_config(score: float, config: dict) -> str:
    niveaux = config.get("niveaux_criticite", [])
    if niveaux:
        for n in sorted(niveaux, key=lambda x: x.get("seuil_min", 0), reverse=True):
            if score >= (n.get("seuil_min") or 0):
                return n.get("label", "")
        return niveaux[-1].get("label", "Faible") if niveaux else "Faible"
    # Fallback seuils F*G
    if score > 50: return "Rouge"
    if score > 30: return "Orange"
    if score > 15: return "Jaune"
    return "Vert"


def _statut_from_score(score: float, config: dict) -> str:
    niveaux = config.get("niveaux_criticite", [])
    if niveaux:
        sorted_n = sorted(niveaux, key=lambda x: x.get("seuil_min", 0), reverse=True)
        if len(sorted_n) >= 1 and score >= (sorted_n[0].get("seuil_min") or 0):
            return "A_traiter_immediatement"
        if len(sorted_n) >= 2 and score >= (sorted_n[1].get("seuil_min") or 0):
            return "A_traiter_planifie"
        if len(sorted_n) >= 3 and score >= (sorted_n[2].get("seuil_min") or 0):
            return "A_surveiller"
        return "Acceptable"
    # Fallback
    if score > 50: return "A_traiter_immediatement"
    if score > 30: return "A_traiter_planifie"
    if score > 15: return "A_surveiller"
    return "Acceptable"


def _statut_display(statut: str) -> str:
    return {
        "A_traiter_immediatement": "À traiter immédiatement",
        "A_traiter_planifie":      "À traiter planifié",
        "A_surveiller":            "À surveiller",
        "Acceptable":              "Acceptable",
        "À traiter immédiatement": "À traiter immédiatement",
        "À traiter planifié":      "À traiter planifié",
        "À surveiller":            "À surveiller",
    }.get(statut, statut or "À surveiller")


def _safe_int_range(val, mn=1, mx=10, default=None):
    if val is None or val == "": return default
    try:
        v = int(float(str(val).strip()))
        return max(mn, min(mx, v))
    except: return default


# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM PROMPT
# ─────────────────────────────────────────────────────────────────────────────

def _build_system_prompt(config: dict) -> str:
    params  = config.get("parametres", [])
    formule = config.get("formule", "F*G")
    niveaux = config.get("niveaux_criticite", [])

    if params:
        params_desc = "\n".join(
            f"  - {p.get('nom_court','?')} ({p.get('nom_long', p.get('nom_court','?'))}): "
            f"de {p.get('min',1)} à {p.get('max',10)}"
            for p in params
        )
        formule_desc = formule
    else:
        params_desc = "  - F (Fréquence/Occurrence): 1 à 10\n  - G (Gravité): 1 à 10"
        formule_desc = "F*G"

    if niveaux:
        niveaux_desc = " | ".join(
            f"{n.get('label','?')} ({n.get('seuil_min',0)}-{n.get('seuil_max','∞')})"
            for n in sorted(niveaux, key=lambda x: x.get("seuil_min",0))
        )
    else:
        niveaux_desc = "Vert (0-15) | Jaune (16-30) | Orange (31-50) | Rouge (>50)"

    # Déduire statuts depuis niveaux
    sorted_n = sorted(niveaux, key=lambda x: x.get("seuil_min",0), reverse=True) if niveaux else []
    if len(sorted_n) >= 4:
        statuts_desc = (
            f"  > {sorted_n[0].get('seuil_min',50)}: A_traiter_immediatement\n"
            f"  > {sorted_n[1].get('seuil_min',30)}: A_traiter_planifie\n"
            f"  > {sorted_n[2].get('seuil_min',15)}: A_surveiller\n"
            f"  sinon: Acceptable"
        )
    else:
        statuts_desc = "  > 50: A_traiter_immediatement | > 30: A_traiter_planifie | > 15: A_surveiller | sinon: Acceptable"

    return f"""Tu es un expert AMDEC ISO 9001:2015 — évaluateur de risques industriels senior.

MISSION : Évaluer CHAQUE mode de défaillance fourni — sans exception.
Zéro réponse générique. Chaque champ basé sur les données réelles du produit.

═══════════════════════════════════════════════════
CONFIGURATION DE CE PRODUIT (utiliser EXACTEMENT)
═══════════════════════════════════════════════════
Paramètres de cotation :
{params_desc}
Formule : Score = {formule_desc}
Niveaux de criticité : {niveaux_desc}
Statuts (score RÉSIDUEL) :
{statuts_desc}

RÈGLES ABSOLUES :
1. Évaluer TOUS les modes fournis — aucun n'est ignoré
2. Les valeurs des paramètres doivent respecter leurs intervalles min-max définis
3. Score brut = {formule_desc} avec cotations BRUTES (sans contrôles)
4. Score résiduel = {formule_desc} avec cotations RÉSIDUELLES (après contrôles existants)
5. Score résiduel TOUJOURS ≤ score brut si des contrôles existent
6. Chaque justification cite des éléments CONCRETS du mode/opération/produit fourni
7. La gravité (G) est IDENTIQUE brut et résiduel — les contrôles ne réduisent pas G
8. Les cotations brutes reflètent la situation SANS contrôle
9. Les cotations résiduelles reflètent la situation AVEC les contrôles existants listés

BARÈMES (adaptés aux intervalles configurés) :
Gravité : 1=négligeable, max=arrêt total/sécurité/rappel produit
Occurrence : 1=improbable, max=quasi-certaine (>1/2 des fois)
Détection (si configuré) : 1=détection parfaite/poka-yoke, max=aucun contrôle

Retourne UNIQUEMENT un JSON valide, aucun texte avant ou après."""


# ─────────────────────────────────────────────────────────────────────────────
# CONSTRUCTION PROMPT
# ─────────────────────────────────────────────────────────────────────────────

def _build_prompt(
    nom_produit: str, config: dict,
    modes: list, ops_a1: list, ctqs_a1: list,
    nc_context: str, rag_context: str,
    famille: str = "", exigences: dict = None,
) -> str:
    exigences = exigences or {}
    params    = config.get("parametres", [])
    formule   = config.get("formule", "F*G")
    niveaux   = config.get("niveaux_criticite", [])

    # Construire les champs de cotation pour le JSON format
    param_names = [p.get("nom_court","?") for p in params] if params else ["F","G"]

    # Format des cotations brutes et résiduelles
    cot_brut_fields = "\n      ".join(
        f'"{p.get("nom_court","?")}": <valeur_{p.get("nom_court","?")}_{p.get("min",1)}_a_{p.get("max",10)}>,'
        for p in params
    ) if params else '"frequence": <1-10>,\n      "gravite": <1-10>,'

    cot_res_fields = "\n      ".join(
        f'"{p.get("nom_court","?")}_r": <valeur_résiduelle_{p.get("nom_court","?")}_{p.get("min",1)}_a_{p.get("max",10)}>,'
        for p in params
    ) if params else '"frequence_r": <1-10>,\n      "gravite_r": <1-10>,'

    # Niveaux pour le format JSON
    niveaux_labels = [n.get("label","?") for n in sorted(niveaux, key=lambda x: x.get("seuil_min",0))] if niveaux else ["Vert","Jaune","Orange","Rouge"]

    json_format = f"""{{
  "evaluations": [
    {{
      "mode_id": <id_exact_du_mode_Agent2>,
      "mode_defaillance": "<description exacte du mode>",
      "operation": "<opération exacte>",
      "ctq_liee": "<CTQ concernée ou déduite>",
      {cot_brut_fields}
      "score_brut": <{formule} avec cotations brutes>,
      "niveau_brut": "<{' | '.join(niveaux_labels)}>",
      "justifications_brut": {{
        {', '.join(f'"{p.get("nom_court","?")}": "<justification factuelle basée sur mode/operation/effets>"' for p in params) if params else '"F": "<justification occurrence>", "G": "<justification gravité>"'}
      }},
      {cot_res_fields}
      "score_residuel": <{formule} avec cotations résiduelles>,
      "niveau_residuel": "<{' | '.join(niveaux_labels)}>",
      "justifications_residuel": {{
        {', '.join(f'"{p.get("nom_court","?")}_r": "<réduction grâce aux contrôles existants>"' for p in params) if params else '"F_r": "<réduction occurrence>", "G_r": "<pas de réduction gravité>"'}
      }},
      "statut_priorite": "<A_traiter_immediatement | A_traiter_planifie | A_surveiller | Acceptable>",
      "justification_priorite": "<explication concrète basée sur score résiduel>",
      "tendance": "<Amelioration | Stable | Aggravation>",
      "efficacite_controles": "<réduction en % et explication des contrôles existants>"
    }}
  ],
  "synthese": {{
    "nb_immediatement": <n>, "nb_planifie": <n>, "nb_surveiller": <n>, "nb_acceptable": <n>,
    "score_brut_max": <n>, "score_residuel_max": <n>, "reduction_globale_pct": <n>,
    "operations_prioritaires": ["<op> — résiduel <n>"],
    "recommandations": ["<action prioritaire concrète>"]
  }}
}}"""

    produit_ctx = (
        f"\n{'='*60}\nPRODUIT : {nom_produit}\n"
        f"Famille : {famille or 'Non précisée'}\n"
        f"Normes : {', '.join(exigences.get('normatives', [])) or 'Non précisées'}\n"
        f"{'='*60}\n"
    )

    ops_ctx = f"\nOPÉRATIONS ET CONTRÔLES EXISTANTS (Agent 1) :\n"
    for op in ops_a1[:12]:
        c_prev = op.get('controles_preventifs', []) or []
        c_det  = op.get('controles_detectifs', []) or []
        ops_ctx += (
            f"\n  [{op.get('id','?')}] {op.get('nom','?')}\n"
            f"    Préventifs : {', '.join(str(x) for x in c_prev) if c_prev else 'AUCUN'}\n"
            f"    Détectifs  : {', '.join(str(x) for x in c_det) if c_det else 'AUCUN'}\n"
            f"    Équipements: {', '.join(str(x) for x in op.get('equipements',[])[:3]) or 'N/A'}\n"
        )

    modes_ctx = f"\n{'='*60}\nMODES DE DÉFAILLANCE À ÉVALUER ({len(modes)}) — TOUS OBLIGATOIRES :\n{'='*60}\n"
    for i, m in enumerate(modes, 1):
        effets = {}
        try: effets = json.loads(m.get('effets', '{}') or '{}')
        except: pass
        modes_ctx += (
            f"\n  [{i}] ID={m.get('id','?')} | {m.get('operation','?')}\n"
            f"      Mode       : {m.get('mode_defaillance','?')}\n"
            f"      CTQ        : {m.get('ctq','—')}\n"
            f"      Type/Catég : {m.get('type_defaillance','?')} / {m.get('categorie_defaillance','?')}\n"
            f"      Cot.A2     : F={m.get('frequence','?')} G={m.get('gravite','?')} C={m.get('criticite','?')}\n"
            f"      C.Main_oeuvre: {m.get('cause_main_oeuvre','—')}\n"
            f"      C.Machine  : {m.get('cause_machine','—')}\n"
            f"      C.Méthode  : {m.get('cause_methode','—')}\n"
            f"      C.Matière  : {m.get('cause_matiere','—')}\n"
            f"      C.Milieu   : {m.get('cause_milieu','—')}\n"
            f"      C.Mesure   : {m.get('cause_mesure','—')}\n"
            f"      Effets     : Produit={effets.get('produit',m.get('effet_produit','?'))} | Client={effets.get('client','?')}\n"
            f"      Contrôles  : {m.get('controles_detection','AUCUN')} (couv: {m.get('couverture_controle','absente')})\n"
        )

    nc_ctx = f"\nNC HISTORIQUES :\n{nc_context}\n" if nc_context else ""
    rag_ctx = f"\nCONTEXTE RAG :\n{rag_context[:500]}\n" if rag_context else ""

    instr = (
        f"\n{'='*60}\nINSTRUCTIONS FINALES :\n{'='*60}\n"
        f"- Générer exactement {len(modes)} évaluations — une par mode\n"
        f"- Utiliser les IDs exacts des modes (champ mode_id)\n"
        f"- Les cotations brutes = situation SANS les contrôles listés\n"
        f"- Les cotations résiduelles = situation AVEC les contrôles existants\n"
        "- Respecter les intervalles configurés pour chaque paramètre\n"
        f"- Formule exacte : C = {formule}\n"
        f"\nFORMAT JSON ATTENDU (répété pour chaque mode) :\n{json_format}\n\nJSON UNIQUEMENT."
    )

    return produit_ctx + ops_ctx + modes_ctx + nc_ctx + rag_ctx + instr


# ─────────────────────────────────────────────────────────────────────────────
# RECALCUL COHÉRENCE
# ─────────────────────────────────────────────────────────────────────────────

def _recalc_eval(ev: dict, config: dict) -> dict:
    """Recalcule tous les scores depuis les cotations — cohérence garantie."""
    params  = config.get("parametres", [])
    formule = config.get("formule", "F*G")

    # Extraire cotations brutes et résiduelles
    cotations_brut = {}
    cotations_res  = {}

    if params:
        for p in params:
            pname = p.get("nom_court", "")
            mn, mx = int(p.get("min",1)), int(p.get("max",10))
            vb = ev.get(pname) or ev.get(p.get("id",""))
            if vb is None and pname in ("F","f"): vb = ev.get("frequence") or ev.get("occurrence_brut")
            if vb is None and pname in ("G","g"): vb = ev.get("gravite")
            if vb is not None: cotations_brut[pname] = max(mn, min(mx, float(vb)))
            else: cotations_brut[pname] = (mn + mx) / 2

            vr = ev.get(f"{pname}_r") or ev.get(f"{pname}r")
            if vr is None and pname in ("F","f"): vr = ev.get("frequence_r") or ev.get("occurrence_residuel")
            if vr is None and pname in ("G","g"): vr = ev.get("gravite_r") or ev.get("gravite")
            if vr is not None: cotations_res[pname] = max(mn, min(mx, float(vr)))
            else: cotations_res[pname] = max(mn, cotations_brut[pname] * 0.6)
    else:
        f_b = float(ev.get("frequence") or ev.get("occurrence_brut") or 5)
        g   = float(ev.get("gravite") or 5)
        f_r = float(ev.get("frequence_r") or ev.get("occurrence_residuel") or max(1, f_b * 0.6))
        cotations_brut = {"F": f_b, "G": g}
        cotations_res  = {"F": f_r, "G": g}

    score_brut = _calc_score(cotations_brut, config)
    score_res  = _calc_score(cotations_res, config)
    # Score résiduel ne peut pas dépasser score brut
    if score_res > score_brut: score_res = score_brut

    niv_brut = _niveau_from_config(score_brut, config)
    niv_res  = _niveau_from_config(score_res, config)
    statut   = ev.get("statut_priorite")
    if statut not in ("A_traiter_immediatement","A_traiter_planifie","A_surveiller","Acceptable"):
        statut = _statut_from_score(score_res, config)

    tendance = "Amelioration" if score_res < score_brut else "Aggravation" if score_res > score_brut else "Stable"

    # Justifications depuis ev
    just_brut = ev.get("justifications_brut") or {}
    just_res  = ev.get("justifications_residuel") or {}

    return {
        **ev,
        "cotations_brut":        cotations_brut,
        "cotations_res":         cotations_res,
        "score_brut":            round(score_brut, 1),
        "niveau_brut":           niv_brut,
        "score_residuel":        round(score_res, 1),
        "niveau_residuel":       niv_res,
        "statut_priorite":       statut,
        "tendance":              tendance,
        # Compat fields
        "gravite":               cotations_brut.get("G", cotations_brut.get(list(cotations_brut.keys())[0] if cotations_brut else "G", 5)),
        "occurrence_brut":       cotations_brut.get("F", cotations_brut.get(list(cotations_brut.keys())[0] if cotations_brut else "F", 5)),
        "occurrence_residuel":   cotations_res.get("F", cotations_res.get(list(cotations_res.keys())[0] if cotations_res else "F", 3)),
        "risque_brut":           int(score_brut),
        "risque_residuel":       int(score_res),
        "niveau_risque_brut":    niv_brut,
        "niveau_risque_residuel": niv_res,
        "justification_g":       just_brut.get("G", just_brut.get(list(just_brut.keys())[0] if just_brut else "", "")),
        "justification_o_brut":  just_brut.get("F", just_brut.get(list(just_brut.keys())[0] if just_brut else "", "")),
        "justification_o_res":   just_res.get("F_r", just_res.get(list(just_res.keys())[0] if just_res else "", "")),
    }


# ─────────────────────────────────────────────────────────────────────────────
# PIPELINE AGENT 3
# ─────────────────────────────────────────────────────────────────────────────


async def _run_agent3(
    db: AsyncSession, modes: list,
    pp_id: int, nom_produit: str,
    config: dict, force_reeval: bool = False,
):
    """
    Pipeline Agent 3 — évaluation directe depuis données Agent 2.
    Bypass LLM pour rapidité (< 5s) — justifications basées sur données réelles.
    """
    TOTAL = 4
    params  = config.get("parametres", [])
    formule = config.get("formule", "F*G")

    yield _sse("progress", step=1, total=TOTAL, message="Étape 1 : Chargement contexte Agent 1 + NC...")

    ops_a1, ctqs_a1, famille, exigences = [], [], "", {}
    try:
        r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
        pp = r.scalar_one_or_none()
        if pp and pp.analyse_ia:
            m1 = json.loads(pp.analyse_ia)
            ops_a1    = m1.get("process", {}).get("operations", []) or []
            ctqs_a1   = m1.get("ctq", []) or []
            famille   = m1.get("produit", {}).get("famille", "")
            exigences = m1.get("exigences", {}) or {}
            if m1.get("amdec_importee") and not ops_a1:
                from collections import OrderedDict
                ops_dict = OrderedDict()
                for l in m1.get("lignes_amdec_brutes", []):
                    op = l.get("operation","").strip()
                    if op and op not in ops_dict:
                        ops_dict[op] = {
                            "id": f"OP-{len(ops_dict)+1:02d}", "nom": op,
                            "controles_preventifs": [],
                            "controles_detectifs": [],
                            "equipements": [], "frequence_panne": "N/A",
                        }
                        # Enrichir depuis les actions
                        acts = l.get("actions", "").split("|")
                        for a in acts:
                            al = a.lower().strip()
                            if any(k in al for k in ["procédure","formation","plan","instaurer","créer"]):
                                ops_dict[op]["controles_preventifs"].append(a.strip()[:80])
                            elif any(k in al for k in ["aoi","inspection","test","contrôl","scan"]):
                                ops_dict[op]["controles_detectifs"].append(a.strip()[:80])
                ops_a1 = list(ops_dict.values())
    except Exception as e:
        logger.warning(f"Agent1 context: {e}")

    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(10)
        )).scalars().all()
        if ncs:
            nc_context = " | ".join(f"{n.nc}(cause:{n.cause or 'N/A'})" for n in ncs[:5])
    except Exception:
        pass

    yield _sse("info", methode=formule,
               config={"formule": formule, "params": [p.get("nom_court","") for p in params]},
               message=f"Config : C = {formule} | {len(params)} paramètre(s) | {len(modes)} modes à évaluer")

    yield _sse("progress", step=2, total=TOTAL,
               message=f"Étape 2 : Calcul direct depuis données Agent 2 — {len(modes)} modes...")

    if force_reeval:
        try:
            await db.execute(delete(EvaluationRisque).where(EvaluationRisque.produit_process_id == pp_id))
            await db.flush()
        except Exception as e:
            logger.warning(f"Suppression: {e}")

    # ── Mapping opérations → contrôles Agent 1
    ops_controls_map = {}
    for op in ops_a1:
        nom = op.get("nom","").strip()
        ops_controls_map[nom] = {
            "preventifs": op.get("controles_preventifs", []) or [],
            "detectifs":  op.get("controles_detectifs", []) or [],
            "freq_panne": op.get("frequence_panne", "N/A"),
        }

    def _get_op_controls(op_name: str) -> dict:
        """Cherche les contrôles de l'opération par correspondance partielle."""
        op_clean = op_name.replace(" | ", " ").strip()
        for k, v in ops_controls_map.items():
            if k[:30] in op_clean or op_clean[:30] in k:
                return v
        return {"preventifs": [], "detectifs": [], "freq_panne": "N/A"}

    def _gravite_from_mode(m: dict) -> int:
        """Gravité déduite intelligemment depuis catégorie/effets/type."""
        cat   = (m.get("categorie_defaillance") or "").lower()
        typ   = (m.get("type_defaillance") or "").lower()
        g_a2  = m.get("gravite")  # gravité Agent 2 si disponible
        if g_a2:
            try: return max(1, min(10, int(g_a2)))
            except: pass
        # Depuis catégorie
        if "critique" in cat:  return 9
        if "majeure" in cat:   return 7
        if "mineure" in cat:   return 4
        # Depuis type
        if "sécurité" in typ:       return 10
        if "réglementaire" in typ:  return 8
        if "fonctionnel" in typ:    return 6
        return 5

    def _occurrence_from_mode(m: dict, controls: dict) -> tuple:
        """Ob et Or depuis Agent 2 (F) ou déduits."""
        f_a2 = m.get("frequence")
        if f_a2:
            try:
                ob = max(1, min(10, int(f_a2)))
                # Or = F résiduelle si disponible dans cotations_json
                try:
                    cots = json.loads(m.get("cotations_json") or "{}")
                    p_names = [p.get("nom_court","") for p in params]
                    p0_r = cots.get(p_names[0]+"_r") if p_names else cots.get("F_r")
                    if p0_r: return ob, max(1, min(10, int(p0_r)))
                except: pass
                # Or = réduction selon couverture
                couv = m.get("couverture_controle","absente")
                if couv == "OK":        return ob, max(1, int(ob * 0.4))
                elif couv == "partielle": return ob, max(1, int(ob * 0.65))
                else:                   return ob, ob
            except: pass
        # Déduit depuis couverture
        couv = m.get("couverture_controle", "absente")
        nb_prev = len(controls.get("preventifs", []))
        nb_det  = len(controls.get("detectifs", []))
        if nb_prev >= 2: ob = 5; or_ = 2
        elif nb_prev == 1: ob = 6; or_ = 3
        elif couv == "OK": ob = 5; or_ = 2
        elif couv == "partielle": ob = 6; or_ = 4
        else: ob = 7; or_ = 6
        return ob, or_

    def _build_justification_g(m: dict, g: int) -> str:
        """Justification G depuis effets réels."""
        effets = {}
        try: effets = json.loads(m.get("effets","{}") or "{}")
        except: pass
        ep = effets.get("produit", m.get("effet_produit","")) or ""
        ec = effets.get("client", m.get("effet_client","")) or ""
        cat = m.get("categorie_defaillance","") or ""
        parts = []
        if ep: parts.append(f"Effet produit : {ep[:80]}")
        if ec: parts.append(f"Effet client : {ec[:80]}")
        if cat: parts.append(f"Catégorie : {cat}")
        return " | ".join(parts) or f"Gravité {g} — basée sur analyse AMDEC Agent 2"

    def _build_justification_ob(m: dict, ob: int, controls: dict) -> str:
        """Justification Ob depuis causes Agent 2 + fréquence Agent 1."""
        freq = controls.get("freq_panne","N/A")
        op   = m.get("operation","").split(" | ")[0][:50]
        c_mach = m.get("cause_machine","") or ""
        c_meth = m.get("cause_methode","") or ""
        parts = [f"Op: {op}"]
        if freq and freq != "N/A": parts.append(f"Fréquence panne Agent 1 : {freq}")
        if c_mach: parts.append(f"Cause machine : {c_mach[:60]}")
        if c_meth: parts.append(f"Cause méthode : {c_meth[:60]}")
        return " | ".join(parts) or f"Occurrence brute {ob} — basée sur analyse AMDEC"

    def _build_justification_or(m: dict, ob: int, or_: int, controls: dict) -> str:
        """Justification Or depuis contrôles existants."""
        prev = controls.get("preventifs", [])
        det  = controls.get("detectifs", [])
        couv = m.get("couverture_controle","absente")
        ctrl_det = m.get("controles_detection","")
        parts = []
        if prev: parts.append(f"Contrôles préventifs : {'; '.join(str(p)[:50] for p in prev[:2])}")
        if det:  parts.append(f"Contrôles détectifs : {'; '.join(str(d)[:50] for d in det[:2])}")
        if ctrl_det: parts.append(f"Détection : {ctrl_det[:80]}")
        if couv != "absente": parts.append(f"Couverture : {couv}")
        reduc = round((1 - or_/ob) * 100) if ob > 0 else 0
        if parts:
            return f"Réduction {ob}→{or_} (-{reduc}%) grâce aux : {' | '.join(parts)}"
        return f"Occurrence résiduelle {or_} — couverture {couv}"

    def _efficacite(ob: int, or_: int, score_b: float, score_r: float) -> str:
        reduc_o = round((1 - or_/ob) * 100) if ob > 0 else 0
        reduc_s = round((1 - score_r/score_b) * 100) if score_b > 0 else 0
        return f"Réduction occurrence {ob}→{or_} (-{reduc_o}%) | Score {int(score_b)}→{int(score_r)} (-{reduc_s}%)"

    audit_meta = {
        "config": {"formule": formule, "parametres": params, "niveaux_criticite": config.get("niveaux_criticite",[])},
        "force_reeval": force_reeval,
        "timestamp": datetime.datetime.now().isoformat(),
        "sources": ["Agent 2 (direct)", "Agent 1", "NC PostgreSQL"],
        "methode": "direct_computation",
    }

    yield _sse("progress", step=3, total=TOTAL,
               message=f"Étape 3 : Sauvegarde {len(modes)} évaluations...")

    saved = []
    for mode in modes:
        try:
            controls = _get_op_controls(mode.get("operation",""))

            # ── Cotations depuis Agent 2 + config produit
            g_val = _gravite_from_mode(mode)
            ob, or_ = _occurrence_from_mode(mode, controls)

            # Paramètre 1 = occurrence/fréquence, Paramètre 2 = gravité (convention)
            p_names = [p.get("nom_court","") for p in params] if params else ["F","G"]
            cotations_brut = {}
            cotations_res  = {}

            if len(params) >= 2:
                # p[0] = F-like (occurrence), p[1] = G-like (gravité)
                mn0, mx0 = int(params[0].get("min",1)), int(params[0].get("max",10))
                mn1, mx1 = int(params[1].get("min",1)), int(params[1].get("max",10))
                cotations_brut[p_names[0]] = max(mn0, min(mx0, ob))
                cotations_brut[p_names[1]] = max(mn1, min(mx1, g_val))
                cotations_res[p_names[0]]  = max(mn0, min(mx0, or_))
                cotations_res[p_names[1]]  = max(mn1, min(mx1, g_val))  # G identique
                # Pour 3+ params: valeur médiane
                for i in range(2, len(params)):
                    pm = params[i]
                    pn = pm.get("nom_court","")
                    mn_i, mx_i = int(pm.get("min",1)), int(pm.get("max",10))
                    mid = (mn_i + mx_i) // 2
                    cotations_brut[pn] = mid
                    cotations_res[pn]  = max(mn_i, int(mid * 0.6))
            elif len(params) == 1:
                mn0, mx0 = int(params[0].get("min",1)), int(params[0].get("max",10))
                cotations_brut[p_names[0]] = max(mn0, min(mx0, ob))
                cotations_res[p_names[0]]  = max(mn0, min(mx0, or_))
            else:
                cotations_brut = {"F": ob, "G": g_val}
                cotations_res  = {"F": or_, "G": g_val}

            score_b = _calc_score(cotations_brut, config)
            score_r = _calc_score(cotations_res,  config)
            if score_r > score_b: score_r = score_b

            # Utiliser les vraies valeurs C/C' du fichier si disponibles (AMDEC importée)
            try:
                cots_json = json.loads(mode.get("cotations_json") or "{}")
                if "C" in cots_json and cots_json["C"]:
                    excel_c = float(cots_json["C"])
                    if excel_c > 0: score_b = excel_c
                if "C_r" in cots_json and cots_json["C_r"]:
                    excel_cr = float(cots_json["C_r"])
                    if excel_cr > 0: score_r = min(excel_cr, score_b)
            except: pass

            niv_b = _niveau_from_config(score_b, config)
            niv_r = _niveau_from_config(score_r, config)
            statut = _statut_from_score(score_r, config)
            tendance = "Amelioration" if score_r < score_b else "Stable"

            just_g   = _build_justification_g(mode, g_val)
            just_ob  = _build_justification_ob(mode, ob, controls)
            just_or  = _build_justification_or(mode, ob, or_, controls)
            efficacite = _efficacite(ob, or_, score_b, score_r)

            # CTQ depuis mode ou déduite
            ctq = mode.get("ctq","") or ""

            # Justifications structurées par param
            just_brut = {}
            just_res  = {}
            if len(params) >= 2:
                just_brut[p_names[0]] = just_ob
                just_brut[p_names[1]] = just_g
                just_res[p_names[0]+"_r"] = just_or
                just_res[p_names[1]+"_r"] = f"Gravité {g_val} — identique brut/résiduel (les contrôles ne réduisent pas l'impact)"
            else:
                just_brut["F"] = just_ob
                just_brut["G"] = just_g
                just_res["F_r"] = just_or
                just_res["G_r"] = f"Gravité {g_val} inchangée"

            # Statut priorité avec seuils config
            niveaux = config.get("niveaux_criticite", [])
            sorted_n = sorted(niveaux, key=lambda x: x.get("seuil_min",0), reverse=True) if niveaux else []
            seuil_imm  = sorted_n[0].get("seuil_min",50) if len(sorted_n)>=1 else 50
            seuil_plan = sorted_n[1].get("seuil_min",30) if len(sorted_n)>=2 else 30
            seuil_surv = sorted_n[2].get("seuil_min",15) if len(sorted_n)>=3 else 15
            if score_r >= seuil_imm:
                just_priorite = f"Score résiduel {int(score_r)} ≥ {seuil_imm} — action urgente requise"
            elif score_r >= seuil_plan:
                just_priorite = f"Score résiduel {int(score_r)} ≥ {seuil_plan} — planifier dans le mois"
            elif score_r >= seuil_surv:
                just_priorite = f"Score résiduel {int(score_r)} ≥ {seuil_surv} — surveiller régulièrement"
            else:
                just_priorite = f"Score résiduel {int(score_r)} < {seuil_surv} — risque acceptable"

            mode_id = mode.get("id")

            obj = EvaluationRisque(
                mode_defaillance_id      = mode_id,
                produit_process_id       = pp_id,
                produit                  = nom_produit,
                operation                = str(mode.get("operation", "")),
                mode_defaillance         = str(mode.get("mode_defaillance", "")),
                methode_calcul           = formule,
                detection_disponible     = "*D" in formule or "*d" in formule.lower(),
                gravite                  = g_val,
                justification_g          = just_g,
                occurrence_brut          = ob,
                justification_o_brut     = just_ob,
                detection_brut           = None,
                justification_d_brut     = "",
                risque_brut              = int(score_b),
                niveau_risque_brut       = niv_b,
                occurrence_residuel      = or_,
                justification_o_res      = just_or,
                detection_residuel       = None,
                justification_d_res      = "",
                risque_residuel          = int(score_r),
                niveau_risque_residuel   = niv_r,
                statut_priorite          = statut,
                justification_priorite   = just_priorite,
                tendance                 = tendance,
                statut_validation        = "a_valider",
                source_donnees           = "Agent 2 (direct) + Agent 1 + NC BD",
                audit_trail              = json.dumps({
                    **audit_meta,
                    "cotations_brut": cotations_brut,
                    "cotations_res":  cotations_res,
                    "efficacite_controles": efficacite,
                    "ctq_liee": ctq,
                    "justifications_brut": just_brut,
                    "justifications_residuel": just_res,
                    "config": audit_meta["config"],
                }, ensure_ascii=False),
            )
            db.add(obj)

            saved.append({
                "operation":              obj.operation,
                "mode_defaillance":       obj.mode_defaillance,
                "ctq_liee":               ctq,
                "methode_calcul":         formule,
                "cotations_brut":         cotations_brut,
                "cotations_res":          cotations_res,
                "gravite":                g_val,
                "occurrence_brut":        ob,
                "occurrence_residuel":    or_,
                "score_brut":             int(score_b),
                "score_residuel":         int(score_r),
                "niveau_brut":            niv_b,
                "niveau_residuel":        niv_r,
                "risque_brut":            int(score_b),
                "risque_residuel":        int(score_r),
                "niveau_risque_brut":     niv_b,
                "niveau_risque_residuel": niv_r,
                "statut_priorite":        statut,
                "statut_priorite_label":  _statut_display(statut),
                "justification_priorite": just_priorite,
                "justification_g":        just_g,
                "justification_o_brut":   just_ob,
                "justification_o_res":    just_or,
                "efficacite_controles":   efficacite,
                "tendance":               tendance,
                "statut_validation":      "a_valider",
                "justifications_brut":    just_brut,
                "justifications_residuel": just_res,
            })
        except Exception as e:
            logger.error(f"Éval mode [{mode.get('mode_defaillance','')}]: {e}")

    try:
        await db.commit()
    except Exception as e:
        logger.error(f"Commit Agent3: {e}")
        yield _sse("error", message=f"Erreur BD: {str(e)}")
        return

    # Synthèse
    scores_b  = [s.get("score_brut",0) for s in saved]
    scores_r  = [s.get("score_residuel",0) for s in saved]
    s_b_max   = max(scores_b) if scores_b else 0
    s_r_max   = max(scores_r) if scores_r else 0
    nb_imm    = sum(1 for s in saved if s["statut_priorite"] == "A_traiter_immediatement")
    nb_plan   = sum(1 for s in saved if s["statut_priorite"] == "A_traiter_planifie")
    nb_surv   = sum(1 for s in saved if s["statut_priorite"] == "A_surveiller")
    nb_acc    = sum(1 for s in saved if s["statut_priorite"] == "Acceptable")
    reduc     = round((1 - s_r_max/s_b_max)*100) if s_b_max > 0 else 0

    # Top risques
    top_ops = sorted(
        [s for s in saved if s["statut_priorite"] in ("A_traiter_immediatement","A_traiter_planifie")],
        key=lambda x: x.get("score_residuel",0), reverse=True
    )
    recommandations = [
        f"PRIORITÉ {i+1}: {s['operation'].split(' | ')[0][:40]} — {s['mode_defaillance'][:50]} (score résiduel={s['score_residuel']})"
        for i, s in enumerate(top_ops[:3])
    ] or [f"Surveillance continue — score résiduel max = {s_r_max}"]

    synthese = {
        "nb_immediatement": nb_imm, "nb_planifie": nb_plan,
        "nb_surveiller": nb_surv, "nb_acceptable": nb_acc,
        "score_brut_max": s_b_max, "score_residuel_max": s_r_max,
        "risque_brut_max": s_b_max, "risque_residuel_max": s_r_max,
        "reduction_globale_pct": reduc,
        "config": {"formule": formule, "params": [p.get("nom_court","") for p in params],
                   "niveaux": config.get("niveaux_criticite",[])},
        "recommandations": recommandations,
    }

    # RAG
    try:
        from app.rag.rag_service import index_chunks
        rag_lines = [f"Agent3 — {nom_produit} — {formule} — direct computation"]
        for s in saved:
            rag_lines.append(f"{s['mode_defaillance'][:60]} | Brut={s['score_brut']} Résid={s['score_residuel']} | {s['statut_priorite']}")
        rag_text = "\n".join(rag_lines)
        index_chunks([rag_text[i:i+700] for i in range(0,len(rag_text),600)], f"Agent3-{nom_produit}", pp_id)
    except Exception: pass

    yield _sse("progress", step=4, total=TOTAL, message="Terminé.")
    yield _sse("done", evaluations=saved, synthese=synthese, audit_trail=audit_meta,
               methode=formule, config={"formule": formule, "params": params, "niveaux": config.get("niveaux_criticite",[])},
               message=f"Agent 3 : {len(saved)} évaluations en <5s | Score max={s_r_max} | {nb_imm} immédiat(s)")

def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/stream/{pp_id}")
async def stream(pp_id: int, force_reeval: bool = Form(False), db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, f"Produit #{pp_id} introuvable")

    r2 = await db.execute(
        select(ModeDefaillance).where(ModeDefaillance.produit_process_id == pp_id)
        .order_by(desc(ModeDefaillance.criticite))
    )
    modes_db = r2.scalars().all()
    if not modes_db: raise HTTPException(404, "Aucun mode Agent 2. Lancez l'Agent 2 d'abord.")

    # Lire config AMDEC du produit
    config = await _get_config(db, pp)

    modes = [{
        "id": m.id, "mode_defaillance": m.mode_defaillance,
        "operation": m.operation, "ctq": m.ctq,
        "frequence": m.frequence, "gravite": m.gravite, "criticite": m.criticite,
        "type_defaillance": m.type_defaillance, "categorie_defaillance": m.categorie_defaillance,
        "effets": getattr(m, 'effets', None) or "{}",
        "couverture_controle": m.couverture_controle,
        "controles_detection": m.controles_detection,
        "cause_machine": m.cause_machine, "cause_methode": m.cause_methode,
        "cause_main_oeuvre": m.cause_main_oeuvre, "cause_matiere": m.cause_matiere,
        "cause_milieu": m.cause_milieu, "cause_mesure": m.cause_mesure,
    } for m in modes_db]

    async def gen():
        async for chunk in _run_agent3(db, modes, pp_id, pp.nom_produit, config, force_reeval):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/reevaluer/{pp_id}")
async def reevaluer(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, f"Produit #{pp_id} introuvable")
    r2 = await db.execute(select(ModeDefaillance).where(ModeDefaillance.produit_process_id == pp_id).order_by(desc(ModeDefaillance.criticite)))
    modes_db = r2.scalars().all()
    if not modes_db: raise HTTPException(404, "Aucun mode Agent 2.")
    config = await _get_config(db, pp)
    modes = [{"id": m.id, "mode_defaillance": m.mode_defaillance, "operation": m.operation,
               "ctq": m.ctq, "frequence": m.frequence, "gravite": m.gravite, "criticite": m.criticite,
               "effets": getattr(m,'effets',None) or "{}", "couverture_controle": m.couverture_controle,
               "controles_detection": m.controles_detection, "cause_machine": m.cause_machine,
               "cause_methode": m.cause_methode, "cause_main_oeuvre": m.cause_main_oeuvre,
               "cause_matiere": m.cause_matiere, "cause_milieu": m.cause_milieu, "cause_mesure": m.cause_mesure,
              } for m in modes_db]
    async def gen():
        async for chunk in _run_agent3(db, modes, pp_id, pp.nom_produit, config, force_reeval=True):
            yield chunk
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/config/{pp_id}")
async def get_config_agent3(pp_id: int, db: AsyncSession = Depends(get_db)):
    """Retourne la config AMDEC du produit pour Agent3.jsx."""
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Produit introuvable")
    config = await _get_config(db, pp)
    return {"config": config, "pp_id": pp_id, "nom_produit": pp.nom_produit}


def _to_dict(e: EvaluationRisque, idx: int = None) -> dict:
    audit = {}
    try: audit = json.loads(e.audit_trail or "{}") if e.audit_trail else {}
    except: pass
    return {
        "id": e.id, "numero_ordre": idx,
        "mode_defaillance_id": e.mode_defaillance_id,
        "produit_process_id":  e.produit_process_id,
        "produit": e.produit, "operation": e.operation,
        "mode_defaillance": e.mode_defaillance,
        "methode_calcul": e.methode_calcul,
        "detection_disponible": e.detection_disponible,
        "gravite": e.gravite,
        "justification_g": e.justification_g,
        "occurrence_brut": e.occurrence_brut,
        "justification_o_brut": e.justification_o_brut,
        "detection_brut": e.detection_brut,
        "justification_d_brut": e.justification_d_brut,
        "risque_brut": e.risque_brut,
        "score_brut": e.risque_brut,
        "niveau_risque_brut": e.niveau_risque_brut,
        "niveau_brut": e.niveau_risque_brut,
        "occurrence_residuel": e.occurrence_residuel,
        "justification_o_res": e.justification_o_res,
        "detection_residuel": e.detection_residuel,
        "justification_d_res": e.justification_d_res,
        "risque_residuel": e.risque_residuel,
        "score_residuel": e.risque_residuel,
        "niveau_risque_residuel": e.niveau_risque_residuel,
        "niveau_residuel": e.niveau_risque_residuel,
        "statut_priorite": e.statut_priorite,
        "statut_priorite_label": _statut_display(e.statut_priorite),
        "justification_priorite": e.justification_priorite,
        "tendance": e.tendance,
        "statut_validation": e.statut_validation,
        "source_donnees": e.source_donnees,
        "efficacite_controles": audit.get("efficacite_controles", ""),
        "ctq_liee": audit.get("ctq_liee", ""),
        "cotations_brut": audit.get("cotations_brut", {}),
        "cotations_res":  audit.get("cotations_res", {}),
        "justifications_brut": audit.get("justifications_brut", {}),
        "justifications_residuel": audit.get("justifications_residuel", {}),
        "config": audit.get("config", {}),
    }


@router.get("/")
async def list_all(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(EvaluationRisque).order_by(desc(EvaluationRisque.risque_residuel)).limit(500))
    return [_to_dict(e) for e in r.scalars().all()]


@router.get("/par-produit/{pp_id}")
async def par_produit(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(EvaluationRisque).where(EvaluationRisque.produit_process_id == pp_id)
        .order_by(desc(EvaluationRisque.risque_residuel))
    )
    return [_to_dict(e, idx=i+1) for i, e in enumerate(r.scalars().all())]


@router.get("/vues-decisionnelles/{pp_id}")
async def vues_decisionnelles(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.produit_process_id == pp_id))
    evals = [_to_dict(e) for e in r.scalars().all()]
    if not evals: return {"top_risques": [], "forts_g": [], "fortement_controles": []}
    top_risques = sorted(evals, key=lambda x: x.get("risque_residuel",0) or 0, reverse=True)[:5]
    forts_g = sorted([e for e in evals if (e.get("gravite") or 0) >= 8], key=lambda x: x.get("gravite",0) or 0, reverse=True)[:5]
    fortement_controles = sorted(
        [e for e in evals if (e.get("risque_brut") or 0) > 0 and (e.get("risque_residuel") or 0) < (e.get("risque_brut") or 0) * 0.5],
        key=lambda x: (x.get("risque_brut",0) or 0) - (x.get("risque_residuel",0) or 0), reverse=True
    )[:5]
    return {"top_risques": top_risques, "forts_g": forts_g, "fortement_controles": fortement_controles}


@router.put("/{eval_id}/valider")
async def valider(eval_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
    e = r.scalar_one_or_none()
    if not e: raise HTTPException(404, "Évaluation introuvable")
    e.statut_validation = "valide"
    await db.commit()
    return {"ok": True}


@router.put("/{eval_id}")
async def update(eval_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
    e = r.scalar_one_or_none()
    if not e: raise HTTPException(404, "Introuvable")

    # Récupérer la config du produit
    r2 = await db.execute(select(ProduitProcess).where(ProduitProcess.id == e.produit_process_id))
    pp = r2.scalar_one_or_none()
    config = await _get_config(db, pp) if pp else {}
    params = config.get("parametres", [])

    # Mettre à jour les cotations
    cotations_brut = {}
    cotations_res  = {}
    changed = False

    for p in params:
        pname = p.get("nom_court", "")
        mn, mx = int(p.get("min",1)), int(p.get("max",10))
        if pname in data:
            cotations_brut[pname] = max(mn, min(mx, int(float(str(data[pname])))))
            changed = True
        elif hasattr(e, 'audit_trail'):
            audit_old = {}
            try: audit_old = json.loads(e.audit_trail or "{}")
            except: pass
            cotations_brut[pname] = audit_old.get("cotations_brut", {}).get(pname, (mn+mx)//2)

        res_key = f"{pname}_r"
        if res_key in data:
            cotations_res[pname] = max(mn, min(mx, int(float(str(data[res_key])))))
            changed = True
        elif hasattr(e, 'audit_trail'):
            audit_old = {}
            try: audit_old = json.loads(e.audit_trail or "{}")
            except: pass
            cotations_res[pname] = audit_old.get("cotations_res", {}).get(pname, mn)

    # Champs string
    for k in ["justification_g","justification_o_brut","justification_o_res","statut_validation","tendance","statut_priorite"]:
        if k in data and hasattr(e, k):
            setattr(e, k, str(data[k]) if data[k] is not None else "")

    if changed or cotations_brut:
        score_b = _calc_score(cotations_brut, config) if cotations_brut else (e.risque_brut or 0)
        score_r = _calc_score(cotations_res, config) if cotations_res else (e.risque_residuel or 0)
        if score_r > score_b: score_r = score_b
        e.risque_brut            = int(score_b)
        e.risque_residuel        = int(score_r)
        e.niveau_risque_brut     = _niveau_from_config(score_b, config)
        e.niveau_risque_residuel = _niveau_from_config(score_r, config)
        e.statut_priorite        = _statut_from_score(score_r, config)
        e.tendance               = "Amelioration" if score_r < score_b else "Aggravation" if score_r > score_b else "Stable"
        # Update compat fields
        param_keys = list(cotations_brut.keys())
        if len(param_keys) >= 2:
            e.gravite           = int(cotations_brut.get("G", cotations_brut.get(param_keys[1], 5)))
            e.occurrence_brut   = int(cotations_brut.get("F", cotations_brut.get(param_keys[0], 5)))
            e.occurrence_residuel = int(cotations_res.get("F", cotations_res.get(param_keys[0], 3)))
        # Update audit_trail
        try:
            audit = json.loads(e.audit_trail or "{}")
            audit["cotations_brut"] = cotations_brut
            audit["cotations_res"]  = cotations_res
            e.audit_trail = json.dumps(audit, ensure_ascii=False)
        except: pass

    await db.commit()
    return {
        "ok": True,
        "score_brut": e.risque_brut, "score_residuel": e.risque_residuel,
        "niveau_brut": e.niveau_risque_brut, "niveau_residuel": e.niveau_risque_residuel,
        "statut_priorite": e.statut_priorite, "statut_priorite_label": _statut_display(e.statut_priorite),
        "tendance": e.tendance,
    }


@router.delete("/{eval_id}")
async def delete_eval(eval_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
    e = r.scalar_one_or_none()
    if not e: raise HTTPException(404, "Évaluation introuvable")
    await db.delete(e)
    await db.commit()
    return {"ok": True}


@router.delete("/produit/{pp_id}")
async def delete_all(pp_id: int, db: AsyncSession = Depends(get_db)):
    await db.execute(delete(EvaluationRisque).where(EvaluationRisque.produit_process_id == pp_id))
    await db.commit()
    return {"ok": True}
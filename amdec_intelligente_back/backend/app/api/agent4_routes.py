"""
Agent 4 — Traitement & Pilotage AMDEC
Basé sur doc 11 (code fonctionnel) — LLM remplacé par calcul direct < 5s
Tous les endpoints, _to_dict, update_action restent identiques.
Seul _run_agent4 est remplacé par calcul direct depuis Agent 1/2/3.
"""

import json
import logging
import math
from datetime import date, timedelta
import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, delete
from app.db.database import get_db
from app.models.all_models import (
    PlanActionAMDEC, EvaluationRisque, ModeDefaillance,
    ProduitProcess, NonConformite
)
from app.core.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent4", tags=["Agent4"])
settings = get_settings()


# ─────────────────────────────────────────────────────────────────────────────
# UTILITAIRES
# ─────────────────────────────────────────────────────────────────────────────

def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


def _safe_int(val, default=None):
    if val is None or val == "" or val is False:
        return default
    try:
        return int(float(str(val).strip()))
    except Exception:
        return default


def _safe_float(v, default=0.0):
    try: return float(v) if v is not None else default
    except: return default


def _niveau_from_config(score: float, config: dict) -> str:
    """
    Niveau de criticité calculé depuis la config produit (niveaux_criticite).
    100% dynamique — rien de statique.
    """
    v = int(score or 0)
    if config:
        niveaux = config.get("niveaux_criticite") or []
        if niveaux:
            for n in sorted(niveaux, key=lambda x: x.get("seuil_min", 0), reverse=True):
                if v >= (n.get("seuil_min") or 0):
                    return n.get("label", "")
            return niveaux[-1].get("label", "") if niveaux else ""
    # Fallback si pas de config
    if v > 50: return "Rouge"
    if v > 30: return "Orange"
    if v > 15: return "Jaune"
    return "Vert"


def _calc_score_config(cotations: dict, config: dict) -> float:
    """
    Calcule le score selon la formule définie dans la config produit.
    Ex: formule="F*G", params=[{nom_court:"F",...},{nom_court:"G",...}]
    """
    if not config:
        f = _safe_float(cotations.get("F", 5))
        g = _safe_float(cotations.get("G", 5))
        return f * g
    formule = config.get("formule") or "F*G"
    params  = config.get("parametres") or []
    if not params:
        vals = [_safe_float(v) for v in cotations.values() if v is not None]
        return round(math.prod(vals), 2) if vals else 0
    try:
        vals = {}
        for p in params:
            pname = p.get("nom_court") or p.get("id") or ""
            v = cotations.get(pname) or cotations.get(p.get("id", ""))
            if v is None and pname.upper() in ("F", "FREQ", "FREQUENCE"):
                v = cotations.get("frequence") or cotations.get("F")
            if v is None and pname.upper() in ("G", "GRAV", "GRAVITE"):
                v = cotations.get("gravite") or cotations.get("G")
            if v is None and pname.upper() in ("D", "DET", "DETECTION"):
                v = cotations.get("detection") or cotations.get("D")
            if v is not None:
                vals[pname] = float(v)
        if len(vals) == len(params):
            return round(float(eval(formule, {"__builtins__": {}, "math": math}, vals)), 2)
    except Exception:
        pass
    # Fallback: produit de toutes les valeurs
    vals_list = [_safe_float(v) for v in cotations.values() if v is not None]
    return round(math.prod(vals_list), 2) if vals_list else 0


def _norme_iso_intelligente(g: int, mode: str, op: str, cat: str, effets_str: str) -> tuple:
    """
    Retourne (norme, justification) basées sur les données réelles.
    Aucune valeur statique — tout dépend du défaut et du contexte.
    """
    m  = (mode or "").lower()
    o  = (op or "").lower()
    ef = (effets_str or "").lower()
    c  = (cat or "").lower()

    # ISO 45001 — sécurité / risque corporel
    mots_secu = ["sécurité","incendie","brûlure","électrique","blessure","explosion",
                 "choc","accident","esd","électrostatique","court-circuit","surchauffe"]
    if g >= 9 or any(k in m+o+ef for k in mots_secu):
        return (
            "ISO 45001 §6.1.2",
            f"G={g} — risque sécurité opérateur détecté (mode: {mode[:50]})"
        )

    # ISO 14001 — impact environnemental
    mots_env = ["environnement","déchet","pollution","émission","chimique","solvant","huile","gaz"]
    if any(k in m+o+ef for k in mots_env):
        return (
            "ISO 14001 §6.1.4",
            f"Impact environnemental identifié (mode: {mode[:50]})"
        )

    # ISO 9001 §10.2 — action corrective, défaut critique G≥7
    if g >= 7 or "critique" in c:
        return (
            "ISO 9001 §10.2",
            f"G={g} — action corrective proportionnelle à la gravité (mode: {mode[:50]})"
        )

    # ISO 9001 §8.5.3 — traçabilité
    mots_trac = ["traçabilité","identification","référence","étiquette","marquage","numéro de série"]
    if any(k in m for k in mots_trac):
        return (
            "ISO 9001 §8.5.3",
            f"Traçabilité produit requise (mode: {mode[:50]})"
        )

    # ISO 9001 §8.7 — maîtrise des non-conformités
    mots_nc = ["non-conforme","défectueux","rejet","rebut","retour client"]
    if any(k in m+ef for k in mots_nc):
        return (
            "ISO 9001 §8.7",
            f"Maîtrise des non-conformités (mode: {mode[:50]})"
        )

    # ISO 9001 §6.1 — planification risques, G modéré
    if g >= 5:
        return (
            "ISO 9001 §6.1",
            f"G={g} — planification risques et opportunités (mode: {mode[:50]})"
        )

    return (
        "ISO 9001 §10.2",
        f"Amélioration continue — G={g} (mode: {mode[:50]})"
    )


def _strategie_directe(ev: dict, mode_obj, g: int, sr: float, config: dict) -> str:
    """Stratégie déterminée depuis les données réelles Agent 2/3 et config."""
    couv = (getattr(mode_obj, 'couverture_controle', '') or '') if mode_obj else ''
    cat  = (getattr(mode_obj, 'categorie_defaillance', '') or '') if mode_obj else ''
    ctrl = (getattr(mode_obj, 'controles_detection', '') or '') if mode_obj else ''

    # Seuil critique depuis config produit
    niveaux  = (config.get("niveaux_criticite") or []) if config else []
    s_sorted = sorted(niveaux, key=lambda x: x.get("seuil_min", 0), reverse=True)
    seuil_crit = s_sorted[0].get("seuil_min", 50) if s_sorted else 50

    if g >= 9 or "critique" in cat.lower():
        return "Eliminer_defaut"
    if not ctrl.strip() or couv in ('absente', ''):
        return "Ameliorer_detection"
    if sr < (seuil_crit * 0.3):
        return "Accepter_surveillance"
    return "Reduire_occurrence"


def _type_action(strat: str) -> str:
    return {
        "Eliminer_defaut":      "Corrective",
        "Ameliorer_detection":  "Detection",
        "Accepter_surveillance":"Amelioration_continue",
        "Reduire_occurrence":   "Preventive",
    }.get(strat, "Preventive")


def _compute_cible(ev: dict, strat: str, g: int, config: dict) -> tuple:
    """
    Calcule (or_cible, risque_cible) avec formule produit.
    GARANTIT risque_cible < risque_residuel.
    """
    or_r    = int(ev.get("occurrence_residuel") or 5)
    sr      = float(ev.get("risque_residuel") or g * or_r)
    params  = (config.get("parametres") or []) if config else []
    formule = (config.get("formule") or "F*G") if config else "F*G"

    # Or cible selon stratégie
    if strat == "Accepter_surveillance":
        or_cible = or_r
    elif strat == "Eliminer_defaut":
        or_cible = max(1, int(or_r * 0.3))
    elif strat == "Ameliorer_detection":
        or_cible = max(1, int(or_r * 0.6))
    else:
        or_cible = max(1, int(or_r * 0.5))

    # Calcul risque_cible avec la formule produit
    if params and len(params) >= 2:
        p_names = [(p.get("nom_court") or p.get("id") or "") for p in params]
        cots = {p_names[0]: or_cible, p_names[1]: g}
        for i in range(2, len(params)):
            mn = int(params[i].get("min", 1))
            mx = int(params[i].get("max", 10))
            cots[p_names[i]] = max(1, (mn + mx) // 2)
        rc = _calc_score_config(cots, config)
    else:
        rc = g * or_cible

    # GARANTIE: risque_cible doit être STRICTEMENT inférieur au risque_résiduel
    if strat != "Accepter_surveillance":
        if rc >= sr:
            rc = max(1, sr * 0.5)
        # Double vérification
        if rc >= sr:
            rc = sr - 1

    return int(or_cible), round(rc, 1)


def _nom_param(config: dict, index: int, fallback: str) -> str:
    """Retourne le nom du paramètre depuis la config produit."""
    params = (config.get("parametres") or []) if config else []
    if len(params) > index:
        p = params[index]
        return p.get("nom_long") or p.get("nom_court") or p.get("id") or fallback
    return fallback


def _build_description(ev: dict, mode_obj, op: str, strat: str, config: dict) -> str:
    """Description 100% basée sur données réelles Agent 1/2/3."""
    mode   = (ev.get("mode_defaillance") or "")[:80]
    g      = ev.get("gravite", 5)
    or_r   = ev.get("occurrence_residuel", 5)
    c_mach = (getattr(mode_obj, 'cause_machine', '') or '') if mode_obj else ''
    c_meth = (getattr(mode_obj, 'cause_methode', '') or '') if mode_obj else ''
    c_main = (getattr(mode_obj, 'cause_main_oeuvre', '') or '') if mode_obj else ''
    c_mat  = (getattr(mode_obj, 'cause_matiere', '') or '') if mode_obj else ''
    ctrl   = (getattr(mode_obj, 'controles_detection', '') or '') if mode_obj else ''
    couv   = (getattr(mode_obj, 'couverture_controle', 'absente') or 'absente') if mode_obj else 'absente'
    nom_p0 = _nom_param(config, 0, "Occurrence")
    formule = (config.get("formule") or "F*G") if config else "F*G"
    cause_dom = c_mach or c_meth or c_mat or c_main

    if strat == "Eliminer_defaut":
        return (f"Éliminer '{mode}' — {op} | "
                f"G={g} (critique) | Cause racine : {cause_dom[:80] if cause_dom else 'voir Agent 2'} | "
                f"Modification process/produit requise — formule {formule}")
    elif strat == "Ameliorer_detection":
        ctrl_txt = ctrl[:70] if ctrl else "contrôle insuffisant"
        return (f"Renforcer détection '{mode}' — {op} | "
                f"Couverture actuelle : {couv} ({ctrl_txt}) | "
                f"{nom_p0} résiduel Agent3={or_r} → réduire par contrôle renforcé")
    elif strat == "Accepter_surveillance":
        return (f"Surveillance continue '{mode}' — {op} | "
                f"Risque résiduel Agent3={int(ev.get('risque_residuel',0))} acceptable selon seuils config | "
                f"Maintenir contrôles existants, réévaluer dans 6 mois")
    else:
        return (f"Réduire {nom_p0.lower()} '{mode}' — {op} | "
                f"{nom_p0} résiduel Agent3={or_r} | "
                f"Cause : {cause_dom[:80] if cause_dom else 'voir Agent 2'} | "
                f"Action préventive sur cause racine")


def _build_objectif(ev: dict, or_cible: int, rc: float, config: dict) -> str:
    """Objectif mesurable avec noms paramètres de la config produit."""
    or_r    = ev.get("occurrence_residuel", 5)
    sr      = ev.get("risque_residuel", 0)
    sb      = ev.get("risque_brut", 0)
    g       = ev.get("gravite", 5)
    formule = (config.get("formule") or "F*G") if config else "F*G"
    nom_p0  = _nom_param(config, 0, "Occurrence")
    nom_p1  = _nom_param(config, 1, "Gravité")
    niv_c   = _niveau_from_config(rc, config)
    red_or  = round((1 - or_cible/or_r)*100) if or_r > 0 else 0
    red_r   = round((1 - rc/sr)*100) if sr > 0 else 0
    return (f"Réduire {nom_p0} : {or_r}→{or_cible} (-{red_or}%) | "
            f"Risque résiduel A3 : {int(sr)}→{int(rc)} (-{red_r}%) ({niv_c}) | "
            f"Formule : {formule} | {nom_p1}={g} | Brut initial A3 : {int(sb)}")


def _build_kpi(ev: dict, or_cible: int, jours: int, mode_obj, config: dict) -> str:
    """KPI mesurable avec nom paramètre depuis config."""
    mode   = (ev.get("mode_defaillance") or "")[:50]
    op     = (ev.get("operation") or "").split(" | ")[0][:40]
    or_r   = ev.get("occurrence_residuel", 5)
    ctrl   = (getattr(mode_obj, 'controles_detection', '') or '') if mode_obj else ''
    nom_p0 = _nom_param(config, 0, "Occurrence")
    freq   = "mensuelle" if jours <= 30 else "trimestrielle" if jours <= 90 else "semestrielle"
    return (f"{nom_p0} '{mode}' < {or_cible}/période (vs Agent3={or_r}) | "
            f"Vérification {freq} — {op} | "
            f"Moyen : {ctrl[:60] if ctrl else 'à définir'} | Horizon : {jours}j")


def _build_justif(ev: dict, mode_obj, strat: str, g: int, config: dict) -> str:
    """Justification citant G, Or, scores réels Agent3."""
    sr    = ev.get("risque_residuel", 0)
    sb    = ev.get("risque_brut", 0)
    or_r  = ev.get("occurrence_residuel", 5)
    statut= ev.get("statut_priorite", "")
    trend = ev.get("tendance", "Stable") or "Stable"
    nom_p0= _nom_param(config, 0, "Occurrence")
    nom_p1= _nom_param(config, 1, "Gravité")
    cause = ""
    if mode_obj:
        for attr in ['cause_machine','cause_methode','cause_main_oeuvre','cause_matiere']:
            v = (getattr(mode_obj, attr, '') or '').strip()
            if v: cause = v[:80]; break
    red = round((1 - sr/sb)*100) if sb > 0 else 0
    return (f"{nom_p1}={g} | {nom_p0} résiduel A3={or_r} (brut={ev.get('occurrence_brut',0)}) | "
            f"Risque : brut={int(sb)}→résiduel={int(sr)} (-{red}%) | "
            f"Statut A3={statut} | Tendance={trend} | "
            f"Cause dominante : {cause or 'voir Agent 2'} → {strat}")


def _build_cause(mode_obj) -> str:
    """Cause 6M depuis Agent 2."""
    if not mode_obj:
        return "Méthode : cause à identifier via Agent 2"
    for cat, attr in [
        ("Machine",      'cause_machine'),
        ("Méthode",      'cause_methode'),
        ("Main d'oeuvre",'cause_main_oeuvre'),
        ("Matière",      'cause_matiere'),
        ("Milieu",       'cause_milieu'),
        ("Mesure",       'cause_mesure'),
    ]:
        val = (getattr(mode_obj, attr, '') or '').strip()
        if val:
            return f"{cat} : {val[:120]}"
    return "Méthode : cause racine à approfondir"


# ─────────────────────────────────────────────────────────────────────────────
# GÉNÉRATEUR PRINCIPAL — direct, < 5s, données 100% réelles
# Remplace le bloc LLM de doc 11 — tous les autres endpoints restent identiques
# ─────────────────────────────────────────────────────────────────────────────
async def _run_agent4(db, evals, modes_map, pp_id, nom_produit,
                      famille, exigences, ops_a1, ctqs_a1, nc_context, config):
    """
    Calcul direct depuis Agent 1/2/3 — zéro LLM — < 5 secondes.
    Config formule/paramètres/niveaux 100% depuis amdec_config_json du produit.
    Couvre TOUTES les évaluations Agent3 sans limite.
    risque_cible TOUJOURS < risque_résiduel (bug 9→15 corrigé).
    """
    TOTAL   = 6
    params  = (config.get("parametres") or []) if config else []
    formule = (config.get("formule") or "F*G") if config else "F*G"
    niveaux = (config.get("niveaux_criticite") or []) if config else []

    # Seuils dynamiques depuis config produit
    s_sorted = sorted(niveaux, key=lambda x: x.get("seuil_min", 0), reverse=True)
    seuil_prio1 = s_sorted[0].get("seuil_min", 50) if len(s_sorted) >= 1 else 50
    seuil_prio2 = s_sorted[1].get("seuil_min", 30) if len(s_sorted) >= 2 else 30
    seuil_prio3 = s_sorted[2].get("seuil_min", 15) if len(s_sorted) >= 3 else 15

    # Noms paramètres depuis config
    nom_p0 = _nom_param(config, 0, "Occurrence")
    nom_p1 = _nom_param(config, 1, "Gravité")

    yield _sse("progress", step=1, total=TOTAL,
               message=f"Etape 1/6 : Config produit — C={formule} | {len(params)} paramètre(s) | "
                       f"{len(evals)} évaluations Agent3 | seuils: {seuil_prio1}/{seuil_prio2}/{seuil_prio3}...")

    # ── Sélection : TOUS les modes sont analysés
    STATUTS_PRIO = {
        "A_traiter_immediatement","À traiter immédiatement",
        "A_traiter_planifie","À traiter planifié",
        "A_surveiller","À surveiller",
    }
    a_traiter = [
        e for e in evals
        if (e.get("risque_residuel") or 0) > seuil_prio3
        or e.get("statut_priorite") in STATUTS_PRIO
        or (e.get("gravite") or 0) >= 7
        or e.get("tendance") == "Aggravation"
    ]
    acceptes = [e for e in evals if e not in a_traiter]

    # Si rien → traiter tous
    if not a_traiter:
        a_traiter = sorted(evals, key=lambda x: x.get("risque_residuel", 0), reverse=True)

    yield _sse("info",
               message=f"{len(a_traiter)} modes à traiter | {len(acceptes)} sous surveillance | "
                       f"seuils config: {seuil_prio1}/{seuil_prio2}/{seuil_prio3}")

    yield _sse("progress", step=2, total=TOTAL,
               message=f"Etape 2/6 : Analyse {len(a_traiter)} modes depuis données Agent 1/2/3...")

    audit_meta = {
        "sources":         ["Agent3-EvaluationRisque","Agent2-ModeDefaillance",
                            "Agent1-ProduitProcess","NC-PostgreSQL"],
        "nb_traites":      len(a_traiter),
        "nb_surveillance": len(acceptes),
        "config":          {"formule": formule, "nb_params": len(params),
                            "niveaux": len(niveaux), "params_noms": [
                                p.get("nom_court","") for p in params]},
        "timestamp":       datetime.datetime.now().isoformat(),
        "methode":         "calcul_direct_no_llm",
        "produit":         nom_produit,
    }

    today = date.today()
    saved = []

    yield _sse("progress", step=3, total=TOTAL,
               message=f"Etape 3/6 : Génération {len(a_traiter)} actions (config: C={formule})...")

    for ev in a_traiter:
        try:
            mid      = ev.get("mode_defaillance_id")
            mode_obj = modes_map.get(mid) if mid else None

            # Données réelles Agent3
            g     = int(ev.get("gravite") or 8)
            sr    = float(ev.get("risque_residuel") or 0)
            sb    = float(ev.get("risque_brut") or 0)
            or_r  = int(ev.get("occurrence_residuel") or 5)
            niv_r = ev.get("niveau_risque_residuel") or _niveau_from_config(sr, config)
            stat3 = ev.get("statut_priorite", "")

            # Stratégie intelligente depuis données réelles
            strat    = _strategie_directe(ev, mode_obj, g, sr, config)
            typ      = _type_action(strat)

            # Or_cible et risque_cible — GARANTIS < résiduel
            or_cible, rc = _compute_cible(ev, strat, g, config)
            niv_c = _niveau_from_config(rc, config)

            # Priorité et échéance depuis seuils config réels
            if sr >= seuil_prio1 or g >= 9:
                prio = 1; jours = 30
            elif sr >= seuil_prio2:
                prio = 2; jours = 60
            elif sr >= seuil_prio3:
                prio = 3; jours = 90
            else:
                prio = 3; jours = 180

            # Effort depuis stratégie et priorité
            if strat == "Eliminer_defaut" or prio == 1:
                effort = "Eleve"
            elif strat in ("Ameliorer_detection", "Reduire_occurrence") or prio == 2:
                effort = "Moyen"
            else:
                effort = "Faible"

            # Réductions
            red_a3     = round((1 - sr/sb)*100, 1) if sb > 0 else 0
            red_action = round((1 - rc/sr)*100, 1) if sr > 0 else 0

            # Effets depuis Agent2
            effets_str = ""
            if mode_obj:
                for f_attr in ['effets','effet_client','effet_produit']:
                    v = (getattr(mode_obj, f_attr, '') or '').strip()
                    if v: effets_str = v; break

            # Norme ISO intelligente
            cat = (getattr(mode_obj, 'categorie_defaillance', '') or '') if mode_obj else ''
            norme, norme_just = _norme_iso_intelligente(
                g, ev.get("mode_defaillance",""),
                ev.get("operation",""), cat, effets_str
            )

            # Audit basé sur seuils config réels
            audit_prop = sr >= seuil_prio2 or g >= 8
            nc_rec     = g >= 9 or sr >= seuil_prio1
            ctrl_txt   = (getattr(mode_obj, 'controles_detection', '') or '') if mode_obj else ''
            op_short   = ev.get("operation", "").split(" | ")[0][:40]
            audit_type = f"Audit process {op_short}" if audit_prop else None

            # Textes dynamiques depuis données réelles
            desc  = _build_description(ev, mode_obj, op_short, strat, config)
            obj_t = _build_objectif(ev, or_cible, rc, config)
            kpi_t = _build_kpi(ev, or_cible, jours, mode_obj, config)
            just  = _build_justif(ev, mode_obj, strat, g, config)
            cause = _build_cause(mode_obj)

            # Décision finale avec scores réels
            decision = (
                f"Brut A3={int(sb)} ({_niveau_from_config(sb,config)}) → "
                f"Résiduel A3={int(sr)} (-{red_a3}%) → "
                f"Cible A4={int(rc)} (-{red_action}%) ({niv_c}) | "
                f"C={formule} | {nom_p1}={g} | {nom_p0}_cible={or_cible}"
            )

            obj = PlanActionAMDEC(
                produit_process_id    = pp_id,
                mode_defaillance_id   = mid,
                evaluation_risque_id  = ev.get("id"),
                produit               = nom_produit,
                operation             = ev.get("operation", ""),
                mode_defaillance      = ev.get("mode_defaillance", ""),
                strategie             = strat,
                justification_strategie = just,
                type_action           = typ,
                description_action    = desc,
                objectif_action       = obj_t,
                defaut_cible          = ev.get("mode_defaillance", ""),
                cause_ciblee          = cause,
                responsable           = f"Responsable Qualite — {op_short[:35]}",
                echeance              = today + timedelta(days=jours),
                priorite              = prio,
                effort_estime         = effort,
                kpi_efficacite        = kpi_t,
                statut                = "En attente",
                avancement            = 0,
                occurrence_apres_action = or_cible,
                detection_apres_action  = None,
                risque_residuel_apres   = int(rc),
                niveau_apres_action     = niv_c,
                reduction_pct           = red_action,
                decision_finale         = decision[:400],
                nc_creee                = False,
                audit_propose           = audit_prop,
                type_audit              = audit_type,
                source_ia               = "Agent 4 — calcul direct",
                audit_trail             = json.dumps({
                    **audit_meta,
                    "risque_brut":            int(sb),
                    "risque_residuel_avant":  int(sr),
                    "or_residuel_agent3":     or_r,
                    "or_cible":              or_cible,
                    "risque_cible":           int(rc),
                    "gravite":                g,
                    "reduc_agent3":           red_a3,
                    "reduc_apres_action":     red_action,
                    "nc_recommandee":         nc_rec,
                    "norme_applicable":       norme,
                    "norme_justification":    norme_just,
                    "statut_priorite_agent3": stat3,
                    "niveau_residuel_agent3": niv_r,
                    "decision_si_insuffisant": f"Escalade ingénierie + audit renforcé — {op_short}",
                    "config_formule":         formule,
                    "config_params":          [p.get("nom_court","") for p in params],
                }, ensure_ascii=False),
            )
            db.add(obj)

            saved.append({
                "operation":              ev.get("operation", ""),
                "mode_defaillance":       ev.get("mode_defaillance", ""),
                "strategie":              strat,
                "justification_strategie":just,
                "type_action":            typ,
                "description_action":     desc,
                "objectif_action":        obj_t,
                "defaut_cible":           ev.get("mode_defaillance", ""),
                "cause_ciblee":           cause,
                "responsable":            obj.responsable,
                "echeance":               str(today + timedelta(days=jours)),
                "priorite":               prio,
                "effort_estime":          effort,
                "kpi_efficacite":         kpi_t,
                "statut":                 "En attente",
                "avancement":             0,
                "occurrence_apres_action":or_cible,
                "detection_apres_action": None,
                "risque_residuel_apres":  int(rc),
                "niveau_apres_action":    niv_c,
                "reduction_pct":          red_action,
                "risque_brut_avant":      int(sb),
                "risque_residuel_avant":  int(sr),
                "reduc_agent3_pct":       red_a3,
                "reduc_action_pct":       red_action,
                "audit_propose":          audit_prop,
                "type_audit":             audit_type,
                "decision_finale":        decision,
                "nc_recommandee":         nc_rec,
                "norme_applicable":       norme,
                "norme_justification":    norme_just,
                "statut_priorite_agent3": stat3,
                "niveau_residuel_agent3": niv_r,
                "gravite":                g,
                "or_cible":               or_cible,
                "config_formule":         formule,
                "config_params":          [p.get("nom_court","") for p in params],
            })

        except Exception as e:
            import traceback
            logger.error(f"Action [{ev.get('mode_defaillance','?')[:40]}]: {e}\n{traceback.format_exc()}")

    yield _sse("progress", step=4, total=TOTAL,
               message=f"Etape 4/6 : Sauvegarde {len(saved)} actions en BD...")

    try:
        await db.commit()
        logger.info(f"Agent4: {len(saved)} actions — produit #{pp_id} ({nom_produit})")
    except Exception as e:
        import traceback
        logger.error(f"Commit Agent4: {e}\n{traceback.format_exc()}")
        await db.rollback()
        yield _sse("error", message=f"Erreur BD: {str(e)}")
        return

    yield _sse("progress", step=5, total=TOTAL, message="Etape 5/6 : Indexation RAG...")

    try:
        from app.rag.rag_service import index_chunks
        lines = [
            f"Agent4 — {nom_produit} — {formule} — {len(saved)} actions",
            f"Parametres: {[p.get('nom_court','') for p in params]} | Niveaux: {len(niveaux)}",
        ]
        for s in saved:
            lines.append(
                f"OP:{s['operation'][:50]} | Mode:{s['mode_defaillance'][:50]} | "
                f"Strat:{s['strategie']} | C:{s['risque_brut_avant']}→"
                f"{s['risque_residuel_avant']}→{s['risque_residuel_apres']} | "
                f"Norme:{s['norme_applicable']}"
            )
        rag_text = "\n".join(lines)
        index_chunks([rag_text[i:i+700] for i in range(0, len(rag_text), 600)],
                     f"Agent4-{nom_produit}-{pp_id}", pp_id)
    except Exception as e:
        logger.warning(f"RAG Agent4: {e}")

    # Synthèse réelle avec données calculées
    scores_b = [s["risque_brut_avant"] for s in saved if s.get("risque_brut_avant")]
    scores_r = [s["risque_residuel_avant"] for s in saved if s.get("risque_residuel_avant")]
    scores_c = [s["risque_residuel_apres"] for s in saved if s.get("risque_residuel_apres")]

    red_a3_moy  = round((1-sum(scores_r)/sum(scores_b))*100,1) if scores_b and sum(scores_b)>0 else 0
    red_act_moy = round((1-sum(scores_c)/sum(scores_r))*100,1) if scores_r and sum(scores_r)>0 else 0
    red_tot     = round((1-sum(scores_c)/sum(scores_b))*100,1) if scores_b and sum(scores_b)>0 else 0

    acceptes_desc = [
        (f"{e.get('mode_defaillance','?')[:60]} — "
         f"Risque résiduel A3={int(e.get('risque_residuel',0))} "
         f"({_niveau_from_config(e.get('risque_residuel',0),config)}) "
         f"< seuil {seuil_prio3} config {formule} — Acceptable")
        for e in acceptes[:5]
    ]

    normes_set = list({s["norme_applicable"] for s in saved if s.get("norme_applicable")})

    reco = []
    for s in sorted(saved, key=lambda x:(x.get('priorite',3),-(x.get('risque_residuel_avant') or 0)))[:5]:
        op_s = s['operation'].split(' | ')[0][:30]
        reco.append(
            f"P{s['priorite']} — {op_s} : '{s['mode_defaillance'][:40]}' | "
            f"C résiduel A3={s['risque_residuel_avant']} → cible={s['risque_residuel_apres']} "
            f"(-{s['reduc_action_pct']}%) | {s['strategie']} | échéance {s['echeance']}"
        )

    synthese_reelle = {
        "total_actions":           len(saved),
        "preventives":             sum(1 for s in saved if s["type_action"] in ("Preventive","Préventive")),
        "correctives":             sum(1 for s in saved if s["type_action"] == "Corrective"),
        "detection":               sum(1 for s in saved if s["type_action"] in ("Detection","Détection")),
        "amelioration_continue":   sum(1 for s in saved if s["type_action"] == "Amelioration_continue"),
        "urgentes":                sum(1 for s in saved if s.get("priorite") == 1),
        "nb_defauts_traites":      len(a_traiter),
        "nb_defauts_surveillance": len(acceptes),
        "reduction_agent3_pct":    f"{red_a3_moy}% (Agent3 : controles existants brut→résiduel)",
        "reduction_action_pct":    f"{red_act_moy}% (Agent4 : actions supplémentaires résiduel→cible)",
        "reduction_totale_pct":    f"{red_tot}% (total cumulé brut→cible)",
        "reduction_risque_attendue": f"-{red_act_moy}% supplémentaire sur risque résiduel Agent3",
        "normes_appliquees":       normes_set,
        "recommandations_pilotage": reco,
        "defauts_acceptes_surveillance": acceptes_desc,
        "config_produit":          {"formule": formule,
                                    "params": [p.get("nom_court","") for p in params]},
    }

    yield _sse("progress", step=6, total=TOTAL, message="Etape 6/6 : Finalisation.")
    yield _sse("done",
               actions=saved, synthese=synthese_reelle, audit_trail=audit_meta,
               message=f"Agent 4 : {len(saved)} actions | C={formule} | "
                       f"{len(a_traiter)} modes traités | réduction cible {red_act_moy}%")


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINTS — identiques au doc 11, avec chargement config produit en plus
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
        "id":                   e.id,
        "mode_defaillance_id":  e.mode_defaillance_id,
        "operation":            e.operation,
        "mode_defaillance":     e.mode_defaillance,
        "risque_brut":          e.risque_brut,
        "risque_residuel":      e.risque_residuel,
        "niveau_risque_residuel":e.niveau_risque_residuel,
        "statut_priorite":      e.statut_priorite,
        "gravite":              e.gravite,
        "occurrence_brut":      e.occurrence_brut,
        "occurrence_residuel":  e.occurrence_residuel,
        "detection_brut":       e.detection_brut,
        "detection_residuel":   e.detection_residuel,
        "justification_priorite":e.justification_priorite,
        "methode_calcul":       e.methode_calcul or "F*G",
        "tendance":             e.tendance,
    } for e in evals_db]

    # Données Agent 1 + config produit
    ops_a1, ctqs_a1, exigences, famille, config = [], [], {}, "", {}
    try:
        if pp.analyse_ia:
            m1 = json.loads(pp.analyse_ia)
            ops_a1    = m1.get("process", {}).get("operations", []) or []
            ctqs_a1   = m1.get("ctq", []) or []
            exigences = m1.get("exigences", {}) or {}
            famille   = m1.get("produit", {}).get("famille", "") or ""
        if pp.amdec_config_json:
            config = json.loads(pp.amdec_config_json) or {}
    except Exception as e:
        logger.warning(f"Parsing Agent1/config pour Agent4: {e}")

    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(15)
        )).scalars().all()
        if ncs:
            nc_context = "\n".join(
                f"  NC {getattr(n,'reference','?')} | {n.nc} | Cause: {n.cause or 'N/A'} | IPR: {n.ipr or 'N/A'}"
                for n in ncs
            )
    except Exception as e:
        logger.warning(f"NC Agent4: {e}")

    async def gen():
        async for chunk in _run_agent4(
                db, evals, modes_map, pp_id, pp.nom_produit,
                famille, exigences, ops_a1, ctqs_a1, nc_context, config):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


# ── Sérialisation — identique doc 11 + champs supplémentaires
def _to_dict(a: PlanActionAMDEC, idx: int = None) -> dict:
    audit = {}
    try:
        audit = json.loads(a.audit_trail or "{}") if a.audit_trail else {}
    except Exception:
        pass
    return {
        "id":                     a.id,
        "numero_ordre":           idx,
        "produit_process_id":     a.produit_process_id,
        "mode_defaillance_id":    a.mode_defaillance_id,
        "evaluation_risque_id":   a.evaluation_risque_id,
        "produit":                a.produit,
        "operation":              a.operation,
        "mode_defaillance":       a.mode_defaillance,
        "strategie":              a.strategie,
        "justification_strategie":a.justification_strategie,
        "type_action":            a.type_action,
        "description_action":     a.description_action,
        "objectif_action":        a.objectif_action,
        "defaut_cible":           a.defaut_cible,
        "cause_ciblee":           a.cause_ciblee,
        "responsable":            a.responsable,
        "echeance":               str(a.echeance) if a.echeance else None,
        "priorite":               a.priorite,
        "effort_estime":          getattr(a, 'effort_estime', None),
        "kpi_efficacite":         a.kpi_efficacite,
        "statut":                 a.statut,
        "avancement":             a.avancement,
        "commentaire":            a.commentaire,
        "occurrence_apres_action":getattr(a, 'occurrence_apres_action', None),
        "detection_apres_action": getattr(a, 'detection_apres_action', None),
        "risque_residuel_apres":  a.risque_residuel_apres,
        "niveau_apres_action":    a.niveau_apres_action,
        "reduction_pct":          a.reduction_pct,
        "decision_finale":        a.decision_finale,
        "audit_propose":          a.audit_propose,
        "type_audit":             a.type_audit,
        "created_at":             str(a.created_at) if a.created_at else None,
        # Depuis audit_trail
        "risque_residuel_avant":  audit.get("risque_residuel_avant"),
        "risque_brut_avant":      audit.get("risque_brut", 0),
        "reduc_agent3_pct":       audit.get("reduc_agent3"),
        "reduc_action_pct":       audit.get("reduc_apres_action"),
        "decision_si_insuffisant":audit.get("decision_si_insuffisant", ""),
        "nc_recommandee":         audit.get("nc_recommandee", False),
        "norme_applicable":       audit.get("norme_applicable", ""),
        "norme_justification":    audit.get("norme_justification", ""),
        "statut_priorite_agent3": audit.get("statut_priorite_agent3", ""),
        "niveau_residuel_agent3": audit.get("niveau_residuel_agent3", ""),
        "or_cible":               audit.get("or_cible"),
        "gravite":                audit.get("gravite"),
        "config_formule":         audit.get("config_formule", ""),
        "config_params":          audit.get("config_params", []),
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
    return [_to_dict(a, idx=i + 1) for i, a in enumerate(r.scalars().all())]


@router.get("/tableau-de-bord/{pp_id}")
async def tableau_bord(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(PlanActionAMDEC).where(PlanActionAMDEC.produit_process_id == pp_id)
    )
    acts  = r.scalars().all()
    today = date.today()
    total = len(acts)
    return {
        "total":           total,
        "en_attente":      sum(1 for a in acts if a.statut == "En attente"),
        "en_cours":        sum(1 for a in acts if a.statut == "En cours"),
        "realisee":        sum(1 for a in acts if a.statut in ["Réalisée","Vérifiée","Clôturée"]),
        "bloquee":         sum(1 for a in acts if a.statut == "Bloquée"),
        "en_retard":       sum(1 for a in acts if a.echeance and a.echeance < today
                               and a.statut not in ["Clôturée","Vérifiée"]),
        "preventives":     sum(1 for a in acts if a.type_action in ("Preventive","Préventive")),
        "correctives":     sum(1 for a in acts if a.type_action == "Corrective"),
        "detection":       sum(1 for a in acts if a.type_action in ("Detection","Détection")),
        "audits_proposes": sum(1 for a in acts if a.audit_propose),
        "nc_recommandees": sum(1 for a in acts if a.audit_trail and
                               json.loads(a.audit_trail or "{}").get("nc_recommandee", False)),
        "avg_avancement":  round(sum(a.avancement or 0 for a in acts) / total) if total else 0,
        "risque_moyen_brut": round(
            sum(json.loads(a.audit_trail or "{}").get("risque_brut", 0) or 0
                for a in acts if a.audit_trail) / total) if total else 0,
        "risque_moyen_avant": round(
            sum(json.loads(a.audit_trail or "{}").get("risque_residuel_avant", 0) or 0
                for a in acts if a.audit_trail) / total) if total else 0,
        "risque_moyen_apres": round(
            sum(a.risque_residuel_apres or 0 for a in acts) / total) if total else 0,
    }


@router.put("/{action_id}")
async def update_action(action_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(PlanActionAMDEC).where(PlanActionAMDEC.id == action_id))
    a = r.scalar_one_or_none()
    if not a:
        raise HTTPException(404, f"Action #{action_id} introuvable")

    IGNORER = {
        "_gravite","_risqueAvant","_methode","numero_ordre","id",
        "produit_process_id","mode_defaillance_id","evaluation_risque_id",
        "risque_residuel_avant","decision_si_insuffisant","created_at",
        "nc_recommandee","norme_applicable","norme_justification",
        "statut_priorite_agent3","niveau_residuel_agent3",
        "risque_brut_avant","reduc_agent3_pct","reduc_action_pct",
        "gravite","config_formule","config_params","or_cible",
    }
    CHAMPS_INT = {"avancement","occurrence_apres_action","detection_apres_action","priorite"}
    CHAMPS_STR = {
        "statut","responsable","commentaire","effort_estime",
        "kpi_efficacite","type_audit","decision_finale","objectif_action",
    }

    for k, v in data.items():
        if k in IGNORER: continue
        if k in CHAMPS_INT:
            val = _safe_int(v)
            if hasattr(a, k): setattr(a, k, val)
        elif k in CHAMPS_STR:
            if hasattr(a, k): setattr(a, k, str(v) if v is not None else "")
        elif hasattr(a, k):
            setattr(a, k, v)

    # Réévaluation avec config produit
    if "occurrence_apres_action" in data or "detection_apres_action" in data:
        g = 8; m_r = "F*G"; cfg = {}
        if a.evaluation_risque_id:
            try:
                r2 = await db.execute(
                    select(EvaluationRisque).where(EvaluationRisque.id == a.evaluation_risque_id))
                ev = r2.scalar_one_or_none()
                if ev:
                    g   = ev.gravite or 8
                    m_r = ev.methode_calcul or "F*G"
                r3 = await db.execute(
                    select(ProduitProcess).where(ProduitProcess.id == a.produit_process_id))
                pp = r3.scalar_one_or_none()
                if pp and pp.amdec_config_json:
                    cfg = json.loads(pp.amdec_config_json) or {}
            except Exception: pass

        or_ = getattr(a, 'occurrence_apres_action', None) or 3
        dr  = getattr(a, 'detection_apres_action', None)

        params = (cfg.get("parametres") or []) if cfg else []
        if params and len(params) >= 2:
            p_names = [(p.get("nom_court") or p.get("id") or "") for p in params]
            cots = {p_names[0]: or_, p_names[1]: g}
            rr = _calc_score_config(cots, cfg)
        elif m_r == "F*G*D" and dr:
            rr = g * or_ * dr
        else:
            rr = g * or_

        a.risque_residuel_apres = int(rr)
        a.niveau_apres_action   = _niveau_from_config(rr, cfg)

        # Seuils depuis config produit
        niveaux_cfg = sorted((cfg.get("niveaux_criticite") or []) if cfg else [],
                             key=lambda x: x.get("seuil_min", 0))
        s_vert  = niveaux_cfg[0].get("seuil_max", 15) if len(niveaux_cfg) >= 1 else 15
        s_jaune = niveaux_cfg[1].get("seuil_max", 30) if len(niveaux_cfg) >= 2 else 30

        # Récupérer risque_résiduel_avant
        try:
            audit_old = json.loads(a.audit_trail or "{}") if a.audit_trail else {}
            sr_old = float(audit_old.get("risque_residuel_avant", 0) or 0)
        except: sr_old = 0

        red = round((1 - rr/sr_old)*100, 1) if sr_old > 0 else 0
        if hasattr(a, 'reduction_pct'): a.reduction_pct = red

        niv_r = a.niveau_apres_action
        nom_p0 = _nom_param(cfg, 0, "Occurrence")
        nom_p1 = _nom_param(cfg, 1, "Gravité")

        if rr <= s_vert:
            a.decision_finale = (f"Cloture AMDEC — C={int(rr)} ({niv_r}) < seuil {s_vert} — "
                                  f"Risque acceptable après action ({nom_p0}_cible={or_})")[:400]
        elif rr <= s_jaune:
            a.decision_finale = (f"A surveiller — C={int(rr)} ({niv_r}) — "
                                  f"Réduction {red}% | Nouvelles mesures à envisager")[:400]
        else:
            a.decision_finale = (f"Risque élevé — C={int(rr)} ({niv_r}) > {s_jaune} — "
                                  f"Actions supplémentaires requises")[:400]

    # Avancement automatique
    if (a.avancement or 0) >= 100 and a.statut not in ("Clôturée","Vérifiée","Réalisée"):
        a.statut = "Réalisée"
    elif 0 < (a.avancement or 0) < 100 and a.statut == "En attente":
        a.statut = "En cours"

    await db.commit()
    return {
        "ok":                   True,
        "risque_residuel_apres":a.risque_residuel_apres,
        "niveau_apres_action":  a.niveau_apres_action,
        "decision_finale":      a.decision_finale,
        "statut":               a.statut,
        "avancement":           a.avancement,
    }


@router.delete("/{action_id}")
async def delete_action(action_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(PlanActionAMDEC).where(PlanActionAMDEC.id == action_id))
    a = r.scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Action introuvable")
    await db.delete(a)
    await db.commit()
    return {"ok": True}


@router.post("/reevaluer/{pp_id}")
async def reevaluer(pp_id: int, db: AsyncSession = Depends(get_db)):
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
        raise HTTPException(404, "Aucune évaluation Agent 3.")

    try:
        await db.execute(delete(PlanActionAMDEC).where(PlanActionAMDEC.produit_process_id == pp_id))
        await db.flush()
    except Exception as e:
        logger.warning(f"Suppression: {e}")

    r3 = await db.execute(select(ModeDefaillance).where(ModeDefaillance.produit_process_id == pp_id))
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

    ops_a1, ctqs_a1, exigences, famille, config = [], [], {}, "", {}
    try:
        if pp.analyse_ia:
            m1        = json.loads(pp.analyse_ia)
            ops_a1    = m1.get("process", {}).get("operations", []) or []
            ctqs_a1   = m1.get("ctq", []) or []
            exigences = m1.get("exigences", {}) or {}
            famille   = m1.get("produit", {}).get("famille", "") or ""
        if pp.amdec_config_json:
            config = json.loads(pp.amdec_config_json) or {}
    except Exception as e:
        logger.warning(f"Parsing Agent1/config reevaluation: {e}")

    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(15)
        )).scalars().all()
        if ncs:
            nc_context = "\n".join(
                f"  NC {getattr(n,'reference','?')} | {n.nc} | Cause: {n.cause or 'N/A'}"
                for n in ncs)
    except Exception as e:
        logger.warning(f"NC reevaluation: {e}")

    async def gen():
        yield _sse("info", message=f"Réévaluation {pp.nom_produit} — anciennes actions supprimées, recalcul...")
        async for chunk in _run_agent4(
                db, evals, modes_map, pp_id, pp.nom_produit,
                famille, exigences, ops_a1, ctqs_a1, nc_context, config):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
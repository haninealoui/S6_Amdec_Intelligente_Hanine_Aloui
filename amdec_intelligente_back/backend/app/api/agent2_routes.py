import json
import logging
from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, delete, text
from collections import defaultdict
import math
from app.db.database import get_db
from app.models.all_models import ModeDefaillance, ProduitProcess, NonConformite
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent2", tags=["Agent2"])
settings = get_settings()


# ════════════════════════════════════════════════════════════════════════
# CONFIG AMDEC — lire depuis le produit (identique Agent 1)
# ════════════════════════════════════════════════════════════════════════

async def _get_config_produit(db: AsyncSession, pp: ProduitProcess) -> dict:
    """Lit la config AMDEC propre à CE produit."""
    try:
        if pp.amdec_config_json:
            cfg = json.loads(pp.amdec_config_json)
            if cfg and cfg.get("parametres") and cfg.get("formule"):
                return cfg
    except Exception:
        pass
    # Fallback: table amdec_config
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


def _calc_criticite(cotations: dict, config: dict):
    """Calcule la criticité selon la formule du produit.
    Stratégie: essaie nom_court puis id comme clé de cotations.
    La formule utilise TOUJOURS nom_court comme variable (ex: F*G, F*G*D).
    """
    formule = config.get("formule", "") or "F*G"
    params  = config.get("parametres", [])

    # Fallback simple si pas de config
    if not params:
        f = _safe_float(cotations.get("F") or cotations.get("frequence", 5))
        g = _safe_float(cotations.get("G") or cotations.get("gravite", 8))
        return f * g

    try:
        vals = {}
        for p in params:
            pname = p.get("nom_court", "") or p.get("id", "")
            pid   = p.get("id", "") or pname
            # Chercher la valeur: nom_court > id > nom_court.lower() > "frequence"/"gravite"
            v = (cotations.get(pname) if pname else None)
            if v is None and pid != pname: v = cotations.get(pid)
            if v is None: v = cotations.get(pname.lower())
            # Fallback sémantique pour les noms conventionnels
            if v is None:
                if pname in ("F", "f", "Fréquence", "Frequence"): v = cotations.get("frequence")
                elif pname in ("G", "g", "Gravité", "Gravite"):   v = cotations.get("gravite")
                elif pname in ("D", "d", "Détection", "Detection"): v = cotations.get("detection")
            if v is None:
                # Pas de valeur → utiliser fallback produit
                raise ValueError(f"No value for param {pname}")
            vals[pname] = float(v)

        if len(vals) == len(params):
            return round(float(eval(formule, {"__builtins__": {}, "math": math}, vals)), 2)
    except Exception:
        pass

    # Fallback final: produit des valeurs disponibles (exclure C, C_r etc.)
    param_names = {p.get("nom_court","") for p in params} | {p.get("id","") for p in params}
    raw_vals = [float(v) for k, v in cotations.items()
                if v is not None and k in param_names and not str(k).endswith("_r")]
    if raw_vals:
        return round(math.prod(raw_vals), 2)
    # Dernier recours: F*G
    f = _safe_float(cotations.get("F") or cotations.get("frequence", 5))
    g = _safe_float(cotations.get("G") or cotations.get("gravite", 8))
    return f * g


def _safe_float(v, default=0.0) -> float:
    try: return float(v) if v is not None else default
    except: return default


def _niveau_criticite(crit: float, config: dict) -> str:
    """Retourne le niveau de criticité selon les seuils configurés."""
    niveaux = config.get("niveaux_criticite", [])
    if niveaux:
        for n in sorted(niveaux, key=lambda x: x.get("seuil_min", 0), reverse=True):
            if crit >= n.get("seuil_min", 0):
                return n.get("label", "")
        return niveaux[-1].get("label", "Faible") if niveaux else "Faible"
    # Seuils par défaut F*G
    if crit > 50:   return "Rouge"
    if crit > 30:   return "Orange"
    if crit > 15:   return "Jaune"
    return "Vert"


def _build_system_prompt(config: dict) -> str:
    """Prompt système dynamique basé sur la config AMDEC du produit."""
    params   = config.get("parametres", [])
    formule  = config.get("formule", "F*G")
    niveaux  = config.get("niveaux_criticite", [])

    # Décrire les paramètres réels
    if params:
        params_desc = "\n".join(
            f"  - {p['nom_court']} ({p.get('nom_long', p['nom_court'])}) : "
            f"de {p.get('min', 1)} à {p.get('max', 10)}"
            for p in params
        )
        formule_desc = formule
    else:
        params_desc = "  - F (Fréquence) : 1 à 10\n  - G (Gravité) : 1 à 10"
        formule_desc = "F*G"

    if niveaux:
        niveaux_desc = " | ".join(
            f"{n.get('label', '?')} ({n.get('seuil_min', 0)}-{n.get('seuil_max', '+')})"
            for n in sorted(niveaux, key=lambda x: x.get("seuil_min", 0))
        )
    else:
        niveaux_desc = "Vert (0-15) | Jaune (16-30) | Orange (31-50) | Rouge (>50)"

    return f"""Tu es un expert AMDEC Processus ISO 9001:2015 spécialisé en analyse de défaillances industrielles.

MISSION ABSOLUE : Générer une analyse AMDEC EXHAUSTIVE et PRÉCISE basée UNIQUEMENT sur les données réelles du produit fourni.

═══════════════════════════════════════════════════
MÉTHODE DE CALCUL CONFIGURÉE POUR CE PRODUIT
═══════════════════════════════════════════════════
Paramètres de cotation :
{params_desc}
Formule de criticité : C = {formule_desc}
Niveaux de criticité : {niveaux_desc}

IMPORTANT : Utilise EXACTEMENT ces paramètres et cette formule. Jamais F×G par défaut si la formule est différente.

═══════════════════════════════════════════════════
RÈGLES D'ANALYSE (OBLIGATOIRES)
═══════════════════════════════════════════════════

1. DONNÉES RÉELLES UNIQUEMENT — Jamais de placeholders comme "Cause precise equipement"
   ✓ BON : "Dérive de la température du four de refusion au-delà de ±10°C"
   ✗ MAUVAIS : "Cause precise machine"

2. CHAQUE DÉFAUT DOIT ÊTRE SPÉCIFIQUE au produit et à l'opération fournie
   ✓ BON : "Court-circuit entre pads BGA suite à excès de pâte à braser"
   ✗ MAUVAIS : "Description precise et standardisee"

3. CAUSES 6M = causes RÉELLES identifiées pour CE produit/opération
   ✗ JAMAIS vide, ✗ JAMAIS générique

4. EFFETS = conséquences RÉELLES (produit, client, entreprise, conformité)
   - Inclure les normes applicables si mentionnées (IPC, ISO, IEC...)

5. COTATIONS = valeurs JUSTIFIÉES selon les données fournies
   - Baser sur : historique NC, incidents, fréquence réelle, gravité documentée
   - Respecter l'intervalle défini : {
       ', '.join(f"{p['nom_court']}={p.get('min',1)}-{p.get('max',10)}" for p in params)
       if params else 'F=1-10, G=1-10'
   }

6. ACTIONS = actions CONCRÈTES et RÉALISABLES pour CE défaut précis

7. MINIMUM 2-3 défauts par opération, couvrant différents types de défaillance

TYPE DEFAUT : Fonctionnel / Dimensionnel / Esthétique / Performance / Sécurité / Process / Réglementaire
CATEGORIE : Critique (arrêt production/sécurité) / Majeure (réclamation client) / Mineure (inconfort)

POUR AMDEC IMPORTÉE (si données AMDEC brutes fournies) :
  - Reprends CHAQUE mode de défaillance de l'AMDEC importée
  - Conserve les cotations F/G/C EXACTES du fichier
  - Complète les causes 6M manquantes
  - Enrichis avec actions supplémentaires si nécessaire
  - Génère TOUS les modes fournis (ne pas en ignorer)

Retourne UNIQUEMENT un JSON valide, aucun texte avant ou après."""


def _build_json_format(config: dict) -> str:
    """Format JSON simplifié et robuste pour le LLM."""
    params  = config.get("parametres", [])
    formule = config.get("formule", "F*G")

    # Cotations initiales
    if params:
        cot_init = "\n".join(
            '      "' + p["nom_court"] + '": ' + str((p.get("min",1) + p.get("max",10))//2) + ','
            for p in params
        )
        cot_res = "\n".join(
            '      "' + p["nom_court"] + '_r": ' + str(p.get("min",1)) + ','
            for p in params
        )
        crit_label = formule + " initial"
        crit_r_label = formule + " avec valeurs residuelles"
    else:
        cot_init = '      "frequence": 5,\n      "gravite": 8,'
        cot_res  = '      "frequence_residuelle": 2,\n      "gravite_residuelle": 7,'
        crit_label = "F*G"
        crit_r_label = "F_r*G_r"

    lines = [
        '{',
        '  "defauts": [',
        '    {',
        '      "operation": "Nom exact de l operation issue des donnees Agent 1",',
        '      "operation_numero": 1,',
        '      "ctq_liee": "CTQ concernee ou N/A",',
        '      "defaut": "Description PRECISE et SPECIFIQUE — jamais un placeholder",',
        '      "type_defaut": "Fonctionnel|Dimensionnel|Performance|Securite|Process",',
        '      "categorie": "Critique|Majeure|Mineure",',
        '      "effets": {',
        '        "produit": "Consequence REELLE sur le produit",',
        '        "client": "Impact REEL client",',
        '        "entreprise": "Impact REEL entreprise",',
        '        "conformite": "Norme impactee si applicable"',
        '      },',
        '      "causes_6m": {',
        '        "main_oeuvre": "Cause operateur REELLE ou vide",',
        '        "machine": "Cause equipement REELLE ou vide",',
        '        "methode": "Cause procedure REELLE ou vide",',
        '        "matiere": "Cause matiere REELLE ou vide",',
        '        "milieu": "Cause environnement REELLE ou vide",',
        '        "mesure": "Cause controle REELLE ou vide"',
        '      },',
        '      "controles_existants": {',
        '        "preventifs": ["controle preventif identifie"],',
        '        "detectifs": ["controle detectif identifie"],',
        '        "couverture": "OK|partielle|absente",',
        '        "trous": "trou de couverture si applicable"',
        '      },',
        cot_init,
        '      "criticite": ' + '0' + ',  // calculer: ' + crit_label,
        '      "niveau_criticite": "niveau selon seuils configures",',
        cot_res,
        '      "criticite_residuelle": ' + '0' + ',  // calculer: ' + crit_r_label,
        '      "niveau_criticite_residuelle": "niveau residuel",',
        '      "actions_correctives": ["Action CONCRETE specifique a CE defaut"],',
        '      "actions_preventives": ["Action preventive recommandee"],',
        '      "responsable": "Service ou role responsable",',
        '      "delai": "Delai realiste",',
        '      "justification_cotation": "Pourquoi ces valeurs selon les donnees"',
        '    }',
        '  ],',
        '  "audit_trail": {',
        '    "sources": ["Agent 1", "NC PostgreSQL"],',
        '    "hypotheses": [],',
        '    "doublons_supprimes": 0',
        '  },',
        '  "synthese": {',
        '    "total_defauts": 0,',
        '    "par_niveau": {},',
        '    "criticite_max": 0,',
        '    "criticite_moyenne": 0,',
        '    "operations_a_risque": [],',
        '    "recommandations_prioritaires": []',
        '  }',
        '}',
    ]
    return "\n".join(lines)



# ════════════════════════════════════════════════════════════════════════
# UTILITAIRES
# ════════════════════════════════════════════════════════════════════════

def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


def _parse_json(raw: str) -> dict:
    c = raw.strip()
    for tag in ["```json", "```"]:
        if tag in c:
            parts = c.split(tag)
            c = parts[1].split("```")[0].strip() if len(parts) > 1 else c
            break
    try:
        return json.loads(c)
    except Exception:
        try:
            s, e = c.find("{"), c.rfind("}") + 1
            if s >= 0 and e > s:
                return json.loads(c[s:e])
        except Exception:
            pass
    return {"defauts": [], "synthese": {}, "audit_trail": {}}


def _safe_json_list(val):
    if not val: return "[]"
    if isinstance(val, list): return json.dumps(val, ensure_ascii=False)
    if isinstance(val, str): return val
    return "[]"


# ════════════════════════════════════════════════════════════════════════
# PIPELINE AGENT 2 — dynamique, basé sur config produit
# ════════════════════════════════════════════════════════════════════════

async def _run_agent2(
    db: AsyncSession,
    model_a1: dict,
    nom_produit: str,
    pp_id: int,
    config: dict,
    force_reeval: bool = False,
):
    """
    Pipeline Agent 2 — analyse AMDEC dynamique basée sur la config AMDEC du produit.
    config : dict issu de pp.amdec_config_json (paramètres, formule, niveaux)
    """
    params  = config.get("parametres", [])
    formule = config.get("formule", "F*G")

    # ── Suppression anciens modes si force_reeval
    if force_reeval:
        try:
            await db.execute(delete(ModeDefaillance).where(ModeDefaillance.produit_process_id == pp_id))
            await db.flush()
            yield _sse("info", message="Anciens modes supprimés — relance depuis modèle Agent 1 mis à jour...")
        except Exception as e:
            logger.warning(f"Suppression modes: {e}")

    yield _sse("progress", step=1, total=6, message="Étape 1 : Collecte données NC terrain...")

    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(15)
        )).scalars().all()
        if ncs:
            nc_context = "\n".join(
                f"- NC:{n.nc} | Processus:{n.processus or 'N/A'} | Opération:{n.operation or 'N/A'} | "
                f"Cause:{n.cause or 'N/A'} | Effet:{n.effet or 'N/A'} | IPR:{n.ipr or '?'}"
                for n in ncs
            )
    except Exception:
        pass

    # ── Données Agent 1 réelles
    ops         = model_a1.get("process", {}).get("operations", [])
    ctqs        = model_a1.get("ctq", [])
    matrice     = model_a1.get("matrice_op_ctq", {})
    historique  = model_a1.get("historique", {})
    exigences   = model_a1.get("exigences", {})
    ressources  = model_a1.get("ressources", {})
    lacunes     = model_a1.get("lacunes_detectees", [])
    zones_risque= model_a1.get("zones_risque", [])
    # Pour AMDEC importée : utiliser les lignes brutes
    lignes_amdec_brutes = model_a1.get("lignes_amdec_brutes", [])
    amdec_importee = model_a1.get("amdec_importee", False)

    # Pour AMDEC importée: utiliser les lignes brutes comme opérations
    if amdec_importee and lignes_amdec_brutes:
        # Reconstruire ops depuis les lignes AMDEC importées
        ops_from_import = {}
        for l in lignes_amdec_brutes:
            op_nom = l.get("operation", "").strip()
            if not op_nom: continue
            if op_nom not in ops_from_import:
                ops_from_import[op_nom] = {
                    "id": f"OP-{len(ops_from_import)+1:02d}",
                    "nom": op_nom,
                    "modes_amdec": [],
                    "causes_connues": [],
                    "effets_observes": [],
                    "actions_correctives": [],
                    "equipements": [],
                    "controles_detectifs": [],
                    "controles_preventifs": [],
                }
            ops_from_import[op_nom]["modes_amdec"].append({
                "mode": l.get("mode_defaillance", ""),
                "effets": l.get("effets", ""),
                "causes": l.get("causes", ""),
                "F": l.get("F"), "G": l.get("G"), "C": l.get("C"),
                "F_r": l.get("F_r"), "G_r": l.get("G_r"), "C_r": l.get("C_r"),
                "actions": l.get("actions", ""),
                "statut": l.get("statut", ""),
            })
            if l.get("causes"): ops_from_import[op_nom]["causes_connues"].append(l["causes"][:100])
            if l.get("effets"): ops_from_import[op_nom]["effets_observes"].append(l["effets"][:100])
            if l.get("actions"): ops_from_import[op_nom]["actions_correctives"].append(l["actions"][:100])
        if ops_from_import:
            ops = list(ops_from_import.values())

    # Initialiser les variables de résultat (toujours définies dans toutes les branches)
    defauts_directs = []
    result_direct   = {"defauts": [], "audit_trail": {}, "synthese": {}}

    yield _sse("progress", step=2, total=6,
               message=f"Étape 2 : Préparation analyse — {len(ops)} opérations, {len(ctqs)} CTQ...")

    # ── Contexte historique enrichi
    hist_ctx = ""
    if historique:
        for field, label in [
            ("nc_historiques", "NC HISTORIQUES"), ("incidents", "INCIDENTS"),
            ("tendances", "TENDANCES"), ("audits", "AUDITS"),
            ("reclamations", "RECLAMATIONS")
        ]:
            items = historique.get(field, [])
            if items:
                hist_ctx += f"\n{label} :\n" + "\n".join(f"  - {i}" for i in items[:6])

    # ── Contexte exigences
    exig_ctx = ""
    for field, label in [
        ("normatives", "NORMES"), ("client", "EXIGENCES CLIENT"), ("securite", "SÉCURITÉ")
    ]:
        items = exigences.get(field, [])
        if items:
            exig_ctx += f"\n{label} : {', '.join(str(i) for i in items[:5])}"

    # ── Lacunes identifiées par Agent 1
    lacunes_ctx = ""
    if lacunes:
        lacunes_ctx = "\nLACUNES AGENT 1 (zones à risque prioritaires) :\n"
        lacunes_ctx += "\n".join(f"  - {l.get('type','?')} : {l.get('detail','?')}" for l in lacunes[:8])

    # ── Construire le prompt utilisateur ultra-détaillé
    # Pour AMDEC importée : inclure les lignes brutes comme contexte
    amdec_import_ctx = ""
    if amdec_importee and lignes_amdec_brutes:
        amdec_import_ctx = f"\n{'='*60}\nAMDEC EXISTANTE IMPORTÉE — {len(lignes_amdec_brutes)} LIGNES RÉELLES :\n{'='*60}\n"
        amdec_import_ctx += "Ces données sont RÉELLES et proviennent directement du fichier AMDEC client.\n"
        amdec_import_ctx += "Enrichis-les avec des causes 6M précises et des actions supplémentaires.\n\n"
        for l in lignes_amdec_brutes[:25]:
            amdec_import_ctx += (
                f"N°{l.get('num','?')} | OP : {l.get('operation','')} | "
                f"MODE : {l.get('mode_defaillance','')}\n"
                f"  Effets  : {l.get('effets','—')[:120]}\n"
                f"  Causes  : {l.get('causes','—')[:120]}\n"
                f"  Cotations : F={l.get('F','?')} G={l.get('G','?')} C={l.get('C','?')} "
                f"→ Résiduelles : F'={l.get('F_r','?')} G'={l.get('G_r','?')} C'={l.get('C_r','?')}\n"
                f"  Actions : {l.get('actions','—')[:150]}\n"
                f"  Statut  : {l.get('statut','—')}\n\n"
            )

    # ── Config en clair dans le prompt
    config_ctx = f"""
{'='*60}
CONFIGURATION AMDEC DE CE PRODUIT (à utiliser EXACTEMENT)
{'='*60}
Méthode de calcul : C = {formule}
Paramètres :{chr(10).join(f"  - {p['nom_court']} ({p.get('nom_long',p['nom_court'])}) : {p.get('min',1)} à {p.get('max',10)}" for p in params) if params else "  F (1-10), G (1-10) — formule F*G"}
Niveaux de criticité :{chr(10).join(f"  - {n.get('label','?')} : {n.get('seuil_min',0)} à {n.get('seuil_max','∞')}" for n in sorted(config.get('niveaux_criticite',[]), key=lambda x: x.get('seuil_min',0))) if config.get('niveaux_criticite') else "  Vert ≤15 | Jaune 16-30 | Orange 31-50 | Rouge >50"}
"""

    prompt = f"""{'='*60}
PRODUIT À ANALYSER : {nom_produit}
{'='*60}
{config_ctx}
{'='*60}
OPÉRATIONS DU PROCESS (Agent 1) :
{'='*60}
{json.dumps(ops, ensure_ascii=False, indent=2)[:4000]}

{'='*60}
CTQ — CARACTÉRISTIQUES CRITIQUES (Agent 1) :
{'='*60}
{json.dumps(ctqs, ensure_ascii=False, indent=2)[:1500]}

{'='*60}
MATRICE OPÉRATION ↔ CTQ :
{'='*60}
{json.dumps(matrice, ensure_ascii=False)[:800]}
"""

    if exig_ctx:
        prompt += f"\n{'='*60}\nEXIGENCES ET NORMES :\n{'='*60}{exig_ctx}\n"

    if hist_ctx:
        prompt += f"\n{'='*60}\nHISTORIQUE PRODUIT (données réelles) :\n{'='*60}{hist_ctx}\n"

    if lacunes_ctx:
        prompt += lacunes_ctx

    if nc_context:
        prompt += f"\n{'='*60}\nNC TERRAIN (base de données réelle) :\n{'='*60}\n{nc_context}\n"

    if amdec_import_ctx:
        prompt += amdec_import_ctx

    if force_reeval:
        prompt += "\n⚠️ RÉÉVALUATION : Modèle Agent 1 mis à jour. Analyse complète et actualisée requise.\n"

    if amdec_importee and lignes_amdec_brutes:
        prompt += f"""
{'='*60}
INSTRUCTIONS SPÉCIFIQUES AMDEC IMPORTÉE :
{'='*60}
- Les {len(lignes_amdec_brutes)} modes de défaillance ci-dessus sont RÉELS (extraits du fichier client)
- Reprends CHAQUE mode avec ses cotations EXACTES (F, G, C, F', G', C')
- Complète les causes 6M manquantes en t'appuyant sur le contexte de l'opération
- Enrichis les actions avec des recommandations supplémentaires
- Conserve les valeurs de cotation exactes du fichier source
- MINIMUM : couvre au moins 80% des modes importés
"""
    prompt += f"""
{'='*60}
INSTRUCTIONS FINALES :
{'='*60}
- Génère 2-4 défauts RÉELS et SPÉCIFIQUES par opération
- Utilise les données concrètes fournies ci-dessus
- Les cotations doivent être justifiées et conformes à la config produit : C = {formule}
- Respecte les intervalles des paramètres : {", ".join(f"{p['nom_court']}={p.get('min',1)}-{p.get('max',10)}" for p in params) if params else "F=1-10, G=1-10"}
- Ne reproduis JAMAIS de valeurs génériques ou placeholders

FORMAT JSON :
{_build_json_format(config)}

JSON UNIQUEMENT."""


    # ── BYPASS LLM pour AMDEC importée — direct conversion des données brutes (rapide et fiable)
    if amdec_importee and lignes_amdec_brutes:
        yield _sse("progress", step=3, total=6,
                   message=f"AMDEC importée — Conversion directe de {len(lignes_amdec_brutes)} modes (sans LLM)...")
        
        # Convertir les lignes brutes directement en défauts Agent 2
        defauts_directs = []

        # ── Dictionnaires sémantiques 6M — classification française industrielle
        MACHINE_KW  = ['machine','four','pick','buse','convoyeur','capteur','press','outil',
                       'équipement','calibr','maintenance','alimentation','robot','laser','vis',
                       'vague','thermocouple','buses','pompe','sertissage','lubrification']
        METHODE_KW  = ['procédure','instruction','bom','paramètr','profil thermique','programme',
                       'plan de contrôle','absence de plan','absence de procédure','splice',
                       'check-list','gestion','mal maintenu','sans vérification','non validé',
                       'paramétrage','réglage','méthode','codification','allocation','fifo',
                       'durée de vie','mal réglé','mal paramétré','absence de contrôle',
                       'gabarit',
                       'détrompeur',
                       'non documenté',
                       'non formalisé',
                       'sans instruction',
                       'procédure absente']
        MAIN_KW     = ['opérateur','formation','manuel','fatigue','erreur humain','personnel',
                       'compétence','non habilité','non formé','rotation','recyclage','saisie',
                       'picking par ressemblance','comptage manuel','technique opérateur',
                       'instruction illustrée',
                       'manque de formation',
                       'cadence',
                       'répétitif',
                       'non qualifié']
        MATIERE_KW  = ['flux','soudure','fil de soudure','conditionnement','msl','viscosité',
                       'humidité flux','emballage esd','fournisseur','certificat','lot',
                       'référence similaire','aspect identique','composant fragile',
                       'stock','approvisionnement','composant','matière','alliage',
                       'pâte à braser','bande','bobine','substrat','pcb']
        MILIEU_KW   = ['humidité ambiante','esd','lumière uv','éclairage','vibration',
                       'environnement','atmosphère','contamination','température ambiante',
                       'conditions de stockage','uv directe','antistatique','poussière',
                       'température du fer','température de soudure','température four',
                       'poste de travail','luminosité','lux']
        MESURE_KW   = ['aoi','inspection','détection','couverture','plan de contrôle',
                       'critère','test ict','test fonctionnel','mesure thermique',
                       'absence de vérification','contrôle visuel','scan code-barres',
                       'marquage',
                       'lisibilité',
                       'visible',
                       'non détecté',
                       'non calibr',
                       'habilitation']

        def classify_6m(cause_text: str) -> str:
            """Classifie une cause dans une catégorie 6M."""
            cl = cause_text.lower()
            # Matière avant Machine pour "fournisseur non qualifié" etc.
            if any(k in cl for k in MATIERE_KW):  return "matiere"
            if any(k in cl for k in MACHINE_KW):  return "machine"
            if any(k in cl for k in MAIN_KW):     return "main_oeuvre"
            if any(k in cl for k in MESURE_KW):   return "mesure"
            if any(k in cl for k in MILIEU_KW):   return "milieu"
            if any(k in cl for k in METHODE_KW):  return "methode"
            return "methode"  # défaut le plus fréquent

        def deduce_type(mode: str, op: str) -> str:
            m, o = mode.lower(), op.lower()
            if any(k in m for k in ["incendie","court-circuit","électrostatique","sécurité","explosion","tension","risque"]): return "Sécurité"
            if any(k in m for k in ["norme","iso","iatf","ipc","certification","réglementaire","conformité réglementaire"]): return "Réglementaire"
            if any(k in m for k in ["décalage","tolérance","dimension","cote","mesure","précision","positionnement"]): return "Dimensionnel"
            if any(k in m for k in ["esthétique","aspect","visuel","tache","rayure","apparence"]): return "Esthétique"
            if any(k in m for k in ["rendement","vitesse","productivité","performance"]): return "Performance"
            if any(k in o for k in ["soudage","insertion","montage","réception","préparation","emballage","stockage","contrôle"]): return "Process"
            return "Fonctionnel"

        def deduce_ctq(mode: str, op: str, effets: str) -> str:
            m = mode.lower(); o = op.lower(); e = effets.lower()
            if any(k in m+o for k in ["soudure","soudage","cold joint","pont","refusion","vague"]): return "Qualité soudure (IPC-A-610)"
            if any(k in m for k in ["référence","composant","mélange","conforme reçu","contrefaçon"]): return "Conformité composants / BOM"
            if any(k in m+o for k in ["esd","antistatique","électrostatique"]): return "Protection ESD"
            if any(k in m for k in ["thermique","profil","température","délamination"]): return "Profil thermique refusion"
            if any(k in m+o for k in ["emballage","stockage","expédition","transport"]): return "Conformité emballage / expédition"
            if any(k in m+o for k in ["test","fonctionnel","ict","fct","couverture"]): return "Couverture test fonctionnel"
            if any(k in m+o for k in ["insertion","polarité","orientation","position"]): return "Qualité insertion composants"
            if any(k in m for k in ["fausse","rejet","faux positif","acceptation"]): return "Fiabilité contrôle AOI"
            if any(k in m for k in ["étiquette","traçabilité","enregistrement"]): return "Traçabilité / Étiquetage"
            if any(k in m for k in ["rupture","stock","quantité","manquant"]): return "Gestion stocks / approvisionnements"
            return "Qualité process"

        def deduce_categorie(G_val, C_val, mode: str) -> str:
            g = float(G_val or 0); c = float(C_val or 0)
            m = mode.lower()
            if g >= 9 or c > 50 or any(k in m for k in ["incendie","détruit","irréparable","rappel lot"]): return "Critique"
            if g >= 6 or c > 20: return "Majeure"
            return "Mineure"

        for l in lignes_amdec_brutes:
            op         = l.get("operation", "").strip().replace("\n", " ").replace(" | ", " / ")
            mode       = l.get("mode_defaillance", "").strip().replace("\n", " ").replace(" | ", " — ")
            effets_raw = l.get("effets", "").replace("\n", " | ")
            causes_raw = l.get("causes", "").replace("\n", " | ")
            actions_raw= l.get("actions", "").replace("\n", " | ")

            # Effets structurés (jusqu'à 4 niveaux)
            effets_parts = [e.strip() for e in effets_raw.split("|") if e.strip()]

            # Causes → 6M classification
            cause_parts = [c.strip() for c in causes_raw.split("|") if c.strip()]
            c_main = c_machine = c_methode = c_matiere = c_milieu = c_mesure = []
            buckets = {"main_oeuvre":[], "machine":[], "methode":[], "matiere":[], "milieu":[], "mesure":[]}
            for cause in cause_parts:
                cat = classify_6m(cause)
                buckets[cat].append(cause)
            c_main    = " | ".join(buckets["main_oeuvre"][:2])
            c_machine = " | ".join(buckets["machine"][:2])
            c_methode = " | ".join(buckets["methode"][:2])
            c_matiere = " | ".join(buckets["matiere"][:2])
            c_milieu  = " | ".join(buckets["milieu"][:2])
            c_mesure  = " | ".join(buckets["mesure"][:2])
            # Post-traitement: assurer couverture maximale des causes
            # Répartir les causes non classifiées dans les catégories vides
            all_classified = set()
            for bl in buckets.values():
                all_classified.update(bl)
            unclassified = [c for c in cause_parts if c not in all_classified]
            
            # Distribuer les non-classifiées dans les buckets vides en priorité
            empty_buckets = [k for k in ["methode","machine","main_oeuvre","matiere","milieu","mesure"] 
                             if not buckets[k]]
            for i, c in enumerate(unclassified[:len(empty_buckets)]):
                buckets[empty_buckets[i]].append(c)
            
            # Rebuild from updated buckets
            c_main    = " | ".join(buckets["main_oeuvre"][:2])
            c_machine = " | ".join(buckets["machine"][:2])
            c_methode = " | ".join(buckets["methode"][:2])
            c_matiere = " | ".join(buckets["matiere"][:2])
            c_milieu  = " | ".join(buckets["milieu"][:2])
            c_mesure  = " | ".join(buckets["mesure"][:2])

            # Inférence intelligente pour les slots 6M encore vides
            # en se basant sur le contexte du mode et de l'opération
            mode_ctx = f"{mode} {op}".lower()
            actions_ctx = actions_raw.lower()

            if not c_main:
                if any(k in mode_ctx for k in ['manuel','picking','comptage','assemblage','montage','opér']):
                    c_main = "Opérateur concerné par cette tâche manuelle"
                elif any(k in actions_ctx for k in ['formation','opérateur','personnel','habilitation']):
                    c_main = "Compétence opérateur à renforcer (action identifiée)"
                elif any(k in mode_ctx for k in ['erreur','oubli','confusion','mauvais']):
                    c_main = "Erreur humaine potentielle sur cette opération"

            if not c_machine:
                if any(k in mode_ctx for k in ['machine','équipement','pick','four','capteur','vague','press','convoyeur']):
                    c_machine = "Équipement impliqué dans cette opération"
                elif any(k in actions_ctx for k in ['machine','maintenance','calibration','réglage','équipement']):
                    c_machine = "Équipement à maîtriser selon les actions préventives"
                elif any(k in op_l for k in ['insertion','soudage','assemblage']):
                    c_machine = "Équipement de production de l'opération"

            if not c_methode:
                if any(k in mode_ctx for k in ['procédure','instruction','plan','bom','absence','paramètre']):
                    c_methode = "Méthode/procédure à formaliser pour cette opération"
                elif any(k in actions_ctx for k in ['procédure','instruction','plan','document','bom']):
                    c_methode = "Méthode identifiée dans les actions correctives"
                else:
                    c_methode = f"Méthode opératoire à maîtriser — {op.split(' | ')[0][:50]}"

            if not c_milieu:
                if any(k in mode_ctx for k in ['esd','humidité','température','stockage','environnement','lumière']):
                    c_milieu = "Conditions environnementales impactant ce mode"
                elif any(k in op_l for k in ['stockage','réception','emballage']):
                    c_milieu = "Conditions de stockage et d'environnement"
                elif any(k in mode_ctx for k in ['dégrad','contamina']):
                    c_milieu = "Environnement de travail susceptible d'aggraver le défaut"

            if not c_mesure:
                if any(k in mode_ctx for k in ['détect','contrôle','test','mesure','aoi','non détect']):
                    c_mesure = "Système de détection/mesure insuffisant pour ce mode"
                elif any(k in actions_ctx for k in ['aoi','inspection','test','contrôle','scan','mesure']):
                    c_mesure = "Contrôle à mettre en place selon les actions correctives"
                elif any(k in mode_ctx for k in ['fausse','incorrect']):
                    c_mesure = "Risque de non-détection à ce stade du process"

            # Si toutes vides → répartir équitablement
            if not any([c_main, c_machine, c_methode, c_matiere, c_milieu, c_mesure]) and cause_parts:
                c_methode = cause_parts[0] if len(cause_parts) > 0 else ""
                c_machine = cause_parts[1] if len(cause_parts) > 1 else ""
                c_main    = cause_parts[2] if len(cause_parts) > 2 else ""
                c_matiere = cause_parts[3] if len(cause_parts) > 3 else ""
                c_milieu  = cause_parts[4] if len(cause_parts) > 4 else ""
                c_mesure  = cause_parts[5] if len(cause_parts) > 5 else ""

            # Cotations du fichier
            F_val  = l.get("F");  G_val  = l.get("G");  C_val  = l.get("C")
            Fr_val = l.get("F_r"); Gr_val = l.get("G_r"); Cr_val = l.get("C_r")

            # Calcul criticité avec la config du produit (formule exacte)
            if F_val and G_val and params:
                cots = {params[i]["nom_court"]: float(v) for i, v in enumerate([F_val, G_val]) if i < len(params)}
                crit_calc = _calc_criticite(cots, config)
            else:
                crit_calc = float(C_val or 0)

            # Criticité résiduelle
            if Fr_val and Gr_val and params:
                cots_r = {params[i]["nom_court"]: float(v) for i, v in enumerate([Fr_val, Gr_val]) if i < len(params)}
                crit_r_calc = _calc_criticite(cots_r, config)
            else:
                crit_r_calc = float(Cr_val or 0)

            niv_init  = _niveau_criticite(float(C_val or crit_calc), config)
            niv_res   = _niveau_criticite(crit_r_calc, config)

            # Champs déduits intelligemment
            type_ded   = deduce_type(mode, op)
            cat_ded    = deduce_categorie(G_val, C_val, mode)
            ctq_ded    = deduce_ctq(mode, op, effets_raw)

            # Actions → split préventif / détectif / correctif
            actions_parts = [a.strip().lstrip("•").strip()
                             for a in actions_raw.split("|") if a.strip() and len(a.strip()) > 5]
            preventifs_list = [a for a in actions_parts if any(k in a.lower() for k in
                ["procédure","plan","formation","instaurer","créer","définir","établir","mise en place","qualification","installer","audit"])]
            detectifs_list  = [a for a in actions_parts if any(k in a.lower() for k in
                ["aoi","inspection","test","contrôl","scan","vérif","mesure","check","détect","calibr"])]
            correctifs_list = [a for a in actions_parts if a not in preventifs_list and a not in detectifs_list]

            couverture = "OK" if (preventifs_list and detectifs_list) else "partielle" if (preventifs_list or detectifs_list) else "absente"
            controle_det_str = " | ".join(detectifs_list[:2]) if detectifs_list else ""
            statut_amdec = l.get("statut", "")
            responsable_str = l.get("responsable", "").replace("\n", ", ")
            delai_str = l.get("delai", "")

            defauts_directs.append({
                "operation":        op,
                "operation_numero": l.get("num", 0),
                "ctq_liee":         ctq_ded,
                "defaut":           mode,
                "type_defaut":      type_ded,
                "categorie":        cat_ded,
                "effets": {
                    "produit":    effets_parts[0] if len(effets_parts) > 0 else "",
                    "client":     effets_parts[1] if len(effets_parts) > 1 else "",
                    "entreprise": effets_parts[2] if len(effets_parts) > 2 else "",
                    "conformite": effets_parts[3] if len(effets_parts) > 3 else "",
                },
                "causes_6m": {
                    "main_oeuvre": c_main,
                    "machine":     c_machine,
                    "methode":     c_methode,
                    "matiere":     c_matiere,
                    "milieu":      c_milieu,
                    "mesure":      c_mesure,
                },
                "controles_existants": {
                    "preventifs": preventifs_list[:3],
                    "detectifs":  detectifs_list[:2],
                    "couverture": couverture,
                    "trous":      f"Renforcer contrôle {type_ded.lower()} — {niv_init}" if couverture != "OK" else "",
                },
                "frequence":              F_val,
                "gravite":                G_val,
                "criticite":              int(float(C_val or crit_calc)),
                "niveau_criticite":       niv_init,
                "frequence_residuelle":   Fr_val,
                "gravite_residuelle":     Gr_val,
                "criticite_residuelle":   int(float(Cr_val or crit_r_calc)) if (Cr_val or crit_r_calc) else None,
                "niveau_criticite_residuelle": niv_res,
                "actions_correctives":    (correctifs_list + preventifs_list)[:4],
                "actions_preventives":    preventifs_list[:3],
                "responsable":            responsable_str,
                "delai":                  delai_str,
                "statut_amdec":           statut_amdec,
                "justification_cotation": (
                    f"Cotations issues du fichier AMDEC. "
                    f"F={F_val} × G={G_val} = C={C_val} ({niv_init}). "
                    f"Après contrôles: F'={Fr_val} × G'={Gr_val} = C'={Cr_val} ({niv_res}). "
                    f"Statut: {statut_amdec}. Responsable: {responsable_str}."
                ),
                "_controle_det_str":      controle_det_str,
            })

        goto_save = True
    else:
        goto_save = False
        full_response = ""

    if not goto_save:
        # ── BLOC LLM (uniquement pour produits non-importés)
        full_response = ""
        try:
            async with httpx.AsyncClient(timeout=480) as client:
                async with client.stream(
                    "POST",
                    f"{settings.ollama_base_url}/api/chat",
                    json={
                        "model": settings.ollama_model,
                        "messages": [
                            {"role": "system", "content": _build_system_prompt(config)},
                            {"role": "user",   "content": prompt}
                        ],
                        "stream": True,
                        "options": {
                            "temperature": 0.05,  # Très bas → réponses rapides et cohérentes
                            "num_predict": 2500,  # Réduit: ~4min → ~3min max
                            "num_ctx":     8192,
                            "top_p":       0.85,
                            "repeat_penalty": 1.1,
                        }
                    }
                ) as resp:
                    count = 0
                    async for line in resp.aiter_lines():
                        if not line: continue
                        try:
                            chunk = json.loads(line)
                            full_response += chunk.get("message", {}).get("content", "")
                            count += 1
                            if count % 200 == 0:
                                yield _sse("progress", step=3, total=6,
                                           message=f"Analyse en cours... ({len(full_response)} car.)")
                            if chunk.get("done"): break
                        except Exception:
                            continue
        except Exception as e:
            yield _sse("error", message=f"Erreur LLM Ollama: {str(e)}")
            return

    # Initialisation obligatoire avant if/else (Python scoping)
    defauts = []
    result  = {}

    if not goto_save:
        yield _sse("progress", step=4, total=6, message="Étape 4 : Structuration et déduplication...")
        result  = _parse_json(full_response)
        defauts = result.get("defauts", [])
        if not defauts:
            yield _sse("error", message="Aucun défaut généré. Vérifiez la modélisation Agent 1.")
            return
    else:
        # goto_save=True → defauts_directs et result_direct définis plus haut
        defauts = defauts_directs
        result  = result_direct
        yield _sse("progress", step=4, total=6,
                   message=f"Étape 4 : {len(defauts)} modes AMDEC convertis directement (sans LLM)...")

    # Dédupliquer
    seen, unique = set(), []
    for d in defauts:
        key = (str(d.get("operation", ""))[:60], str(d.get("defaut", ""))[:60])
        if key not in seen:
            seen.add(key)
            unique.append(d)
    doublons = len(defauts) - len(unique)
    defauts  = unique

    sources = [f"Agent 1 — {nom_produit}", "NC PostgreSQL"]
    if hist_ctx:   sources.append("Historique produit")
    if amdec_importee: sources.append("AMDEC importée — conversion directe")

    audit = result.get("audit_trail", {
        "sources": sources, "hypotheses": [], "doublons_supprimes": doublons, "version": "2.0"
    }) if result else {
        "sources": sources, "hypotheses": [], "doublons_supprimes": doublons, "version": "direct"
    }
    audit["doublons_supprimes"] = doublons
    audit["config_utilisee"]    = {
        "formule": formule,
        "nb_parametres": len(params),
        "parametres": [p["nom_court"] for p in params],
    }

    yield _sse("progress", step=5, total=6, message=f"Étape 5 : Sauvegarde {len(defauts)} défauts...")

    # Calculer niveaux de criticité selon la config du produit
    niveaux_labels = [n.get("label", "") for n in sorted(
        config.get("niveaux_criticite", []), key=lambda x: x.get("seuil_min", 0)
    )] or ["Vert", "Jaune", "Orange", "Rouge"]

    for d in defauts:
        try:
            # ── Extraire les cotations depuis le défaut
            # Pour AMDEC importée: d a "frequence"=F_val, "gravite"=G_val, "criticite"=C_val (Excel)
            cotations   = {}
            cotations_r = {}

            if params:
                for p in params:
                    pname = p.get("nom_court", "") or p.get("id", "")
                    mn = int(p.get("min", 1))
                    mx = int(p.get("max", 10))
                    # Chercher la valeur: nom_court > id > frequence/gravite/detection fallback
                    v = d.get(pname)
                    if v is None: v = d.get(p.get("id",""))
                    if v is None: v = d.get(pname.lower())
                    if v is None:
                        if pname in ("F","f"): v = d.get("frequence")
                        elif pname in ("G","g"): v = d.get("gravite")
                        elif pname in ("D","d"): v = d.get("detection")
                    cotations[pname] = max(mn, min(mx, int(float(str(v))))) if v is not None else (mn + mx) // 2

                    # Résiduelle
                    vr = d.get(f"{pname}_r") or d.get(f"{pname.lower()}_r")
                    if vr is None:
                        if pname in ("F","f"): vr = d.get("frequence_residuelle")
                        elif pname in ("G","g"): vr = d.get("gravite_residuelle")
                    cotations_r[pname] = max(mn, min(mx, int(float(str(vr))))) if vr is not None else max(mn, int(cotations[pname] * 0.6))
            else:
                fv = _safe_float(d.get("frequence", 5))
                gv = _safe_float(d.get("gravite", 8))
                cotations   = {"F": int(fv), "G": int(gv)}
                cotations_r = {"F": max(1, int(d.get("frequence_residuelle") or fv * 0.6)),
                               "G": max(1, int(d.get("gravite_residuelle") or gv))}

            # Calcul criticité avec formule du produit
            crit   = _calc_criticite(cotations, config)
            crit_r = _calc_criticite(cotations_r, config)

            # PRIORITÉ: pour AMDEC importée, utiliser les valeurs Excel si disponibles
            excel_crit  = d.get("criticite")
            excel_critr = d.get("criticite_residuelle")
            if excel_crit is not None:
                try: crit = float(excel_crit)
                except: pass
            if excel_critr is not None:
                try: crit_r = float(excel_critr)
                except: pass

            niv   = _niveau_criticite(crit, config)
            niv_r = _niveau_criticite(crit_r, config)

            # Valeurs scalaires pour colonnes frequence/gravite (1er et 2e param)
            param_names = [p.get("nom_court","") or p.get("id","") for p in params] if params else ["F","G"]
            f_val = int(cotations.get(param_names[0], cotations.get("F", d.get("frequence", 5))))
            g_val = int(cotations.get(param_names[1] if len(param_names)>1 else param_names[0], cotations.get("G", d.get("gravite", 8))))
            f_r   = int(cotations_r.get(param_names[0], cotations_r.get("F", 2)))
            g_r   = int(cotations_r.get(param_names[1] if len(param_names)>1 else param_names[0], cotations_r.get("G", g_val)))

            effets = d.get("effets", {})
            c6m    = d.get("causes_6m", {})
            ctrl   = d.get("controles_existants", {})

            effets_json = json.dumps({
                "produit":    str(effets.get("produit", "")) if isinstance(effets, dict) else "",
                "client":     str(effets.get("client", ""))     if isinstance(effets, dict) else "",
                "entreprise": str(effets.get("entreprise", "")) if isinstance(effets, dict) else "",
                "conformite": str(effets.get("conformite", "")) if isinstance(effets, dict) else "",
            }, ensure_ascii=False)

            # Stocker toutes les cotations en JSON
            cotations_json = json.dumps({**cotations, "C": crit, **{f"{k}_r": v for k,v in cotations_r.items()}, "C_r": crit_r}, ensure_ascii=False)

            det_list  = ctrl.get("detectifs",  []) if isinstance(ctrl, dict) else []
            prev_list = ctrl.get("preventifs", []) if isinstance(ctrl, dict) else []
            controle_det  = d.get("_controle_det_str") or (" | ".join(str(x) for x in det_list[:2]) if det_list else "")
            controle_prev = " | ".join(str(x) for x in prev_list[:2]) if prev_list else ""

            db.add(ModeDefaillance(
                produit_process_id    = pp_id,
                produit               = nom_produit,
                operation             = str(d.get("operation", "")),
                operation_numero      = d.get("operation_numero"),
                ctq                   = str(d.get("ctq_liee", "")),
                mode_defaillance      = str(d.get("defaut", "")),
                type_defaillance      = str(d.get("type_defaut", "")),
                categorie_defaillance = str(d.get("categorie", "")),
                effets                = effets_json,
                causes                = str(c6m) if c6m else "",
                cause_main_oeuvre     = str(c6m.get("main_oeuvre", "")) if isinstance(c6m, dict) else "",
                cause_machine         = str(c6m.get("machine", ""))     if isinstance(c6m, dict) else "",
                cause_methode         = str(c6m.get("methode", ""))     if isinstance(c6m, dict) else "",
                cause_matiere         = str(c6m.get("matiere", ""))     if isinstance(c6m, dict) else "",
                cause_milieu          = str(c6m.get("milieu", ""))      if isinstance(c6m, dict) else "",
                cause_mesure          = str(c6m.get("mesure", ""))      if isinstance(c6m, dict) else "",
                cotations_json        = cotations_json,
                frequence             = f_val,
                gravite               = g_val,
                criticite             = int(d.get("criticite") or crit),  # Excel value takes priority
                niveau_criticite      = niv,
                frequence_residuelle  = f_r,
                gravite_residuelle    = g_r,
                criticite_residuelle  = int(d.get("criticite_residuelle") or crit_r or 0),
                controles_detection   = controle_det,
                couverture_controle   = str(ctrl.get("couverture", "partielle")) if isinstance(ctrl, dict) else "partielle",
                actions_correctives   = _safe_json_list(d.get("actions_correctives", [])),
                actions_preventives   = _safe_json_list(d.get("actions_preventives", [])),
                responsable_action    = str(d.get("responsable", "")),
                delai_action          = str(d.get("delai", "")),
                statut_validation     = "a_valider",
                source_donnees        = ", ".join(sources),
                commentaire_ia        = json.dumps({
                    **audit,
                    "justification_cotation": d.get("justification_cotation", ""),
                    "cotations_detail": {**cotations, "C": crit},
                    "cotations_residuelles": {**cotations_r, "C_r": crit_r},
                }, ensure_ascii=False),
            ))
        except Exception as e:
            logger.error(f"Sauvegarde défaut: {e}")

    try:
        await db.commit()
        try:
            from app.rag.rag_service import index_chunks
            rag_text = f"AMDEC {nom_produit} — Analyse Agent 2:\n"
            for d in defauts:
                rag_text += (
                    f"Op:{d.get('operation','')} | Mode:{d.get('defaut','')} | "
                    f"Causes:{d.get('causes_6m',{})} | Effets:{d.get('effets',{})}\n"
                )
            chunks = [rag_text[i:i+700] for i in range(0, len(rag_text), 600)]
            index_chunks(chunks, f"Agent2-{nom_produit}-{pp_id}", pp_id)
        except Exception as e:
            logger.warning(f"RAG Agent2: {e}")
    except Exception as e:
        logger.error(f"Commit Agent2: {e}")

    # Synthèse dynamique
    synthese_result = result.get("synthese", {})
    par_niveau = defaultdict(int)
    for d_saved in defauts:
        nv = _niveau_criticite(_calc_criticite(
            {p["nom_court"]: d_saved.get(p["nom_court"], 5) for p in params} if params else {"F": d_saved.get("frequence",5), "G": d_saved.get("gravite",8)},
            config
        ), config)
        par_niveau[nv] += 1

    yield _sse("progress", step=6, total=6, message="Terminé.")
    yield _sse("done",
               defauts=defauts,
               synthese={**synthese_result, "par_niveau": dict(par_niveau)},
               audit_trail=audit,
               config={"formule": formule, "params": params, "niveaux": config.get("niveaux_criticite", [])},
               message=f"Agent 2 : {len(defauts)} défauts analysés et sauvegardés")


# ════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ════════════════════════════════════════════════════════════════════════

@router.post("/stream")
async def agent2_stream(
    agent1_id: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    if not agent1_id.strip():
        raise HTTPException(400, "agent1_id obligatoire")
    try:
        pp_id = int(agent1_id)
    except ValueError:
        raise HTTPException(400, "agent1_id invalide")

    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Modélisation #{pp_id} introuvable")

    model = json.loads(pp.analyse_ia) if pp.analyse_ia else {}
    if not model.get("process", {}).get("operations"):
        raise HTTPException(400, "Modélisation Agent 1 sans opérations. Relancez l'Agent 1.")

    # Lire la config AMDEC du produit
    config = await _get_config_produit(db, pp)

    async def gen():
        async for chunk in _run_agent2(db, model, pp.nom_produit, pp_id, config, force_reeval=False):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.post("/reevaluer/{pp_id}")
async def reevaluer(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Produit #{pp_id} introuvable")

    model = json.loads(pp.analyse_ia) if pp.analyse_ia else {}
    if not model.get("process", {}).get("operations"):
        raise HTTPException(400, "Modèle Agent 1 sans opérations. Relancez l'Agent 1 d'abord.")

    config = await _get_config_produit(db, pp)

    async def gen():
        async for chunk in _run_agent2(db, model, pp.nom_produit, pp_id, config, force_reeval=True):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/config/{pp_id}")
async def get_config_agent2(pp_id: int, db: AsyncSession = Depends(get_db)):
    """Retourne la config AMDEC du produit — utilisée par Agent2.jsx pour affichage dynamique."""
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, "Produit introuvable")
    config = await _get_config_produit(db, pp)
    return {"config": config, "pp_id": pp_id, "nom_produit": pp.nom_produit}


@router.get("/")
async def list_modes(db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(ModeDefaillance)
        .order_by(ModeDefaillance.produit_process_id.asc(), ModeDefaillance.criticite.desc())
        .limit(500)
    )
    result = []
    for m in r.scalars().all():
        effets = {}
        try: effets = json.loads(m.effets or "{}")
        except Exception: pass
        cotations = {}
        try: cotations = json.loads(m.cotations_json or "{}")
        except Exception: pass
        result.append({
            "id": m.id,
            "produit_process_id": m.produit_process_id,
            "produit": m.produit,
            "operation": m.operation,
            "operation_numero": m.operation_numero,
            "ctq": m.ctq,
            "mode_defaillance": m.mode_defaillance,
            "type_defaillance": m.type_defaillance,
            "categorie_defaillance": m.categorie_defaillance,
            "effets": m.effets,
            "effet_produit":     effets.get("produit", ""),
            "effet_client":      effets.get("client", ""),
            "effet_entreprise":  effets.get("entreprise", ""),
            "effet_conformite":  effets.get("conformite", ""),
            "cause_main_oeuvre": m.cause_main_oeuvre,
            "cause_machine":     m.cause_machine,
            "cause_methode":     m.cause_methode,
            "cause_matiere":     m.cause_matiere,
            "cause_milieu":      m.cause_milieu,
            "cause_mesure":      m.cause_mesure,
            "frequence":         m.frequence,
            "gravite":           m.gravite,
            "criticite":         m.criticite,
            "niveau_criticite":  m.niveau_criticite,
            "frequence_residuelle": m.frequence_residuelle,
            "gravite_residuelle":   m.gravite_residuelle,
            "criticite_residuelle": m.criticite_residuelle,
            "cotations_json":    m.cotations_json,
            "cotations":         cotations,
            "controles_detection": m.controles_detection,
            "couverture_controle": m.couverture_controle,
            "actions_correctives": m.actions_correctives,
            "actions_preventives": m.actions_preventives,
            "responsable_action":  m.responsable_action,
            "delai_action":        m.delai_action,
            "statut_validation":   m.statut_validation,
            "source_donnees":      m.source_donnees,
        })
    return result


@router.get("/par-produit/{pp_id}")
async def modes_par_produit(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(ModeDefaillance)
        .where(ModeDefaillance.produit_process_id == pp_id)
        .order_by(ModeDefaillance.criticite.desc())
    )
    result = []
    for m in r.scalars().all():
        effets = {}
        try: effets = json.loads(m.effets or "{}")
        except Exception: pass
        cotations = {}
        try: cotations = json.loads(m.cotations_json or "{}")
        except Exception: pass
        result.append({
            "id": m.id,
            "operation": m.operation,
            "operation_numero": m.operation_numero,
            "ctq": m.ctq,
            "mode_defaillance": m.mode_defaillance,
            "type_defaillance": m.type_defaillance,
            "categorie_defaillance": m.categorie_defaillance,
            "effets": m.effets,
            "effet_produit":     effets.get("produit", ""),
            "effet_client":      effets.get("client", ""),
            "effet_entreprise":  effets.get("entreprise", ""),
            "effet_conformite":  effets.get("conformite", ""),
            "cause_main_oeuvre": m.cause_main_oeuvre,
            "cause_machine":     m.cause_machine,
            "cause_methode":     m.cause_methode,
            "cause_matiere":     m.cause_matiere,
            "cause_milieu":      m.cause_milieu,
            "cause_mesure":      m.cause_mesure,
            "frequence":         m.frequence,
            "gravite":           m.gravite,
            "criticite":         m.criticite,
            "niveau_criticite":  m.niveau_criticite,
            "frequence_residuelle": m.frequence_residuelle,
            "gravite_residuelle":   m.gravite_residuelle,
            "criticite_residuelle": m.criticite_residuelle,
            "cotations_json":    m.cotations_json,
            "cotations":         cotations,
            "controles_detection": m.controles_detection,
            "couverture_controle": m.couverture_controle,
            "actions_correctives": m.actions_correctives,
            "actions_preventives": m.actions_preventives,
            "responsable_action":  m.responsable_action,
            "delai_action":        m.delai_action,
            "statut_validation":   m.statut_validation,
        })
    return result


@router.get("/dashboard-synthese")
async def dashboard_synthese(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance))
    modes = r.scalars().all()
    par_op = defaultdict(list)
    for m in modes:
        key = f"{m.operation_numero or 0:04d}|{m.operation}"
        par_op[key].append(m)

    result = []
    for op_key, ms in sorted(par_op.items()):
        crits    = [m.criticite for m in ms if m.criticite]
        crit_res = [m.criticite_residuelle for m in ms if m.criticite_residuelle]
        reduc = None
        if crits and crit_res:
            moy   = sum(crits) / len(crits)
            moy_r = sum(crit_res) / len(crit_res)
            reduc = f"{round((1 - moy_r / moy) * 100)}%" if moy > 0 else None
        result.append({
            "operation":         ms[0].operation,
            "operation_numero":  ms[0].operation_numero,
            "produit":           ms[0].produit,
            "nb_modes":          len(ms),
            "criticite_max":     max(crits) if crits else 0,
            "criticite_moyenne": round(sum(crits) / len(crits), 1) if crits else 0,
            "nb_rouge":          sum(1 for m in ms if m.niveau_criticite == "Rouge"),
            "nb_orange":         sum(1 for m in ms if m.niveau_criticite == "Orange"),
            "nb_jaune":          sum(1 for m in ms if m.niveau_criticite == "Jaune"),
            "nb_vert":           sum(1 for m in ms if m.niveau_criticite == "Vert"),
            "nb_critiques":      sum(1 for m in ms if (m.criticite or 0) > 50),
            "criticite_res_max": max(crit_res) if crit_res else None,
            "criticite_res_moy": round(sum(crit_res) / len(crit_res), 1) if crit_res else None,
            "reduction_risque":  reduc,
        })
    return result


@router.put("/{mode_id}/valider")
async def valider_mode(mode_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance).where(ModeDefaillance.id == mode_id))
    m = r.scalar_one_or_none()
    if not m:
        raise HTTPException(404, "Introuvable")
    m.statut_validation = "valide"
    await db.commit()
    return {"ok": True, "message": "Mode validé. Il sera inclus dans l'évaluation Agent 3."}


@router.put("/{mode_id}")
async def update_mode(mode_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance).where(ModeDefaillance.id == mode_id))
    m = r.scalar_one_or_none()
    if not m:
        raise HTTPException(404, "Introuvable")

    # Mise à jour des champs autorisés
    ALLOWED = {
        "frequence", "gravite", "frequence_residuelle", "gravite_residuelle",
        "niveau_criticite", "statut_validation", "responsable_action", "delai_action",
        "cause_machine", "cause_methode", "cause_main_oeuvre", "cause_matiere",
        "cause_milieu", "cause_mesure", "cotations_json",
        "type_defaillance", "categorie_defaillance", "ctq",
        "controles_detection", "actions_correctives", "actions_preventives",
    }
    for k, v in data.items():
        if k in ALLOWED and hasattr(m, k):
            setattr(m, k, v)

    # Si cotations_json mis à jour → recalculer criticité
    if "cotations_json" in data:
        try:
            cotations = json.loads(data["cotations_json"])
            # Récupérer la config du produit
            r2 = await db.execute(select(ProduitProcess).where(ProduitProcess.id == m.produit_process_id))
            pp = r2.scalar_one_or_none()
            if pp:
                cfg = await _get_config_produit(db, pp)
                crit = _calc_criticite(cotations, cfg)
                m.criticite       = int(crit)
                m.niveau_criticite = _niveau_criticite(crit, cfg)
        except Exception as e:
            logger.warning(f"Recalcul criticite: {e}")
    elif "frequence" in data or "gravite" in data:
        # Fallback F*G
        f = int(data.get("frequence") or m.frequence or 5)
        g = int(data.get("gravite")   or m.gravite   or 8)
        crit = f * g
        m.criticite = crit
        m.niveau_criticite = (
            "Rouge" if crit > 50 else "Orange" if crit > 30 else "Jaune" if crit > 15 else "Vert"
        )

    await db.commit()
    return {"ok": True, "criticite": m.criticite, "niveau": m.niveau_criticite}


@router.delete("/{mode_id}")
async def delete_mode(mode_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance).where(ModeDefaillance.id == mode_id))
    m = r.scalar_one_or_none()
    if not m:
        raise HTTPException(404, "Introuvable")
    await db.delete(m)
    await db.commit()
    return {"ok": True}
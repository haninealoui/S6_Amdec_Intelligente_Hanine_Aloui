import json
import logging
import tempfile
import os
from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional
from app.db.database import get_db
from app.models.all_models import ProduitProcess, NonConformite
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent1", tags=["Agent1"])
settings = get_settings()

SUPPORTED_EXTENSIONS = {"pdf", "txt", "csv", "json", "docx", "doc", "xlsx", "xls"}

# ─────────────────────────────────────────────────────────────
# SYSTEM PROMPT
# ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """Tu es un expert AMDEC ISO 9001:2015 en modélisation Produit-Process industriel.

RÈGLE 1 — EXTRACTION COMPLÈTE ET PRÉCISE:
Extrais EXACTEMENT ce qui est dans les données, mot pour mot.
Si les données ont 5 étapes dans une opération → tu retournes les 5 étapes complètes, pas un résumé.
Si une valeur et son unité sont mentionnées → extrais les deux ensemble.

RÈGLE 2 — RAISONNEMENT INTELLIGENT POUR CHAMPS MANQUANTS:
Quand une information n'est pas explicitement écrite, RAISONNE depuis le contexte:
- Type de produit → détermine les risques typiques
- Opération connue → détermine les causes et effets probables
- Secteur (médical, industriel, alimentaire) → détermine les normes et exigences habituelles
Formule la déduction clairement en français, sans "(déduit)" ni abréviations.
Exemple: au lieu de "Non spécifié" → écris "Défaillance capteur pouvant entraîner une erreur de mesure"
JAMAIS écrire "Non spécifié", "Information non disponible", "N/A".

RÈGLE 3 — CTQ CORRECTES ET DISTINCTES:
Une CTQ est une CARACTÉRISTIQUE MESURABLE du produit final avec valeur numérique et unité.
Chaque CTQ doit être DIFFÉRENTE des autres et mesurer quelque chose de distinct.
critique=true si: impacte la sécurité patient/opérateur, exigence réglementaire, ou défaillance grave.
critique=false si: qualité esthétique, performance secondaire, non liée à la sécurité.

RÈGLE 4 — LIAISON CTQ ↔ OPÉRATIONS PRÉCISE:
Chaque opération impacte les CTQ qu'elle influence DIRECTEMENT.
Si OP-01 traite le débit → ctq_impactees: ["CTQ-01"] seulement si CTQ-01 = débit.
Si OP-02 traite la pression → ctq_impactees: ["CTQ-02"] seulement si CTQ-02 = pression.
Ne pas mettre toutes les CTQ pour toutes les opérations.

RÈGLE 5 — SÉPARATION STRICTE DES CATÉGORIES:
NORMES (ex: ISO 9001, NF EN 13485, IEC 60601): vont dans exigences.normatives UNIQUEMENT.
NC (non-conformités): sont des défauts/écarts constatés, vont dans historique.nc_historiques.
INCIDENTS: pannes/arrêts/accidents, vont dans historique.incidents.
Ne jamais mettre une norme dans nc_historiques ni un incident dans les normes.

RÈGLE 6 — FORMAT LISIBLE:
Dates: format DD/MM/YYYY lisible.
Descriptions: phrases complètes en français, pas de dict Python, pas de clés techniques.
Incidents: "Date - Description de l'incident" (ex: "15/12/2021 - Arrêt soudain pendant perfusion")
NC: "Code - Description" (ex: "NC-001 - Dérive du capteur de pression au-delà des limites")
Fréquence: "1 fois par semaine", "2 fois par mois" — jamais de fraction "1/6".

RÈGLE 7 — ZONES À RISQUE PRÉCISES:
Identifie des zones à risque SPÉCIFIQUES et CONCRÈTES basées sur les données.
Exemple: "Capteur de pression sans redondance sur OP-02 — risque de dérive non détectée"
Pas de généralités vagues comme "risques potentiels".

Retourne UNIQUEMENT un JSON valide, sans markdown, sans texte avant ou après."""


JSON_SCHEMA = """{
  "produit": {
    "nom": "<nom exact>",
    "famille": "<famille: Dispositif médical / Machine-outil / Équipement industriel / Système automatisé / autre>",
    "description": "<description complète extraite>",
    "variantes": ["<variante si mentionnée>"],
    "fonctions": ["<fonction principale extraite>"]
  },
  "exigences": {
    "client": ["<exigence client extraite ou déduite du contexte>"],
    "normatives": ["<norme complète: ex NF EN 13485:2019 - Dispositifs médicaux, IEC 60601-1 - Équipements électromédicaux>"],
    "reglementaires": ["<réglementation extraite ou déduite selon le secteur>"],
    "securite": ["<exigence sécurité extraite ou déduite du contexte>"]
  },
  "ctq": [
    {
      "id": "CTQ-01",
      "designation": "<caractéristique MESURABLE — ex: Débit de perfusion, Pression d'alimentation>",
      "specification": "<valeur numérique + tolérance — ex: 10 ml/h +/- 5%>",
      "unite": "<unité réelle — ex: ml/h, mmHg, bar, °C, mm, %>",
      "critique": "<true si sécurité/vie/réglementation, false si qualité secondaire>"
    }
  ],
  "process": {
    "operations": [
      {
        "id": "OP-01",
        "nom": "<nom exact de l opération>",
        "description": "<description COMPLÈTE copiée mot pour mot — toutes les étapes détaillées>",
        "equipements": ["<équipement extrait ou déduit de cette opération>"],
        "parametres_cles": ["<Nom: valeur unité — ex: Débit: 10 ml/h, Température: 37°C>"],
        "controles_preventifs": ["<contrôle préventif extrait ou déduit pour cette opération>"],
        "controles_detectifs": ["<contrôle détectif extrait ou déduit>"],
        "ctq_impactees": ["<id CTQ directement influencée par CETTE opération spécifique>"],
        "documents": ["<document associé extrait ou déduit>"],
        "causes_connues": ["<cause réelle extraite OU déduite logiquement depuis le type d opération>"],
        "effets_observes": ["<effet réel extrait OU déduit depuis les données de l opération>"],
        "frequence_panne": "<texte lisible: 1 fois par semaine, Rarement, 2 fois par mois>",
        "temps_retour_panne": "<texte lisible: 2 heures, 30 minutes, 4 heures>",
        "actions_correctives": ["<action corrective extraite ou déduite pour cette opération>"],
        "actions_preventives": ["<action préventive extraite ou déduite>"],
        "reclamations_clients": ["<réclamation extraite ou déduite depuis les NC et incidents>"]
      }
    ]
  },
  "historique": {
    "audits": [{"date": "<JJ/MM/AAAA>", "resultat": "<résultat exact>", "observations": "<observations exactes>"}],
    "incidents": ["<JJ/MM/AAAA - Description complète de l incident en texte lisible>"],
    "nc_historiques": ["<Code NC - Description complète de la non-conformité>"],
    "tendances": ["<tendance concrète identifiée depuis les données — ex: Augmentation des pannes capteur au-delà de 6 mois d utilisation>"]
  },
  "matrice_op_ctq": {
    "<id opération>": ["<id CTQ directement impactée — cohérent avec ctq_impactees de l opération>"]
  },
  "zones_risque": ["<zone à risque SPÉCIFIQUE: opération + CTQ + conséquence — ex: OP-02 sans contrôle détectif sur CTQ-02 — risque de surdosage non détecté>"],
  "synthese": "<résumé factuel 3-5 phrases basé sur les données analysées>"
}"""


# ─────────────────────────────────────────────────────────────
# PROMPTS 2 PASSES
# ─────────────────────────────────────────────────────────────

def _prompt_pass1(context: str) -> str:
    return (
        "PASSE 1 — EXTRACTION BRUTE ET CLASSIFICATION\n\n"
        "Analyse ces données industrielles et extrais TOUT en séparant STRICTEMENT les catégories.\n\n"
        "EXTRAIS ET CLASSE:\n\n"
        "A. PRODUIT:\n"
        "   - Nom exact, famille (Dispositif médical? Machine-outil? Équipement industriel?)\n"
        "   - Fonctions, variantes, description complète\n\n"
        "B. CTQ MESURABLES UNIQUEMENT (caractéristiques avec valeur numérique + unité):\n"
        "   - Ex valide: 'Débit: 10 ml/h +/-5%', 'Pression: 100 mmHg +/-10%'\n"
        "   - Ex INVALIDE: 'Surdosage patient' (effet), 'Arrêt machine' (incident)\n"
        "   - Pour chaque CTQ: est-elle critique pour la sécurité? (oui/non avec justification)\n\n"
        "C. OPÉRATIONS (extraire TOUTES avec description COMPLÈTE mot pour mot):\n"
        "   - Pour chaque opération: quelles CTQ elle influence DIRECTEMENT\n"
        "   - Équipements, paramètres avec valeurs, contrôles\n"
        "   - Causes probables, effets probables, fréquence panne si mentionnée\n\n"
        "D. NORMES (ISO, IEC, NF EN, EN...): liste séparée avec numéro complet\n"
        "   ATTENTION: les normes NE SONT PAS des NC\n\n"
        "E. NC (non-conformités, défauts, écarts): liste séparée avec codes\n"
        "   ATTENTION: les NC NE SONT PAS des normes\n\n"
        "F. AUDITS: dates + résultats + observations\n"
        "G. INCIDENTS: dates + descriptions d'accidents/pannes\n"
        "H. TENDANCES: évolutions identifiées\n\n"
        "DONNÉES:\n"
        f"{context}\n\n"
        "Retourne JSON:\n"
        '{"produit_nom":"","produit_famille":"","produit_description":"","produit_fonctions":[],'
        '"ctq_trouvees":[{"designation":"","valeur":"","unite":"","tolerance":"","est_critique":true,'
        '"justification_critique":"","operations_qui_limpactent":[]}],'
        '"operations_trouvees":[{"nom":"","description_complete":"","equipements":[],'
        '"parametres":[{"nom":"","valeur":"","unite":""}],'
        '"controles_preventifs":[],"controles_detectifs":[],'
        '"ctq_directement_impactees":["<désignation CTQ>"],'
        '"causes_connues":[],"effets_observes":[],'
        '"frequence_panne":"","temps_retour":"","actions_correctives":[],"actions_preventives":[],'
        '"reclamations":[]}],'
        '"normes_trouvees":["<norme complète avec numéro>"],'
        '"nc_trouvees":["<code NC - description>"],'
        '"audits_trouves":[{"date":"JJ/MM/AAAA","resultat":"","observations":""}],'
        '"incidents_trouves":["JJ/MM/AAAA - description"],'
        '"tendances_trouvees":[]}'
    )


def _norm_to_str(val) -> str:
    """Convertit n'importe quel type (dict, list, str...) en string lisible."""
    if val is None: return ""
    if isinstance(val, str): return val.strip()
    if isinstance(val, (int, float, bool)): return str(val)
    if isinstance(val, dict):
        # Priorité aux clés descriptives connues
        for k in ["norme", "code", "numero", "numero_norme", "name", "nom", "titre", "title", "id"]:
            if k in val and val[k]:
                base = str(val[k]).strip()
                for dk in ["description", "desc", "detail", "intitule", "libelle"]:
                    if dk in val and val[dk]:
                        return f"{base} - {str(val[dk]).strip()}"
                return base
        # Fallback: joindre toutes les valeurs non vides
        parts = [str(v).strip() for v in val.values() if v and str(v).strip()]
        return " - ".join(parts) if parts else ""
    if isinstance(val, list):
        return ", ".join(_norm_to_str(i) for i in val if i)
    return str(val).strip()


def _safe_list_of_str(lst) -> list:
    """Garantit une liste de strings propres depuis n'importe quelle structure."""
    if not lst: return []
    result = []
    for item in lst:
        s = _norm_to_str(item)
        if s and s.lower() not in ("", "null", "none", "non spécifié"):
            result.append(s)
    return result


def _prompt_pass2(context: str, ext: dict) -> str:
    nb_ops = len(ext.get("operations_trouvees", []))
    nb_ctq = len(ext.get("ctq_trouvees", []))
    # ✅ FIX: normaliser en strings avant tout traitement
    normes = _safe_list_of_str(ext.get("normes_trouvees", []))
    nc_list = _safe_list_of_str(ext.get("nc_trouvees", []))
    incidents = _safe_list_of_str(ext.get("incidents_trouves", []))
    tendances = _safe_list_of_str(ext.get("tendances_trouvees", []))

    ext_str = json.dumps(ext, ensure_ascii=False, indent=2)[:5000]
    normes_str = ", ".join(normes) if normes else "aucune norme citée explicitement"

    # Construire mapping CTQ → ops depuis les extractions
    ctq_op_mapping = ""
    for i, ctq in enumerate(ext.get("ctq_trouvees", []), 1):
        if not isinstance(ctq, dict): continue
        ops_impactees = _safe_list_of_str(ctq.get("operations_qui_limpactent", []))
        designation = _norm_to_str(ctq.get("designation", ""))
        ctq_op_mapping += f"  CTQ-{i:02d} ({designation}) → opérations: {', '.join(ops_impactees) or 'à déterminer depuis contexte'}\n"

    return (
        f"PASSE 2 — STRUCTURATION AMDEC COMPLÈTE\n\n"
        f"Résumé extraction: {nb_ctq} CTQ mesurables, {nb_ops} opérations\n"
        f"Normes identifiées: {normes_str}\n"
        f"NC identifiées: {len(nc_list)}\n"
        f"Incidents: {len(incidents)}\n\n"
        "LIAISON CTQ ↔ OPÉRATIONS (respecter impérativement):\n"
        f"{ctq_op_mapping if ctq_op_mapping else '  (à déterminer depuis le contexte)'}\n\n"
        "RÈGLES IMPÉRATIVES:\n"
        f"1. Exactement {nb_ops} opérations (OP-01 à OP-{nb_ops:02d})\n"
        f"2. Exactement {nb_ctq} CTQ (CTQ-01 à CTQ-{nb_ctq:02d})\n"
        f"3. Matrice: {nb_ops} entrées — une par opération\n"
        f"4. Normes dans exigences.normatives UNIQUEMENT: {normes_str}\n"
        f"5. NC dans historique.nc_historiques UNIQUEMENT (format: 'Code - Description')\n"
        "6. Incidents dans historique.incidents (format: 'JJ/MM/AAAA - Description')\n"
        "7. Chaque opération → seulement les CTQ qu'elle influence DIRECTEMENT\n"
        "8. JAMAIS écrire 'Non spécifié', 'Information non disponible', 'N/A'\n"
        "   Pour tout champ manquant: déduire intelligemment depuis le contexte et formuler en français\n"
        "9. critique=true si la CTQ impacte directement la sécurité ou une réglementation\n"
        "10. Zones à risque: spécifiques avec opération + CTQ + conséquence concrète\n"
        "11. Historique: format texte lisible uniquement — pas de dict Python\n\n"
        "DONNÉES EXTRAITES:\n"
        f"{ext_str}\n\n"
        "DONNÉES ORIGINALES:\n"
        f"{context[:2500]}\n\n"
        "FORMAT:\n"
        f"{JSON_SCHEMA}\n\n"
        "JSON FINAL:"
    )


# ─────────────────────────────────────────────────────────────
# VALIDATION ET CORRECTION
# ─────────────────────────────────────────────────────────────

def _format_duree(val: str) -> str:
    import re
    if not val: return ""
    val = str(val).strip()
    conversions = {
        r"^1/1$": "1 fois par jour", r"^1/2$": "1 fois tous les 2 jours",
        r"^1/7$": "1 fois par semaine", r"^2/7$": "2 fois par semaine",
        r"^1/4$": "1 fois par trimestre", r"^1/6$": "1 fois par semestre",
        r"^1/12$": "1 fois par an", r"^1/30$": "1 fois par mois",
        r"^2/30$": "2 fois par mois", r"^1/52$": "1 fois par an",
    }
    for pattern, replacement in conversions.items():
        if re.match(pattern, val): return replacement
    if any(w in val.lower() for w in ["fois", "heure", "minute", "jour", "semaine",
                                       "mois", "an", "rare", "quotidien", "hebdo", "mensuel"]):
        return val
    m = re.match(r"^(\d+)/(\d+)$", val)
    if m:
        n, d = int(m.group(1)), int(m.group(2))
        mapping = {7: "semaine", 30: "mois", 12: "an", 52: "an", 365: "an"}
        unit = mapping.get(d, f"{d} jours")
        return f"{n} fois par {unit}"
    return val


def _extract_unite(spec: str) -> str:
    import re
    units = ["ml/h", "ml/min", "mL/h", "L/h", "L/min", "mmHg", "bar", "mbar",
             "kPa", "MPa", "Pa", "psi", "°C", "degC", "°F", "K",
             "mm", "cm", "µm", "μm", "nm", "m", "%", "rpm", "tr/min",
             "Hz", "kHz", "V", "mV", "A", "mA", "W", "kW",
             "N", "Nm", "kg", "g", "mg", "dB", "lux", "s", "ms", "min", "h"]
    for u in units:
        if u in spec: return u
    m = re.search(r"[\d.,]+\s*([a-zA-Z°/µμ%]+)", spec)
    return m.group(1) if m else ""


# _norm_to_str et _safe_list_of_str définis plus bas dans le fichier — utilisés partout


def _validate_and_fix(model: dict) -> dict:
    if not model: return model

    ops = model.get("process", {}).get("operations", [])
    ctqs = model.get("ctq", [])
    ctq_ids = {c.get("id") for c in ctqs if c.get("id")}

    # IDs séquentiels
    for i, op in enumerate(ops):
        if not op.get("id"): op["id"] = f"OP-{i+1:02d}"

    # Corriger critique CTQ
    if ctqs and all(not c.get("critique", False) for c in ctqs):
        safety_kw = ["sécurité", "safety", "pression", "température", "débit",
                     "dose", "tension", "patient", "toxique", "vital", "critique", "alarm"]
        for c in ctqs:
            desig = str(c.get("designation", "")).lower()
            spec = str(c.get("specification", "")).lower()
            if any(kw in desig or kw in spec for kw in safety_kw):
                c["critique"] = True

    # Normaliser unités CTQ
    for c in ctqs:
        u = str(c.get("unite", "")).strip()
        if not u or u in ("", "—", "-", "null", "None"):
            extracted = _extract_unite(str(c.get("specification", "")))
            c["unite"] = extracted if extracted else "—"

    # Normaliser fréquence/durée
    for op in ops:
        f = _format_duree(op.get("frequence_panne", ""))
        t = _format_duree(op.get("temps_retour_panne", ""))
        op["frequence_panne"] = f
        op["temps_retour_panne"] = t

    # Corriger ctq_impactees
    for op in ops:
        imp = op.get("ctq_impactees", [])
        valides = [c for c in (imp if isinstance(imp, list) else []) if c in ctq_ids]
        op["ctq_impactees"] = valides if valides else (list(ctq_ids)[:1] if ctq_ids else [])

    # Reconstruire matrice complète
    matrice = model.get("matrice_op_ctq", {})
    matrice_new = {}
    for op in ops:
        oid = op.get("id")
        if not oid: continue
        if oid in matrice:
            lst = matrice[oid]
            valides = [c for c in (lst if isinstance(lst, list) else []) if c in ctq_ids]
            matrice_new[oid] = valides if valides else op.get("ctq_impactees", [])
        else:
            matrice_new[oid] = op.get("ctq_impactees", [])
    model["matrice_op_ctq"] = matrice_new

    # Normaliser parametres_cles
    for op in ops:
        if isinstance(op.get("parametres_cles"), list):
            cleaned = []
            for item in op["parametres_cles"]:
                s = _norm_to_str(item)
                if s and s.lower() not in ("", "non spécifié", "n/a"):
                    cleaned.append(s)
            op["parametres_cles"] = cleaned if cleaned else []

    # Nettoyer toutes les listes d'opérations
    list_fields = ["equipements", "controles_preventifs", "controles_detectifs",
                   "causes_connues", "effets_observes", "actions_correctives",
                   "actions_preventives", "reclamations_clients", "documents"]
    bad = {"non spécifié", "information non disponible", "informations non disponibles",
           "n/a", "", "null", "none", "à compléter", "non renseigné"}
    for op in ops:
        for field in list_fields:
            if isinstance(op.get(field), list):
                seen, cl = set(), []
                for item in op[field]:
                    s = _norm_to_str(item)
                    if s.lower() not in bad and s not in seen:
                        seen.add(s); cl.append(s)
                op[field] = cl

    # Normaliser historique — convertir dicts/listes en strings lisibles
    hist = model.get("historique", {})
    for field in ["audits", "incidents", "nc_historiques", "tendances"]:
        if isinstance(hist.get(field), list):
            normalized = []
            for item in hist[field]:
                s = _norm_to_str(item)
                if s and s.lower() not in bad:
                    normalized.append(s)
            hist[field] = normalized

    # Nettoyer nc_historiques: retirer les normes mal classées
    norm_keywords = ["iso ", "iec ", "nf en", "en iso", "astm", "din ", "bs ", "nf en"]
    nc_clean, misplaced_norms = [], []
    for nc in hist.get("nc_historiques", []):
        if any(kw in str(nc).lower() for kw in norm_keywords):
            misplaced_norms.append(_norm_to_str(nc))
        else:
            nc_clean.append(nc)
    hist["nc_historiques"] = nc_clean

    # Déplacer les normes mal placées vers exigences.normatives
    if misplaced_norms:
        exig = model.setdefault("exigences", {})
        existing = _safe_list_of_str(exig.get("normatives", []))
        for n in misplaced_norms:
            if n and n not in existing:
                existing.append(n)
        exig["normatives"] = existing

    # Normaliser aussi exigences (peuvent contenir des dicts)
    exig = model.setdefault("exigences", {})
    for field in ["client", "normatives", "reglementaires", "securite"]:
        exig[field] = _safe_list_of_str(exig.get(field, []))

    return model


# ─────────────────────────────────────────────────────────────
# UTILITAIRES
# ─────────────────────────────────────────────────────────────

def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


def _parse_json(raw: str) -> dict:
    if not raw or not raw.strip(): return {}
    c = raw.strip()
    for tag in ["```json", "```"]:
        if tag in c:
            parts = c.split(tag)
            c = parts[1].split("```")[0].strip() if len(parts) > 1 else c
            break
    for attempt in [
        c,
        c[c.find("{"):c.rfind("}")+1] if "{" in c else "",
        c[c.find("{"):] + "}" * max(0, c.count("{") - c.count("}")) if "{" in c else ""
    ]:
        if not attempt: continue
        try: return json.loads(attempt)
        except Exception: continue
    logger.error(f"_parse_json échec. Début: {raw[:200]}")
    return {}


def _safe_json(val) -> str:
    if val is None: return ""
    if isinstance(val, (list, dict)):
        try: return json.dumps(val, ensure_ascii=False)
        except Exception: return str(val)
    return str(val)


# ─────────────────────────────────────────────────────────────
# EXTRACTION TEXTE
# ─────────────────────────────────────────────────────────────

def _read_word(path: str) -> str:
    try:
        from docx import Document
        doc = Document(path)
        lines = []
        for para in doc.paragraphs:
            if para.text.strip(): lines.append(para.text.strip())
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells: lines.append(" | ".join(cells))
        return "\n".join(lines)[:10000]
    except Exception as e:
        logger.warning(f"Word: {e}"); return ""


def _read_excel(path: str, ext: str) -> str:
    try:
        import pandas as pd
        engine = "xlrd" if ext == "xls" else "openpyxl"
        sheets = pd.read_excel(path, sheet_name=None, engine=engine)
        lines = []
        for name, df in sheets.items():
            lines.append(f"=== {name} ===")
            lines.append(" | ".join(str(c) for c in df.columns))
            for _, row in df.head(150).iterrows():
                r = " | ".join(str(v) for v in row.values
                               if v is not None and str(v).strip() not in ("", "nan", "NaT"))
                if r: lines.append(r)
        return "\n".join(lines)[:10000]
    except Exception as e:
        logger.warning(f"Excel: {e}"); return ""


def _read_csv(path: str) -> str:
    try:
        import pandas as pd
        df = pd.read_csv(path, sep=None, engine="python", nrows=200,
                         encoding="utf-8", errors="ignore")
        lines = [" | ".join(str(c) for c in df.columns)]
        for _, row in df.iterrows():
            r = " | ".join(str(v) for v in row.values
                           if v is not None and str(v).strip() not in ("", "nan", "NaT"))
            if r: lines.append(r)
        return "\n".join(lines)[:10000]
    except Exception as e:
        logger.warning(f"CSV: {e}"); return ""


async def _extract_text(path: str, ext: str, filename: str) -> str:
    ext = ext.lower().strip()
    if ext in ("docx", "doc"):
        text = _read_word(path)
        if text: return text
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()[:6000]
        except Exception: return f"[Word non lisible: {filename}]"
    if ext in ("xlsx", "xls"):
        text = _read_excel(path, ext)
        return text if text else f"[Excel non lisible: {filename}]"
    if ext == "csv":
        text = _read_csv(path)
        if text: return text
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()[:6000]
        except Exception: return f"[CSV non lisible: {filename}]"
    try:
        from app.services.file_parser import extract_text_and_ncs
        text, _ = extract_text_and_ncs(path, ext, filename)
        if text and len(text.strip()) > 20: return text
    except Exception as e:
        logger.warning(f"file_parser {filename}: {e}")
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()[:6000]
    except Exception: return f"[Fichier non lisible: {filename}]"


async def _index_rag(text: str, source: str, pp_id: int):
    try:
        from app.rag.rag_service import index_chunks
        chunks = [text[i:i+700] for i in range(0, min(len(text), 10000), 600)]
        if chunks: index_chunks(chunks, source, pp_id)
    except Exception as e: logger.warning(f"RAG {source}: {e}")


async def _ollama(prompt: str, label: str):
    full = ""
    try:
        async with httpx.AsyncClient(timeout=600) as client:
            async with client.stream(
                "POST", f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt}
                    ],
                    "stream": True,
                    "options": {"temperature": 0.05, "num_predict": 6000, "num_ctx": 8192}
                }
            ) as resp:
                if resp.status_code != 200:
                    body = await resp.aread()
                    return "", f"Ollama HTTP {resp.status_code}: {body.decode('utf-8', errors='ignore')[:200]}"
                async for line in resp.aiter_lines():
                    if not line: continue
                    try:
                        chunk = json.loads(line)
                        full += chunk.get("message", {}).get("content", "")
                        if chunk.get("done"): break
                    except json.JSONDecodeError: continue
    except httpx.ConnectError: return "", "Ollama inaccessible. Lancez: ollama serve"
    except httpx.TimeoutException: return "", f"Timeout ({label})"
    except Exception as e: return "", f"Erreur ({label}): {str(e)}"
    if not full.strip(): return "", f"Réponse vide ({label}). Vérifiez: ollama list"
    logger.info(f"Ollama {label}: {len(full)} chars")
    return full, None


# ─────────────────────────────────────────────────────────────
# PIPELINE
# ─────────────────────────────────────────────────────────────

async def _run_agent1(
    db: AsyncSession, context: str, nom_produit: str,
    file_names: list, raw_texts: list, enrich_id: Optional[int] = None
):
    TOTAL = 6

    yield _sse("progress", step=1, total=TOTAL,
               message="Étape 1/6 : Collecte NC historiques base de données...")
    try:
        ncs = (await db.execute(select(NonConformite).limit(10))).scalars().all()
        if ncs:
            nc_lines = "\n".join(
                f"- Ref:{n.reference} | NC:{n.nc} | Cause:{n.cause or '?'} | "
                f"Effet:{n.effet or '?'} | G:{n.gravite} O:{n.occurrence}"
                for n in ncs
            )
            context += f"\n\n=== NC HISTORIQUES BD ===\n{nc_lines}"
    except Exception as e: logger.warning(f"NC fetch: {e}")

    existing_model = {}
    if enrich_id:
        try:
            r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == enrich_id))
            pp_old = r.scalar_one_or_none()
            if pp_old and pp_old.analyse_ia:
                existing_model = json.loads(pp_old.analyse_ia)
                context = (f"=== MODÉLISATION EXISTANTE ===\n"
                           f"{json.dumps(existing_model, ensure_ascii=False)[:2000]}\n\n"
                           f"=== NOUVELLES DONNÉES ===\n{context}")
        except Exception as e: logger.warning(f"Enrich fetch: {e}")

    yield _sse("progress", step=2, total=TOTAL,
               message="Étape 2/6 : Extraction exhaustive et classification des données...")
    raw1, err1 = await _ollama(_prompt_pass1(context[:7000]), "Extraction")
    if err1:
        yield _sse("error", message=err1); return

    extractions = _parse_json(raw1) or {}
    nb_ops = len(extractions.get("operations_trouvees", []))
    nb_ctq = len(extractions.get("ctq_trouvees", []))
    # ✅ FIX: normaliser en strings pour éviter TypeError sur dict
    normes = _safe_list_of_str(extractions.get("normes_trouvees", []))
    logger.info(f"Passe 1: {nb_ctq} CTQ, {nb_ops} ops, {len(normes)} normes")

    yield _sse("progress", step=3, total=TOTAL,
               message=f"Étape 3/6 : Structuration AMDEC ({nb_ctq} CTQ, {nb_ops} opérations)...")
    raw2, err2 = await _ollama(_prompt_pass2(context[:5000], extractions), "Structuration")
    if err2:
        yield _sse("error", message=err2); return

    model = _parse_json(raw2)
    if not model:
        yield _sse("error", message=f"Réponse IA non parseable ({len(raw2)} chars). Début: {raw2[:150]}")
        return

    yield _sse("progress", step=4, total=TOTAL,
               message="Étape 4/6 : Validation, correction et nettoyage...")
    model = _validate_and_fix(model)

    if "produit" not in model: model["produit"] = {}
    if not model["produit"].get("nom") and nom_produit:
        model["produit"]["nom"] = nom_produit
    famille = extractions.get("produit_famille", "")
    if famille and not model["produit"].get("famille"):
        model["produit"]["famille"] = famille

    nb_ctq_f = len(model.get("ctq", []))
    nb_ops_f = len(model.get("process", {}).get("operations", []))
    nb_mat = len(model.get("matrice_op_ctq", {}))

    yield _sse("progress", step=5, total=TOTAL,
               message="Étape 5/6 : Sauvegarde PostgreSQL + indexation RAG...")

    produit = model.get("produit", {})
    ops = model.get("process", {}).get("operations", [])
    ctqs = model.get("ctq", [])
    exigences = model.get("exigences", {})

    # ✅ Normaliser toutes les listes qui peuvent contenir des dicts
    def _clean_list_for_db(lst):
        """Garantit une liste JSON sérialisable avec strings propres."""
        if not lst: return []
        result = []
        for item in lst:
            s = _norm_to_str(item)
            if s: result.append(s)
        return result

    # Normaliser les listes d'exigences
    client_clean = _clean_list_for_db(exigences.get("client", []))
    normatives_clean = _clean_list_for_db(exigences.get("normatives", []))
    reglementaires_clean = _clean_list_for_db(exigences.get("reglementaires", []))
    securite_clean = _clean_list_for_db(exigences.get("securite", []))

    # Remettre les listes nettoyées dans le modèle avant sauvegarde
    if "exigences" not in model: model["exigences"] = {}
    model["exigences"]["client"] = client_clean
    model["exigences"]["normatives"] = normatives_clean
    model["exigences"]["reglementaires"] = reglementaires_clean
    model["exigences"]["securite"] = securite_clean

    # Normaliser fonctions et variantes
    fonctions_clean = _clean_list_for_db(produit.get("fonctions", []))
    variantes_clean = _clean_list_for_db(produit.get("variantes", []))

    data = {
        "nom_produit": nom_produit or _norm_to_str(produit.get("nom")) or "Sans nom",
        "famille": _norm_to_str(produit.get("famille")),
        "description": _norm_to_str(produit.get("description")),
        "variantes": json.dumps(variantes_clean, ensure_ascii=False),
        "fonctions": json.dumps(fonctions_clean, ensure_ascii=False),
        "exigences_client": json.dumps(client_clean, ensure_ascii=False),
        "exigences_normatives": json.dumps(normatives_clean, ensure_ascii=False),
        "ctq_liste": json.dumps(ctqs, ensure_ascii=False),
        "operations": json.dumps(ops, ensure_ascii=False),
        "matrice_op_ctq": json.dumps(model.get("matrice_op_ctq", {}), ensure_ascii=False),
        "analyse_ia": json.dumps(model, ensure_ascii=False),
        "source_fichier": ", ".join(str(f) for f in file_names) if file_names else "formulaire",
        "statut": "brouillon",
    }

    pp_id = None
    try:
        if enrich_id and existing_model:
            r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == enrich_id))
            pp = r.scalar_one_or_none()
            if pp:
                for k, v in data.items(): setattr(pp, k, v)
                await db.commit(); await db.refresh(pp); pp_id = pp.id
        if pp_id is None:
            pp = ProduitProcess(**data)
            db.add(pp); await db.commit(); await db.refresh(pp); pp_id = pp.id

        model["_id"] = pp_id
        for i, text in enumerate(raw_texts):
            if text and text.strip() and "[non lisible" not in text.lower():
                await _index_rag(text, file_names[i] if i < len(file_names) else f"source_{i}", pp_id)

        # ✅ RAG summary: utiliser _norm_to_str pour éviter les dicts
        normes_rag = ", ".join(normatives_clean[:5])
        ctq_rag = ", ".join(_norm_to_str(c.get("designation", c)) for c in ctqs[:10])
        ops_rag = ", ".join(_norm_to_str(o.get("nom", o)) for o in ops[:10])
        rag_summary = (
            f"Produit: {data['nom_produit']} | Famille: {data['famille']}\n"
            f"Normes: {normes_rag}\n"
            f"CTQ ({nb_ctq_f}): {ctq_rag}\n"
            f"Ops ({nb_ops_f}): {ops_rag}\n"
            f"Matrice: {json.dumps(model.get('matrice_op_ctq', {}), ensure_ascii=False)[:400]}"
        )
        await _index_rag(rag_summary, f"Agent1-{data['nom_produit']}", pp_id)
    except Exception as e:
        logger.error(f"Sauvegarde: {e}")
        yield _sse("error", message=f"Erreur sauvegarde BD: {str(e)}"); return

    yield _sse("progress", step=6, total=TOTAL,
               message=f"Terminé — {nb_ctq_f} CTQ, {nb_ops_f} opérations, {nb_mat} entrées matrice.")
    yield _sse("done", modele=model)


# ─────────────────────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────────────────────

@router.post("/stream-fichier")
async def stream_fichier(
    files: List[UploadFile] = File(...), nom_produit: str = Form(""),
    operations: str = Form(""), equipements: str = Form(""),
    controles: str = Form(""), exigences: str = Form(""),
    nc_observees: str = Form(""), enrichir_id: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    texts, names = [], []
    for f in files:
        ext = Path(f.filename).suffix.lstrip(".").lower()
        if ext not in SUPPORTED_EXTENSIONS: continue
        content = await f.read()
        with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
            tmp.write(content); tmp_path = tmp.name
        try: text = await _extract_text(tmp_path, ext, f.filename)
        finally:
            try: os.unlink(tmp_path)
            except Exception: pass
        texts.append(text); names.append(f.filename)

    if not texts:
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "Aucun fichier lisible. Formats: PDF, Word, Excel, CSV, TXT"}, status_code=400)

    max_per_file = 7000 // max(len(texts), 1)
    parts = [f"=== FICHIERS: {', '.join(names)} ===\n\n" +
             "\n\n--- DOCUMENT SUIVANT ---\n\n".join(t[:max_per_file] for t in texts)]
    for label, val in [("Opérations", operations), ("Équipements", equipements),
                        ("Contrôles", controles), ("Exigences", exigences), ("NC", nc_observees)]:
        if val: parts.append(f"{label}: {val}")

    eid = int(enrichir_id) if enrichir_id and enrichir_id.isdigit() else None

    async def gen():
        async for chunk in _run_agent1(db, "\n\n".join(parts), nom_produit, names, texts, eid):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/stream-formulaire")
async def stream_formulaire(
    nom_produit: str = Form(""), famille: str = Form(""), variantes: str = Form(""),
    fonctions: str = Form(""), exigences_client: str = Form(""),
    exigences_normatives: str = Form(""), operations: str = Form(""),
    equipements: str = Form(""), parametres: str = Form(""), controles: str = Form(""),
    nc_observees: str = Form(""), causes_connues: str = Form(""), effets: str = Form(""),
    source_nc: str = Form(""), enrichir_id: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    parts = []
    if nom_produit:
        parts.append(f"Produit: {nom_produit}" + (f" | Famille: {famille}" if famille else ""))
    for label, val in [("Variantes", variantes), ("Fonctions", fonctions),
                        ("Exigences client", exigences_client), ("Normes", exigences_normatives),
                        ("Opérations", operations), ("Équipements", equipements),
                        ("Paramètres", parametres), ("Contrôles", controles)]:
        if val: parts.append(f"{label}: {val}")
    if nc_observees:
        p = f"NC: {nc_observees}"
        if causes_connues: p += f"\nCauses: {causes_connues}"
        if effets: p += f"\nEffets: {effets}"
        if source_nc: p += f"\nSource: {source_nc}"
        parts.append(p)
    if not parts:
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "Aucune donnée saisie"}, status_code=400)

    eid = int(enrichir_id) if enrichir_id and enrichir_id.isdigit() else None

    async def gen():
        async for chunk in _run_agent1(db, "\n\n".join(parts), nom_produit, [], [], eid):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/enrichir/{pp_id}")
async def enrichir(
    pp_id: int, files: List[UploadFile] = File(None),
    operations: str = Form(""), equipements: str = Form(""),
    controles: str = Form(""), nc_observees: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Modélisation introuvable")

    texts, names = [], []
    if files:
        for f in files:
            ext = Path(f.filename).suffix.lstrip(".").lower()
            if ext not in SUPPORTED_EXTENSIONS: continue
            content = await f.read()
            with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
                tmp.write(content); tmp_path = tmp.name
            try: text = await _extract_text(tmp_path, ext, f.filename)
            finally:
                try: os.unlink(tmp_path)
                except Exception: pass
            texts.append(text); names.append(f.filename)

    parts = []
    if texts: parts.append("\n\n---\n\n".join(t[:3000] for t in texts))
    for label, val in [("Nouvelles opérations", operations), ("Équipements", equipements),
                        ("Contrôles", controles), ("NC", nc_observees)]:
        if val: parts.append(f"{label}: {val}")

    async def gen():
        async for chunk in _run_agent1(db, "\n\n".join(parts), pp.nom_produit, names, texts, pp_id):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/")
async def list_all(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).order_by(ProduitProcess.created_at.desc()))
    result = []
    for pp in r.scalars().all():
        ops, ctqs = [], []
        try: ops = [o.get("nom", "") for o in json.loads(pp.operations or "[]")]
        except Exception: pass
        try: ctqs = [c.get("designation", "") for c in json.loads(pp.ctq_liste or "[]")]
        except Exception: pass
        result.append({
            "id": pp.id, "nom_produit": pp.nom_produit, "famille": pp.famille,
            "description": pp.description, "statut": pp.statut, "source": pp.source_fichier,
            "nb_operations": len(ops), "nb_ctq": len(ctqs),
            "operations_noms": ops[:8], "ctq_noms": ctqs[:6],
            "created_at": pp.created_at.isoformat() if pp.created_at else None,
        })
    return result


@router.get("/{pp_id}")
async def get_one(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Introuvable")
    return {"id": pp.id, "nom_produit": pp.nom_produit, "famille": pp.famille,
            "statut": pp.statut, "source": pp.source_fichier,
            "modele": json.loads(pp.analyse_ia) if pp.analyse_ia else {},
            "created_at": pp.created_at.isoformat() if pp.created_at else None}


@router.delete("/{pp_id}")
async def delete_one(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Introuvable")
    await db.delete(pp); await db.commit()
    return {"ok": True}
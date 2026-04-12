"""
Extraction de texte + mapping intelligent des colonnes AMDEC
depuis xlsx / csv / pdf, quelle que soit la nomenclature des colonnes.
Gestion complète des données manquantes.
"""
import re
import json
import logging
from pathlib import Path
from typing import Optional
import pandas as pd

logger = logging.getLogger(__name__)

# ── Mapping alias → champ AMDEC standard ──────────────────────────────────────
# Couvre les variantes FR/EN les plus courantes dans les fichiers SEAMTECH
COLUMN_ALIASES: dict[str, list[str]] = {
    "reference":        ["référence", "ref", "n°", "numero", "id", "num", "n° nc", "no nc", "n°nc", "nc id", "fiche"],
    "processus":        ["processus", "process", "proc", "flux", "activite", "activité"],
    "sous_processus":   ["sous-processus", "sous processus", "sub process", "subprocess"],
    "operation":        ["opération", "operation", "op", "étape", "etape", "step", "phase", "poste opération"],
    "service":          ["service", "département", "departement", "dept", "unit", "unité", "entité"],
    "poste":            ["poste", "machine", "équipement", "equipement", "station", "ressource"],
    "composant":        ["composant", "pièce", "piece", "article", "élément", "element", "matière"],
    "responsable":      ["responsable", "resp.", "pilote", "owner", "chargé", "charge"],
    "nc":               ["non-conformité", "non conformité", "nc", "défaillance", "defaillance",
                         "anomalie", "écart", "ecart", "problème", "probleme", "mode de défaillance",
                         "mode defaillance", "libellé nc", "description nc", "intitulé"],
    "description":      ["description", "détail", "detail", "commentaire", "observation", "remarque"],
    "type_nc":          ["type", "type nc", "catégorie", "categorie", "nature"],
    "source":           ["source", "origine", "type audit", "détecté par", "detecte par"],
    "cause":            ["cause", "causes", "cause(s)", "cause de la défaillance", "raison"],
    "cause_racine":     ["cause racine", "root cause", "cause profonde", "5m", "ishikawa"],
    "effet":            ["effet", "effets", "impact", "conséquence", "consequence", "effet sur"],
    "effet_client":     ["effet client", "impact client", "conséquence client"],
    "effet_interne":    ["effet interne", "impact interne", "conséquence interne"],
    "intensite":        ["intensité", "intensite", "sévérité brute", "severite", "gravité brute"],
    "frequence":        ["fréquence", "frequence", "frq", "freq", "occurrence label"],
    "etat":             ["état", "etat", "statut", "status", "avancement traitement"],
    "gravite":          ["gravité", "gravite", "g", "sévérité", "severite", "s", "gravity", "severity"],
    "occurrence":       ["occurrence", "o", "fréquence score", "frequence score", "f", "freq score"],
    "detection":        ["détection", "detection", "d", "maitrise", "contrôle", "control"],
    "ipr":              ["ipr", "criticité", "criticite", "indice priorité risque", "riskpriority",
                         "risk priority", "npri", "npn", "pn", "indice de priorité", "score risque"],
    "criticite":        ["criticité score", "criticite score"],
    "gravite_residuel":     ["gravité résiduelle", "gravite residuelle", "g résiduel", "g residuel"],
    "occurrence_residuel":  ["occurrence résiduelle", "o résiduel", "f résiduelle"],
    "detection_residuel":   ["détection résiduelle", "d résiduel"],
    "ipr_residuel":         ["ipr résiduel", "criticité résiduelle", "ipr apres action"],
    "action_corrective":    ["action corrective", "ac", "action(s) corrective(s)", "correction",
                             "mesure corrective", "traitement"],
    "action_preventive":    ["action préventive", "action preventive", "ap", "prévention",
                             "prevention", "mesure préventive"],
    "action_detection":     ["moyen de détection", "moyen detection", "contrôle", "vérification",
                             "verification", "inspection", "outil détection"],
    "delai_action":         ["délai", "delai", "échéance", "echeance", "date cible", "deadline"],
    "avancement":           ["avancement", "%, progression", "taux réalisation"],
    "date_detection":       ["date détection", "date detection", "date constat", "date nc", "date"],
    "date_ouverture":       ["date ouverture", "date création", "date creation", "opened"],
    "date_echeance":        ["date échéance", "date echeance", "due date"],
    "date_cloture":         ["date clôture", "date cloture", "date fermeture", "closed date"],
}

# Champs obligatoires minimum pour une NC valide
REQUIRED_FIELDS = ["nc"]

# Champs importants (avertissement si absents)
IMPORTANT_FIELDS = ["processus", "gravite", "occurrence", "detection", "ipr",
                    "cause", "effet", "action_corrective"]


def _normalize_col(col: str) -> str:
    """Normalise un nom de colonne : minuscules, sans accents, sans caractères spéciaux"""
    import unicodedata
    col = str(col).lower().strip()
    col = unicodedata.normalize("NFD", col)
    col = "".join(c for c in col if unicodedata.category(c) != "Mn")
    col = re.sub(r"[^a-z0-9 /().-]", " ", col)
    col = re.sub(r"\s+", " ", col).strip()
    return col


def map_columns(df_columns: list[str]) -> dict[str, str]:
    """
    Construit un mapping {colonne_originale → champ_amdec}.
    Retourne seulement les colonnes reconnues.
    """
    mapping = {}
    norm_cols = {col: _normalize_col(col) for col in df_columns}

    for amdec_field, aliases in COLUMN_ALIASES.items():
        norm_aliases = [_normalize_col(a) for a in aliases]
        for orig_col, norm_col in norm_cols.items():
            if orig_col in mapping.values():
                continue
            if norm_col in norm_aliases or any(a in norm_col for a in norm_aliases):
                mapping[orig_col] = amdec_field
                break

    return mapping


def handle_missing(row: dict) -> tuple[dict, list[str], float]:
    """
    Gère les données manquantes :
    - Applique des valeurs par défaut raisonnables
    - Liste les champs manquants
    - Calcule un score de confiance
    Retourne (row_complété, champs_manquants, score_confiance)
    """
    manquants = []
    defaults = {
        "processus":     "PROCESSUS NON IDENTIFIÉ",
        "service":       None,
        "operation":     None,
        "type_nc":       "Process",
        "source":        "Inconnu",
        "intensite":     "Majeure",
        "frequence":     "FRQ-002 : Ponctuelle",
        "etat":          "En cours",
        "cause":         None,
        "effet":         None,
        "action_corrective": None,
        "action_preventive": None,
        "responsable":   None,
        "date_detection": None,
    }

    for field, default in defaults.items():
        val = row.get(field)
        if val is None or (isinstance(val, str) and val.strip() in ("", "nan", "None", "-", "N/A", "n/a")):
            row[field] = default
            if field in IMPORTANT_FIELDS:
                manquants.append(field)

    # Score confiance : 1.0 si tout présent, diminue par champ important manquant
    confiance = max(0.1, 1.0 - len(manquants) * 0.1)
    return row, manquants, confiance


def clean_value(val) -> Optional[str]:
    """Nettoie une valeur : None si vide/nan"""
    if val is None:
        return None
    s = str(val).strip()
    if s.lower() in ("nan", "none", "", "-", "n/a", "na", "#n/a"):
        return None
    return s


def try_int(val) -> Optional[int]:
    """Essaie de convertir en entier"""
    try:
        return int(float(str(val)))
    except Exception:
        return None


def parse_dataframe_to_ncs(df: pd.DataFrame, source_name: str) -> list[dict]:
    """
    Transforme un DataFrame en liste de dicts AMDEC.
    Gère le mapping de colonnes + données manquantes.
    """
    # 1. Mapping des colonnes
    col_map = map_columns(list(df.columns))
    logger.info(f"Colonnes mappées ({source_name}): {col_map}")

    # Colonnes non reconnues (pour log)
    unrecognized = [c for c in df.columns if c not in col_map]
    if unrecognized:
        logger.warning(f"Colonnes non reconnues dans {source_name}: {unrecognized}")

    ncs = []
    for idx, row_raw in df.iterrows():
        # Construire le dict AMDEC depuis le mapping
        row: dict = {}
        for orig_col, amdec_field in col_map.items():
            val = row_raw.get(orig_col)
            row[amdec_field] = clean_value(val)

        # Ignorer les lignes complètement vides
        if all(v is None for v in row.values()):
            continue

        # NC minimale requise
        if not row.get("nc") and not row.get("description"):
            logger.debug(f"Ligne {idx} ignorée : NC et description vides")
            continue

        # Si nc vide mais description présente, utiliser description
        if not row.get("nc") and row.get("description"):
            row["nc"] = row["description"]

        # Conversion numérique G/O/D/IPR
        for num_field in ["gravite", "occurrence", "detection", "ipr",
                          "gravite_residuel", "occurrence_residuel", "detection_residuel", "ipr_residuel"]:
            if row.get(num_field):
                row[num_field] = try_int(row[num_field])

        # Référence auto si absente
        if not row.get("reference"):
            row["reference"] = f"NCR/EXT/{idx+1:04d}/{source_name[:6].upper()}"

        # Gestion données manquantes
        row, manquants, confiance = handle_missing(row)
        row["confiance_extraction"] = confiance
        row["donnees_manquantes"] = json.dumps(manquants, ensure_ascii=False) if manquants else None

        ncs.append(row)

    logger.info(f"{len(ncs)} NC extraites depuis le tableau {source_name}")
    return ncs


# ── Extraction texte brut ────────────────────────────────────────────────────

def extract_text_and_ncs(file_path: str, extension: str, source_name: str) -> tuple[str, list[dict]]:
    """
    Point d'entrée principal.
    Retourne (texte_brut, liste_ncs_structurées).
    """
    ext = extension.lower().lstrip(".")
    path = Path(file_path)

    if ext == "pdf":
        return _process_pdf(path, source_name)
    elif ext in ("xlsx", "xls"):
        return _process_excel(path, source_name)
    elif ext == "csv":
        return _process_csv(path, source_name)
    else:
        text = path.read_text(encoding="utf-8", errors="ignore")
        return text, []


def _process_excel(path: Path, source_name: str) -> tuple[str, list[dict]]:
    xl = pd.ExcelFile(path)
    all_texts, all_ncs = [], []

    for sheet in xl.sheet_names:
        df = pd.read_excel(xl, sheet_name=sheet, dtype=str).fillna("")
        text_part = f"=== Feuille: {sheet} ===\n{df.to_string(index=False)}"
        all_texts.append(text_part)

        # Essayer d'extraire les NC si les colonnes ressemblent à de l'AMDEC
        col_map = map_columns(list(df.columns))
        if len(col_map) >= 2:
            ncs = parse_dataframe_to_ncs(df, f"{source_name}:{sheet}")
            all_ncs.extend(ncs)

    return "\n\n".join(all_texts), all_ncs


def _process_csv(path: Path, source_name: str) -> tuple[str, list[dict]]:
    df = None
    for enc in ("utf-8", "latin-1", "cp1252", "utf-8-sig"):
        try:
            df = pd.read_csv(path, encoding=enc, dtype=str).fillna("")
            break
        except Exception:
            continue

    if df is None:
        text = path.read_text(encoding="latin-1", errors="replace")
        return text, []

    text = df.to_string(index=False)
    ncs = parse_dataframe_to_ncs(df, source_name)
    return text, ncs


def _process_pdf(path: Path, source_name: str) -> tuple[str, list[dict]]:
    import pdfplumber
    texts = []
    # Pour les PDF on extrait le texte ; l'IA via Ollama extraira les NC
    try:
        with pdfplumber.open(path) as pdf:
            for i, page in enumerate(pdf.pages):
                t = page.extract_text()
                if t:
                    texts.append(f"--- Page {i+1} ---\n{t.strip()}")

                # Essayer d'extraire les tableaux dans le PDF
                for table in page.extract_tables():
                    if not table or len(table) < 2:
                        continue
                    try:
                        headers = [str(h or "").strip() for h in table[0]]
                        rows_data = []
                        for row in table[1:]:
                            rows_data.append({headers[j]: str(v or "").strip()
                                              for j, v in enumerate(row) if j < len(headers)})
                        df_table = pd.DataFrame(rows_data)
                        col_map = map_columns(headers)
                        if len(col_map) >= 2:
                            # Contient probablement des données AMDEC
                            texts.append(f"[Tableau extrait page {i+1}]\n{df_table.to_string(index=False)}")
                    except Exception:
                        pass
    except Exception as e:
        logger.error(f"Erreur lecture PDF {path}: {e}")

    return "\n\n".join(texts), []   # NC extraites via Ollama pour les PDF


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 150) -> list[str]:
    """Découpe le texte en chunks avec overlap pour le RAG"""
    if not text:
        return []
    chunks, start = [], 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start += chunk_size - overlap
    return chunks

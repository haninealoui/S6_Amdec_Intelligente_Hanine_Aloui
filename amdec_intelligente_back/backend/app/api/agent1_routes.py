"""
Agent 1 — Modélisation Produit/Process
Import AMDEC : parser direct Excel (pandas) sans LLM → fiable, exhaustif, rapide
Analyse fichiers : LLM pipeline extraction + consolidation
"""

import json
import logging
import math
import tempfile
import os
import asyncio
import re as _re
from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from typing import List, Optional
from app.db.database import get_db
from app.models.all_models import ProduitProcess, NonConformite
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent1", tags=["Agent1"])
settings = get_settings()

SUPPORTED_EXTENSIONS = {"pdf", "txt", "csv", "json", "docx", "doc", "xlsx", "xls"}


# ════════════════════════════════════════════════════════════════════════
# SYSTEM PROMPTS — EXTRACTION + CONSOLIDATION
# ════════════════════════════════════════════════════════════════════════

SYSTEM_EXTRACTION = """Tu es un extracteur de données industrielles AMDEC.
Ta seule tâche : lire le document et en extraire UNIQUEMENT les informations EXPLICITEMENT présentes.
RÈGLES ABSOLUES :
1. JAMAIS inventer — extrais uniquement ce qui est écrit.
2. Si une info est absente → retourne [] pour ce champ.
3. CTQ = caractéristique MESURABLE avec valeur numérique ET unité.
   JAMAIS : "Qualité", "Sécurité", "Gravité", "Occurrence".
4. Opération = étape CONCRÈTE du process. JAMAIS : "Analyse des processus".
5. Extrais TOUTES les CTQ et TOUTES les opérations sans limite.
6. Retourne UNIQUEMENT du JSON valide."""

SYSTEM_CONSOLIDATION = """Tu es un expert AMDEC ISO 9001:2015.
PHASE A — CONSOLIDE les données réelles (fusionne, élimine doublons).
PHASE B — ENRICHIS intelligemment les champs vides ([déduit]).
PHASE C — DÉTECTE les lacunes (CTQ sans opération, opération sans contrôle).
RÈGLE : JAMAIS de placeholders. Retourne UNIQUEMENT du JSON valide."""

SYSTEM_IMPORT_AMDEC = """Tu es un expert AMDEC industriel senior spécialisé en extraction exhaustive de données qualité.

MISSION : Extraire TOUTES les informations d'un document AMDEC avec la précision maximale.

═══════════════════════════════════════════
DONNÉES À EXTRAIRE — AUCUNE EXCEPTION
═══════════════════════════════════════════

IDENTIFICATION DU DOCUMENT :
  - Titre exact du document (nom produit/process complet)
  - Société/site, Client, Référence, Indice/Révision
  - Statut du document (Approuvé, En cours, Draft...)
  - Rédacteur(s), Approbateur(s)
  - Date de création, Prochain révision
  - Normes applicables (IPC, ISO, etc.)

MÉTHODE DE CALCUL :
  - Paramètres : identifier chaque paramètre (F=Fréquence, G=Gravité, D=Détection...)
  - Formule exacte (C=F×G, NPR=F×G×D...)
  - Barèmes et seuils de criticité (Vert≤15, Jaune 16-30, Orange 31-50, Rouge>50...)

TABLEAU AMDEC — CHAQUE LIGNE :
  Pour chaque mode de défaillance, extraire EXACTEMENT :
  - N° de ligne, Opération/Process concerné
  - Mode de défaillance (description complète)
  - Effets potentiels (sur produit, client, entreprise)
  - Causes racines (toutes les causes listées)
  - Cotations INITIALES : F (ou O), G (ou S), D si présent, C (ou IPR/NPR)
  - Actions correctives/préventives (texte complet)
  - Responsable(s) de l'action
  - Délai de réalisation
  - Cotations RÉSIDUELLES si présentes : F'/G'/C' ou F_r/G_r/C_r
  - Statut de l'action (En cours, Planifié, Réalisé, Prioritaire...)

RÈGLES ABSOLUES :
  - Copie les valeurs EXACTEMENT telles qu'écrites (ne recalcule jamais)
  - Si une cellule est vide → null (jamais inventer)
  - Préserve les sauts de ligne comme " | " dans les textes
  - Pour les opérations fusionnées (cellules groupées), répète le nom de l'opération
  - Extrait TOUTES les lignes sans exception (26 lignes = 26 entrées)

Retourne UNIQUEMENT du JSON valide, aucun texte avant/après."""


# ════════════════════════════════════════════════════════════════════════
# PARSER EXCEL DIRECT — AMDEC EXISTANTE (sans LLM, 100% fiable)
# ════════════════════════════════════════════════════════════════════════

def _parse_amdec_excel_direct(path: str) -> dict:
    """
    Parser AMDEC Excel direct — extraction exhaustive sans LLM.
    Lit toutes les donnees : metadonnees, parametres, niveaux criticite,
    formule de calcul, toutes les lignes AMDEC avec F/G/C/F'/G'/C',
    actions, responsables, delais, statuts, plan surveillance, tableau bord.
    """
    import pandas as pd

    result = {
        "nom_produit":         "",
        "processus":           "",
        "societe":             "",
        "client":              "",
        "reference":           "",
        "indice":              "",
        "statut_doc":          "",
        "redacteur":           "",
        "approbateur":         "",
        "date_doc":            "",
        "prochaine_revision":  "",
        "methode_calcul":      "",
        "formule_detectee":    "",
        "formule_latex":       "",
        "parametres_detectes": [],
        "niveaux_detectes":    [],
        "lignes_amdec":        [],
        "plan_surveillance":   [],
        "tableau_bord":        [],
        "nb_lignes":           0,
        "nb_operations":       0,
        "nb_critiques":        0,
        "C_max":               0,
        "C_moy":               0.0,
        "C_r_max":             0,
        "C_r_moy":             0.0,
        "reduction_moy":       0.0,
        "feuilles":            [],
        "error":               None,
    }

    try:
        xl = pd.ExcelFile(path)
        result["feuilles"] = xl.sheet_names
    except Exception as e:
        result["error"] = f"Impossible d'ouvrir: {e}"
        return result

    # ── Feuille AMDEC principale
    amdec_sheet = None
    for name in xl.sheet_names:
        n = name.lower()
        if any(k in n for k in ["amdec","processus","fmea","process","risque"]):
            amdec_sheet = name
            break
    if not amdec_sheet:
        amdec_sheet = xl.sheet_names[0]

    try:
        df = pd.read_excel(path, sheet_name=amdec_sheet, header=None)
        rows = df.values.tolist()
        n_rows = len(rows)

        def clean(v):
            if v is None:
                return ""
            s = str(v).strip()
            return "" if s in ('nan', 'NaN', 'None', 'NaT', '') else s

        def clean_ml(v):
            s = clean(v)
            return s.replace('\n', ' | ').replace('\r', '') if s else ""

        def to_int(v):
            try:
                s = str(v).strip()
                if not s or not _re.match(r'^[\d.]+$', s):
                    return None
                return int(float(s))
            except Exception:
                return None

        # L0 : titre = nom produit/process
        l0 = [clean(v) for v in rows[0] if clean(v)]
        if l0:
            result["nom_produit"] = l0[0]

        # L1-L5 : metadonnees cle:valeur
        meta_map = {
            'societe': 'societe', 'site': 'societe', 'client': 'client',
            'processus': 'processus', 'reference': 'reference', 'reference': 'reference',
            'indice': 'indice', 'statut': 'statut_doc',
            'redacteur': 'redacteur', 'approbateur': 'approbateur',
            'date': 'date_doc', 'revision': 'prochaine_revision',
        }
        for i in range(1, 7):
            if i >= n_rows:
                break
            row = rows[i]
            vals = [clean(v) for v in row if clean(v)]
            j = 0
            while j < len(vals) - 1:
                k = vals[j].rstrip(':').strip().lower()
                v = vals[j + 1].strip() if j + 1 < len(vals) else ''
                k_norm = k.replace('é','e').replace('è','e').replace('ê','e').replace('â','a').replace('û','u').replace(' ','')
                k_norm = k_norm.rstrip('/')
                for key_frag, field in meta_map.items():
                    if key_frag in k_norm and not result.get(field):
                        result[field] = v
                        break
                j += 2

        # L3-L7 : extraire parametres, formule, niveaux criticite depuis la legende
        for i in range(3, min(8, n_rows)):
            row_text = ' '.join(clean(v) for v in rows[i] if clean(v))
            if not row_text:
                continue

            # Parametres: "F = Frequence (1-10)" ou "G = Gravite (1-10)"
            params_found = _re.findall(
                r'([A-Za-z])\s*=\s*([\w\s\'\-éèêàùûîôç]+?)\s*\((\d+)[–\-](\d+)\)',
                row_text
            )
            for pid, pnom, pmin, pmax in params_found:
                pid = pid.strip().upper()
                pnom = pnom.strip()
                if not any(p['id'] == pid for p in result["parametres_detectes"]):
                    result["parametres_detectes"].append({
                        "id": pid,
                        "nom_court": pid,
                        "nom_long": pnom,
                        "min": int(pmin),
                        "max": int(pmax),
                    })

            # Formule: "C = F x G" ou "NPR = F * G * D"
            fm = _re.search(
                r'([A-Z]+)\s*=\s*([A-Za-z]\s*[x\xd7\*]\s*[A-Za-z](?:\s*[x\xd7\*]\s*[A-Za-z])*)',
                row_text
            )
            if fm and not result["formule_detectee"]:
                res_param = fm.group(1).strip()
                expr = fm.group(2).replace('\xd7', '*').replace('x', '*').replace(' ', '')
                result["formule_detectee"] = f"{res_param} = {expr}"
                result["methode_calcul"] = expr
                result["formule_latex"] = fm.group(0)

            # Niveaux criticite: "Vert <= 15" "Rouge > 50" "Jaune 16-30"
            for label, seuil in _re.findall(r'([\w]+)\s*[<=\u2264]+\s*(\d+)', row_text):
                label = label.capitalize()
                if len(label) <= 10 and not any(n.get('label','').lower() == label.lower() for n in result["niveaux_detectes"]):
                    result["niveaux_detectes"].append({"label": label, "seuil_max": int(seuil)})
            for label, seuil in _re.findall(r'([\w]+)\s*[>=\u2265]+\s*(\d+)', row_text):
                label = label.capitalize()
                if len(label) <= 10 and not any(n.get('label','').lower() == label.lower() for n in result["niveaux_detectes"]):
                    result["niveaux_detectes"].append({"label": label, "seuil_min": int(seuil)})

        # ── Trouver la ligne d'en-tetes du tableau AMDEC
        header_row_idx = None
        col_map = {}

        for i in range(n_rows):
            row = rows[i]
            joined = ' '.join(str(v).strip().upper().replace('\n', ' ')
                              for v in row if str(v).strip() not in ('', 'nan', 'NaN'))
            if ('MODE DE' in joined and ('FAIL' in joined or 'DEFAIL' in joined)):
                header_row_idx = i
                for j, cell in enumerate(row):
                    c = str(cell).strip().upper().replace('\n', ' ')
                    raw = str(cell).strip()

                    if _re.match(r"^N[o\xb0]?$", c.strip()):
                        col_map['num'] = j
                    elif 'OPÉRATION' in c or 'OPERATION' in c:
                        col_map['operation'] = j
                    elif 'MODE' in c and ('FAIL' in c or 'DEFAIL' in c):
                        col_map['mode'] = j
                    elif 'EFFET' in c or 'EFFECT' in c:
                        col_map['effets'] = j
                    elif 'CAUSE' in c:
                        col_map['causes'] = j
                    elif 'ACTION' in c:
                        col_map['actions'] = j
                    elif 'RESPONSABLE' in c or 'RESP.' in c:
                        col_map['responsable'] = j
                    elif 'DÉLAI' in c or 'DELAI' in c or 'ECHEANCE' in c or 'ÉCHÉANCE' in c:
                        col_map['delai'] = j
                    elif 'STATUT' in c or 'STATUS' in c or 'ÉTAT' in c:
                        col_map['statut'] = j
                    # Colonnes residuelles en premier (contiennent ')
                    elif "'" in raw and raw.startswith("F"):
                        col_map['F_r'] = j
                    elif "'" in raw and raw.startswith("G"):
                        col_map['G_r'] = j
                    elif "'" in raw and raw.startswith("C") and 'F_r' in col_map:
                        col_map['C_r'] = j
                    # Colonnes initiales
                    elif raw.startswith('F') and '1-10' in c and 'F' not in col_map:
                        col_map['F'] = j
                    elif raw.startswith('G') and '1-10' in c and 'G' not in col_map:
                        col_map['G'] = j
                    elif ('F' in c and 'G' in c and ('×' in c or '*' in c or 'CRIT' in c)
                          and 'C' not in col_map and "'" not in raw):
                        col_map['C'] = j
                break

        # Fallback positions standard AMDEC
        STD = {
            'num': 0, 'operation': 1, 'mode': 2, 'effets': 3, 'causes': 4,
            'F': 5, 'G': 6, 'C': 7, 'actions': 8, 'responsable': 9,
            'delai': 10, 'F_r': 11, 'G_r': 12, 'C_r': 13, 'statut': 14,
        }
        for k, v in STD.items():
            if k not in col_map:
                col_map[k] = v

        logger.info(f"AMDEC col_map: {col_map}")

        def get_col(row, key):
            idx = col_map.get(key)
            if idx is None or idx >= len(row):
                return None
            return row[idx]

        # ── Lire toutes les lignes de donnees AMDEC
        data_start = (header_row_idx if header_row_idx is not None else 7) + 1
        lignes = []
        ops_uniques = {}

        for i in range(data_start, n_rows):
            row = rows[i]
            num_raw = clean(get_col(row, 'num'))
            if not num_raw:
                continue
            if any(k in num_raw.upper() for k in ('TOTAL', 'SOMME', 'MOYENNE', 'FIN', 'SYNTHÈSE')):
                break
            try:
                num = int(float(num_raw))
            except (ValueError, TypeError):
                continue

            op   = clean_ml(get_col(row, 'operation'))
            mode = clean_ml(get_col(row, 'mode'))
            if not op and not mode:
                continue

            F  = to_int(get_col(row, 'F'))
            G  = to_int(get_col(row, 'G'))
            C  = to_int(get_col(row, 'C'))
            Fr = to_int(get_col(row, 'F_r'))
            Gr = to_int(get_col(row, 'G_r'))
            Cr = to_int(get_col(row, 'C_r'))

            # Recalculer C si absent
            if C is None and F is not None and G is not None:
                try:
                    expr = (result['methode_calcul'] or 'F*G').replace('\xd7', '*')
                    C = int(eval(expr, {"__builtins__": {}, "math": math}, {'F': F, 'G': G}))
                except Exception:
                    C = F * G

            # Recalculer Cr si absent
            if Cr is None and Fr is not None and Gr is not None:
                try:
                    expr = (result['methode_calcul'] or 'F*G').replace('\xd7', '*')
                    Cr = int(eval(expr, {"__builtins__": {}, "math": math}, {'F': Fr, 'G': Gr}))
                except Exception:
                    Cr = Fr * Gr

            reduction = None
            if C and Cr and C > 0:
                reduction = round((1 - Cr / C) * 100, 1)

            def niveau_label(val):
                if val is None:
                    return ""
                if val <= 15:
                    return "Faible"
                elif val <= 30:
                    return "Modere"
                elif val <= 50:
                    return "Eleve"
                else:
                    return "Critique"

            ligne = {
                "num":                num,
                "operation":          op,
                "mode_defaillance":   mode,
                "effets":             clean_ml(get_col(row, 'effets')),
                "causes":             clean_ml(get_col(row, 'causes')),
                "F":                  F,
                "G":                  G,
                "C":                  C,
                "niveau_criticite":   niveau_label(C),
                "F_r":                Fr,
                "G_r":                Gr,
                "C_r":                Cr,
                "niveau_criticite_r": niveau_label(Cr),
                "reduction_pct":      reduction,
                "actions":            clean_ml(get_col(row, 'actions')),
                "responsable":        clean(get_col(row, 'responsable')).replace('\n', ', '),
                "delai":              clean(get_col(row, 'delai')),
                "statut":             clean(get_col(row, 'statut')),
            }
            lignes.append(ligne)

            if C and C > 50:
                result["nb_critiques"] += 1

            op_key = op.replace(' | ', '').strip()[:50]
            if op_key not in ops_uniques:
                ops_uniques[op_key] = {"nom": op, "lignes": []}
            ops_uniques[op_key]["lignes"].append(ligne)

        result["lignes_amdec"]  = lignes
        result["nb_lignes"]     = len(lignes)
        result["nb_operations"] = len(ops_uniques)

        # Statistiques
        c_vals  = [l["C"]   for l in lignes if l["C"]   is not None]
        cr_vals = [l["C_r"] for l in lignes if l["C_r"] is not None]
        rd_vals = [l["reduction_pct"] for l in lignes if l["reduction_pct"] is not None]
        if c_vals:
            result["C_max"] = max(c_vals)
            result["C_moy"] = round(sum(c_vals) / len(c_vals), 1)
        if cr_vals:
            result["C_r_max"] = max(cr_vals)
            result["C_r_moy"] = round(sum(cr_vals) / len(cr_vals), 1)
        if rd_vals:
            result["reduction_moy"] = round(sum(rd_vals) / len(rd_vals), 1)

    except Exception as e:
        logger.error(f"Parser AMDEC Excel: {e}")
        result["error"] = str(e)

    # ── Feuille Plan de Surveillance
    surv_sheet = None
    for name in xl.sheet_names:
        if any(k in name.lower() for k in ['surveillance', 'controle', 'contrôle', 'suivi']):
            surv_sheet = name
            break
    if surv_sheet:
        try:
            df2 = pd.read_excel(path, sheet_name=surv_sheet, header=None)
            rows2 = df2.values.tolist()
            surveillance = []
            hdr = None
            for i, row in enumerate(rows2):
                j2 = ' '.join(str(v).upper() for v in row)
                if 'CARACTÉRISTIQUE' in j2 or 'SPECIFICATION' in j2 or 'MÉTHODE' in j2:
                    hdr = i
                    break
            if hdr is not None:
                for i in range(hdr + 1, len(rows2)):
                    row = rows2[i]
                    try:
                        int(float(str(row[0]).strip()))
                    except Exception:
                        continue
                    if 'TOTAL' in str(row[0]).upper():
                        break

                    def gcs(idx):
                        v = row[idx] if idx < len(row) else None
                        s = str(v).replace('\n', ' ').strip() if v else ""
                        return "" if s in ('nan', 'NaN', '') else s

                    surveillance.append({
                        "num":                    gcs(0),
                        "operation":              gcs(1),
                        "caracteristique":        gcs(2),
                        "specification":          gcs(3),
                        "methode_controle":       gcs(4),
                        "moyen_mesure":           gcs(5),
                        "frequence":              gcs(6) if len(row) > 6 else "",
                        "taille_echantillon":     gcs(7) if len(row) > 7 else "",
                        "responsable":            gcs(8) if len(row) > 8 else "",
                        "enregistrement":         gcs(9) if len(row) > 9 else "",
                        "critere_declenchement":  gcs(10) if len(row) > 10 else "",
                        "reaction_nc":            gcs(11) if len(row) > 11 else "",
                        "lien_amdec":             gcs(12) if len(row) > 12 else "",
                        "statut":                 gcs(13) if len(row) > 13 else "",
                    })
            result["plan_surveillance"] = surveillance
        except Exception as e:
            logger.warning(f"Plan surveillance: {e}")

    # ── Feuille Tableau de Bord
    dash_sheet = None
    for name in xl.sheet_names:
        if any(k in name.lower() for k in ['bord', 'tableau', 'dashboard', 'synthese', 'synthèse', 'kpi']):
            dash_sheet = name
            break
    if dash_sheet:
        try:
            df3 = pd.read_excel(path, sheet_name=dash_sheet, header=None)
            rows3 = df3.values.tolist()
            bord = []
            hdr = None
            for i, row in enumerate(rows3):
                j3 = ' '.join(str(v).upper() for v in row)
                if ('OPÉRATION' in j3 or 'OPERATION' in j3) and (
                    'NB' in j3 or 'MODE' in j3 or 'MAX' in j3 or 'MOY' in j3 or 'CRIT' in j3
                ):
                    hdr = i
                    break
                elif i == 0 and ('OPÉRATION' in j3 or 'OPERATION' in j3):
                    hdr = i
                    break
            if hdr is not None:
                for i in range(hdr + 1, len(rows3)):
                    row = rows3[i]
                    try:
                        int(float(str(row[0]).strip()))
                    except Exception:
                        continue
                    if 'TOTAL' in str(row[0]).upper():
                        break

                    def gdb(idx):
                        v = row[idx] if idx < len(row) else None
                        s = str(v).replace('\n', ' ').strip() if v else ""
                        return "" if s in ('nan', 'NaN', '') else s

                    bord.append({
                        "num":              gdb(0),
                        "operation":        gdb(1),
                        "nb_modes":         gdb(2),
                        "C_max":            gdb(3),
                        "C_moy":            gdb(4),
                        "nb_critiques":     gdb(5),
                        "actions_prio":     gdb(6),
                        "C_r_max":          gdb(7),
                        "C_r_moy":          gdb(8),
                        "reduction_pct":    gdb(9),
                        # Stats additionnelles si présentes
                        "col10":            gdb(10) if len(row) > 10 else "",
                    })
            result["tableau_bord"] = bord
        except Exception as e:
            logger.warning(f"Tableau de bord: {e}")

    return result




# ════════════════════════════════════════════════════════════════════════
# UTILITAIRES
# ════════════════════════════════════════════════════════════════════════

def _norm(val) -> str:
    if val is None: return ""
    if isinstance(val, str): return val.strip()
    if isinstance(val, (int, float, bool)): return str(val)
    if isinstance(val, dict):
        for k in ["norme","code","numero","name","nom","titre","title","id"]:
            if k in val and val[k]:
                base = str(val[k]).strip()
                for dk in ["description","desc","detail","intitule","libelle"]:
                    if dk in val and val[dk]:
                        return f"{base} - {str(val[dk]).strip()}"
                return base
        parts = [str(v).strip() for v in val.values() if v and str(v).strip()]
        return " - ".join(parts) if parts else ""
    if isinstance(val, list):
        return ", ".join(_norm(i) for i in val if i)
    return str(val).strip()


def _clean(lst) -> list:
    if not lst: return []
    bad = {"","null","none","n/a","à compléter","information non disponible","non renseigné",
           "valeur unité","jj/mm/aaaa","<description>","texte","placeholder"}
    return [s for item in lst
            if (s := _norm(item)) and s.lower() not in bad
            and not (s.startswith("<") and s.endswith(">"))]


def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


def _parse_json(raw: str) -> dict:
    if not raw or not raw.strip(): return {}
    c = raw.strip()
    for tag in ["```json","```"]:
        if tag in c:
            parts = c.split(tag)
            c = parts[1].split("```")[0].strip() if len(parts) > 1 else c
            break
    start = c.find("{")
    if start == -1: return {}
    end = c.rfind("}")
    c = c[start:end+1] if end != -1 else c[start:]
    attempts = [c]
    opens = c.count("{"); closes = c.count("}")
    if opens > closes:
        attempts.append(c + "}" * (opens - closes))
    for attempt in attempts:
        if not attempt: continue
        try: return json.loads(attempt)
        except Exception: continue
    return {}


def _is_placeholder(val: str) -> bool:
    bad = {"valeur unité","jj/mm/aaaa","<description>","description","texte","placeholder",
           "valeur","unité","nom param","...","à compléter","non spécifié","n/a"}
    return not val or val.lower().strip() in bad or (val.startswith("<") and val.endswith(">"))


ABSTRACT_CTQ = {"gravité","occurrence","détection","detection","gravite","qualité","qualite",
                "performance","sécurité","securite","fiabilité","criticité","risque","ipr","rpn"}
GENERIC_OPS  = {"analyse des processus","contrôle général","controle general","phase x","étape x"}


def _format_freq(val: str) -> str:
    if not val: return ""
    val = str(val).strip()
    m = _re.match(r"^(\d+)/(\d+)$", val)
    if m:
        n, d = int(m.group(1)), int(m.group(2))
        mp = {7:"semaine",30:"mois",12:"an",52:"an"}
        return f"{n} fois par {mp.get(d, f'{d} jours')}"
    return val


def _extract_unit(spec: str) -> str:
    units = ["ml/h","ml/min","mmHg","bar","mbar","kPa","MPa","Pa",
             "°C","°F","K","mm","cm","µm","m","%","rpm","Hz","V","mV","A","mA","W","kW","N","Nm","kg","g","mg","dB","s","ms","min","h"]
    for u in units:
        if u in spec: return u
    m = _re.search(r"[\d.,]+\s*([a-zA-Z°/µμ%]+)", spec)
    return m.group(1) if m else ""


def _validate_and_fix(model: dict, nom_produit: str) -> dict:
    if not model: return {}
    if "produit" not in model: model["produit"] = {}
    if not model["produit"].get("nom") and nom_produit:
        model["produit"]["nom"] = nom_produit

    ctqs_valid = []
    for c in model.get("ctq", []):
        desig = _norm(c.get("designation","")).lower()
        if any(kw in desig for kw in ABSTRACT_CTQ): continue
        spec = _norm(c.get("specification", c.get("valeur_numerique","")))
        val_num = c.get("valeur_numerique","")
        if _is_placeholder(spec) and val_num and not _is_placeholder(str(val_num)):
            spec = str(val_num)
        if not c.get("id"):
            c["id"] = f"CTQ-{len(ctqs_valid)+1:02d}"
        unite = _norm(c.get("unite",""))
        if not unite or _is_placeholder(unite):
            unite = _extract_unit(spec) or "—"
        c["unite"] = unite
        c["specification"] = spec if spec else "[déduit] valeur selon standard secteur"
        ctqs_valid.append(c)
    model["ctq"] = ctqs_valid
    ctq_ids = {c["id"] for c in ctqs_valid}

    ops_valid = []
    for op in model.get("process",{}).get("operations",[]):
        nom = _norm(op.get("nom","")).lower()
        if any(g in nom for g in GENERIC_OPS): continue
        if not op.get("id"): op["id"] = f"OP-{len(ops_valid)+1:02d}"
        if not op.get("ordre"): op["ordre"] = len(ops_valid)+1
        op["frequence_panne"]    = _format_freq(op.get("frequence_panne",""))
        op["temps_retour_panne"] = _format_freq(op.get("temps_retour_panne",""))
        imp = op.get("ctq_impactees",[])
        valides = [c for c in (imp if isinstance(imp,list) else []) if c in ctq_ids]
        op["ctq_impactees"] = valides if valides else (list(ctq_ids)[:1] if ctq_ids else [])
        params = op.get("parametres_cles",[])
        if isinstance(params, list):
            pc = []
            for p in params:
                if isinstance(p, dict):
                    n = _norm(p.get("nom",""))
                    v = _norm(p.get("valeur",""))
                    u = _norm(p.get("unite",""))
                    if n and not _is_placeholder(n):
                        entry = n
                        if v and not _is_placeholder(v):
                            entry += f": {v}"
                            if u and not _is_placeholder(u): entry += f" {u}"
                        pc.append(entry)
                elif isinstance(p,str) and not _is_placeholder(p):
                    pc.append(p)
            op["parametres_cles"] = pc
        for field in ["equipements","controles_preventifs","controles_detectifs","causes_connues",
                      "effets_observes","actions_correctives","actions_preventives","reclamations_clients","matieres"]:
            raw = op.get(field,[])
            if isinstance(raw,list): op[field] = _clean(raw)
            elif isinstance(raw,str) and raw: op[field] = [raw] if not _is_placeholder(raw) else []
        ops_valid.append(op)

    if "process" not in model: model["process"] = {}
    model["process"]["operations"] = ops_valid

    matrice_raw = model.get("matrice_op_ctq",{})
    matrice = {}
    for op in ops_valid:
        oid = op["id"]
        existing = matrice_raw.get(oid,[])
        valid_ctqs = [c for c in (existing if isinstance(existing,list) else []) if c in ctq_ids]
        matrice[oid] = valid_ctqs if valid_ctqs else op.get("ctq_impactees",[])
    model["matrice_op_ctq"] = matrice

    hist = model.get("historique",{})
    for field in ["audits","incidents","nc_historiques","tendances","reclamations"]:
        raw = hist.get(field,[])
        if isinstance(raw,list):
            hist[field] = [i for i in (_norm(x) for x in raw) if i and not _is_placeholder(i)]
    model["historique"] = hist

    lacunes = model.get("lacunes_detectees",[])
    zones   = [z for z in model.get("zones_risque",[]) if z and not _is_placeholder(z)]
    ops_ids_set = {op["id"] for op in ops_valid}
    for ctq in ctqs_valid:
        ops_resp = ctq.get("operations_responsables",[])
        if not any(o in ops_ids_set for o in ops_resp):
            lacunes.append({"type":"CTQ_sans_operation","detail":f"{ctq['id']} ({ctq.get('designation','?')}) sans opération responsable"})
            zones.append(f"Lacune: {ctq['id']} — aucune opération ne couvre cette CTQ")
    for op in ops_valid:
        if not op.get("controles_detectifs"):
            lacunes.append({"type":"operation_sans_controle","detail":f"{op['id']} ({op.get('nom','?')}) sans contrôle détectif"})
    model["lacunes_detectees"] = lacunes
    model["zones_risque"]      = zones
    exig = model.setdefault("exigences",{})
    for f in ["client","normatives","reglementaires","securite"]:
        exig[f] = _clean(exig.get(f,[]))
    if "ressources" not in model: model["ressources"] = {}
    at = model.setdefault("audit_trail",{})
    at["nb_ctq_extraites"]        = len(ctqs_valid)
    at["nb_operations_extraites"] = len(ops_valid)
    return model


# ════════════════════════════════════════════════════════════════════════
# EXTRACTION TEXTE MULTI-FORMAT
# ════════════════════════════════════════════════════════════════════════

def _read_pdf_sync(path: str) -> str:
    try:
        import pdfplumber
        lines = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t and t.strip(): lines.append(t.strip())
                for table in (page.extract_tables() or []):
                    for row in table:
                        cells = [str(c).strip() for c in (row or []) if c and str(c).strip()]
                        if cells: lines.append(" | ".join(cells))
        r = "\n".join(lines)
        if r.strip(): return r[:10000]
    except Exception as e: logger.warning(f"pdfplumber: {e}")
    try:
        import PyPDF2
        lines = []
        with open(path,"rb") as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                t = page.extract_text()
                if t and t.strip(): lines.append(t.strip())
        r = "\n".join(lines)
        if r.strip(): return r[:10000]
    except Exception as e: logger.warning(f"PyPDF2: {e}")
    try:
        with open(path,"r",encoding="utf-8",errors="ignore") as f:
            return f.read()[:8000]
    except: return ""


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


def _read_excel_full(path: str, ext: str) -> str:
    try:
        import pandas as pd
        engine = "xlrd" if ext == "xls" else "openpyxl"
        sheets = pd.read_excel(path, sheet_name=None, engine=engine)
        lines = []
        for name, df in sheets.items():
            lines.append(f"=== Feuille: {name} ===")
            lines.append(" | ".join(str(c) for c in df.columns))
            for _, row in df.iterrows():
                r = " | ".join(str(v) for v in row.values if v is not None and str(v).strip() not in ("","nan","NaT"))
                if r: lines.append(r)
        return "\n".join(lines)[:15000]
    except Exception as e:
        logger.warning(f"Excel: {e}"); return ""


def _read_csv(path: str) -> str:
    try:
        import pandas as pd
        df = pd.read_csv(path, sep=None, engine="python", nrows=500, encoding="utf-8", errors="ignore")
        lines = [" | ".join(str(c) for c in df.columns)]
        for _, row in df.iterrows():
            r = " | ".join(str(v) for v in row.values if v is not None and str(v).strip() not in ("","nan","NaT"))
            if r: lines.append(r)
        return "\n".join(lines)[:10000]
    except Exception as e:
        logger.warning(f"CSV: {e}"); return ""


async def _extract_text(path: str, ext: str, filename: str) -> str:
    loop = asyncio.get_event_loop()
    ext = ext.lower().strip()
    if ext == "pdf":
        t = await loop.run_in_executor(None, _read_pdf_sync, path)
        if t and len(t.strip()) > 30: return t
    elif ext in ("docx","doc"):
        t = await loop.run_in_executor(None, _read_word, path)
        if t: return t
    elif ext in ("xlsx","xls"):
        t = await loop.run_in_executor(None, _read_excel_full, path, ext)
        if t: return t
    elif ext == "csv":
        t = await loop.run_in_executor(None, _read_csv, path)
        if t: return t
    try:
        from app.services.file_parser import extract_text_and_ncs
        t, _ = extract_text_and_ncs(path, ext, filename)
        if t and len(t.strip()) > 20: return t
    except Exception as e:
        logger.warning(f"file_parser {filename}: {e}")
    try:
        with open(path,"r",encoding="utf-8",errors="ignore") as f:
            return f.read()[:8000]
    except: pass
    return ""


# ════════════════════════════════════════════════════════════════════════
# LLM
# ════════════════════════════════════════════════════════════════════════

async def _ollama(prompt: str, label: str, system: str,
                  timeout: int = 480, num_predict: int = 3500) -> tuple:
    full = ""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST", f"{settings.ollama_base_url}/api/chat",
                json={
                    "model":   settings.ollama_model,
                    "messages":[
                        {"role":"system","content":system},
                        {"role":"user",  "content":prompt}
                    ],
                    "stream":True,
                    "options":{"temperature":0.02,"num_predict":num_predict,"num_ctx":8192,
                               "repeat_penalty":1.05,"top_k":20,"top_p":0.85}
                }
            ) as resp:
                if resp.status_code != 200:
                    body = await resp.aread()
                    return "", f"Ollama HTTP {resp.status_code}: {body.decode('utf-8','ignore')[:200]}"
                async for line in resp.aiter_lines():
                    if not line: continue
                    try:
                        chunk = json.loads(line)
                        full += chunk.get("message",{}).get("content","")
                        if chunk.get("done"): break
                    except json.JSONDecodeError: continue
    except httpx.ConnectError:
        return "", "Ollama inaccessible — lancez: ollama serve"
    except httpx.TimeoutException:
        return "", f"Timeout ({label})"
    except Exception as e:
        return "", f"Erreur ({label}): {str(e)}"
    if not full.strip():
        return "", f"Réponse vide ({label})"
    return full, None


async def _index_rag(text: str, source: str, pp_id: int):
    try:
        from app.rag.rag_service import index_chunks
        chunks = [text[i:i+700] for i in range(0, min(len(text),20000), 600)]
        if chunks:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, index_chunks, chunks, source, pp_id)
    except Exception as e:
        logger.warning(f"RAG {source}: {e}")


# ════════════════════════════════════════════════════════════════════════
# CONFIG AMDEC — LECTURE/ÉCRITURE
# ════════════════════════════════════════════════════════════════════════

async def _get_config(db: AsyncSession, produit_id: Optional[int] = None) -> dict:
    """Config AMDEC : priorité ProduitProcess.amdec_config_json → amdec_config table → {}"""
    try:
        if produit_id:
            r = await db.execute(
                select(ProduitProcess.amdec_config_json).where(ProduitProcess.id == produit_id)
            )
            row = r.scalar_one_or_none()
            if row:
                cfg = json.loads(row)
                if cfg and cfg.get("parametres") and cfg.get("formule"):
                    return cfg
            # Template lié au produit
            result = await db.execute(
                text("SELECT nom, parametres, formule, niveaux_criticite FROM amdec_config WHERE produit_id = :pid AND active = true ORDER BY id DESC LIMIT 1"),
                {"pid": produit_id}
            )
            row2 = result.fetchone()
            if row2:
                return {"nom":row2[0],"parametres":json.loads(row2[1] or "[]"),
                        "formule":row2[2],"niveaux_criticite":json.loads(row2[3] or "[]")}
    except Exception as e:
        logger.warning(f"Config produit {produit_id}: {e}")
    # Pas de config globale partagée — chaque produit a sa propre config
    return {}


def _calc_npr(cotations: dict, config: dict) -> Optional[float]:
    try:
        formule = config.get("formule","")
        params  = config.get("parametres",[])
        if not formule or not params: return None
        vals = {}
        for p in params:
            v = cotations.get(p["id"])
            if v is None: return None
            vals[p["id"]] = float(v)
        return round(eval(formule, {"__builtins__":{},"math":math}, vals), 2)
    except: return None


def _niveau_criticite(npr: float, config: dict) -> dict:
    niveaux = config.get("niveaux_criticite",[])
    if not niveaux:
        return {"label":"Non configuré","couleur":"#999","bg":"#f5f5f5"}
    for n in sorted(niveaux, key=lambda x: x.get("seuil_min",0), reverse=True):
        if npr >= n.get("seuil_min",0):
            return n
    return niveaux[-1]


# ════════════════════════════════════════════════════════════════════════
# PIPELINE ANALYSE (LLM)
# ════════════════════════════════════════════════════════════════════════

def _prompt_extract(text: str, filename: str, nom_produit: str, i: int, n: int) -> str:
    return f"""Document {i}/{n} : "{filename}"
Produit : {nom_produit or "à identifier"}

Extrais UNIQUEMENT ce qui est EXPLICITEMENT écrit. N'invente rien. Si absent → [].
Extrais TOUTES les CTQ et TOUTES les opérations sans limite.

=== DOCUMENT ===
{text}
=== FIN ===

JSON :
{{
  "source": "{filename}", "produit_nom": "", "produit_famille": "",
  "produit_description": "", "produit_fonctions": [],
  "ctq": [{{"designation":"","valeur_numerique":"","unite":"","est_critique":true,"source_spec":""}}],
  "operations": [{{
    "nom":"","description":"","ordre":0,"equipements":[],
    "parametres":[{{"nom":"","valeur":"","unite":""}}],
    "controles_preventifs":[],"controles_detectifs":[],
    "causes_defaillance":[],"effets":[],"frequence_panne":"","temps_retour":"",
    "actions_correctives":[],"actions_preventives":[]
  }}],
  "normes":[],"exigences_client":[],"exigences_securite":[],
  "nc_defauts":[],"incidents":[],"audits":[],"tendances":[]
}}"""


SCHEMA_FINAL = """{
  "produit": {"nom":"","famille":"","description":"","variantes":[],"fonctions":[]},
  "exigences": {"client":[],"normatives":[],"reglementaires":[],"securite":[]},
  "ctq": [{"id":"CTQ-01","designation":"","specification":"","unite":"","critique":true,"source":"","operations_responsables":[]}],
  "process": {"operations": [{"id":"OP-01","ordre":1,"nom":"","description":"",
    "equipements":[],"matieres":[],"parametres_cles":[],"controles_preventifs":[],
    "controles_detectifs":[],"ctq_impactees":[],"causes_connues":[],"effets_observes":[],
    "frequence_panne":"","temps_retour_panne":"","actions_correctives":[],"actions_preventives":[]}]},
  "ressources":{"machines":[],"outillages":[],"matieres":[],"operateurs":[]},
  "historique":{"audits":[],"incidents":[],"nc_historiques":[],"tendances":[],"reclamations":[]},
  "matrice_op_ctq":{},"lacunes_detectees":[],"zones_risque":[],
  "audit_trail":{"sources_utilisees":[],"nb_ctq_extraites":0,"nb_operations_extraites":0,"champs_deduits":[]},
  "synthese":""
}"""


def _prompt_consolidate(extractions: list, nom_produit: str, sources: list,
                        form_context: str, nc_terrain: str, config: dict) -> str:
    total_ctq = sum(len(e.get("ctq",[])) for e in extractions)
    total_ops = sum(len(e.get("operations",[])) for e in extractions)
    params_noms = [f"{p['nom_court']} ({p['nom_long']})" for p in config.get("parametres",[])]
    formule = config.get("formule","")

    ext_str = ""
    for i, (ext, src) in enumerate(zip(extractions, sources), 1):
        ext_str += f"\n--- Source {i}: {src} ---\n"
        ext_str += json.dumps(ext, ensure_ascii=False, separators=(',',':'))[:4000]

    form_part = f"\n=== FORMULAIRE ===\n{form_context}\n" if form_context.strip() else ""
    nc_part   = f"\n=== NC TERRAIN (contexte uniquement) ===\n{nc_terrain}\n" if nc_terrain else ""

    return f"""=== CONSOLIDATION AMDEC — {nom_produit or "Produit"} ===
Config : paramètres = {', '.join(params_noms) or 'non définis'} | Formule = {formule or 'non définie'}
{total_ctq} CTQ réelles, {total_ops} opérations depuis {len(sources)} source(s)
{form_part}{nc_part}
=== EXTRACTIONS ===
{ext_str}
=== FIN ===

ÉTAPE 1 — CTQ : fusionner, REJETER "Gravité","Occurrence","Détection", assigner CTQ-01...
ÉTAPE 2 — OPÉRATIONS : fusionner, REJETER génériques, compléter avec [déduit], assigner OP-01...
ÉTAPE 3 — LIAISONS OP ↔ CTQ : matrice complète
ÉTAPE 4 — LACUNES : CTQ sans opération, opération sans contrôle
ÉTAPE 5 — COMPLÉTER : ressources, audit_trail

FORMAT : {SCHEMA_FINAL}

JSON :"""


async def _run_agent1(db, docs, form_context, nom_produit, enrich_id, queue, config):
    async def send(t, **kw): await queue.put(_sse(t, **kw))

    nb_docs = len(docs)
    TOTAL   = nb_docs + 3

    nc_terrain = ""
    try:
        ncs = (await db.execute(select(NonConformite).limit(6))).scalars().all()
        if ncs: nc_terrain = " | ".join(f"Ref:{n.reference} {n.nc}" for n in ncs)
    except Exception as e: logger.warning(f"NC: {e}")

    existing_model = {}
    if enrich_id:
        try:
            r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == enrich_id))
            pp_old = r.scalar_one_or_none()
            if pp_old and pp_old.analyse_ia:
                existing_model = json.loads(pp_old.analyse_ia)
        except: pass

    extractions, sources, errors = [], [], []
    step = 0

    for i, (text, filename) in enumerate(docs):
        step += 1
        await send("progress", step=step, total=TOTAL,
                   message=f"Extraction {i+1}/{nb_docs} : {filename}...")
        if not text or len(text.strip()) < 50:
            errors.append(f"{filename} (vide)"); continue
        raw, err = await _ollama(
            _prompt_extract(text[:6000], filename, nom_produit, i+1, nb_docs),
            f"Extract-{i+1}/{nb_docs}", system=SYSTEM_EXTRACTION, timeout=480, num_predict=3500
        )
        if err:
            logger.warning(f"Doc {filename}: {err}"); errors.append(f"{filename}: {err}"); continue
        ext = _parse_json(raw)
        if ext:
            extractions.append(ext); sources.append(filename)
        else:
            errors.append(f"{filename}: JSON non parseable")

    if not extractions and not form_context.strip():
        await send("error", message="Aucun document analysable."); return

    step += 1
    total_ctq = sum(len(e.get("ctq",[])) for e in extractions)
    total_ops = sum(len(e.get("operations",[])) for e in extractions)
    await send("progress", step=step, total=TOTAL,
               message=f"Consolidation... ({total_ctq} CTQ, {total_ops} opérations)")

    enrich_ctx = ""
    if existing_model:
        enrich_ctx = f"\n=== MODÈLE EXISTANT ===\n{json.dumps({'produit':existing_model.get('produit',{}),'ctq':existing_model.get('ctq',[])[:3]},ensure_ascii=False)[:600]}\n"

    raw_final, err_final = await _ollama(
        _prompt_consolidate(extractions, nom_produit, sources, form_context+enrich_ctx, nc_terrain, config)[:18000],
        f"Consolidation-{nom_produit or 'produit'}", system=SYSTEM_CONSOLIDATION, timeout=900, num_predict=8000
    )
    if err_final:
        await send("error", message=f"Erreur consolidation: {err_final}"); return

    step += 1
    await send("progress", step=step, total=TOTAL, message="Validation et correction...")

    model = _parse_json(raw_final)
    if not model:
        await send("error", message="Modèle non parseable. Essayez avec moins de fichiers."); return

    model = _validate_and_fix(model, nom_produit)
    model["amdec_config"] = config

    nb_ctq = len(model.get("ctq",[])); nb_ops = len(model.get("process",{}).get("operations",[]))
    nb_lac = len(model.get("lacunes_detectees",[]))

    step += 1
    await send("progress", step=step, total=TOTAL, message=f"Sauvegarde ({nb_ctq} CTQ, {nb_ops} ops)...")

    produit = model.get("produit",{}); ops = model.get("process",{}).get("operations",[])
    ctqs = model.get("ctq",[]); exigences = model.get("exigences",{})
    def _cl(lst): return [s for s in (_norm(i) for i in (lst or [])) if s]

    data = {
        "nom_produit":          nom_produit or _norm(produit.get("nom")) or "Sans nom",
        "famille":              _norm(produit.get("famille")),
        "description":          _norm(produit.get("description")),
        "variantes":            json.dumps(_cl(produit.get("variantes",[])),    ensure_ascii=False),
        "fonctions":            json.dumps(_cl(produit.get("fonctions",[])),     ensure_ascii=False),
        "exigences_client":     json.dumps(_cl(exigences.get("client",[])),     ensure_ascii=False),
        "exigences_normatives": json.dumps(_cl(exigences.get("normatives",[])), ensure_ascii=False),
        "ctq_liste":            json.dumps(ctqs,                                ensure_ascii=False),
        "operations":           json.dumps(ops,                                 ensure_ascii=False),
        "matrice_op_ctq":       json.dumps(model.get("matrice_op_ctq",{}),      ensure_ascii=False),
        "analyse_ia":           json.dumps(model,                               ensure_ascii=False),
        "amdec_config_json":    json.dumps(config,ensure_ascii=False) if config else None,
        "source_fichier":       ", ".join(sources) if sources else "formulaire",
        "statut":               "brouillon",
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
            pp = ProduitProcess(**data); db.add(pp)
            await db.commit(); await db.refresh(pp); pp_id = pp.id
        model["_id"] = pp_id
        rag_tasks = [_index_rag(t, n, pp_id) for t, n in docs if t and t.strip()]
        ctq_rag = " | ".join(f"{_norm(c.get('designation','?'))} ({c.get('specification','?')})" for c in ctqs[:15])
        ops_rag = " | ".join(_norm(o.get("nom","?")) for o in ops[:15])
        rag_tasks.append(_index_rag(
            f"Produit: {data['nom_produit']}\nCTQ ({nb_ctq}): {ctq_rag}\nOps ({nb_ops}): {ops_rag}",
            f"Agent1-{data['nom_produit']}-{pp_id}", pp_id
        ))
        if rag_tasks: await asyncio.gather(*rag_tasks, return_exceptions=True)
    except Exception as e:
        logger.error(f"Sauvegarde: {e}"); await send("error", message=f"Erreur sauvegarde: {str(e)}"); return

    msg = f"Terminé — {nb_ctq} CTQ, {nb_ops} opérations, {nb_lac} lacune(s)"
    if errors: msg += f" | {len(errors)} fichier(s) ignoré(s)"
    await send("progress", step=TOTAL, total=TOTAL, message=msg)
    await send("done", modele=model)


async def _stream(db, docs, form_context, nom_produit, enrich_id, config):
    queue = asyncio.Queue()
    async def run():
        try: await _run_agent1(db, docs, form_context, nom_produit, enrich_id, queue, config)
        except Exception as e: await queue.put(_sse("error", message=f"Erreur: {e}"))
        finally: await queue.put(None)
    task = asyncio.create_task(run())
    while True:
        item = await queue.get()
        if item is None: break
        yield item
    await task


# ════════════════════════════════════════════════════════════════════════
# ENDPOINTS PARAMÉTRAGE
# ════════════════════════════════════════════════════════════════════════

@router.get("/parametrage")
async def get_parametrage(produit_id: Optional[int] = None, db: AsyncSession = Depends(get_db)):
    config = await _get_config(db, produit_id)
    params = config.get("parametres", [])
    max_val = 1
    for p in params:
        try: max_val *= int(p.get("max") or 10)
        except: pass
    return {**config, "valeur_max_possible": max_val}


@router.put("/parametrage")
async def save_parametrage(payload: dict, db: AsyncSession = Depends(get_db)):
    try:
        produit_id  = payload.get("produit_id")
        config_json = json.dumps({
            "nom":               payload.get("nom",""),
            "parametres":        payload.get("parametres",[]),
            "formule":           payload.get("formule",""),
            "niveaux_criticite": payload.get("niveaux_criticite",[]),
        }, ensure_ascii=False)
        if produit_id:
            r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == produit_id))
            pp = r.scalar_one_or_none()
            if pp:
                pp.amdec_config_json = config_json
                await db.commit()
        await db.execute(text("""
            INSERT INTO amdec_config (nom, parametres, formule, niveaux_criticite, produit_id, active)
            VALUES (:nom, :parametres, :formule, :niveaux, :produit_id, true)
        """), {
            "nom":        payload.get("nom",""),
            "parametres": json.dumps(payload.get("parametres",[]), ensure_ascii=False),
            "formule":    payload.get("formule",""),
            "niveaux":    json.dumps(payload.get("niveaux_criticite",[]), ensure_ascii=False),
            "produit_id": produit_id,
        })
        await db.commit()
        if produit_id:
            await db.execute(text("UPDATE amdec_config SET active=false WHERE produit_id=:pid AND id < (SELECT MAX(id) FROM amdec_config WHERE produit_id=:pid)"), {"pid":produit_id})
        else:
            await db.execute(text("UPDATE amdec_config SET active=false WHERE produit_id IS NULL AND id < (SELECT MAX(id) FROM amdec_config WHERE produit_id IS NULL)"))
        await db.commit()
        return {"ok": True, "message": "Configuration sauvegardée"}
    except Exception as e:
        logger.error(f"Save config: {e}"); raise HTTPException(500, f"Erreur: {str(e)}")


@router.get("/parametrage/matrice")
async def get_matrice_criticite(produit_id: Optional[int] = None, db: AsyncSession = Depends(get_db)):
    """
    Matrice de criticité dynamique — formule EXACTE du produit.
    Limitée à 10×10 pour la lisibilité.
    Axe Y = 1er paramètre, Axe X = 2e paramètre.
    Paramètres supplémentaires : valeur MAX (cas le plus critique).
    """
    config  = await _get_config(db, produit_id)
    params  = config.get("parametres",[])
    niveaux = config.get("niveaux_criticite",[])
    formule = config.get("formule","")

    if not params:
        return {"error": "Aucune configuration AMDEC définie."}
    if not formule:
        return {"error": "Aucune formule définie."}

    p_y    = params[0]
    p_x    = params[1] if len(params) > 1 else params[0]
    autres = params[2:] if len(params) > 2 else []

    # ── Limiter à 10 valeurs max par axe pour la lisibilité
    min_y = int(p_y.get("min") or 1); max_y = int(p_y.get("max") or 10)
    min_x = int(p_x.get("min") or 1); max_x = int(p_x.get("max") or 10)

    MAX_STEPS = 10
    def compute_steps(mn, mx):
        total = mx - mn + 1
        if total <= MAX_STEPS:
            return list(range(mn, mx+1)), 1
        step = max(1, total // MAX_STEPS)
        vals = list(range(mn, mx+1, step))
        if vals[-1] != mx: vals.append(mx)
        return vals[:MAX_STEPS], step

    steps_y, step_y = compute_steps(min_y, max_y)
    steps_x, step_x = compute_steps(min_x, max_x)

    # Pour les paramètres supplémentaires : générer les variantes (min, milieu, max)
    # Chaque matrice 2D est calculée pour chaque combinaison des extras
    extra_vals_list = []
    if autres:
        # Générer toutes combinaisons: pour chaque extra, prendre [min, max]
        import itertools
        extra_ranges = []
        for p_extra in autres:
            mn_e = int(p_extra.get("min") or 1)
            mx_e = int(p_extra.get("max") or 10)
            mid_e = (mn_e + mx_e) // 2
            # Pour une matrice lisible: seulement max (cas le plus critique)
            # mais on expose aussi les autres variantes pour le frontend
            extra_ranges.append([mx_e])  # Par défaut: valeur max (cas critique)
        for combo in itertools.product(*extra_ranges):
            extra_dict = {autres[i]["id"]: combo[i] for i in range(len(autres))}
            extra_vals_list.append(extra_dict)
    else:
        extra_vals_list = [{}]

    # Construire la matrice principale (premiers extras au max = cas le plus critique)
    extra_default = extra_vals_list[0] if extra_vals_list else {}
    lignes = []
    for v_y in steps_y:
        ligne = []
        for v_x in steps_x:
            vals = {p_y["id"]: v_y, p_x["id"]: v_x, **extra_default}
            try:
                npr = round(float(eval(formule, {"__builtins__":{},"math":math}, vals)), 2)
            except:
                npr = v_y * v_x
            ligne.append({"v_y":v_y, "v_x":v_x, "npr":npr, "niveau":_niveau_criticite(npr, config)})
        lignes.append(ligne)

    # Pour chaque paramètre extra: générer aussi sa matrice dédiée (range complet × param_y)
    matrices_extras = []
    for p_extra in autres:
        mn_e = int(p_extra.get("min") or 1)
        mx_e = int(p_extra.get("max") or 10)
        steps_e, _ = compute_steps(mn_e, mx_e)
        # Matrice: p_y × p_extra (p_x au max)
        mx_x = int(p_x.get("max") or 10)
        lignes_e = []
        for v_y in steps_y:
            ligne_e = []
            for v_e in steps_e:
                vals_e = {p_y["id"]: v_y, p_x["id"]: mx_x, p_extra["id"]: v_e}
                for p2 in autres:
                    if p2["id"] != p_extra["id"]:
                        vals_e[p2["id"]] = int(p2.get("max") or 10)
                try:
                    npr_e = round(float(eval(formule, {"__builtins__":{},"math":math}, vals_e)), 2)
                except:
                    npr_e = v_y * v_e
                ligne_e.append({"v_y":v_y, "v_x":v_e, "npr":npr_e, "niveau":_niveau_criticite(npr_e, config)})
            lignes_e.append(ligne_e)
        matrices_extras.append({
            "param": p_extra,
            "param_fixe": p_x,
            "val_fixe": mx_x,
            "matrice": lignes_e,
            "steps_x": steps_e,
        })

    return {
        "param_x":         p_x,
        "param_y":         p_y,
        "params":          params,
        "params_extras":   autres,
        "info_extras":     [f"{p['nom_court']}={p.get('max','max')} (valeur max — cas le plus critique)" for p in autres],
        "formule":         formule,
        "niveaux":         niveaux,
        "matrice":         lignes,
        "matrices_extras": matrices_extras,
        "steps_y":         steps_y,
        "steps_x":         steps_x,
        "nb_params":       len(params),
        "sous_echantillon": step_y > 1 or step_x > 1,
        "nb_lignes_reelles": max_y - min_y + 1,
        "nb_cols_reelles":   max_x - min_x + 1,
    }


# ════════════════════════════════════════════════════════════════════════
# ENDPOINT IMPORT AMDEC EXISTANTE (parser direct Excel)
# ════════════════════════════════════════════════════════════════════════

@router.post("/import-amdec/stream")
async def import_amdec_stream(
    files: List[UploadFile] = File(...),
    nom_produit: str = Form(""),
    produit_id: Optional[int] = Form(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Import AMDEC existante — Parser DIRECT (Excel : pandas, PDF/Word : LLM).
    Extrait toutes les données : métadonnées, 26+ lignes AMDEC, plan surveillance, tableau de bord.
    """
    config = await _get_config(db, produit_id)

    file_data = []
    for f in files:
        ext = Path(f.filename).suffix.lstrip(".").lower()
        if ext not in SUPPORTED_EXTENSIONS: continue
        content = await f.read()
        tmp = tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False)
        tmp.write(content); tmp.close()
        file_data.append((tmp.name, ext, f.filename))

    if not file_data:
        return JSONResponse({"error": "Aucun fichier supporté"}, status_code=400)

    queue = asyncio.Queue()

    async def run_import():
        try:
            TOTAL = len(file_data) + 2
            step  = 0
            all_data = []
            sources  = []

            for path, ext, fname in file_data:
                step += 1
                await queue.put(_sse("progress", step=step, total=TOTAL,
                                     message=f"Parsing {fname}..."))
                try:
                    if ext in ("xlsx","xls"):
                        # ── Parser direct Excel (fiable, exhaustif, rapide)
                        loop = asyncio.get_event_loop()
                        data = await loop.run_in_executor(None, _parse_amdec_excel_direct, path)
                        if data and not data.get("error"):
                            nb = len(data.get("lignes_amdec",[]))
                            await queue.put(_sse("progress", step=step, total=TOTAL,
                                                 message=f"Excel parsé : {nb} lignes AMDEC extraites depuis {fname}"))
                            all_data.append(data); sources.append(fname)
                        else:
                            err_msg = data.get("error","Parsing échoué") if data else "Parsing échoué"
                            await queue.put(_sse("progress", step=step, total=TOTAL,
                                                 message=f"Erreur {fname}: {err_msg}"))
                    else:
                        # ── PDF/Word : extraction texte + LLM
                        text = await _extract_text(path, ext, fname)
                        if not text:
                            continue
                        params_noms = [f"{p['id']} ({p['nom_long']})" for p in config.get("parametres",[])]
                        prompt_import = f"""Fichier AMDEC : "{fname}"
Paramètres configurés : {', '.join(params_noms) or 'F, G, C'}
Formule : {config.get('formule','F*G')}

Extrais TOUTE l'AMDEC de ce document.
=== CONTENU ===
{text[:8000]}
=== FIN ===

JSON :
{{
  "produit_nom":"","processus":"","reference":"","date_doc":"",
  "redacteur":"","approbateur":"","societe":"","client":"",
  "methode_calcul":"F*G",
  "lignes_amdec":[{{
    "num":1,"operation":"","mode_defaillance":"","effets":"","causes":"",
    "F":null,"G":null,"C":null,"F_r":null,"G_r":null,"C_r":null,
    "actions":"","responsable":"","delai":"","statut":""
  }}],
  "plan_surveillance":[]
}}"""
                        raw, err = await _ollama(prompt_import, f"Import-{fname[:20]}",
                                                  system=SYSTEM_IMPORT_AMDEC, timeout=600, num_predict=6000)
                        if not err:
                            data = _parse_json(raw)
                            if data and data.get("lignes_amdec"):
                                all_data.append(data); sources.append(fname)
                finally:
                    try: os.unlink(path)
                    except: pass

            if not all_data:
                await queue.put(_sse("error", message="Aucune AMDEC extraite. Vérifiez le format du fichier.")); return

            step += 1
            total_lignes = sum(len(d.get("lignes_amdec",[])) for d in all_data)
            total_surv   = sum(len(d.get("plan_surveillance",[])) for d in all_data)
            await queue.put(_sse("progress", step=step, total=TOTAL,
                                 message=f"Construction du modèle... ({total_lignes} lignes AMDEC, {total_surv} points surveillance)"))

            # ── Fusionner toutes les données
            primary = all_data[0]
            nom_detect = nom_produit or primary.get("produit_nom","") or primary.get("processus","AMDEC importée")

            # Regrouper les lignes par opération
            ops_from_amdec = {}
            for d in all_data:
                for ligne in d.get("lignes_amdec",[]):
                    op_nom = ligne.get("operation","") or "Opération inconnue"
                    if op_nom not in ops_from_amdec:
                        ops_from_amdec[op_nom] = {"nom":op_nom, "modes":[]}
                    ops_from_amdec[op_nom]["modes"].append(ligne)

            # Statistiques
            all_lignes = []
            for d in all_data:
                all_lignes.extend(d.get("lignes_amdec",[]))

            nb_critiques = sum(1 for l in all_lignes if l.get("C") and int(l.get("C") or 0) >= 50)
            C_max        = max((int(l.get("C") or 0) for l in all_lignes), default=0)
            C_moy        = round(sum(int(l.get("C") or 0) for l in all_lignes) / max(len(all_lignes),1), 1)

            # Construire opérations Agent 1
            operations_list = []
            for idx, (op_nom, op_data) in enumerate(ops_from_amdec.items()):
                operations_list.append({
                    "id":             f"OP-{idx+1:02d}",
                    "ordre":          idx+1,
                    "nom":            op_nom,
                    "description":    f"{len(op_data['modes'])} modes de défaillance analysés",
                    "equipements":    [],
                    "matieres":       [],
                    "parametres_cles": [],
                    "controles_preventifs":  [],
                    "controles_detectifs":   [],
                    "ctq_impactees":  [],
                    "causes_connues": list({m.get("causes","") for m in op_data["modes"] if m.get("causes","")})[:3],
                    "effets_observes":list({m.get("effets","")  for m in op_data["modes"] if m.get("effets","")})[:3],
                    "frequence_panne":"",
                    "temps_retour_panne":"",
                    "actions_correctives": list({m.get("actions","") for m in op_data["modes"] if m.get("actions","")})[:3],
                    "actions_preventives": [],
                    "reclamations_clients":[],
                    "documents_associes":  [],
                    # Données AMDEC complètes pour Agents 2, 3, 4
                    "amdec_import": op_data["modes"],
                })

            model = {
                "produit": {
                    "nom":         nom_detect,
                    "famille":     "À identifier",
                    "description": f"AMDEC importée depuis {', '.join(sources)}",
                    "fonctions":   [],
                    "variantes":   [],
                },
                "exigences": {
                    "client":       [primary.get("client","")],
                    "normatives":   [],
                    "reglementaires":[],
                    "securite":     [],
                },
                "ctq": [],
                "process": {"operations": operations_list},
                "ressources": {"machines":[],"outillages":[],"matieres":[],"operateurs":[]},
                "historique": {"audits":[],"incidents":[],"nc_historiques":[],"tendances":[],"reclamations":[]},
                "matrice_op_ctq": {},
                "lacunes_detectees": [],
                "zones_risque": [],
                "amdec_config":        config,
                "amdec_importee":      True,
                "lignes_amdec_brutes": all_lignes,       # toutes les lignes pour Agents 2,3,4
                "plan_surveillance":   primary.get("plan_surveillance",[]),
                "tableau_bord":        primary.get("tableau_bord",[]),
                "metadata_import": {
                    "societe":             primary.get("societe",""),
                    "client":              primary.get("client",""),
                    "reference":           primary.get("reference",""),
                    "indice":              primary.get("indice",""),
                    "statut_doc":          primary.get("statut_doc",""),
                    "redacteur":           primary.get("redacteur",""),
                    "approbateur":         primary.get("approbateur",""),
                    "date_doc":            primary.get("date_doc",""),
                    "prochaine_revision":  primary.get("prochaine_revision",""),
                    "methode_calcul":      primary.get("methode_calcul","F*G"),
                    "formule_detectee":    primary.get("formule_detectee",""),
                    "niveaux_detectes":    primary.get("niveaux_detectes",[]),
                    "feuilles":            primary.get("feuilles",[]),
                },
                "stats_import": {
                    "nb_lignes_total":   len(all_lignes),
                    "nb_operations":     len(ops_from_amdec),
                    "nb_critiques":      nb_critiques,
                    "C_max":             C_max,
                    "C_moy":             C_moy,
                    "C_r_max":           primary.get("C_r_max", 0),
                    "C_r_moy":           primary.get("C_r_moy", 0.0),
                    "reduction_moy":     primary.get("reduction_moy", 0.0),
                    "nb_surveillance":   len(primary.get("plan_surveillance",[])),
                    "sources":           sources,
                },
                "audit_trail": {
                    "sources_utilisees":     sources,
                    "nb_operations_extraites": len(ops_from_amdec),
                    "nb_lignes_amdec":       len(all_lignes),
                    "champs_deduits":        [],
                    "hypotheses":            [],
                },
                "synthese": (f"AMDEC importée depuis {', '.join(sources)} — "
                             f"{len(all_lignes)} modes de défaillance, "
                             f"{len(ops_from_amdec)} opérations, "
                             f"{nb_critiques} modes critiques (C≥50). "
                             f"C max={C_max}, C moy={C_moy}. "
                             f"Prêt pour analyse par les Agents 2, 3, 4."),
            }

            step += 1
            await queue.put(_sse("progress", step=step, total=TOTAL,
                                 message=f"Sauvegarde BD + RAG ({len(all_lignes)} lignes AMDEC)..."))

            def _cl(lst): return [s for s in (_norm(i) for i in (lst or [])) if s]
            data_db = {
                "nom_produit":          nom_detect,
                "famille":              "À identifier",
                "description":          primary.get("processus","") or f"AMDEC importée de {', '.join(sources)}",
                "variantes":            "[]",
                "fonctions":            "[]",
                "exigences_client":     json.dumps([primary.get("client","")], ensure_ascii=False),
                "exigences_normatives": "[]",
                "ctq_liste":            "[]",
                "operations":           json.dumps([o["nom"] for o in operations_list], ensure_ascii=False),
                "matrice_op_ctq":       "{}",
                "analyse_ia":           json.dumps(model, ensure_ascii=False),
                "amdec_config_json":    json.dumps(config, ensure_ascii=False) if config else None,
                "source_fichier":       ", ".join(sources),
                "statut":               "importe",
            }

            pp = ProduitProcess(**data_db)
            db.add(pp)
            await db.commit(); await db.refresh(pp)
            model["_id"] = pp.id

            # RAG
            rag_tasks = []
            # Indexer les lignes AMDEC pour le chatbot
            lignes_text = f"AMDEC {nom_detect}\n"
            for l in all_lignes:
                lignes_text += f"OP:{l.get('operation','')} | Mode:{l.get('mode_defaillance','')} | F={l.get('F')} G={l.get('G')} C={l.get('C')} | Actions:{l.get('actions','')[:100]}\n"
            rag_tasks.append(_index_rag(lignes_text, f"AMDEC-{nom_detect}-lignes-{pp.id}", pp.id))

            # Indexer les métadonnées
            meta_text = (f"Produit: {nom_detect}\nSociété: {primary.get('societe','')}\n"
                        f"Référence: {primary.get('reference','')}\nDate: {primary.get('date_doc','')}\n"
                        f"Rédacteur: {primary.get('redacteur','')}\nApprobateur: {primary.get('approbateur','')}")
            rag_tasks.append(_index_rag(meta_text, f"AMDEC-{nom_detect}-meta-{pp.id}", pp.id))

            if rag_tasks: await asyncio.gather(*rag_tasks, return_exceptions=True)

            await queue.put(_sse("progress", step=TOTAL, total=TOTAL,
                                  message=f"Import terminé — {len(all_lignes)} modes, {len(ops_from_amdec)} opérations, {nb_critiques} critiques"))
            await queue.put(_sse("done", modele=model))

        except Exception as e:
            logger.error(f"Import AMDEC: {e}")
            await queue.put(_sse("error", message=f"Erreur import: {str(e)}"))
        finally:
            await queue.put(None)

    async def gen():
        task = asyncio.create_task(run_import())
        while True:
            item = await queue.get()
            if item is None: break
            yield item
        await task

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})


# ════════════════════════════════════════════════════════════════════════
# ENDPOINTS ANALYSE STANDARD
# ════════════════════════════════════════════════════════════════════════

@router.post("/stream-fichier")
async def stream_fichier(
    files: List[UploadFile] = File(...),
    nom_produit: str = Form(""),
    operations: str = Form(""), equipements: str = Form(""),
    controles: str = Form(""), exigences: str = Form(""),
    nc_observees: str = Form(""), enrichir_id: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    eid = int(enrichir_id) if enrichir_id and enrichir_id.isdigit() else None
    config = await _get_config(db, eid)

    file_data = []
    for f in files:
        ext = Path(f.filename).suffix.lstrip(".").lower()
        if ext not in SUPPORTED_EXTENSIONS: continue
        content = await f.read()
        tmp = tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False)
        tmp.write(content); tmp.close()
        file_data.append((tmp.name, ext, f.filename))

    if not file_data:
        return JSONResponse({"error": "Aucun fichier supporté"}, status_code=400)

    async def _extract(path, ext, fname):
        try: return await _extract_text(path, ext, fname), fname
        finally:
            try: os.unlink(path)
            except: pass

    results = await asyncio.gather(*[_extract(p, e, f) for p, e, f in file_data], return_exceptions=True)
    docs = [(t, n) for r in results if not isinstance(r, Exception) for t, n in [r]]

    form_parts = []
    for lbl, val in [("Opérations",operations),("Équipements",equipements),
                     ("Contrôles",controles),("Exigences",exigences),("NC",nc_observees)]:
        if val: form_parts.append(f"{lbl}: {val}")

    return StreamingResponse(
        _stream(db, docs, "\n".join(form_parts), nom_produit, eid, config),
        media_type="text/event-stream",
        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"}
    )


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
    eid = int(enrichir_id) if enrichir_id and enrichir_id.isdigit() else None
    config = await _get_config(db, eid)
    parts = []
    if nom_produit:
        parts.append(f"Produit: {nom_produit}" + (f" | Famille: {famille}" if famille else ""))
    for lbl, val in [("Variantes",variantes),("Fonctions",fonctions),("Exigences client",exigences_client),
                     ("Normes",exigences_normatives),("Opérations du process",operations),
                     ("Équipements",equipements),("Paramètres",parametres),("Contrôles",controles)]:
        if val: parts.append(f"{lbl}: {val}")
    if nc_observees:
        p = f"NC observées: {nc_observees}"
        if causes_connues: p += f"\nCauses: {causes_connues}"
        if effets:         p += f"\nEffets: {effets}"
        if source_nc:      p += f"\nSource: {source_nc}"
        parts.append(p)
    if not parts:
        return JSONResponse({"error": "Aucune donnée saisie"}, status_code=400)
    return StreamingResponse(
        _stream(db, [], "\n".join(parts), nom_produit, eid, config),
        media_type="text/event-stream",
        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"}
    )


@router.post("/enrichir/{pp_id}")
async def enrichir(
    pp_id: int, files: List[UploadFile] = File(None),
    operations: str = Form(""), equipements: str = Form(""),
    controles: str = Form(""), nc_observees: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Introuvable")
    config = await _get_config(db, pp_id)

    docs = []
    if files:
        async def _proc(f):
            ext = Path(f.filename).suffix.lstrip(".").lower()
            if ext not in SUPPORTED_EXTENSIONS: return None
            content = await f.read()
            tmp = tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False)
            tmp.write(content); tmp.close()
            try: return await _extract_text(tmp.name, ext, f.filename), f.filename
            finally:
                try: os.unlink(tmp.name)
                except: pass
        results = await asyncio.gather(*[_proc(f) for f in files], return_exceptions=True)
        docs = [r for r in results if r and not isinstance(r, Exception)]

    form_parts = []
    for lbl, val in [("Nouvelles opérations",operations),("Équipements",equipements),("Contrôles",controles),("NC",nc_observees)]:
        if val: form_parts.append(f"{lbl}: {val}")

    return StreamingResponse(
        _stream(db, docs, "\n".join(form_parts), pp.nom_produit, pp_id, config),
        media_type="text/event-stream",
        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"}
    )


# ════════════════════════════════════════════════════════════════════════
# CRUD
# ════════════════════════════════════════════════════════════════════════

@router.get("/")
async def list_all(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).order_by(ProduitProcess.id.asc()))
    result = []
    for numero, pp in enumerate(r.scalars().all(), start=1):
        ops, ctqs = [], []
        nb_modes_amdec = 0
        amdec_importee = False; has_config = False
        famille_affichage = pp.famille or ""
        
        try:
            raw_ops = json.loads(pp.operations or "[]")
            # Handle both string list (AMDEC importée) and dict list (new analysis)
            ops = [o.get("nom","") if isinstance(o,dict) else str(o) for o in raw_ops if o]
        except: pass
        
        try: ctqs = [c.get("designation","") for c in json.loads(pp.ctq_liste or "[]")]
        except: pass
        
        try:
            analyse = json.loads(pp.analyse_ia or "{}")
            amdec_importee = analyse.get("amdec_importee", False)
            # Pour AMDEC importée: compter les modes bruts réels
            if amdec_importee:
                lignes_brutes = analyse.get("lignes_amdec_brutes", [])
                nb_modes_amdec = len(lignes_brutes)
                # Récupérer la famille depuis metadata si "À identifier"
                meta = analyse.get("metadata_import", {})
                if not famille_affichage or famille_affichage == "À identifier":
                    # Déduire la famille depuis le nom produit
                    nom = pp.nom_produit or ""
                    if any(k in nom.upper() for k in ["PCB","CARTE","ÉLECTRONIQUE","ELECTRONIC"]):
                        famille_affichage = "Électronique / Cartes PCB"
                    elif any(k in nom.upper() for k in ["VOILE","NAUTIQUE","SAIL"]):
                        famille_affichage = "Nautique / Voilerie"
                    elif any(k in nom.upper() for k in ["AÉRO","AERO","AVION","COMPOSITE"]):
                        famille_affichage = "Aéronautique / Composite"
                    elif any(k in nom.upper() for k in ["MÉCANIQUE","MECANIQUE","ASSEMBLAGE"]):
                        famille_affichage = "Mécanique / Assemblage"
                    elif meta.get("societe"):
                        famille_affichage = f"Process {meta.get('societe','')}"
                    else:
                        famille_affichage = "Process industriel"
                # Récupérer opérations depuis analyse_ia si ops vide
                if not ops:
                    ops_ia = analyse.get("process", {}).get("operations", [])
                    ops = [o.get("nom","") if isinstance(o,dict) else str(o) for o in ops_ia if o]
        except: pass
        try:
            if pp.amdec_config_json:
                cfg = json.loads(pp.amdec_config_json)
                has_config = bool(cfg and cfg.get("parametres") and cfg.get("formule"))
        except: pass
        result.append({
            "id":               pp.id,
            "numero_affichage": numero,
            "nom_produit":      pp.nom_produit,
            "famille":          famille_affichage or pp.famille or "",
            "description":      pp.description,
            "statut":           pp.statut,
            "source":           pp.source_fichier,
            "nb_operations":    len(ops),
            "nb_ctq":           len(ctqs),
            "nb_modes_amdec":   nb_modes_amdec,  # pour AMDEC importée
            "operations_noms":  ops[:8],
            "ctq_noms":         ctqs[:6],
            "amdec_importee":   amdec_importee,
            "has_amdec_config": has_config,
            "created_at":       pp.created_at.isoformat() if pp.created_at else None,
        })
    return result


@router.get("/{pp_id}")
async def get_one(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Introuvable")
    amdec_config = {}
    if pp.amdec_config_json:
        try: amdec_config = json.loads(pp.amdec_config_json)
        except: pass
    return {
        "id":           pp.id,
        "nom_produit":  pp.nom_produit,
        "famille":      pp.famille,
        "statut":       pp.statut,
        "source":       pp.source_fichier,
        "modele":       json.loads(pp.analyse_ia) if pp.analyse_ia else {},
        "amdec_config": amdec_config,
        "created_at":   pp.created_at.isoformat() if pp.created_at else None,
    }


@router.delete("/{pp_id}")
async def delete_one(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp: raise HTTPException(404, "Introuvable")
    await db.delete(pp); await db.commit()
    return {"ok": True}
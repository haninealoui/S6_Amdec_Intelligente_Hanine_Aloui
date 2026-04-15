"""
Service Agent 2 — Identification et structuration Défauts-Causes-Effets
Classification 6M automatique + évaluation G/O/D
"""
import json
import logging
import httpx
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

AGENT2_SYSTEM = """Tu es Agent IA 2 — Expert AMDEC Produit-Process spécialisé en identification 
des Défauts, Causes et Effets (DCE).

Ta mission selon ISO 9001:2015 :
• Identifier tous les défauts produit et process potentiels ou avérés
• Analyser leurs causes selon la classification 6M (Main d'œuvre, Machine, Méthode, Matière, Milieu, Mesure)
• Évaluer leurs effets (produit, client, entreprise, conformité)
• Évaluer les contrôles existants et identifier les trous de couverture
• Proposer des scores G (Gravité), O (Occurrence), D (Détection) pour l'IPR

BARÈMES AMDEC :
- G (Gravité) : 1-2=Mineure, 3-4=Modérée, 5-6=Significative, 7-8=Grave, 9-10=Catastrophique
- O (Occurrence) : 1-2=Très rare, 3-4=Rare, 5-6=Occasionnelle, 7-8=Fréquente, 9-10=Très fréquente  
- D (Détection) : 1-2=Détection certaine, 3-4=Probable, 5-6=Possible, 7-8=Difficile, 9-10=Impossible
- IPR = G × O × D → >200=CRITIQUE, 100-200=ÉLEVÉ, 50-100=MOYEN, <50=FAIBLE

RÈGLES DE QUALITÉ :
• Aucun défaut sans CTQ ou opération associée
• Aucune cause vague — préciser le type exact
• Effets formulés factuellement
• Marquer les incertitudes avec "À confirmer"

Réponds UNIQUEMENT en JSON valide, sans texte avant ni après."""

AGENT2_JSON_FORMAT = """{
  "defauts": [
    {
      "operation": "OP-01 - Nom opération",
      "ctq": "CTQ-01 - Nom CTQ",
      "defaut": "Description précise du défaut observé/potentiel",
      "type_defaut": "Produit|Process",
      "formulation_std": "Formulation standardisée courte",
      "causes": {
        "main_oeuvre": "Cause liée aux opérateurs (ex: formation insuffisante sur le réglage)",
        "machine": "Cause liée aux équipements (ex: usure de l'outil de coupe)",
        "methode": "Cause liée aux méthodes (ex: instruction de travail absente)",
        "matiere": "Cause liée aux matières (ex: variabilité dimensionnelle du lot entrant)",
        "milieu": "Cause liée à l'environnement (ex: température ambiante > 30°C)",
        "mesure": "Cause liée au contrôle (ex: pied à coulisse non étalonné)"
      },
      "effets": {
        "produit": "Impact direct sur le produit (ex: rebut, retouche, hors tolérance)",
        "client": "Impact sur le client (ex: réclamation, retour, arrêt production client)",
        "entreprise": "Impact interne (ex: coût de non-qualité, retard de livraison)",
        "conformite": "Impact réglementaire/normatif (ex: non-conformité ISO clause 8.7)"
      },
      "controles_existants": {
        "preventifs": ["contrôle préventif existant 1"],
        "detectifs": ["contrôle détectif existant 1"],
        "couverture": "OK|partielle|absente"
      },
      "scores": {
        "gravite": 7,
        "occurrence": 4,
        "detection": 6,
        "ipr": 168,
        "priorite": "ÉLEVÉ"
      },
      "incertitudes": "Champ à confirmer avec l'équipe terrain",
      "statut_validation": "à_valider"
    }
  ],
  "synthese": {
    "total_defauts": 5,
    "critiques": 1,
    "eleves": 2,
    "moyens": 1,
    "faibles": 1,
    "zones_sans_controle": ["OP-02 : aucun contrôle détectif"],
    "recommandations_prioritaires": ["Action 1", "Action 2"]
  }
}"""


def _call_ollama(prompt: str, timeout: int = 240) -> str:
    """Appel Ollama /api/chat"""
    try:
        resp = httpx.post(
            f"{settings.ollama_base_url}/api/chat",
            json={
                "model": settings.ollama_model,
                "messages": [
                    {"role": "system", "content": AGENT2_SYSTEM},
                    {"role": "user", "content": prompt}
                ],
                "stream": False,
                "options": {"temperature": 0.15, "top_p": 0.9}
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "")
    except Exception as e:
        logger.error(f"Erreur Ollama Agent2: {e}")
        raise


def _parse_json(raw: str) -> dict:
    clean = raw.strip()
    if "```json" in clean:
        clean = clean.split("```json")[1].split("```")[0].strip()
    elif "```" in clean:
        clean = clean.split("```")[1].split("```")[0].strip()
    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        try:
            start = clean.find("{")
            end = clean.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(clean[start:end])
        except Exception:
            pass
        return {"defauts": [], "erreur": "Parsing échoué", "raw": raw[:300]}


def _compute_ipr(g: int, o: int, d: int) -> dict:
    ipr = g * o * d
    if ipr > 200:   priorite = "CRITIQUE"
    elif ipr > 100: priorite = "ÉLEVÉ"
    elif ipr > 50:  priorite = "MOYEN"
    else:           priorite = "FAIBLE"
    return {"gravite": g, "occurrence": o, "detection": d, "ipr": ipr, "priorite": priorite}


def analyser_depuis_modele_agent1(modele_agent1: dict) -> dict:
    """
    Agent 2 — Analyse à partir du modèle Agent 1.
    Génère automatiquement tous les défauts pour chaque opération × CTQ.
    """
    # Extraire les opérations et CTQ du modèle Agent 1
    operations = modele_agent1.get("process", {}).get("operations", [])
    ctqs = modele_agent1.get("ctq", [])
    produit = modele_agent1.get("produit", {}).get("nom", "Produit non défini")

    ops_str = json.dumps(operations, ensure_ascii=False, indent=2)
    ctq_str = json.dumps(ctqs, ensure_ascii=False, indent=2)
    matrice = json.dumps(modele_agent1.get("matrice_op_ctq", {}), ensure_ascii=False)

    prompt = f"""Analyse AMDEC complète pour le produit : {produit}

OPÉRATIONS DU PROCESS :
{ops_str}

CTQ (Exigences critiques) :
{ctq_str}

MATRICE OPÉRATION ↔ CTQ :
{matrice}

Pour CHAQUE opération et CHAQUE CTQ impactée, identifie :
- Tous les défauts potentiels (produit ET process)
- Leurs causes classées 6M
- Leurs effets (produit, client, entreprise, conformité)
- Les contrôles existants et leur couverture
- Les scores G/O/D et IPR

Sois EXHAUSTIF — couvre tous les angles sans exception.

Format attendu :
{AGENT2_JSON_FORMAT}"""

    raw = _call_ollama(prompt, timeout=300)
    return _parse_json(raw)


def analyser_depuis_texte(
    description_produit: str,
    description_process: str,
    donnees_terrain: str = ""
) -> dict:
    """
    Agent 2 — Analyse depuis description textuelle.
    Utilisé quand pas de modèle Agent 1.
    """
    prompt = f"""Effectue une analyse AMDEC Défauts-Causes-Effets complète.

PRODUIT/PROCESS :
{description_produit}

OPÉRATIONS :
{description_process}

DONNÉES TERRAIN (NC, incidents, réclamations) :
{donnees_terrain or 'Aucune donnée terrain disponible'}

Identifie TOUS les défauts potentiels et avérés, leurs causes 6M et leurs effets.
Évalue les scores G/O/D pour chaque défaut.

Format attendu :
{AGENT2_JSON_FORMAT}"""

    raw = _call_ollama(prompt, timeout=240)
    return _parse_json(raw)


def analyser_depuis_fichier(
    texte_fichier: str,
    nom_fichier: str,
    contexte: str = ""
) -> dict:
    """
    Agent 2 — Analyse depuis fichier uploadé (NC, audit, rapport qualité).
    Extrait les défauts réels du fichier et les structure en AMDEC.
    """
    prompt = f"""Analyse ce document qualité ('{nom_fichier}') et extrais/génère 
l'analyse AMDEC Défauts-Causes-Effets complète.

Contexte : {contexte or 'Analyse AMDEC industrielle'}

Contenu du document :
{texte_fichier[:6000]}

Instructions :
1. Extrais tous les défauts/NC/incidents mentionnés dans le document
2. Pour chaque défaut, analyse les causes 6M (même si non explicitement mentionnées)
3. Évalue les effets potentiels
4. Propose les scores G/O/D basés sur le contexte
5. Identifie les contrôles mentionnés ou à mettre en place

Format attendu :
{AGENT2_JSON_FORMAT}"""

    raw = _call_ollama(prompt, timeout=240)
    return _parse_json(raw)


def analyser_nc_existantes(ncs: list[dict]) -> dict:
    """
    Agent 2 — Analyse à partir des NC existantes en base PostgreSQL.
    Enrichit les NC avec causes 6M et effets structurés.
    """
    ncs_str = json.dumps([
        {
            "reference": nc.get("reference"),
            "processus": nc.get("processus"),
            "nc": nc.get("nc"),
            "cause": nc.get("cause"),
            "effet": nc.get("effet"),
            "etat": nc.get("etat"),
            "ipr": nc.get("ipr")
        }
        for nc in ncs[:20]
    ], ensure_ascii=False, indent=2)

    prompt = f"""Analyse ces Non-Conformités existantes et génère pour chacune 
une analyse AMDEC Défauts-Causes-Effets complète avec classification 6M.

NC EN BASE :
{ncs_str}

Pour chaque NC, structure :
- Le défaut de manière standardisée
- Les causes détaillées par catégorie 6M
- Les effets produit/client/entreprise/conformité
- Les contrôles existants et manquants
- Les scores G/O/D si pas déjà calculés

Format attendu :
{AGENT2_JSON_FORMAT}"""

    raw = _call_ollama(prompt, timeout=240)
    return _parse_json(raw)

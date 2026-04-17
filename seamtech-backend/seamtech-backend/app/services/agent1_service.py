"""
Service Agent 1 — Modélisation Produit-Process via llama3.2
"""
import json
import logging
import httpx
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

AGENT1_SYSTEM = """Tu es Agent IA 1 — Expert en Modélisation Produit-Process pour AMDEC (ISO 9001:2015).

Ta mission : transformer les informations sur un produit et son process de fabrication en une 
modélisation structurée et exploitable pour une analyse AMDEC.

Tu dois produire :
1. Description structurée du produit et ses variantes
2. Fonctions principales et exigences CTQ (Critical To Quality)
3. Décomposition du process en opérations séquencées
4. Équipements et ressources par opération
5. Contrôles existants (préventifs et détectifs)
6. Paramètres clés par opération
7. Matrice Opération ↔ CTQ (quelle opération impacte quelle exigence)
8. Exigences clients, normatives (ISO, réglementaire), sécurité

Réponds UNIQUEMENT en JSON valide, sans texte avant ni après.
Sois exhaustif — ne laisse aucun angle mort."""

AGENT1_JSON_FORMAT = """{
  "produit": {
    "nom": "Nom du produit",
    "famille": "Famille produit",
    "variantes": ["variante 1", "variante 2"],
    "fonctions_principales": ["fonction 1", "fonction 2"],
    "description": "Description générale"
  },
  "exigences": {
    "client": ["exigence client 1", "exigence client 2"],
    "normatives": ["ISO 9001", "autre norme"],
    "reglementaires": ["réglementation 1"],
    "securite": ["exigence SST 1"]
  },
  "ctq": [
    {
      "id": "CTQ-01",
      "designation": "Nom CTQ",
      "specification": "Valeur ou critère",
      "unite": "mm / % / autre",
      "critique": true
    }
  ],
  "process": {
    "operations": [
      {
        "id": "OP-01",
        "nom": "Nom de l'opération",
        "description": "Description détaillée",
        "equipements": ["équipement 1", "équipement 2"],
        "parametres_cles": ["paramètre 1 : valeur", "paramètre 2 : valeur"],
        "controles_preventifs": ["contrôle préventif 1"],
        "controles_detectifs": ["contrôle détectif 1"],
        "ctq_impactees": ["CTQ-01", "CTQ-02"],
        "ressources_humaines": "Compétences requises",
        "documents_associes": ["instruction OP-01", "enregistrement"]
      }
    ]
  },
  "matrice_op_ctq": {
    "OP-01": ["CTQ-01", "CTQ-02"],
    "OP-02": ["CTQ-01"]
  },
  "zones_risque": ["Zone sans contrôle détectif", "Opération critique non documentée"],
  "synthese": "Résumé de la modélisation en 3-5 phrases"
}"""


def _call_ollama(prompt: str, system: str, timeout: int = 180) -> str:
    """Appel Ollama /api/chat avec llama3.2"""
    try:
        resp = httpx.post(
            f"{settings.ollama_base_url}/api/chat",
            json={
                "model": settings.ollama_model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt}
                ],
                "stream": False,
                "options": {"temperature": 0.2, "top_p": 0.9}
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "")
    except Exception as e:
        logger.error(f"Erreur Ollama Agent1: {e}")
        raise


def _parse_json_response(raw: str) -> dict:
    """Parse la réponse JSON d'Ollama proprement"""
    clean = raw.strip()
    # Supprimer les balises markdown
    if "```json" in clean:
        clean = clean.split("```json")[1].split("```")[0].strip()
    elif "```" in clean:
        clean = clean.split("```")[1].split("```")[0].strip()
    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        # Tentative de récupération partielle
        logger.warning("JSON invalide — tentative de récupération")
        try:
            start = clean.find("{")
            end = clean.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(clean[start:end])
        except Exception:
            pass
        return {"erreur": "Parsing JSON échoué", "raw": raw[:500]}


def modeliser_depuis_texte(description: str) -> dict:
    """
    Agent 1 — Mode texte libre.
    L'utilisateur décrit le produit et son process en texte.
    L'IA structure tout automatiquement.
    """
    prompt = f"""Analyse cette description de produit/process et génère la modélisation AMDEC complète.

Description fournie par l'utilisateur :
{description}

Format de sortie attendu :
{AGENT1_JSON_FORMAT}

Génère une modélisation exhaustive et cohérente. Pour les informations non précisées, 
propose des valeurs typiques basées sur le contexte industriel."""

    raw = _call_ollama(prompt, AGENT1_SYSTEM, timeout=180)
    return _parse_json_response(raw)


def modeliser_depuis_fichier(texte_extrait: str, nom_fichier: str) -> dict:
    """
    Agent 1 — Mode fichier uploadé.
    Extrait et structure les données depuis le contenu du fichier.
    """
    prompt = f"""Analyse le contenu de ce fichier industriel ('{nom_fichier}') et extrais 
toute l'information pour construire la modélisation Produit-Process AMDEC complète.

Contenu du fichier :
{texte_extrait[:6000]}

Format de sortie attendu :
{AGENT1_JSON_FORMAT}

Extrais toutes les informations disponibles. Pour les champs manquants, indique "À préciser"."""

    raw = _call_ollama(prompt, AGENT1_SYSTEM, timeout=180)
    return _parse_json_response(raw)


def modeliser_depuis_formulaire(
    nom_produit: str,
    fonctions: str,
    operations: str,
    equipements: str,
    controles: str,
    exigences: str,
    variantes: str = ""
) -> dict:
    """
    Agent 1 — Mode formulaire manuel.
    L'utilisateur remplit les champs et l'IA enrichit et structure.
    """
    prompt = f"""À partir de ces informations saisies manuellement, génère la modélisation 
Produit-Process AMDEC complète et enrichie.

Produit : {nom_produit}
Variantes : {variantes or 'Non précisé'}
Fonctions principales : {fonctions}
Opérations du process : {operations}
Équipements utilisés : {equipements}
Contrôles existants : {controles}
Exigences (client/normatives) : {exigences}

Format de sortie attendu :
{AGENT1_JSON_FORMAT}

Enrichis les données fournies avec des éléments typiques du secteur industriel.
Identifie les CTQ probables et la matrice Opération-CTQ."""

    raw = _call_ollama(prompt, AGENT1_SYSTEM, timeout=180)
    return _parse_json_response(raw)












def modeliser_unifie(type_input: str, data: dict) -> dict:
    """
    Fonction unifiée pour appeler le bon mode de modélisation
    """

    if type_input == "texte":
        return modeliser_depuis_texte(
            description=data.get("description", "")
        )

    elif type_input == "fichier":
        return modeliser_depuis_fichier(
            texte_extrait=data.get("texte", ""),
            nom_fichier=data.get("nom_fichier", "fichier")
        )

    elif type_input == "formulaire":
        return modeliser_depuis_formulaire(
            nom_produit=data.get("nom_produit", ""),
            fonctions=data.get("fonctions", ""),
            operations=data.get("operations", ""),
            equipements=data.get("equipements", ""),
            controles=data.get("controles", ""),
            exigences=data.get("exigences", ""),
            variantes=data.get("variantes", "")
        )

    else:
        return {"erreur": "type_input invalide"}
"""
Service Agent 2 — Défauts/Causes/Effets AMDEC
6 étapes cahier des charges
"""
import json, logging
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

SYSTEM = """Tu es un expert AMDEC Processus ISO 9001:2015.
Mission : transformer le modèle Produit-Process en table AMDEC Défauts-Causes-Effets.

ÉTAPES :
1. Pour chaque CTQ × opération : génère TOUS les défauts typiques
2. Causes 6M précises (jamais cause vague)
3. Effets 4 niveaux : produit, client, entreprise, conformité
4. Contrôles existants + trous de couverture
5. Déduplification + normalisation vocabulaire
6. Marquer incertitudes "À confirmer"

F×G = C : ≤15=Vert | 16-30=Jaune | 31-50=Orange | >50=Rouge
TYPE : Fonctionnel / Dimensionnel / Esthétique / Performance / Sécurité / Process / Réglementaire
CATÉGORIE : Critique / Majeure / Mineure
JSON UNIQUEMENT."""

JSON_FORMAT = """{
  "defauts": [
    {
      "operation": "OP-01 — Nom",
      "operation_numero": 1,
      "ctq_liee": "CTQ-01",
      "defaut": "Description précise",
      "type_defaut": "Fonctionnel",
      "categorie": "Majeure",
      "effets": {
        "produit": "Rebut / retouche",
        "client": "Réclamation",
        "entreprise": "Coût NC",
        "conformite": "Non-conformité ISO 8.7"
      },
      "causes_6m": {
        "main_oeuvre": "Cause précise opérateur",
        "machine": "Cause précise équipement",
        "methode": "Cause précise méthode",
        "matiere": "Cause précise matière",
        "milieu": "Cause précise milieu",
        "mesure": "Cause précise contrôle"
      },
      "controles_existants": {
        "preventifs": ["contrôle préventif"],
        "detectifs": ["contrôle détectif"],
        "couverture": "OK|partielle|absente",
        "trous": "Description trou"
      },
      "frequence": 5,
      "gravite": 8,
      "criticite": 40,
      "niveau_criticite": "Orange",
      "frequence_residuelle": 3,
      "gravite_residuelle": 8,
      "criticite_residuelle": 24,
      "actions_correctives": ["AC précise"],
      "actions_preventives": ["AP"],
      "responsable": "Service",
      "delai": "2 semaines",
      "incertitudes": "À confirmer"
    }
  ],
  "audit_trail": {
    "sources": ["Agent 1"],
    "hypotheses": [],
    "doublons_supprimes": 0,
    "version": "1.0"
  },
  "synthese": {
    "total_defauts": 10,
    "rouge": 1, "orange": 3, "jaune": 4, "vert": 2,
    "criticite_max": 54,
    "criticite_moyenne": 28.5,
    "operations_a_risque": ["OP-03"],
    "defauts_sans_controle": ["défaut X"],
    "recommandations": ["Action 1"]
  }
}"""


def _compute_criticite(f: int, g: int) -> dict:
    c = f * g
    if c > 50:   niv = "Rouge"
    elif c > 30: niv = "Orange"
    elif c > 15: niv = "Jaune"
    else:        niv = "Vert"
    return {"criticite": c, "niveau": niv}

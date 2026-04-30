"""
Intégration API QALITAS
QALITAS expose une API REST standard.
Ce module envoie les données Agent1 et Agent2 vers QALITAS.
"""
import httpx
import logging
import json
from typing import Optional
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class QalitasClient:
    """
    Client API QALITAS.
    Configurez QALITAS_URL et QALITAS_TOKEN dans votre .env
    """

    def __init__(self):
        self.base_url = getattr(settings, "qalitas_url", "https://votre-instance.qalitas.fr/api")
        self.token    = getattr(settings, "qalitas_token", "")
        self.headers  = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def test_connexion(self) -> dict:
        """Teste la connexion à l'API QALITAS"""
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.get(f"{self.base_url}/health", headers=self.headers)
                return {"ok": r.status_code == 200, "status": r.status_code}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def creer_amdec(self, modele_agent1: dict) -> Optional[str]:
        """
        Crée une entrée AMDEC dans QALITAS depuis le modèle Agent 1.
        Retourne l'ID QALITAS créé.
        """
        produit = modele_agent1.get("produit", {})
        payload = {
            "type": "AMDEC_PROCESS",
            "produit": {
                "nom": produit.get("nom"),
                "famille": produit.get("famille"),
                "variantes": produit.get("variantes", []),
                "fonctions": produit.get("fonctions", []),
            },
            "exigences": modele_agent1.get("exigences", {}),
            "ctq": modele_agent1.get("ctq", []),
            "operations": modele_agent1.get("process", {}).get("operations", []),
            "matrice_op_ctq": modele_agent1.get("matrice_op_ctq", {}),
        }
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                r = await c.post(f"{self.base_url}/amdec", headers=self.headers, json=payload)
                if r.status_code in (200, 201):
                    data = r.json()
                    return data.get("id") or data.get("amdec_id")
        except Exception as e:
            logger.error(f"QALITAS creer_amdec: {e}")
        return None

    async def pousser_defauts(self, amdec_id: str, defauts: list) -> bool:
        """
        Pousse les défauts Agent 2 dans une AMDEC QALITAS existante.
        """
        lignes = []
        for d in defauts:
            causes = d.get("causes", {})
            effets  = d.get("effets", {})
            scores  = d.get("scores", {})
            lignes.append({
                "operation": d.get("operation"),
                "ctq": d.get("ctq"),
                "mode_defaillance": d.get("defaut"),
                "type": d.get("type_defaut"),
                "causes": {
                    "6M": {
                        "main_oeuvre": causes.get("main_oeuvre"),
                        "machine":     causes.get("machine"),
                        "methode":     causes.get("methode"),
                        "matiere":     causes.get("matiere"),
                        "milieu":      causes.get("milieu"),
                        "mesure":      causes.get("mesure"),
                    }
                },
                "effets": {
                    "produit":    effets.get("produit"),
                    "client":     effets.get("client"),
                    "entreprise": effets.get("entreprise"),
                    "conformite": effets.get("conformite"),
                },
                "controles": {
                    "preventifs": d.get("controles_existants", {}).get("preventifs", []),
                    "detectifs":  d.get("controles_existants", {}).get("detectifs",  []),
                    "couverture": d.get("controles_existants", {}).get("couverture", "absente"),
                },
                "cotation": {
                    "gravite":    scores.get("gravite"),
                    "occurrence": scores.get("occurrence"),
                    "detection":  scores.get("detection"),
                    "ipr":        scores.get("ipr"),
                    "priorite":   scores.get("priorite"),
                },
            })
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                r = await c.post(
                    f"{self.base_url}/amdec/{amdec_id}/lignes",
                    headers=self.headers,
                    json={"lignes": lignes}
                )
                return r.status_code in (200, 201)
        except Exception as e:
            logger.error(f"QALITAS pousser_defauts: {e}")
        return False

    async def creer_nc(self, nc: dict) -> Optional[str]:
        """Crée une NC dans QALITAS"""
        payload = {
            "reference":    nc.get("reference"),
            "processus":    nc.get("processus"),
            "description":  nc.get("nc"),
            "cause":        nc.get("cause"),
            "effet":        nc.get("effet"),
            "statut":       nc.get("etat"),
            "gravite":      nc.get("gravite"),
            "occurrence":   nc.get("occurrence"),
            "detection":    nc.get("detection"),
            "ipr":          nc.get("ipr"),
            "priorite":     nc.get("priorite"),
            "action":       nc.get("action_corrective"),
        }
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                r = await c.post(f"{self.base_url}/nc", headers=self.headers, json=payload)
                if r.status_code in (200, 201):
                    return r.json().get("id")
        except Exception as e:
            logger.error(f"QALITAS creer_nc: {e}")
        return None


qalitas = QalitasClient()

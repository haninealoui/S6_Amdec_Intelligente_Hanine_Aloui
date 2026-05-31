"""
Calcul AMDEC — Barèmes SEAMTECH
"""

GRAVITE_MAP = {
    "Mineure": 2, "Point sensible": 3,
    "Majeure": 5, "Grave": 7, "Catastrophique": 10,
}
FREQUENCE_MAP = {
    "FRQ-002 : Ponctuelle": 4,
    "FRQ-001 : Répétitive": 7,
    "FRQ-003 : Très fréquente": 10,
}
DETECTION_MAP = {
    "Clôturée": 2, "Réalisé(e)": 3, "Programmé(e)": 5,
    "En cours": 7, "Approuvé(e)": 4, "Annulé(e)": 9,
}

# Mapping numérique direct (si les fichiers contiennent déjà des chiffres)
def _clamp(v: int, lo=1, hi=10) -> int:
    return max(lo, min(hi, int(v)))


def compute_amdec(intensite: str = "", frequence: str = "", etat: str = "",
                  g_raw: int = None, f_raw: int = None, d_raw: int = None) -> dict:
    """
    Calcule G, F (occurrence), D et IPR.
    Accepte soit les libellés SEAMTECH, soit des valeurs numériques brutes.
    """
    G = _clamp(g_raw) if g_raw is not None else GRAVITE_MAP.get(intensite, 5)
    F = _clamp(f_raw) if f_raw is not None else FREQUENCE_MAP.get(frequence, 4)
    D = _clamp(d_raw) if d_raw is not None else DETECTION_MAP.get(etat, 7)
    IPR = G * F * D

    if IPR > 200:   priorite = "CRITIQUE"
    elif IPR > 100: priorite = "ÉLEVÉ"
    elif IPR > 50:  priorite = "MOYEN"
    else:           priorite = "FAIBLE"

    return {"gravite": G, "occurrence": F, "detection": D,
            "ipr": IPR, "criticite": float(IPR), "priorite": priorite}


def compute_residuel(g: int, f: int, d: int) -> dict:
    ipr = g * f * d
    return {"gravite_residuel": g, "occurrence_residuel": f,
            "detection_residuel": d, "ipr_residuel": ipr}


def get_kpi_status(cible_min: float, cible_max: float, resultat: float) -> str:
    if cible_min == cible_max:
        return "OK" if resultat >= cible_min * 0.95 else ("ALERTE" if resultat >= cible_min * 0.80 else "KO")
    if cible_min <= resultat <= cible_max:
        return "OK"
    if resultat > cible_max * 1.2 or resultat < cible_min * 0.8:
        return "KO"
    return "ALERTE"


def get_kpi_impact_f(statut: str) -> str:
    return {"KO": "F élevée (7-10)", "ALERTE": "F moyenne (4-7)"}.get(statut, "F faible (1-4)")

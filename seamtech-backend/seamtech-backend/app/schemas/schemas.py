from pydantic import BaseModel, Field
from typing import Optional, List, Any
from datetime import datetime


# ── Non-Conformité ───────────────────────────────────────────
class NCBase(BaseModel):
    reference: str
    processus: Optional[str] = None
    sous_processus: Optional[str] = None
    operation: Optional[str] = None
    service: Optional[str] = None
    poste: Optional[str] = None
    composant: Optional[str] = None
    responsable: Optional[str] = None
    nc: str
    description: Optional[str] = None
    type_nc: Optional[str] = None
    source: Optional[str] = None
    cause: Optional[str] = None
    cause_racine: Optional[str] = None
    effet: Optional[str] = None
    effet_client: Optional[str] = None
    effet_interne: Optional[str] = None
    intensite: Optional[str] = None
    frequence: Optional[str] = None
    etat: Optional[str] = None
    gravite: Optional[int] = None
    occurrence: Optional[int] = None
    detection: Optional[int] = None
    ipr: Optional[int] = None
    criticite: Optional[float] = None
    priorite: Optional[str] = None
    gravite_residuel: Optional[int] = None
    occurrence_residuel: Optional[int] = None
    detection_residuel: Optional[int] = None
    ipr_residuel: Optional[int] = None
    action_corrective: Optional[str] = None
    action_preventive: Optional[str] = None
    action_detection: Optional[str] = None
    delai_action: Optional[str] = None
    avancement: Optional[str] = None
    date_detection: Optional[str] = None
    date_ouverture: Optional[str] = None
    date_echeance: Optional[str] = None
    date_cloture: Optional[str] = None
    commentaire_ia: Optional[str] = None
    confiance_extraction: Optional[float] = None
    donnees_manquantes: Optional[str] = None
    fichier_id: Optional[int] = None


class NCCreate(NCBase):
    pass


class NCResponse(NCBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class NCListResponse(BaseModel):
    total: int
    items: List[NCResponse]


# ── Fichier ──────────────────────────────────────────────────
class FichierResponse(BaseModel):
    id: int
    nom_original: str
    taille_bytes: Optional[int] = None
    extension: Optional[str] = None
    statut: str
    nc_extraites: int
    chunks_crees: int
    rag_indexe: bool
    created_at: Optional[datetime] = None
    processed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ── KPI ─────────────────────────────────────────────────────
class KPIResponse(BaseModel):
    id: int
    processus: str
    indicateur: str
    periode: Optional[str] = None
    cible_min: Optional[float] = None
    cible_max: Optional[float] = None
    resultat: Optional[float] = None
    statut: Optional[str] = None
    impact_f: Optional[str] = None

    class Config:
        from_attributes = True


# ── Chat / RAG ───────────────────────────────────────────────
class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    historique: Optional[List[dict]] = []


class ChatResponse(BaseModel):
    reponse: str
    sources: Optional[List[str]] = []
    chunks_utilises: Optional[int] = 0


# ── Saisie manuelle ──────────────────────────────────────────
class ManualNCRequest(BaseModel):
    processus: str
    service: Optional[str] = None
    operation: Optional[str] = None
    nc: str
    description: Optional[str] = None
    type_nc: Optional[str] = "Process"
    source: Optional[str] = "Audit Interne"
    intensite: str = "Mineure"
    frequence: str = "FRQ-002 : Ponctuelle"
    etat: str = "En cours"
    cause: Optional[str] = None
    responsable: Optional[str] = None
    delai_action: Optional[str] = None


# ── Dashboard ────────────────────────────────────────────────
class DashboardStats(BaseModel):
    total_nc: int
    nc_critiques: int
    nc_en_cours: int
    nc_cloturees: int
    ipr_moyen: float
    par_processus: dict
    top10: List[NCResponse]

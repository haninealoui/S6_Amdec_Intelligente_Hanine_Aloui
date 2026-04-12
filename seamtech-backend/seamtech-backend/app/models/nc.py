"""
Modèle NonConformite — tous les attributs AMDEC étendus
"""
from sqlalchemy import Column, Integer, String, Float, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class NonConformite(Base):
    __tablename__ = "non_conformites"

    # ── Clés ────────────────────────────────────────────────
    id          = Column(Integer, primary_key=True, index=True)
    reference   = Column(String(100), unique=True, index=True, nullable=False)

    # ── Identification AMDEC ─────────────────────────────────
    processus         = Column(String(300), index=True)   # Processus concerné
    sous_processus    = Column(String(300))               # Sous-processus (si disponible)
    operation         = Column(String(300))               # Opération / étape du processus
    service           = Column(String(200))               # Service responsable
    poste             = Column(String(200))               # Poste de travail / machine
    composant         = Column(String(200))               # Composant / pièce concernée
    responsable       = Column(String(200))               # Responsable de l'action

    # ── Description ─────────────────────────────────────────
    nc                = Column(Text, nullable=False)      # Intitulé NC / mode de défaillance
    description       = Column(Text)                      # Description détaillée
    type_nc           = Column(String(50))                # Process / Produit / Système / Autres
    source            = Column(String(100))               # Audit Interne / Certification / ...

    # ── Analyse causale ──────────────────────────────────────
    cause             = Column(Text)                      # Cause(s) de la défaillance
    cause_racine      = Column(Text)                      # Cause racine identifiée
    effet             = Column(Text)                      # Effet sur client / processus
    effet_client      = Column(Text)                      # Effet spécifique côté client
    effet_interne     = Column(Text)                      # Effet spécifique interne

    # ── Cotation brute (avant actions) ───────────────────────
    intensite         = Column(String(50))                # Mineure / Majeure / Grave / Catastrophique
    frequence         = Column(String(50))                # FRQ-001 / FRQ-002 / FRQ-003
    etat              = Column(String(50), index=True)    # En cours / Clôturée / Programmé(e)

    # ── Scores AMDEC calculés ────────────────────────────────
    gravite           = Column(Integer)                   # G  (1-10)
    occurrence        = Column(Integer)                   # O  alias Fréquence (1-10)
    detection         = Column(Integer)                   # D  (1-10)
    ipr               = Column(Integer, index=True)       # IPR = G × O × D
    criticite         = Column(Float)                     # Alias IPR (certains docs utilisent ce terme)
    priorite          = Column(String(20))                # CRITIQUE / ÉLEVÉ / MOYEN / FAIBLE

    # ── Cotation résiduelle (après actions) ──────────────────
    gravite_residuel      = Column(Integer)
    occurrence_residuel   = Column(Integer)
    detection_residuel    = Column(Integer)
    ipr_residuel          = Column(Integer)

    # ── Actions ─────────────────────────────────────────────
    action_corrective     = Column(Text)                  # Action corrective mise en place
    action_preventive     = Column(Text)                  # Action préventive recommandée
    action_detection      = Column(Text)                  # Moyen de détection / contrôle
    delai_action          = Column(String(100))           # Délai de réalisation
    avancement            = Column(String(100))           # % ou statut d'avancement

    # ── Dates ────────────────────────────────────────────────
    date_detection        = Column(String(30))
    date_ouverture        = Column(String(30))
    date_echeance         = Column(String(30))
    date_cloture          = Column(String(30))

    # ── IA / RAG ────────────────────────────────────────────
    commentaire_ia        = Column(Text)                  # Analyse générée par l'IA
    confiance_extraction  = Column(Float, default=1.0)    # Score confiance extraction (0-1)
    donnees_manquantes    = Column(Text)                  # JSON des champs manquants

    # ── Lien fichier source ──────────────────────────────────
    fichier_id    = Column(Integer, ForeignKey("fichiers.id"), nullable=True)
    fichier       = relationship("Fichier", back_populates="non_conformites")

    # ── Timestamps ──────────────────────────────────────────
    created_at    = Column(DateTime(timezone=True), server_default=func.now())
    updated_at    = Column(DateTime(timezone=True), onupdate=func.now())

    def __repr__(self):
        return f"<NC {self.reference} IPR={self.ipr} [{self.priorite}]>"

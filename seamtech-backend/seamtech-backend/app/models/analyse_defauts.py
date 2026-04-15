"""
Modèle Agent 2 — Analyse Défauts-Causes-Effets (AMDEC unifiée)
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class AnalyseDefauts(Base):
    """Table principale Agent 2 — une ligne = un défaut analysé"""
    __tablename__ = "analyse_defauts"

    id              = Column(Integer, primary_key=True, index=True)

    # ── Lien Agent 1 ──────────────────────────────────────
    produit_process_id = Column(Integer, ForeignKey("produit_process.id"), nullable=True)
    produit_process    = relationship("ProduitProcess", back_populates="analyses_defauts")

    # ── Contexte ──────────────────────────────────────────
    produit         = Column(String(300))    # Nom produit/variante
    operation       = Column(String(300))    # Opération concernée
    ctq             = Column(String(300))    # CTQ / exigence liée

    # ── Défaut ────────────────────────────────────────────
    defaut          = Column(Text, nullable=False)   # Description du défaut
    type_defaut     = Column(String(100))    # Produit / Process
    formulation_std = Column(Text)           # Formulation standardisée QALITAS

    # ── Causes classées 6M ────────────────────────────────
    cause_main_oeuvre   = Column(Text)   # Main d'œuvre (compétence, fatigue...)
    cause_machine       = Column(Text)   # Machine/outillage (usure, panne...)
    cause_methode       = Column(Text)   # Méthode (instruction absente...)
    cause_matiere       = Column(Text)   # Matière (variabilité lot, humidité...)
    cause_milieu        = Column(Text)   # Milieu (température, poussière...)
    cause_mesure        = Column(Text)   # Mesure (moyen non étalonné...)
    causes_json         = Column(Text)   # JSON complet toutes causes

    # ── Effets ────────────────────────────────────────────
    effet_produit       = Column(Text)   # Effet sur le produit (rebut, retouche...)
    effet_client        = Column(Text)   # Effet client (réclamation, retour...)
    effet_entreprise    = Column(Text)   # Effet entreprise (coût, image...)
    effet_conformite    = Column(Text)   # Impact conformité (ISO, réglementaire...)
    effets_json         = Column(Text)   # JSON complet tous effets

    # ── Contrôles ─────────────────────────────────────────
    controles_preventifs    = Column(Text)
    controles_detectifs     = Column(Text)
    couverture_controle     = Column(String(20))  # OK / partielle / absente

    # ── Scores AMDEC (à remplir après Agent 2) ────────────
    gravite         = Column(Integer)    # G
    occurrence      = Column(Integer)    # O
    detection       = Column(Integer)    # D
    ipr             = Column(Integer)    # IPR = G × O × D
    priorite        = Column(String(20)) # CRITIQUE / ÉLEVÉ / MOYEN / FAIBLE

    # ── Metadata IA ───────────────────────────────────────
    commentaire_ia      = Column(Text)
    incertitudes        = Column(Text)   # Champs "à confirmer"
    confiance           = Column(Float, default=1.0)
    statut_validation   = Column(String(50), default="à_valider")  # à_valider / validé

    # ── Source ────────────────────────────────────────────
    source_donnees  = Column(String(200))  # NC historiques / audit / terrain / manuel

    created_at  = Column(DateTime(timezone=True), server_default=func.now())
    updated_at  = Column(DateTime(timezone=True), onupdate=func.now())

    def __repr__(self):
        return f"<Défaut: {self.defaut[:50]} | IPR={self.ipr}>"

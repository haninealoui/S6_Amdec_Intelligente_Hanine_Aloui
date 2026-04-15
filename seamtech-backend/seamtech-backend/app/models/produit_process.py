"""
Modèle Agent 1 — Modélisation Produit-Process
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class ProduitProcess(Base):
    """Modèle Produit-Process structuré par Agent 1"""
    __tablename__ = "produit_process"

    id              = Column(Integer, primary_key=True, index=True)

    # ── Identification produit ─────────────────────────────
    nom_produit     = Column(String(300), nullable=False)
    variantes       = Column(Text)           # JSON liste variantes
    fonctions       = Column(Text)           # Fonctions principales
    famille         = Column(String(200))    # Famille produit

    # ── Exigences ─────────────────────────────────────────
    exigences_client       = Column(Text)
    exigences_normatives   = Column(Text)    # ISO, réglementaire
    ctq_liste              = Column(Text)    # JSON liste CTQ (Critical To Quality)

    # ── Process ───────────────────────────────────────────
    operations        = Column(Text)         # JSON liste opérations structurées
    equipements       = Column(Text)         # JSON équipements par opération
    controles         = Column(Text)         # JSON contrôles existants
    parametres_cles   = Column(Text)         # JSON paramètres clés

    # ── Matrice Opération ↔ CTQ ───────────────────────────
    matrice_op_ctq    = Column(Text)         # JSON matrice de liaison

    # ── Résultat IA ───────────────────────────────────────
    analyse_ia        = Column(Text)         # Analyse complète générée par llama3.2
    statut            = Column(String(50), default="brouillon")  # brouillon / validé
    source_fichier    = Column(String(300))  # Fichier source si upload

    # ── Timestamps ────────────────────────────────────────
    created_at  = Column(DateTime(timezone=True), server_default=func.now())
    updated_at  = Column(DateTime(timezone=True), onupdate=func.now())

    # ── Relations ─────────────────────────────────────────
    analyses_defauts = relationship("AnalyseDefauts", back_populates="produit_process")

    def __repr__(self):
        return f"<ProduitProcess {self.nom_produit}>"

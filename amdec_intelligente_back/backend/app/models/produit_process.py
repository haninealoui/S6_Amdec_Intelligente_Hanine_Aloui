"""
Modèle Agent 1 — Produit / Process
Un enregistrement = une modélisation complète d'un produit avec ses opérations
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class ProduitProcess(Base):
    __tablename__ = "produit_process"

    id                   = Column(Integer, primary_key=True, index=True)

    # Identification
    nom_produit          = Column(String(300), nullable=False)
    famille              = Column(String(200))
    description          = Column(Text)
    variantes            = Column(Text)          # JSON list
    fonctions            = Column(Text)          # JSON list

    # Exigences
    exigences_client     = Column(Text)          # JSON list
    exigences_normatives = Column(Text)          # JSON list

    # CTQ
    ctq_liste            = Column(Text)          # JSON list of {id, designation, specification, unite, critique}

    # Opérations du process
    operations           = Column(Text)          # JSON list of operations complètes

    # Matrice Op ↔ CTQ
    matrice_op_ctq       = Column(Text)          # JSON {OP-01: [CTQ-01, ...]}

    # Résultat IA complet
    analyse_ia           = Column(Text)          # JSON complet retourné par llama3.2

    # Métadonnées
    source_fichier       = Column(String(500))   # nom(s) fichier(s) source
    statut               = Column(String(50), default="brouillon")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relation vers les modes de défaillance (Agent 2)
    modes_defaillance = relationship("ModeDefaillance", back_populates="produit_process",
                                     cascade="all, delete-orphan")

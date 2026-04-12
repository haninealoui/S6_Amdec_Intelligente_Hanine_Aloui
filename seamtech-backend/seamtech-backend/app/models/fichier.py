from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class Fichier(Base):
    __tablename__ = "fichiers"

    id              = Column(Integer, primary_key=True, index=True)
    nom_original    = Column(String(255), nullable=False)
    nom_stockage    = Column(String(255), nullable=False)
    chemin          = Column(String(500), nullable=False)
    taille_bytes    = Column(Integer)
    type_mime       = Column(String(100))
    extension       = Column(String(10))
    contenu_texte   = Column(Text)           # Texte brut extrait (tronqué à 100k)

    # Statut traitement : uploaded → processing → done / error
    statut          = Column(String(50), default="uploaded")
    nc_extraites    = Column(Integer, default=0)
    chunks_crees    = Column(Integer, default=0)
    erreur          = Column(Text, nullable=True)
    rag_indexe      = Column(Boolean, default=False)

    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    processed_at    = Column(DateTime(timezone=True), nullable=True)

    non_conformites = relationship("NonConformite", back_populates="fichier")
    rag_chunks      = relationship("RagChunk", back_populates="fichier")

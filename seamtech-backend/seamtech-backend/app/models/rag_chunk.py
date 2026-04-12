from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class RagChunk(Base):
    __tablename__ = "rag_chunks"

    id          = Column(Integer, primary_key=True, index=True)
    fichier_id  = Column(Integer, ForeignKey("fichiers.id"), nullable=False)
    chroma_id   = Column(String(150), unique=True)
    contenu     = Column(Text, nullable=False)
    source      = Column(String(255))
    page        = Column(Integer, nullable=True)
    chunk_index = Column(Integer)

    created_at  = Column(DateTime(timezone=True), server_default=func.now())

    fichier     = relationship("Fichier", back_populates="rag_chunks")

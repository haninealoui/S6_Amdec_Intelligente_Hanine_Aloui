"""
Table : modes_defaillance
Structure AMDEC Processus — conforme cahier des charges + notes encadrant
Produit → Opération → Mode de défaillance → Effets → Causes 6M → F × G = Criticité
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class ModeDefaillance(Base):
    """
    Une ligne = un mode de défaillance AMDEC.
    Noms de colonnes = noms affichés dans l'interface.
    """
    __tablename__ = "modes_defaillance"

    id                    = Column(Integer, primary_key=True, index=True)

    # ── Lien vers modélisation Agent 1
    produit_process_id    = Column(Integer, ForeignKey("produit_process.id", ondelete="CASCADE"))
    produit_process       = relationship("ProduitProcess", back_populates="modes_defaillance")

    # ── Produit / Variante
    produit               = Column(String(300))

    # ── Opération
    operation             = Column(String(300), nullable=False)
    operation_numero      = Column(Integer)

    # ── CTQ / Exigence liée (cahier des charges : "CTQ / exigence liée")
    ctq                   = Column(String(300))

    # ── Mode de défaillance (formulation standard)
    mode_defaillance      = Column(Text, nullable=False)

    # ── Type de défaillance
    type_defaillance      = Column(String(100))

    # ── Catégorie (demande encadrant)
    categorie_defaillance = Column(String(50))   # Critique / Majeure / Mineure

    # ── Effets (JSON : produit / client / entreprise / conformité)
    effets                = Column(Text)

    # ── Causes (texte global)
    causes                = Column(Text)

    # ── Causes 6M (Classification automatique — étape 2 cahier des charges)
    cause_main_oeuvre     = Column(Text)   # M1 : Main d'œuvre
    cause_machine         = Column(Text)   # M2 : Machine
    cause_methode         = Column(Text)   # M3 : Méthode
    cause_matiere         = Column(Text)   # M4 : Matière
    cause_milieu          = Column(Text)   # M5 : Milieu
    cause_mesure          = Column(Text)   # M6 : Mesure

    # ── Cotation F × G = C
    frequence             = Column(Integer)   # F (1-10)
    gravite               = Column(Integer)   # G (1-10)
    criticite             = Column(Integer)   # C = F × G

    # ── Niveau (couleur)
    niveau_criticite      = Column(String(20))  # Vert / Jaune / Orange / Rouge

    # ── Criticité résiduelle (après actions correctives)
    frequence_residuelle  = Column(Integer)
    gravite_residuelle    = Column(Integer)
    criticite_residuelle  = Column(Integer)

    # ── Contrôles existants (étape 4 cahier des charges)
    controles_detection   = Column(Text)         # Moyen de détection
    couverture_controle   = Column(String(20))   # OK / partielle / absente

    # ── Actions
    actions_correctives   = Column(Text)   # JSON list
    actions_preventives   = Column(Text)   # JSON list
    responsable_action    = Column(String(200))
    delai_action          = Column(String(100))

    # ── Validation assistée (étape 6 cahier des charges)
    statut_validation     = Column(String(50), default="à_valider")

    # ── Traçabilité / Audit trail
    source_donnees        = Column(String(500))
    commentaire_ia        = Column(Text)         # JSON audit trail complet

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

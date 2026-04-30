"""
Modèles SQLAlchemy — AMDEC Intelligent
Tous les modèles dans un seul fichier pour éviter les erreurs d'import circulaire
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Boolean, ForeignKey, Date
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


# ══════════════════════════════════════════════════════════════
#  Agent 1 — Modélisation Produit / Process
# ══════════════════════════════════════════════════════════════
class ProduitProcess(Base):
    __tablename__ = "produit_process"

    id                   = Column(Integer, primary_key=True, index=True)
    nom_produit          = Column(String(300), nullable=False)
    famille              = Column(String(200))
    description          = Column(Text)
    variantes            = Column(Text)          # JSON list
    fonctions            = Column(Text)          # JSON list
    exigences_client     = Column(Text)          # JSON list
    exigences_normatives = Column(Text)          # JSON list
    ctq_liste            = Column(Text)          # JSON list
    operations           = Column(Text)          # JSON list
    matrice_op_ctq       = Column(Text)          # JSON dict
    analyse_ia           = Column(Text)          # JSON complet IA
    source_fichier       = Column(String(500))
    statut               = Column(String(50), default="brouillon")
    created_at           = Column(DateTime(timezone=True), server_default=func.now())
    updated_at           = Column(DateTime(timezone=True), onupdate=func.now())

    modes_defaillance  = relationship("ModeDefaillance",   back_populates="produit_process", cascade="all, delete-orphan")
    evaluations_risque = relationship("EvaluationRisque",  back_populates="produit_process", cascade="all, delete-orphan")
    plan_surveillance  = relationship("PlanSurveillance",  back_populates="produit_process", cascade="all, delete-orphan")


# ══════════════════════════════════════════════════════════════
#  Agent 2 — Modes de Défaillance (AMDEC)
# ══════════════════════════════════════════════════════════════
class ModeDefaillance(Base):
    __tablename__ = "modes_defaillance"

    id                    = Column(Integer, primary_key=True, index=True)
    produit_process_id    = Column(Integer, ForeignKey("produit_process.id", ondelete="CASCADE"))
    produit_process       = relationship("ProduitProcess", back_populates="modes_defaillance")

    produit               = Column(String(300))
    operation             = Column(String(300), nullable=False)
    operation_numero      = Column(Integer)
    ctq                   = Column(String(300))      # CTQ / Exigence liée
    mode_defaillance      = Column(Text, nullable=False)
    type_defaillance      = Column(String(100))      # Fonctionnel/Dimensionnel/Process...
    categorie_defaillance = Column(String(50))       # Critique/Majeure/Mineure

    # Effets JSON {produit, client, entreprise, conformite}
    effets                = Column(Text)
    causes                = Column(Text)             # texte global

    # Causes 6M
    cause_main_oeuvre     = Column(Text)
    cause_machine         = Column(Text)
    cause_methode         = Column(Text)
    cause_matiere         = Column(Text)
    cause_milieu          = Column(Text)
    cause_mesure          = Column(Text)

    # Cotation initiale F × G (= C)
    frequence             = Column(Integer)          # F (1-10)
    gravite               = Column(Integer)          # G (1-10)
    criticite             = Column(Integer)          # C = F × G
    niveau_criticite      = Column(String(20))       # Vert/Jaune/Orange/Rouge

    # Criticité résiduelle
    frequence_residuelle  = Column(Integer)
    gravite_residuelle    = Column(Integer)
    criticite_residuelle  = Column(Integer)

    # Contrôles
    controles_detection   = Column(Text)
    couverture_controle   = Column(String(20))       # OK/partielle/absente

    # Actions
    actions_correctives   = Column(Text)             # JSON list
    actions_preventives   = Column(Text)             # JSON list
    responsable_action    = Column(String(200))
    delai_action          = Column(String(100))

    statut_validation     = Column(String(50), default="à_valider")
    source_donnees        = Column(String(500))
    commentaire_ia        = Column(Text)             # audit trail JSON

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    evaluations = relationship("EvaluationRisque", back_populates="mode_defaillance_obj", cascade="all, delete-orphan")
    surveillances = relationship("PlanSurveillance", back_populates="mode_defaillance_obj", cascade="all, delete-orphan")


# ══════════════════════════════════════════════════════════════
#  Agent 3 — Évaluation des Risques G/O/D
# ══════════════════════════════════════════════════════════════
class EvaluationRisque(Base):
    __tablename__ = "evaluations_risque"

    id                       = Column(Integer, primary_key=True, index=True)
    mode_defaillance_id      = Column(Integer, ForeignKey("modes_defaillance.id", ondelete="CASCADE"))
    produit_process_id       = Column(Integer, ForeignKey("produit_process.id", ondelete="CASCADE"))

    mode_defaillance_obj     = relationship("ModeDefaillance", back_populates="evaluations")
    produit_process          = relationship("ProduitProcess",  back_populates="evaluations_risque")

    produit                  = Column(String(300))
    operation                = Column(String(300))
    mode_defaillance         = Column(Text)

    # Méthode adaptive : F*G ou F*G*D selon données disponibles
    methode_calcul           = Column(String(20), default="F*G")
    detection_disponible     = Column(Boolean, default=False)

    # Gravité (identique brut et résiduel — indépendante des contrôles)
    gravite                  = Column(Integer)
    justification_g          = Column(Text)

    # Occurrence brute (sans contrôles)
    occurrence_brut          = Column(Integer)
    justification_o_brut     = Column(Text)

    # Détection brute (si disponible dans les données)
    detection_brut           = Column(Integer)
    justification_d_brut     = Column(Text)

    # ── Risque Brut ──────────────────────────────────────────
    risque_brut              = Column(Integer)    # G×O ou G×O×D
    niveau_risque_brut       = Column(String(20)) # Vert/Jaune/Orange/Rouge

    # Occurrence résiduelle (avec contrôles)
    occurrence_residuel      = Column(Integer)
    justification_o_res      = Column(Text)

    # Détection résiduelle
    detection_residuel       = Column(Integer)
    justification_d_res      = Column(Text)

    # ── Risque Résiduel ───────────────────────────────────────
    risque_residuel          = Column(Integer)
    niveau_risque_residuel   = Column(String(20))

    # Statut de priorité (étape 6 cahier des charges)
    statut_priorite          = Column(String(50))
    # "À traiter immédiatement" / "À traiter planifié" / "À surveiller" / "Acceptable"
    justification_priorite   = Column(Text)

    tendance                 = Column(String(30)) # Aggravation/Amélioration/Stable

    statut_validation        = Column(String(50), default="à_valider")
    valide_par               = Column(String(200))

    source_donnees           = Column(Text)
    audit_trail              = Column(Text)  # JSON complet

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


# ══════════════════════════════════════════════════════════════
#  Plan de Surveillance (lié au produit et aux modes)
# ══════════════════════════════════════════════════════════════
class PlanSurveillance(Base):
    __tablename__ = "plan_surveillance"

    id                      = Column(Integer, primary_key=True, index=True)
    produit_process_id      = Column(Integer, ForeignKey("produit_process.id", ondelete="CASCADE"))
    mode_defaillance_id     = Column(Integer, ForeignKey("modes_defaillance.id", ondelete="CASCADE"))

    produit_process         = relationship("ProduitProcess",   back_populates="plan_surveillance")
    mode_defaillance_obj    = relationship("ModeDefaillance",  back_populates="surveillances")

    operation               = Column(String(300))
    caracteristique         = Column(String(300))
    specification           = Column(Text)
    methode_controle        = Column(String(300))
    moyen_mesure            = Column(String(300))
    frequence_controle      = Column(String(200))
    taille_echantillon      = Column(String(100))
    responsable             = Column(String(200))
    enregistrement          = Column(String(200))
    critere_declenchement   = Column(Text)
    reaction_nc             = Column(Text)
    lien_amdec              = Column(String(100))
    statut                  = Column(String(50), default="Actif")
    created_at              = Column(DateTime(timezone=True), server_default=func.now())


# ══════════════════════════════════════════════════════════════
#  Non-Conformités (NC historiques)
# ══════════════════════════════════════════════════════════════
class NonConformite(Base):
    __tablename__ = "non_conformites"

    id                   = Column(Integer, primary_key=True, index=True)
    reference            = Column(String(100))
    processus            = Column(String(300))
    sous_processus       = Column(String(300))
    operation            = Column(String(300))
    service              = Column(String(200))
    poste                = Column(String(200))
    composant            = Column(String(200))
    responsable          = Column(String(200))
    nc                   = Column(Text)
    description          = Column(Text)
    type_nc              = Column(String(100))
    source               = Column(String(200))
    cause                = Column(Text)
    cause_racine         = Column(Text)
    effet                = Column(Text)
    effet_client         = Column(Text)
    effet_interne        = Column(Text)
    intensite            = Column(String(100))
    frequence            = Column(String(100))
    etat                 = Column(String(100))
    gravite              = Column(Integer)
    occurrence           = Column(Integer)
    detection            = Column(Integer)
    ipr                  = Column(Integer)
    criticite            = Column(String(50))
    priorite             = Column(String(50))
    gravite_residuel     = Column(Integer)
    occurrence_residuel  = Column(Integer)
    detection_residuel   = Column(Integer)
    ipr_residuel         = Column(Integer)
    action_corrective    = Column(Text)
    action_preventive    = Column(Text)
    action_detection     = Column(Text)
    delai_action         = Column(String(100))
    avancement           = Column(String(100))
    date_detection       = Column(Date)
    date_ouverture       = Column(Date)
    date_echeance        = Column(Date)
    date_cloture         = Column(Date)
    commentaire_ia       = Column(Text)
    confiance_extraction = Column(Float)
    donnees_manquantes   = Column(Text)
    fichier_id           = Column(Integer)
    created_at           = Column(DateTime(timezone=True), server_default=func.now())
    updated_at           = Column(DateTime(timezone=True), onupdate=func.now())


# ══════════════════════════════════════════════════════════════
#  KPIs
# ══════════════════════════════════════════════════════════════
class KPI(Base):
    __tablename__ = "kpis"

    id          = Column(Integer, primary_key=True, index=True)
    processus   = Column(String(300))
    indicateur  = Column(String(500))
    periode     = Column(String(50))
    cible_min   = Column(Float)
    cible_max   = Column(Float)
    resultat    = Column(Float)
    statut      = Column(String(50))
    impact_f    = Column(String(100))
    created_at  = Column(DateTime(timezone=True), server_default=func.now())


# ══════════════════════════════════════════════════════════════
#  Fichiers uploadés
# ══════════════════════════════════════════════════════════════
class Fichier(Base):
    __tablename__ = "fichiers"

    id          = Column(Integer, primary_key=True, index=True)
    nom         = Column(String(500))
    chemin      = Column(String(500))
    taille      = Column(Integer)
    type_mime   = Column(String(100))
    created_at  = Column(DateTime(timezone=True), server_default=func.now())


# ══════════════════════════════════════════════════════════════
#  RAG Chunks
# ══════════════════════════════════════════════════════════════
class RagChunk(Base):
    __tablename__ = "rag_chunks"

    id          = Column(Integer, primary_key=True, index=True)
    chroma_id   = Column(String(200))
    source      = Column(String(500))
    fichier_id  = Column(Integer)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())

"""
all_models.py — Source unique des modèles SQLAlchemy
Aucune valeur statique dans les paramètres AMDEC.
La config AMDEC (paramètres, formule, niveaux) est définie par l'utilisateur
PAR PRODUIT avant de lancer l'analyse.
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Boolean, ForeignKey, Date
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


# ════════════════════════════════════════════════════════════════════════
# UTILISATEURS
# ════════════════════════════════════════════════════════════════════════

class Utilisateur(Base):
    __tablename__ = "utilisateurs"
    id           = Column(Integer, primary_key=True, index=True)
    nom          = Column(String(200), nullable=False)
    prenom       = Column(String(200))
    email        = Column(String(300), unique=True, nullable=False, index=True)
    password_hash= Column(String(500), nullable=False)
    role         = Column(String(50), default="utilisateur")
    entreprise   = Column(String(300))
    poste        = Column(String(200))
    actif        = Column(Boolean, default=True)
    last_login   = Column(DateTime(timezone=True))
    created_at   = Column(DateTime(timezone=True), server_default=func.now())
    updated_at   = Column(DateTime(timezone=True), onupdate=func.now())


# ════════════════════════════════════════════════════════════════════════
# AGENT 1 — MODÉLISATION PRODUIT / PROCESS
# ════════════════════════════════════════════════════════════════════════

class ProduitProcess(Base):
    __tablename__ = "produit_process"

    id                   = Column(Integer, primary_key=True, index=True)
    nom_produit          = Column(String(300), nullable=False)
    famille              = Column(String(200))
    description          = Column(Text)
    variantes            = Column(Text)
    fonctions            = Column(Text)
    exigences_client     = Column(Text)
    exigences_normatives = Column(Text)
    ctq_liste            = Column(Text)
    operations           = Column(Text)
    matrice_op_ctq       = Column(Text)
    analyse_ia           = Column(Text)
    amdec_config_json    = Column(Text)
    source_fichier       = Column(String(500))
    statut               = Column(String(50), default="brouillon")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    modes_defaillance = relationship("ModeDefaillance",  back_populates="produit_process", cascade="all, delete-orphan")
    evaluations_risque= relationship("EvaluationRisque", back_populates="produit_process", cascade="all, delete-orphan")
    plan_surveillance = relationship("PlanSurveillance", back_populates="produit_process", cascade="all, delete-orphan")
    plan_actions      = relationship("PlanActionAMDEC",  back_populates="produit_process", cascade="all, delete-orphan")


# ════════════════════════════════════════════════════════════════════════
# AGENT 2 — MODES DE DÉFAILLANCE
# ════════════════════════════════════════════════════════════════════════

class ModeDefaillance(Base):
    __tablename__ = "modes_defaillance"

    id                    = Column(Integer, primary_key=True, index=True)
    produit_process_id    = Column(Integer, ForeignKey("produit_process.id", ondelete="CASCADE"))
    produit_process       = relationship("ProduitProcess", back_populates="modes_defaillance")
    produit               = Column(String(300))
    operation             = Column(String(300), nullable=False)
    operation_numero      = Column(Integer)
    ctq                   = Column(String(300))
    ctq_liee              = Column(String(300))
    mode_defaillance      = Column(Text, nullable=False)
    type_defaillance      = Column(String(100))
    categorie_defaillance = Column(String(50))
    effets                = Column(Text)
    effet_produit         = Column(Text)
    effet_client          = Column(Text)
    effet_entreprise      = Column(Text)
    effet_conformite      = Column(Text)
    causes                = Column(Text)
    causes_6m             = Column(Text)
    cause_main_oeuvre     = Column(Text)
    cause_machine         = Column(Text)
    cause_methode         = Column(Text)
    cause_matiere         = Column(Text)
    cause_milieu          = Column(Text)
    cause_mesure          = Column(Text)
    cotations_json        = Column(Text)
    frequence             = Column(Integer)
    gravite               = Column(Integer)
    criticite             = Column(Integer)
    niveau_criticite      = Column(String(20))
    frequence_residuelle  = Column(Integer)
    gravite_residuelle    = Column(Integer)
    criticite_residuelle  = Column(Integer)
    controles_detection   = Column(Text)
    couverture_controle   = Column(String(20))
    actions_correctives   = Column(Text)
    actions_preventives   = Column(Text)
    responsable_action    = Column(String(200))
    delai_action          = Column(String(100))
    statut_validation     = Column(String(50), default="a_valider")
    source_donnees        = Column(String(500))
    commentaire_ia        = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    evaluations  = relationship("EvaluationRisque", back_populates="mode_defaillance_obj", cascade="all, delete-orphan")
    surveillances= relationship("PlanSurveillance",  back_populates="mode_defaillance_obj", cascade="all, delete-orphan")
    actions      = relationship("PlanActionAMDEC",   back_populates="mode_defaillance_obj", cascade="all, delete-orphan")


# ════════════════════════════════════════════════════════════════════════
# AGENT 3 — ÉVALUATION DES RISQUES
# ════════════════════════════════════════════════════════════════════════

class EvaluationRisque(Base):
    __tablename__ = "evaluations_risque"

    id                    = Column(Integer, primary_key=True, index=True)
    mode_defaillance_id   = Column(Integer, ForeignKey("modes_defaillance.id", ondelete="CASCADE"))
    produit_process_id    = Column(Integer, ForeignKey("produit_process.id",  ondelete="CASCADE"))
    mode_defaillance_obj  = relationship("ModeDefaillance", back_populates="evaluations")
    produit_process       = relationship("ProduitProcess",  back_populates="evaluations_risque")
    produit               = Column(String(300))
    operation             = Column(String(300))
    mode_defaillance      = Column(Text)
    methode_calcul        = Column(String(50))
    detection_disponible  = Column(Boolean, default=False)
    cotations_brutes_json = Column(Text)
    gravite               = Column(Integer)
    justification_g       = Column(Text)
    occurrence_brut       = Column(Integer)
    justification_o_brut  = Column(Text)
    detection_brut        = Column(Integer)
    justification_d_brut  = Column(Text)
    risque_brut           = Column(Integer)
    niveau_risque_brut    = Column(String(20))
    cotations_residuelles_json = Column(Text)
    occurrence_residuel   = Column(Integer)
    justification_o_res   = Column(Text)
    detection_residuel    = Column(Integer)
    justification_d_res   = Column(Text)
    risque_residuel       = Column(Integer)
    niveau_risque_residuel= Column(String(20))
    statut_priorite       = Column(String(50))
    justification_priorite= Column(Text)
    tendance              = Column(String(30))
    statut_validation     = Column(String(50), default="a_valider")
    valide_par            = Column(String(200))
    source_donnees        = Column(Text)
    audit_trail           = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    actions = relationship("PlanActionAMDEC", back_populates="evaluation_obj", cascade="all, delete-orphan")


# ════════════════════════════════════════════════════════════════════════
# AGENT 4 — PLAN D'ACTIONS AMDEC
# Colonnes synchronisées avec agent4_routes.py (version doc 19)
# ════════════════════════════════════════════════════════════════════════

class PlanActionAMDEC(Base):
    __tablename__ = "plan_actions_amdec"

    id                    = Column(Integer, primary_key=True, index=True)
    produit_process_id    = Column(Integer, ForeignKey("produit_process.id",    ondelete="CASCADE"))
    mode_defaillance_id   = Column(Integer, ForeignKey("modes_defaillance.id",  ondelete="SET NULL"), nullable=True)
    evaluation_risque_id  = Column(Integer, ForeignKey("evaluations_risque.id", ondelete="SET NULL"), nullable=True)
    produit_process       = relationship("ProduitProcess",  back_populates="plan_actions")
    mode_defaillance_obj  = relationship("ModeDefaillance", back_populates="actions")
    evaluation_obj        = relationship("EvaluationRisque",back_populates="actions")

    # Identification
    produit               = Column(String(300))
    operation             = Column(String(300))
    mode_defaillance      = Column(Text)

    # Action
    strategie             = Column(String(100))
    justification_strategie = Column(Text)
    type_action           = Column(String(50))
    description_action    = Column(Text, nullable=False)
    objectif_action       = Column(Text)
    defaut_cible          = Column(Text)
    cause_ciblee          = Column(Text)

    # Planification
    responsable           = Column(String(200))
    echeance              = Column(Date)
    priorite              = Column(Integer, default=2)
    # ── Colonnes utilisées par agent4_routes.py (doc 19) ──
    effort_estime         = Column(String(50))       # "Faible" | "Moyen" | "Élevé"
    kpi_efficacite        = Column(Text)

    # Suivi
    statut                = Column(String(50), default="En attente")
    avancement            = Column(Integer, default=0)
    date_realisation      = Column(Date)
    commentaire           = Column(Text)

    # ── Cotations après action (utilisées par agent4_routes.py) ──
    occurrence_apres_action  = Column(Integer)       # Or après action
    detection_apres_action   = Column(Integer)       # Dr après action (optionnel)
    risque_residuel_apres    = Column(Integer)       # C recalculé après action
    niveau_apres_action      = Column(String(30))    # label niveau dynamique

    # JSON complet cotations après (pour formules N params)
    cotations_apres_json  = Column(Text)
    reduction_pct         = Column(Float)

    # Décision
    decision_finale       = Column(Text)

    # NC & Audit
    nc_creee              = Column(Boolean, default=False)
    nc_reference          = Column(String(100))
    audit_propose         = Column(Boolean, default=False)
    type_audit            = Column(String(200))

    # Traçabilité IA
    source_ia             = Column(Text)
    audit_trail           = Column(Text)            # JSON complet

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


# ════════════════════════════════════════════════════════════════════════
# PLAN DE SURVEILLANCE
# ════════════════════════════════════════════════════════════════════════

class PlanSurveillance(Base):
    __tablename__ = "plan_surveillance"

    id                    = Column(Integer, primary_key=True, index=True)
    produit_process_id    = Column(Integer, ForeignKey("produit_process.id",   ondelete="CASCADE"))
    mode_defaillance_id   = Column(Integer, ForeignKey("modes_defaillance.id", ondelete="CASCADE"))
    produit_process       = relationship("ProduitProcess",  back_populates="plan_surveillance")
    mode_defaillance_obj  = relationship("ModeDefaillance", back_populates="surveillances")
    operation             = Column(String(300))
    caracteristique       = Column(String(300))
    specification         = Column(Text)
    methode_controle      = Column(String(300))
    moyen_mesure          = Column(String(300))
    frequence_controle    = Column(String(200))
    taille_echantillon    = Column(String(100))
    responsable           = Column(String(200))
    enregistrement        = Column(String(200))
    critere_declenchement = Column(Text)
    reaction_nc           = Column(Text)
    lien_amdec            = Column(String(100))
    statut                = Column(String(50), default="Actif")
    created_at            = Column(DateTime(timezone=True), server_default=func.now())


# ════════════════════════════════════════════════════════════════════════
# NON-CONFORMITÉS
# ════════════════════════════════════════════════════════════════════════

class NonConformite(Base):
    __tablename__ = "non_conformites"

    id                = Column(Integer, primary_key=True, index=True)
    reference         = Column(String(100))
    processus         = Column(String(300))
    operation         = Column(String(300))
    nc                = Column(Text)
    description       = Column(Text)
    cause             = Column(Text)
    effet             = Column(Text)
    etat              = Column(String(100))
    gravite           = Column(Integer)
    occurrence        = Column(Integer)
    detection         = Column(Integer)
    ipr               = Column(Integer)
    action_corrective = Column(Text)
    responsable       = Column(String(200))
    created_at        = Column(DateTime(timezone=True), server_default=func.now())
    updated_at        = Column(DateTime(timezone=True), onupdate=func.now())


# ════════════════════════════════════════════════════════════════════════
# CONFIG AMDEC
# ════════════════════════════════════════════════════════════════════════

class AmdecConfig(Base):
    __tablename__ = "amdec_config"

    id                = Column(Integer, primary_key=True, index=True)
    nom               = Column(String(200), nullable=False)
    parametres        = Column(Text, nullable=False, default='[]')
    formule           = Column(String(200), nullable=False)
    niveaux_criticite = Column(Text, nullable=False, default='[]')
    produit_id        = Column(Integer, nullable=True)
    active            = Column(Boolean, default=True)
    created_at        = Column(DateTime(timezone=True), server_default=func.now())
    updated_at        = Column(DateTime(timezone=True), onupdate=func.now())


# ════════════════════════════════════════════════════════════════════════
# KPI / FICHIERS / RAG
# ════════════════════════════════════════════════════════════════════════

class KPI(Base):
    __tablename__ = "kpis"
    id         = Column(Integer, primary_key=True, index=True)
    processus  = Column(String(300))
    indicateur = Column(String(500))
    periode    = Column(String(50))
    cible_min  = Column(Float)
    cible_max  = Column(Float)
    resultat   = Column(Float)
    statut     = Column(String(50))
    impact_f   = Column(String(100))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Fichier(Base):
    __tablename__ = "fichiers"
    id         = Column(Integer, primary_key=True, index=True)
    nom        = Column(String(500))
    chemin     = Column(String(500))
    taille     = Column(Integer)
    type_mime  = Column(String(100))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class RagChunk(Base):
    __tablename__ = "rag_chunks"
    id         = Column(Integer, primary_key=True, index=True)
    chroma_id  = Column(String(200))
    source     = Column(String(500))
    fichier_id = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
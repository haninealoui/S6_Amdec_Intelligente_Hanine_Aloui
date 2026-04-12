"""
Insère les 12 NC initiales SEAMTECH en base de données.
Exécuter une seule fois après init :
    python scripts/seed_initial_ncs.py
"""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db.database import AsyncSessionLocal, create_tables
from app.models.nc import NonConformite
from app.services.amdec_service import compute_amdec
from sqlalchemy import select, func

INITIAL_NCS = [
    dict(reference="NCR/AI/016/2025", processus="PROCESSUS MAINTENANCE ET SÉCURITÉ",
         service="SERVICE MAINTENANCE", nc="Les indicateurs de performance du processus ne sont pas actualisés",
         type_nc="Système", source="Audit Interne", intensite="Mineure", frequence="FRQ-002 : Ponctuelle",
         etat="Clôturée", cause="KPIs non calculés malgré la disponibilité des données GMAO",
         action_corrective="Calcul des indicateurs via GMAO réalisé par SAGHROUNI",
         effet="Pilotage du processus maintenance sans données fiables", date_detection="2025-09-18"),
    dict(reference="NCR/AI/018/2025", processus="PROCESSUS MAINTENANCE ET SÉCURITÉ",
         service="SERVICE MAINTENANCE", nc="Absence de maitrise de la documentation technique des machines (ZEMAT)",
         type_nc="Process", source="Audit Interne", intensite="Grave", frequence="FRQ-002 : Ponctuelle",
         etat="En cours", cause="Document technique ZEMAT non connu du personnel",
         action_corrective="Mettre à jour gammes maintenance selon exigences docs techniques",
         effet="Risque d'arrêt machine et non-conformité produit soudé", date_detection="2025-09-18"),
    dict(reference="NCR/AI/019/2025", processus="PROCESSUS MAINTENANCE ET SÉCURITÉ",
         service="SERVICE MAINTENANCE", nc="Manquement au suivi et à la planification de la maintenance préventive",
         type_nc="Process", source="Audit Interne", intensite="Grave", frequence="FRQ-001 : Répétitive",
         etat="Clôturée", cause="Interventions prévues semaine 52/2024 non réalisées et non replanifiées",
         action_corrective="Mise à jour du planning préventif réalisée par SAGHROUNI",
         effet="Défaillances machines non prévenues - indisponibilité accrue", date_detection="2025-09-18"),
    dict(reference="NCR/AI/021/2025", processus="PROCESSUS MAINTENANCE ET SÉCURITÉ",
         service="SERVICE MAINTENANCE", nc="Manque d'évaluation et de prise de décision concernant le prestataire SECURAS",
         type_nc="Système", source="Audit Interne", intensite="Majeure", frequence="FRQ-002 : Ponctuelle",
         etat="Clôturée", cause="Absence de réaction face au manque de réactivité de SECURAS",
         action_corrective="Réclamation et réévaluation négative de SECURAS effectuée",
         effet="Sécurité non maîtrisée - risques réglementaires", date_detection="2025-09-18"),
    dict(reference="NCR/AI/022/2025", processus="PROCESSUS METHODES ET INDUSTRIALISATION",
         service="SERVICE METHODE", nc="Les nouveaux indicateurs de performance n'ont pas été calculés",
         type_nc="Système", source="Audit Interne", intensite="Majeure", frequence="FRQ-002 : Ponctuelle",
         etat="En cours", cause="Absence de tableau de bord - seul le taux de charge calculé",
         action_corrective="Mettre en place des KPIs pertinents validés par le gérant",
         effet="Impossibilité de piloter et améliorer le processus méthodes", date_detection="2025-09-18"),
    dict(reference="NCR/AI/023/2025", processus="PROCESSUS METHODES ET INDUSTRIALISATION",
         service="SERVICE METHODE", nc="La liste des risques et opportunités du processus n'est pas disponible",
         type_nc="Système", source="Audit Interne", intensite="Mineure", frequence="FRQ-002 : Ponctuelle",
         etat="Clôturée", cause="Absence de liste des risques actualisée",
         action_corrective="Mise à jour de la liste des risques et opportunités effectuée",
         effet="Risques process non identifiés ni maîtrisés", date_detection="2025-09-18"),
    dict(reference="NCR/AI/031/2025", processus="PROCESSUS PRODUCTION",
         service="SERVICE SELLERIE AERONAUTIQUE", nc="Thermomètres de vérification de température machine ne fonctionnent pas correctement",
         type_nc="Process", source="Audit Interne", intensite="Grave", frequence="FRQ-002 : Ponctuelle",
         etat="Clôturée", cause="Thermomètre défectueux - relevés fiables impossibles",
         action_corrective="Check-list d'inspection des thermomètres Jehier mise en place (AC/034/2025)",
         effet="Paramètres soudure non contrôlés - risque qualité aéronautique", date_detection="2025-09-12"),
    dict(reference="NCR/AC/018/2024", processus="PROCESSUS PRODUCTION",
         service="SERVICE SELLERIE AERONAUTIQUE", nc="Test au démarrage machine soudure haute fréquence non systématiquement réalisé",
         type_nc="Process", source="Audit Certification", intensite="Grave", frequence="FRQ-001 : Répétitive",
         etat="Clôturée", cause="FQ-DECTH-04 non rempli systématiquement avant utilisation",
         action_corrective="Note de service + procédure de mise en route machines haute fréquence",
         effet="Produit soudé non conforme livré au client Jehier/aéronautique", date_detection="2024-12-05"),
    dict(reference="NCR/AC/019/2024", processus="PROCESSUS PILOTAGE, SURVEILLANCE ET AMÉLIORATION CONTINUE",
         service="SERVICE QUALITE", nc="Actions face aux risques ERP NAVISION non mises en œuvre efficacement",
         type_nc="Système", source="Audit Certification", intensite="Majeure", frequence="FRQ-002 : Ponctuelle",
         etat="Clôturée", cause="Externalisation ERP Navision - sauvegarde et droits d'accès non sécurisés",
         action_corrective="Note de service groupe Lasoie pour externalisation sauvegardes",
         effet="Perte de données ERP - risque continuité opérationnelle", date_detection="2024-12-05"),
    dict(reference="NCR/CQ/001/2026", processus="PROCESSUS PRODUCTION",
         service="SERVICE PRODUCTION", nc="Absence de transmission du plan client actuel avec l'OF vers la production",
         type_nc="Process", source="Contrôles Qualités", intensite="Grave", frequence="FRQ-002 : Ponctuelle",
         etat="En cours", cause="Plan client non joint à l'OF - Sac Gennaker 1.50M",
         action_corrective="À définir", effet="Production sans plan à jour - risque de non-conformité produit",
         date_detection="2026-02-20"),
    dict(reference="NCR/CQ/003/2026", processus="PROCESSUS PRODUCTION",
         service="SERVICE PRODUCTION", nc="Écart de mesure des jupes Sportcom dû à une méthode de mesure non adaptée",
         type_nc="Process", source="Contrôles Qualités", intensite="Grave", frequence="FRQ-001 : Répétitive",
         etat="En cours", cause="Méthode de mesure non conforme pour lot de 4 jupes noir",
         action_corrective="À définir", effet="Mesures incorrectes - lots de jupes potentiellement non conformes",
         date_detection="2026-02-20"),
    dict(reference="NCR/RC/002/2026", processus="PROCESSUS PRODUCTION",
         service="SERVICE PRODUCTION", nc="Défaut d'assemblage créant un pli important sur la grande voile sur enrouleur",
         type_nc="Produit", source="Réclamations Clients", intensite="Majeure", frequence="FRQ-002 : Ponctuelle",
         etat="En cours", cause="Défaut assemblage produit 5113000039",
         action_corrective="À analyser", effet="Insatisfaction client - retour produit et impact image SEAMTECH",
         date_detection="2026-02-19"),
]


async def main():
    await create_tables()
    async with AsyncSessionLocal() as db:
        count = (await db.execute(select(func.count(NonConformite.id)))).scalar()
        if count > 0:
            print(f"⚠️  {count} NC déjà en base. Seed ignoré.")
            return
        for nc_data in INITIAL_NCS:
            amdec = compute_amdec(nc_data["intensite"], nc_data["frequence"], nc_data["etat"])
            nc_data.update(amdec)
            nc_data["commentaire_ia"] = f"IPR={amdec['ipr']} [{amdec['priorite']}] — Donnée initiale SEAMTECH"
            db.add(NonConformite(**nc_data))
        await db.commit()
        print(f"✅ {len(INITIAL_NCS)} NC initiales insérées en base.")

if __name__ == "__main__":
    asyncio.run(main())

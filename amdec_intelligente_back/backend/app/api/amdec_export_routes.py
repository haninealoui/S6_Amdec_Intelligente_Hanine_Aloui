"""
Routes export AMDEC — XLSX, email, alertes
Endpoint: /api/amdec/export-xlsx/{pp_id}
Endpoint: /api/amdec/send-email
Endpoint: /api/amdec/alertes/{pp_id}
"""

import json
import io
import logging
import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from app.db.database import get_db
from app.models.all_models import (
    ProduitProcess, ModeDefaillance, EvaluationRisque, PlanActionAMDEC
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/amdec", tags=["AMDEC-Export"])


async def _load_amdec_data(db: AsyncSession, pp_id: int):
    """Charge toutes les données AMDEC pour un produit (A1→A2→A3→A4)."""
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Produit #{pp_id} introuvable")

    r2 = await db.execute(
        select(ModeDefaillance)
        .where(ModeDefaillance.produit_process_id == pp_id)
        .order_by(ModeDefaillance.operation_numero, ModeDefaillance.id)
    )
    modes = r2.scalars().all()

    r3 = await db.execute(
        select(EvaluationRisque)
        .where(EvaluationRisque.produit_process_id == pp_id)
        .order_by(desc(EvaluationRisque.risque_residuel))
    )
    evals = r3.scalars().all()

    r4 = await db.execute(
        select(PlanActionAMDEC)
        .where(PlanActionAMDEC.produit_process_id == pp_id)
        .order_by(PlanActionAMDEC.priorite, PlanActionAMDEC.echeance)
    )
    actions = r4.scalars().all()

    # Config
    config = {}
    try:
        if pp.amdec_config_json:
            config = json.loads(pp.amdec_config_json) or {}
    except Exception:
        pass

    return pp, modes, evals, actions, config


def _get_eval(mode, evals):
    for e in evals:
        if e.mode_defaillance_id == mode.id:
            return e
        if e.operation == mode.operation and e.mode_defaillance == mode.mode_defaillance:
            return e
    return None


def _get_action(mode, actions):
    for a in actions:
        if a.mode_defaillance_id == mode.id:
            return a
        if a.operation == mode.operation and a.mode_defaillance == mode.mode_defaillance:
            return a
    return None


# ─────────────────────────────────────────────────────────────────────────────
# EXPORT XLSX
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/export-xlsx/{pp_id}")
async def export_xlsx(pp_id: int, db: AsyncSession = Depends(get_db)):
    """
    Génère la fiche AMDEC complète en XLSX.
    Feuilles : Fiche AMDEC | Evaluation A3 | Plan A4 | Synthese
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import (Font, PatternFill, Alignment,
                                      Border, Side, numbers)
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise HTTPException(500, "openpyxl non installé — pip install openpyxl")

    pp, modes, evals, actions, config = await _load_amdec_data(db, pp_id)

    formule = config.get("formule") or "F*G"
    params  = config.get("parametres") or []
    niveaux = config.get("niveaux_criticite") or []
    nom_p0  = params[0].get("nom_court", "F") if params else "F"
    nom_p1  = params[1].get("nom_court", "G") if len(params) > 1 else "G"

    # Couleurs niveaux
    niv_colors = {}
    pal = ["C0392B","D35400","B7950B","1E8449","2471A3","6C3483"]
    for i, n in enumerate(sorted(niveaux, key=lambda x: x.get("seuil_min",0), reverse=True)):
        col = (n.get("couleur") or "#"+pal[i%len(pal)]).lstrip("#")
        niv_colors[n.get("label","")] = col
    niv_colors.setdefault("Critique","C0392B"); niv_colors.setdefault("Rouge","C0392B")
    niv_colors.setdefault("Majeur","D35400");   niv_colors.setdefault("Orange","D35400")
    niv_colors.setdefault("Modere","B7950B");   niv_colors.setdefault("Jaune","B7950B")
    niv_colors.setdefault("Vert","1E8449");     niv_colors.setdefault("Mineur","1E8449")

    def cell_color(sheet, row, col, hex_color, font_white=False):
        c = sheet.cell(row=row, column=col)
        c.fill = PatternFill("solid", start_color=hex_color, end_color=hex_color)
        if font_white:
            c.font = Font(name="Arial", bold=True, size=10, color="FFFFFF")
        return c

    def hdr(sheet, row, col, val, bg="1A2E4A"):
        c = sheet.cell(row=row, column=col, value=val)
        c.fill = PatternFill("solid", start_color=bg, end_color=bg)
        c.font = Font(name="Arial", bold=True, size=10, color="FFFFFF")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        return c

    def cell_write(sheet, row, col, val, bold=False, center=False,
                   bg=None, font_color="000000"):
        c = sheet.cell(row=row, column=col, value=val)
        c.font = Font(name="Arial", size=10, bold=bold, color=font_color)
        if center:
            c.alignment = Alignment(horizontal="center", vertical="center")
        else:
            c.alignment = Alignment(vertical="center", wrap_text=True)
        if bg:
            c.fill = PatternFill("solid", start_color=bg, end_color=bg)
        return c

    wb = Workbook()

    # ══════════════════════════════════════════════════════
    # Feuille 1 — Fiche AMDEC Complète
    # ══════════════════════════════════════════════════════
    ws1 = wb.active
    ws1.title = "Fiche AMDEC"
    ws1.freeze_panes = "A5"

    # Titre
    ws1.merge_cells("A1:T1")
    c = ws1.cell(1, 1, f"FICHE AMDEC PROCESSUS — {pp.nom_produit}")
    c.font = Font(name="Arial", bold=True, size=14, color="FFFFFF")
    c.fill = PatternFill("solid", start_color="1A2E4A", end_color="1A2E4A")
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[1].height = 28

    ws1.merge_cells("A2:T2")
    info = f"Famille : {pp.famille or 'N/A'}  |  Formule : C = {formule}  |  Paramètres : {', '.join(p.get('nom_court','') for p in params)}  |  Date : {datetime.date.today().strftime('%d/%m/%Y')}"
    c2 = ws1.cell(2, 1, info)
    c2.font = Font(name="Arial", size=10, color="FFFFFF")
    c2.fill = PatternFill("solid", start_color="243554", end_color="243554")
    c2.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[2].height = 18

    # Niveaux de criticité
    ws1.merge_cells("A3:B3")
    ws1.cell(3,1,"Niveaux de criticité :").font = Font(name="Arial", size=9, bold=True)
    for i, n in enumerate(sorted(niveaux, key=lambda x: x.get("seuil_min",0))):
        col = 3 + i
        txt = f"{n.get('label','')} ({n.get('seuil_min',0)}-{n.get('seuil_max','∞')})"
        lbl = n.get("label","")
        hex_c = niv_colors.get(lbl,"AAAAAA")
        c3 = ws1.cell(3, col, txt)
        c3.fill = PatternFill("solid", start_color=hex_c, end_color=hex_c)
        c3.font = Font(name="Arial", size=9, bold=True, color="FFFFFF")
        c3.alignment = Alignment(horizontal="center")
    ws1.row_dimensions[3].height = 16

    # En-têtes colonnes
    col_hdrs = ["N","Opération","Mode de défaillance","Type","Catégorie","CTQ",
                "Effets produit","Effets client","Causes (6M)","Contrôles",
                nom_p0, nom_p1, f"C={formule}", "Niveau C",
                f"{nom_p0}'",f"{nom_p1}'","C'",
                "Risque Brut","Risque Résid.","Statut priorité",
                "Action A4","Resp.","Échéance","Risque cible","Validation"]
    for ci, h in enumerate(col_hdrs, 1):
        hdr(ws1, 4, ci, h)
    ws1.row_dimensions[4].height = 30

    # Données
    for i, mode in enumerate(modes):
        ev  = _get_eval(mode, evals)
        act = _get_action(mode, actions)
        row = 5 + i

        ep, ec = "", ""
        try:
            ef = json.loads(mode.effets or "{}")
            ep = ef.get("produit",""); ec = ef.get("client","")
        except Exception:
            pass

        causes_parts = []
        for label, attr in [("Machine",mode.cause_machine),("Méth.",mode.cause_methode),("MO",mode.cause_main_oeuvre)]:
            if attr: causes_parts.append(f"{label}: {attr}")
        causes_txt = " | ".join(causes_parts)

        niv = mode.niveau_criticite or ""
        hex_c = niv_colors.get(niv, "AAAAAA")

        vals = [
            i+1, mode.operation, mode.mode_defaillance, mode.type_defaillance,
            mode.categorie_defaillance, mode.ctq, ep, ec, causes_txt,
            mode.controles_detection or "",
            mode.frequence, mode.gravite, mode.criticite, niv,
            mode.frequence_residuelle, mode.gravite_residuelle, mode.criticite_residuelle,
            ev.risque_brut if ev else None,
            ev.risque_residuel if ev else None,
            ev.statut_priorite if ev else None,
            act.description_action[:80] if act else None,
            act.responsable if act else None,
            str(act.echeance) if act and act.echeance else None,
            act.risque_residuel_apres if act else None,
            "Validé" if mode.statut_validation == "valide" else "À valider",
        ]

        bg_row = "FFF8F8" if (ev and ev.statut_priorite and "immediatement" in ev.statut_priorite) else None
        for ci, val in enumerate(vals, 1):
            cell_write(ws1, row, ci, val, bg=bg_row,
                       center=(ci in (1,11,12,15,16,18,19,24)))

        # Coloriser criticité
        c_crit = ws1.cell(row, 13)
        c_crit.fill = PatternFill("solid", start_color=hex_c, end_color=hex_c)
        c_crit.font = Font(name="Arial", bold=True, size=10, color="FFFFFF")
        c_crit.alignment = Alignment(horizontal="center")

        # Coloriser niveau
        c_niv = ws1.cell(row, 14)
        c_niv.fill = PatternFill("solid", start_color=hex_c+"44", end_color=hex_c+"44")
        c_niv.font = Font(name="Arial", bold=True, size=10, color=hex_c)

        # Coloriser risque résiduel A3
        if ev and ev.risque_residuel:
            niv_r = ev.niveau_risque_residuel or ""
            hex_r = niv_colors.get(niv_r, "AAAAAA")
            ws1.cell(row, 19).fill = PatternFill("solid", start_color=hex_r+"44", end_color=hex_r+"44")

        ws1.row_dimensions[row].height = 18

    # Largeurs colonnes feuille 1
    widths = [5,20,30,14,12,16,22,22,28,22,7,7,12,10,7,7,8,12,12,20,35,20,12,12,10]
    for ci, w in enumerate(widths, 1):
        ws1.column_dimensions[get_column_letter(ci)].width = w

    # ══════════════════════════════════════════════════════
    # Feuille 2 — Evaluation des Risques A3
    # ══════════════════════════════════════════════════════
    ws2 = wb.create_sheet("Evaluation A3")
    ws2.freeze_panes = "A3"

    ws2.merge_cells("A1:M1")
    c = ws2.cell(1, 1, f"EVALUATION DES RISQUES — {pp.nom_produit}  |  C = {formule}")
    c.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
    c.fill = PatternFill("solid", start_color="5D2A00", end_color="5D2A00")
    c.alignment = Alignment(horizontal="center")
    ws2.row_dimensions[1].height = 22

    hdrs2 = ["N","Opération","Mode défaillance",f"{nom_p1}","Ob","Db","Risque Brut","Niveau Brut",
             "Or","Dr","Risque Résiduel","Niveau Résiduel","Statut Priorité","Tendance","Justification"]
    for ci, h in enumerate(hdrs2, 1):
        hdr(ws2, 2, ci, h, bg="5D2A00")
    ws2.row_dimensions[2].height = 24

    for i, ev in enumerate(sorted(evals, key=lambda x: x.risque_residuel or 0, reverse=True)):
        row = 3 + i
        niv_b = ev.niveau_risque_brut or ""
        niv_r = ev.niveau_risque_residuel or ""
        vals2 = [i+1, ev.operation, ev.mode_defaillance, ev.gravite,
                 ev.occurrence_brut, ev.detection_brut, ev.risque_brut, niv_b,
                 ev.occurrence_residuel, ev.detection_residuel, ev.risque_residuel, niv_r,
                 ev.statut_priorite, ev.tendance, ev.justification_priorite]
        for ci, val in enumerate(vals2, 1):
            cell_write(ws2, row, ci, val, center=(ci in (1,4,5,6,7,9,10,11)))
        # Coloriser Risque Brut
        if ev.risque_brut:
            hex_rb = niv_colors.get(niv_b,"AAAAAA")
            ws2.cell(row,7).fill = PatternFill("solid", start_color=hex_rb+"55", end_color=hex_rb+"55")
        # Coloriser Risque Résiduel
        if ev.risque_residuel:
            hex_rr = niv_colors.get(niv_r,"AAAAAA")
            ws2.cell(row,11).fill = PatternFill("solid", start_color=hex_rr+"55", end_color=hex_rr+"55")
        ws2.row_dimensions[row].height = 16

    widths2 = [5,20,30,8,7,7,12,12,7,7,14,14,22,12,40]
    for ci, w in enumerate(widths2, 1):
        ws2.column_dimensions[get_column_letter(ci)].width = w

    # ══════════════════════════════════════════════════════
    # Feuille 3 — Plan d'Actions A4
    # ══════════════════════════════════════════════════════
    ws3 = wb.create_sheet("Plan Actions A4")
    ws3.freeze_panes = "A3"

    ws3.merge_cells("A1:N1")
    c = ws3.cell(1, 1, f"PLAN D'ACTIONS AMDEC — {pp.nom_produit}  |  C = {formule}")
    c.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
    c.fill = PatternFill("solid", start_color="1A4A2A", end_color="1A4A2A")
    c.alignment = Alignment(horizontal="center")
    ws3.row_dimensions[1].height = 22

    hdrs3 = ["N","Opération","Mode défaillance","Stratégie","Type action","Description","Cause ciblée",
             "Responsable","Échéance","Priorité","Effort","Statut","Avancement","Risque avant","Risque cible","Norme"]
    for ci, h in enumerate(hdrs3, 1):
        hdr(ws3, 2, ci, h, bg="1A4A2A")
    ws3.row_dimensions[2].height = 24

    for i, act in enumerate(actions):
        row = 3 + i
        audit = {}
        try: audit = json.loads(act.audit_trail or "{}") if act.audit_trail else {}
        except: pass
        vals3 = [i+1, act.operation, act.mode_defaillance, act.strategie, act.type_action,
                 act.description_action, act.cause_ciblee, act.responsable,
                 str(act.echeance) if act.echeance else None,
                 act.priorite, getattr(act,"effort_estime",None),
                 act.statut, act.avancement,
                 audit.get("risque_residuel_avant"), act.risque_residuel_apres,
                 audit.get("norme_applicable","")]
        for ci, val in enumerate(vals3, 1):
            cell_write(ws3, row, ci, val, center=(ci in (1,9,10,12,13,14,15)))
        # Coloriser avancement
        avanc = act.avancement or 0
        col_av = "27AE60" if avanc >= 100 else "2471A3" if avanc > 0 else "AAAAAA"
        ws3.cell(row,13).fill = PatternFill("solid", start_color=col_av+"33", end_color=col_av+"33")
        ws3.row_dimensions[row].height = 16

    widths3 = [5,20,28,20,14,40,28,20,12,8,10,14,12,12,12,20]
    for ci, w in enumerate(widths3, 1):
        ws3.column_dimensions[get_column_letter(ci)].width = w

    # ══════════════════════════════════════════════════════
    # Feuille 4 — Synthèse
    # ══════════════════════════════════════════════════════
    ws4 = wb.create_sheet("Synthese")

    ws4.merge_cells("A1:D1")
    c = ws4.cell(1, 1, f"SYNTHÈSE AMDEC — {pp.nom_produit}")
    c.font = Font(name="Arial", bold=True, size=14, color="FFFFFF")
    c.fill = PatternFill("solid", start_color="1A2E4A", end_color="1A2E4A")
    c.alignment = Alignment(horizontal="center")
    ws4.row_dimensions[1].height = 26

    synthese_data = [
        ("Produit", pp.nom_produit),
        ("Famille", pp.famille or "N/A"),
        ("Formule criticité", f"C = {formule}"),
        ("Paramètres", ", ".join(p.get("nom_court","") for p in params)),
        ("Date export", datetime.date.today().strftime("%d/%m/%Y")),
        ("", ""),
        ("Nombre modes A2", len(modes)),
        ("Nombre évaluations A3", len(evals)),
        ("Nombre actions A4", len(actions)),
        ("", ""),
        ("Modes critiques (imm.)", sum(1 for e in evals if e.statut_priorite and "immediatement" in e.statut_priorite)),
        ("Modes à planifier", sum(1 for e in evals if e.statut_priorite and "planifie" in e.statut_priorite)),
        ("Modes sous surveillance", sum(1 for e in evals if e.statut_priorite and "surveiller" in e.statut_priorite)),
        ("Modes acceptables", sum(1 for e in evals if e.statut_priorite and "Acceptable" in e.statut_priorite)),
        ("", ""),
        ("Risque résiduel moyen A3", f"{round(sum(e.risque_residuel or 0 for e in evals)/len(evals),1) if evals else 0}"),
        ("Risque cible moyen A4", f"{round(sum(a.risque_residuel_apres or 0 for a in actions)/len(actions),1) if actions else 0}"),
        ("Actions A4 réalisées", sum(1 for a in actions if a.statut in ("Réalisée","Vérifiée","Clôturée"))),
        ("Actions A4 en cours", sum(1 for a in actions if a.statut == "En cours")),
        ("Actions A4 en retard", sum(1 for a in actions if a.echeance and a.echeance < datetime.date.today() and a.statut not in ("Clôturée","Vérifiée"))),
        ("Modes validés A2", sum(1 for m in modes if m.statut_validation == "valide")),
    ]

    for i, (label, val) in enumerate(synthese_data):
        row = 3 + i
        if label:
            c1 = ws4.cell(row, 1, label)
            c1.font = Font(name="Arial", size=11, bold=True)
            c2 = ws4.cell(row, 2, val)
            c2.font = Font(name="Arial", size=11)
        else:
            ws4.row_dimensions[row].height = 8

    ws4.column_dimensions["A"].width = 32
    ws4.column_dimensions["B"].width = 28

    # Sauvegarder
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = f"AMDEC_{pp.nom_produit}_{datetime.date.today().strftime('%Y%m%d')}.xlsx"
    return StreamingResponse(
        io.BytesIO(output.read()),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\""}
    )


# ─────────────────────────────────────────────────────────────────────────────
# ENVOI EMAIL
# ─────────────────────────────────────────────────────────────────────────────

class EmailRequest:
    def __init__(self, to, produit_id, nom_produit, nb_modes, nb_critiques):
        self.to          = to
        self.produit_id  = produit_id
        self.nom_produit = nom_produit
        self.nb_modes    = nb_modes
        self.nb_critiques= nb_critiques


@router.post("/send-email")
async def send_email(data: dict, db: AsyncSession = Depends(get_db)):
    """
    Envoi du rapport AMDEC par email.
    Config SMTP dans les variables d'environnement ou settings.
    """
    to           = data.get("to", "")
    pp_id        = data.get("produit_id")
    nom_produit  = data.get("nom_produit", "Produit")
    nb_modes     = data.get("nb_modes", 0)
    nb_critiques = data.get("nb_critiques", 0)

    if not to or "@" not in to:
        raise HTTPException(400, "Adresse email invalide")

    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        from app.core.config import get_settings
        s = get_settings()

        smtp_host = getattr(s, "smtp_host", "localhost")
        smtp_port = int(getattr(s, "smtp_port", 587))
        smtp_user = getattr(s, "smtp_user", "")
        smtp_pass = getattr(s, "smtp_password", "")
        from_addr = getattr(s, "smtp_from", smtp_user or "amdec@tim-tunisie.tn")

        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"Rapport AMDEC — {nom_produit}"
        msg["From"]    = from_addr
        msg["To"]      = to

        date_str = datetime.date.today().strftime("%d/%m/%Y")
        html_body = f"""
        <html><body style="font-family:Arial,sans-serif;color:#1a2e3b;">
        <div style="max-width:600px;margin:auto;">
        <div style="background:#1a2e4a;color:white;padding:20px;border-radius:6px 6px 0 0;">
            <h2 style="margin:0;font-size:18px;">Rapport AMDEC Processus</h2>
            <p style="margin:5px 0;opacity:0.75;font-size:13px;">{nom_produit} — {date_str}</p>
        </div>
        <div style="padding:20px;background:#f8fafc;border:1px solid #e8ecf0;">
            <table style="width:100%;border-collapse:collapse;">
            <tr><td style="padding:8px;font-weight:bold;">Produit</td><td style="padding:8px;">{nom_produit}</td></tr>
            <tr style="background:#eaf2fb;"><td style="padding:8px;font-weight:bold;">Modes analysés</td><td style="padding:8px;">{nb_modes}</td></tr>
            <tr><td style="padding:8px;font-weight:bold;color:#c0392b;">Modes critiques (à traiter immédiatement)</td><td style="padding:8px;color:#c0392b;font-weight:bold;">{nb_critiques}</td></tr>
            <tr style="background:#eaf2fb;"><td style="padding:8px;font-weight:bold;">Date</td><td style="padding:8px;">{date_str}</td></tr>
            </table>
            <div style="margin-top:16px;padding:12px;background:{'#fde8e8' if nb_critiques>0 else '#e8f8f0'};border-radius:4px;color:{'#c0392b' if nb_critiques>0 else '#1e8449'};font-size:13px;">
            {'⚠ ' + str(nb_critiques) + ' mode(s) nécessitent une action immédiate.' if nb_critiques > 0 else 'Tous les modes sont sous contrôle.'}
            </div>
        </div>
        <div style="padding:12px;text-align:center;font-size:11px;color:#7f8c9a;">
            AMDEC Intelligente — TIM Tunisie — {date_str}
        </div>
        </div></body></html>
        """

        msg.attach(MIMEText(html_body, "html", "utf-8"))

        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.ehlo()
            if smtp_port == 587:
                server.starttls()
            if smtp_user and smtp_pass:
                server.login(smtp_user, smtp_pass)
            server.sendmail(from_addr, [to], msg.as_string())

        logger.info(f"Email AMDEC envoyé à {to} pour produit #{pp_id}")
        return {"ok": True, "message": f"Rapport envoyé à {to}"}

    except Exception as e:
        logger.error(f"Erreur envoi email: {e}")
        raise HTTPException(500, f"Erreur envoi email: {str(e)}")


# ─────────────────────────────────────────────────────────────────────────────
# ALERTES
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/alertes/{pp_id}")
async def get_alertes(pp_id: int, db: AsyncSession = Depends(get_db)):
    """
    Retourne les alertes du produit :
    - Modes à traiter immédiatement
    - Actions en retard
    - Actions urgentes (P1)
    """
    pp, modes, evals, actions, config = await _load_amdec_data(db, pp_id)

    today = datetime.date.today()

    alertes = {
        "critiques_immediats": [
            {"operation": e.operation, "mode": e.mode_defaillance,
             "risque_residuel": e.risque_residuel, "gravite": e.gravite}
            for e in evals if e.statut_priorite and "immediatement" in e.statut_priorite
        ],
        "actions_en_retard": [
            {"operation": a.operation, "mode": a.mode_defaillance,
             "echeance": str(a.echeance), "responsable": a.responsable}
            for a in actions
            if a.echeance and a.echeance < today and a.statut not in ("Clôturée","Vérifiée")
        ],
        "actions_urgentes_p1": [
            {"operation": a.operation, "mode": a.mode_defaillance,
             "description": a.description_action, "echeance": str(a.echeance)}
            for a in actions if a.priorite == 1
        ],
        "modes_a_valider": sum(1 for m in modes if m.statut_validation != "valide"),
        "nb_modes": len(modes),
        "nb_evals": len(evals),
        "nb_actions": len(actions),
        "produit": pp.nom_produit,
    }
    return alertes
import json
import logging
from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, delete
from collections import defaultdict
from app.db.database import get_db
from app.models.all_models import ModeDefaillance, ProduitProcess, NonConformite
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent2", tags=["Agent2"])
settings = get_settings()

SYSTEM_PROMPT = (
    "Tu es un expert AMDEC Processus ISO 9001:2015.\n"
    "Mission: transformer le modele Produit-Process en table AMDEC exhaustive Defauts-Causes-Effets.\n\n"
    "ETAPES OBLIGATOIRES:\n"
    "1. Pour chaque CTQ x operation: genere TOUS les defauts typiques (ecart tolerance, manque, exces, "
    "contamination, mauvais montage, derive parametre, oubli controle...)\n"
    "2. Causes 6M precises - jamais de cause vague (pas 'erreur humaine', mais "
    "'operateur non forme sur reglage X')\n"
    "3. Effets sur 4 niveaux: produit, client, entreprise, conformite reglementaire\n"
    "4. Controles existants + signaler les trous de couverture\n"
    "5. Supprimer les doublons, harmoniser le vocabulaire\n"
    "6. Marquer les incertitudes avec 'A confirmer'\n\n"
    "BAREMES:\n"
    "F (Frequence 1-10) x G (Gravite 1-10) = C (Criticite)\n"
    "C <= 15: Vert | 16-30: Jaune | 31-50: Orange | > 50: Rouge\n\n"
    "TYPE DEFAUT: Fonctionnel / Dimensionnel / Esthetique / Performance / Securite / Process / Reglementaire\n"
    "CATEGORIE: Critique / Majeure / Mineure\n"
    "Minimum 2-3 defauts par operation.\n"
    "Retourne UNIQUEMENT un JSON valide."
)

JSON_FORMAT = """{
  "defauts": [
    {
      "operation": "OP-01 - Nom operation",
      "operation_numero": 1,
      "ctq_liee": "CTQ-01 - Designation",
      "defaut": "Description precise et standardisee",
      "type_defaut": "Fonctionnel",
      "categorie": "Majeure",
      "effets": {
        "produit": "Rebut / retouche",
        "client": "Reclamation / retour",
        "entreprise": "Cout non-qualite",
        "conformite": "Non-conformite ISO 8.7"
      },
      "causes_6m": {
        "main_oeuvre": "Cause precise operateur",
        "machine": "Cause precise equipement",
        "methode": "Cause precise methode/instruction",
        "matiere": "Cause precise matiere",
        "milieu": "Cause precise environnement",
        "mesure": "Cause precise controle"
      },
      "controles_existants": {
        "preventifs": ["controle preventif"],
        "detectifs": ["controle detectif"],
        "couverture": "OK|partielle|absente",
        "trous": "Description trou de couverture"
      },
      "frequence": 5,
      "gravite": 8,
      "criticite": 40,
      "niveau_criticite": "Orange",
      "frequence_residuelle": 3,
      "gravite_residuelle": 8,
      "criticite_residuelle": 24,
      "actions_correctives": ["Action corrective precise et realisable"],
      "actions_preventives": ["Action preventive recommandee"],
      "responsable": "Service responsable",
      "delai": "2 semaines",
      "incertitudes": "A confirmer terrain"
    }
  ],
  "audit_trail": {
    "sources": ["Agent 1", "NC PostgreSQL"],
    "hypotheses": [],
    "doublons_supprimes": 0,
    "version": "1.0"
  },
  "synthese": {
    "total_defauts": 10,
    "rouge": 1,
    "orange": 3,
    "jaune": 4,
    "vert": 2,
    "criticite_max": 54,
    "criticite_moyenne": 28.5,
    "operations_a_risque": ["OP-03"],
    "recommandations": ["Action prioritaire 1"]
  }
}"""


def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


def _parse_json(raw: str) -> dict:
    c = raw.strip()
    for tag in ["```json", "```"]:
        if tag in c:
            parts = c.split(tag)
            c = parts[1].split("```")[0].strip() if len(parts) > 1 else c
            break
    try:
        return json.loads(c)
    except Exception:
        try:
            s, e = c.find("{"), c.rfind("}") + 1
            if s >= 0 and e > s:
                return json.loads(c[s:e])
        except Exception:
            pass
    return {"defauts": [], "synthese": {}, "audit_trail": {}}


def _compute_criticite(f: int, g: int) -> dict:
    c = f * g
    if c > 50:   niveau = "Rouge"
    elif c > 30: niveau = "Orange"
    elif c > 15: niveau = "Jaune"
    else:        niveau = "Vert"
    return {"criticite": c, "niveau": niveau}


async def _run_agent2(
    db: AsyncSession,
    model_a1: dict,
    nom_produit: str,
    pp_id: int,
    force_reeval: bool = False,
):
    """
    Pipeline Agent 2.
    force_reeval=True : supprime les anciens modes et regenère depuis Agent 1 mis a jour.
    Utilise pour : relance initiale ET enrichissement Agent 1.
    """
    # ── Suppression anciens modes si force_reeval (enrichissement produit existant)
    if force_reeval:
        try:
            await db.execute(
                delete(ModeDefaillance).where(ModeDefaillance.produit_process_id == pp_id)
            )
            await db.flush()
            logger.info(f"Anciens modes defaillance supprimes pour produit #{pp_id}")
            yield _sse("info", message="Anciens modes supprimes - relance analyse depuis modele Agent 1 mis a jour...")
        except Exception as e:
            logger.warning(f"Suppression anciens modes: {e}")

    yield _sse("progress", step=1, total=6, message="Etape 1: Collecte donnees terrain NC...")

    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(10)
        )).scalars().all()
        if ncs:
            nc_context = "\n".join(
                f"- {n.nc} | Cause: {n.cause or 'N/A'} | Effet: {n.effet or 'N/A'}"
                for n in ncs
            )
    except Exception:
        pass

    ops  = model_a1.get("process", {}).get("operations", [])
    ctqs = model_a1.get("ctq", [])
    matrice = model_a1.get("matrice_op_ctq", {})
    historique = model_a1.get("historique", {})

    yield _sse("progress", step=2, total=6,
               message=f"Etape 2: Generation defauts - {len(ops)} operations x {len(ctqs)} CTQ...")

    # Contexte historique pour enrichissement
    hist_ctx = ""
    if historique:
        nc_hist = historique.get("nc_historiques", [])
        incidents = historique.get("incidents", [])
        tendances = historique.get("tendances", [])
        if nc_hist:
            hist_ctx += f"\nNC HISTORIQUES PRODUIT:\n" + "\n".join(f"  - {nc}" for nc in nc_hist[:5])
        if incidents:
            hist_ctx += f"\nINCIDENTS IDENTIFIES:\n" + "\n".join(f"  - {inc}" for inc in incidents[:3])
        if tendances:
            hist_ctx += f"\nTENDANCES OBSERVEES:\n" + "\n".join(f"  - {t}" for t in tendances[:3])

    prompt = (
        f"AMDEC Processus - {nom_produit}\n\n"
        f"OPERATIONS:\n{json.dumps(ops, ensure_ascii=False, indent=2)[:3000]}\n\n"
        f"CTQ:\n{json.dumps(ctqs, ensure_ascii=False, indent=2)[:1000]}\n\n"
        f"MATRICE OP-CTQ:\n{json.dumps(matrice, ensure_ascii=False)[:500]}\n\n"
    )
    if nc_context:
        prompt += f"NC TERRAIN (defauts averes):\n{nc_context}\n\n"
    if hist_ctx:
        prompt += f"HISTORIQUE PRODUIT (Agent 1):{hist_ctx}\n\n"
    if force_reeval:
        prompt += "IMPORTANT: Ceci est une REEVALUATION apres enrichissement du modele. Genere une analyse complete et mise a jour integrant toutes les donnees du modele Agent 1 actualise.\n\n"

    prompt += (
        f"Genere l analyse AMDEC complete selon les 6 etapes.\n"
        f"Minimum 2 defauts par operation.\n\n"
        f"FORMAT:\n{JSON_FORMAT}\n\nJSON UNIQUEMENT."
    )

    yield _sse("progress", step=3, total=6, message="Etape 3: Analyse LLM...")

    full_response = ""
    try:
        async with httpx.AsyncClient(timeout=360) as client:
            async with client.stream(
                "POST",
                f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user",   "content": prompt}
                    ],
                    "stream": True,
                    "options": {"temperature": 0.15, "num_predict": 5000}
                }
            ) as resp:
                count = 0
                async for line in resp.aiter_lines():
                    if not line: continue
                    try:
                        chunk = json.loads(line)
                        full_response += chunk.get("message", {}).get("content", "")
                        count += 1
                        if count % 300 == 0:
                            yield _sse("progress", step=3, total=6,
                                       message=f"Generation en cours... ({len(full_response)} car.)")
                        if chunk.get("done"): break
                    except Exception:
                        continue
    except Exception as e:
        yield _sse("error", message=f"Erreur LLM: {str(e)}")
        return

    yield _sse("progress", step=4, total=6, message="Etapes 4-5: Structuration + deduplication...")

    result  = _parse_json(full_response)
    defauts = result.get("defauts", [])

    if not defauts:
        yield _sse("error", message="Aucun defaut genere. Verifiez la modelisation Agent 1.")
        return

    seen, unique = set(), []
    for d in defauts:
        key = (str(d.get("operation", ""))[:60], str(d.get("defaut", ""))[:60])
        if key not in seen:
            seen.add(key)
            unique.append(d)
    doublons = len(defauts) - len(unique)
    defauts  = unique

    sources = ["Agent 1 (modele Produit-Process)"]
    if nc_context: sources.append("NC PostgreSQL")
    if hist_ctx:   sources.append("Historique Agent 1")

    audit = result.get("audit_trail", {
        "sources": sources, "hypotheses": [], "doublons_supprimes": doublons, "version": "1.0"
    })
    audit["doublons_supprimes"] = doublons

    yield _sse("progress", step=5, total=6, message=f"Etape 6: Sauvegarde {len(defauts)} defauts...")

    for d in defauts:
        try:
            f_val = max(1, min(10, int(d.get("frequence", 5))))
            g_val = max(1, min(10, int(d.get("gravite", 8))))
            calc  = _compute_criticite(f_val, g_val)
            effets = d.get("effets", {})
            c6m    = d.get("causes_6m", {})
            ctrl   = d.get("controles_existants", {})

            f_res = d.get("frequence_residuelle")
            g_res = d.get("gravite_residuelle")
            c_res = int(f_res) * int(g_res) if f_res and g_res else None

            effets_json = json.dumps({
                "produit":     str(effets.get("produit", "")),
                "client":      str(effets.get("client", "")),
                "entreprise":  str(effets.get("entreprise", "")),
                "conformite":  str(effets.get("conformite", "")),
            }, ensure_ascii=False)

            det_list   = ctrl.get("detectifs", [])
            controle_det = str(det_list[0]) if det_list else ""

            db.add(ModeDefaillance(
                produit_process_id   = pp_id,
                produit              = nom_produit,
                operation            = str(d.get("operation", "")),
                operation_numero     = d.get("operation_numero"),
                ctq                  = str(d.get("ctq_liee", "")),
                mode_defaillance     = str(d.get("defaut", "")),
                type_defaillance     = str(d.get("type_defaut", "")),
                categorie_defaillance= str(d.get("categorie", "")),
                effets               = effets_json,
                causes               = str(c6m),
                cause_main_oeuvre    = str(c6m.get("main_oeuvre", "")),
                cause_machine        = str(c6m.get("machine", "")),
                cause_methode        = str(c6m.get("methode", "")),
                cause_matiere        = str(c6m.get("matiere", "")),
                cause_milieu         = str(c6m.get("milieu", "")),
                cause_mesure         = str(c6m.get("mesure", "")),
                frequence            = f_val,
                gravite              = g_val,
                criticite            = calc["criticite"],
                niveau_criticite     = calc["niveau"],
                frequence_residuelle = f_res,
                gravite_residuelle   = g_res,
                criticite_residuelle = c_res,
                controles_detection  = controle_det,
                couverture_controle  = str(ctrl.get("couverture", "absente")),
                actions_correctives  = json.dumps(d.get("actions_correctives", []), ensure_ascii=False),
                actions_preventives  = json.dumps(d.get("actions_preventives", []), ensure_ascii=False),
                responsable_action   = str(d.get("responsable", "")),
                delai_action         = str(d.get("delai", "")),
                statut_validation    = "a_valider",
                source_donnees       = ", ".join(sources),
                commentaire_ia       = json.dumps(audit, ensure_ascii=False),
            ))
        except Exception as e:
            logger.error(f"Sauvegarde defaut: {e}")

    try:
        await db.commit()
        try:
            from app.rag.rag_service import index_chunks
            rag_text = f"AMDEC {nom_produit}:\n" + "\n".join(
                f"Op:{d.get('operation','')} | Defaut:{d.get('defaut','')} | "
                f"Causes:{d.get('causes_6m',{})}"
                for d in defauts
            )
            chunks = [rag_text[i:i+700] for i in range(0, len(rag_text), 600)]
            index_chunks(chunks, f"Agent2-{nom_produit}", pp_id)
        except Exception as e:
            logger.warning(f"RAG Agent2: {e}")
    except Exception as e:
        logger.error(f"Commit Agent2: {e}")

    yield _sse("progress", step=6, total=6, message="Termine.")
    yield _sse("done",
               defauts=defauts,
               synthese=result.get("synthese", {}),
               audit_trail=audit,
               message=f"Agent 2: {len(defauts)} defauts analyses et sauvegardes")


# ─────────────────────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────────────────────

@router.post("/stream")
async def agent2_stream(
    agent1_id: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    if not agent1_id.strip():
        raise HTTPException(400, "agent1_id obligatoire")
    try:
        pp_id = int(agent1_id)
    except ValueError:
        raise HTTPException(400, "agent1_id invalide")

    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Modelisation #{pp_id} introuvable")

    model = json.loads(pp.analyse_ia) if pp.analyse_ia else {}
    if not model.get("process", {}).get("operations"):
        raise HTTPException(400, "Modelisation Agent 1 sans operations. Relancez l Agent 1.")

    async def gen():
        async for chunk in _run_agent2(db, model, pp.nom_produit, pp_id, force_reeval=False):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.post("/reevaluer/{pp_id}")
async def reevaluer(
    pp_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Relance l analyse Agent 2 apres enrichissement Agent 1.
    Supprime les anciens modes de defaillance et regenere depuis le modele Agent 1 mis a jour.
    Les donnees existantes (NC historiques, contexte RAG) sont prises en compte.
    """
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Produit #{pp_id} introuvable")

    model = json.loads(pp.analyse_ia) if pp.analyse_ia else {}
    if not model.get("process", {}).get("operations"):
        raise HTTPException(400, "Modele Agent 1 sans operations. Relancez l Agent 1 d abord.")

    async def gen():
        async for chunk in _run_agent2(db, model, pp.nom_produit, pp_id, force_reeval=True):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/")
async def list_modes(db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(ModeDefaillance)
        .order_by(ModeDefaillance.produit_process_id.asc(), ModeDefaillance.criticite.desc())
        .limit(500)
    )
    result = []
    for m in r.scalars().all():
        effets = {}
        try: effets = json.loads(m.effets or "{}")
        except Exception: pass
        result.append({
            "id": m.id,
            "produit_process_id": m.produit_process_id,
            "produit": m.produit,
            "operation": m.operation,
            "operation_numero": m.operation_numero,
            "ctq": m.ctq,
            "mode_defaillance": m.mode_defaillance,
            "type_defaillance": m.type_defaillance,
            "categorie_defaillance": m.categorie_defaillance,
            "effets": m.effets,
            "effet_produit": effets.get("produit", ""),
            "effet_client": effets.get("client", ""),
            "effet_entreprise": effets.get("entreprise", ""),
            "effet_conformite": effets.get("conformite", ""),
            "cause_main_oeuvre": m.cause_main_oeuvre,
            "cause_machine": m.cause_machine,
            "cause_methode": m.cause_methode,
            "cause_matiere": m.cause_matiere,
            "cause_milieu": m.cause_milieu,
            "cause_mesure": m.cause_mesure,
            "frequence": m.frequence,
            "gravite": m.gravite,
            "criticite": m.criticite,
            "niveau_criticite": m.niveau_criticite,
            "frequence_residuelle": m.frequence_residuelle,
            "gravite_residuelle": m.gravite_residuelle,
            "criticite_residuelle": m.criticite_residuelle,
            "controles_detection": m.controles_detection,
            "couverture_controle": m.couverture_controle,
            "actions_correctives": m.actions_correctives,
            "actions_preventives": m.actions_preventives,
            "responsable_action": m.responsable_action,
            "delai_action": m.delai_action,
            "statut_validation": m.statut_validation,
            "source_donnees": m.source_donnees,
        })
    return result


@router.get("/par-produit/{pp_id}")
async def modes_par_produit(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(ModeDefaillance)
        .where(ModeDefaillance.produit_process_id == pp_id)
        .order_by(ModeDefaillance.criticite.desc())
    )
    result = []
    for m in r.scalars().all():
        effets = {}
        try: effets = json.loads(m.effets or "{}")
        except Exception: pass
        result.append({
            "id": m.id,
            "operation": m.operation,
            "operation_numero": m.operation_numero,
            "ctq": m.ctq,
            "mode_defaillance": m.mode_defaillance,
            "type_defaillance": m.type_defaillance,
            "categorie_defaillance": m.categorie_defaillance,
            "effets": m.effets,
            "effet_produit": effets.get("produit", ""),
            "effet_client": effets.get("client", ""),
            "effet_entreprise": effets.get("entreprise", ""),
            "effet_conformite": effets.get("conformite", ""),
            "cause_main_oeuvre": m.cause_main_oeuvre,
            "cause_machine": m.cause_machine,
            "cause_methode": m.cause_methode,
            "cause_matiere": m.cause_matiere,
            "cause_milieu": m.cause_milieu,
            "cause_mesure": m.cause_mesure,
            "frequence": m.frequence,
            "gravite": m.gravite,
            "criticite": m.criticite,
            "niveau_criticite": m.niveau_criticite,
            "frequence_residuelle": m.frequence_residuelle,
            "gravite_residuelle": m.gravite_residuelle,
            "criticite_residuelle": m.criticite_residuelle,
            "controles_detection": m.controles_detection,
            "couverture_controle": m.couverture_controle,
            "actions_correctives": m.actions_correctives,
            "actions_preventives": m.actions_preventives,
            "responsable_action": m.responsable_action,
            "delai_action": m.delai_action,
            "statut_validation": m.statut_validation,
        })
    return result


@router.get("/dashboard-synthese")
async def dashboard_synthese(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance))
    modes = r.scalars().all()
    par_op = defaultdict(list)
    for m in modes:
        key = f"{m.operation_numero or 0:04d}|{m.operation}"
        par_op[key].append(m)

    result = []
    for op_key, ms in sorted(par_op.items()):
        crits     = [m.criticite for m in ms if m.criticite]
        crit_res  = [m.criticite_residuelle for m in ms if m.criticite_residuelle]
        reduc = None
        if crits and crit_res:
            moy   = sum(crits) / len(crits)
            moy_r = sum(crit_res) / len(crit_res)
            reduc = f"{round((1 - moy_r / moy) * 100)}%" if moy > 0 else None
        result.append({
            "operation":         ms[0].operation,
            "operation_numero":  ms[0].operation_numero,
            "produit":           ms[0].produit,
            "nb_modes":          len(ms),
            "criticite_max":     max(crits) if crits else 0,
            "criticite_moyenne": round(sum(crits) / len(crits), 1) if crits else 0,
            "nb_rouge":    sum(1 for m in ms if m.niveau_criticite == "Rouge"),
            "nb_orange":   sum(1 for m in ms if m.niveau_criticite == "Orange"),
            "nb_jaune":    sum(1 for m in ms if m.niveau_criticite == "Jaune"),
            "nb_vert":     sum(1 for m in ms if m.niveau_criticite == "Vert"),
            "nb_critiques": sum(1 for m in ms if (m.criticite or 0) > 50),
            "criticite_res_max": max(crit_res) if crit_res else None,
            "criticite_res_moy": round(sum(crit_res) / len(crit_res), 1) if crit_res else None,
            "reduction_risque":  reduc,
        })
    return result


@router.put("/{mode_id}/valider")
async def valider_mode(mode_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance).where(ModeDefaillance.id == mode_id))
    m = r.scalar_one_or_none()
    if not m:
        raise HTTPException(404, "Introuvable")
    m.statut_validation = "valide"
    await db.commit()
    return {"ok": True, "message": "Mode valide. Il sera inclus dans l evaluation Agent 3."}


@router.put("/{mode_id}")
async def update_mode(mode_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance).where(ModeDefaillance.id == mode_id))
    m = r.scalar_one_or_none()
    if not m:
        raise HTTPException(404, "Introuvable")
    for k, v in data.items():
        if hasattr(m, k):
            setattr(m, k, v)
    if "frequence" in data or "gravite" in data:
        calc = _compute_criticite(m.frequence or 5, m.gravite or 8)
        m.criticite       = calc["criticite"]
        m.niveau_criticite = calc["niveau"]
    await db.commit()
    return {"ok": True}


@router.delete("/{mode_id}")
async def delete_mode(mode_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance).where(ModeDefaillance.id == mode_id))
    m = r.scalar_one_or_none()
    if not m:
        raise HTTPException(404, "Introuvable")
    await db.delete(m)
    await db.commit()
    return {"ok": True}
"""
Agent 3 — Évaluation des Risques AMDEC
7 étapes cahier des charges :
1. Évaluation Gravité (G)
2. Occurrence brute (Ob)
3. Détection (D) — si disponible dans données
4. Risque Brut = G × Ob (× Db si D disponible)
5. Risque Résiduel = G × Or (× Dr si D disponible)
6. Priorisation + statuts
7. Validation assistée

Méthode adaptive : F×G ou F×G×D selon données disponibles
"""
import json, logging
from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from collections import defaultdict
from app.db.database import get_db
from app.models.all_models import ModeDefaillance, EvaluationRisque, ProduitProcess, NonConformite
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent3", tags=["Agent3"])
settings = get_settings()


def _sse(t: str, **kw) -> str:
    return f"data: {json.dumps({'type': t, **kw}, ensure_ascii=False)}\n\n"


def _parse(raw: str) -> dict:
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
    return {"evaluations": []}


def _niveau(score: int) -> str:
    if score > 50:  return "Rouge"
    if score > 30:  return "Orange"
    if score > 15:  return "Jaune"
    return "Vert"


def _statut_priorite(risque_residuel: int, risque_brut: int) -> str:
    if risque_residuel > 50:  return "À traiter immédiatement"
    if risque_residuel > 30:  return "À traiter planifié"
    if risque_residuel > 15:  return "À surveiller"
    return "Acceptable (justifié)"


SYSTEM_AGENT3 = """Tu es un expert AMDEC qui évalue objectivement les risques selon le cahier des charges ISO 9001.

Pour chaque mode de défaillance, tu dois évaluer :
1. G (Gravité 1-10) : basée sur les EFFETS — identique brut et résiduel
2. Ob (Occurrence brute 1-10) : probabilité SANS contrôles
3. Db (Détection brute 1-10) : SEULEMENT si détection mentionnée dans les données
4. Risque Brut = G × Ob (ou G × Ob × Db si D disponible)
5. Or (Occurrence résiduelle) et Dr (Détection résiduelle) : AVEC contrôles existants
6. Risque Résiduel = G × Or (ou G × Or × Dr)
7. Statut : "À traiter immédiatement" (>50) / "À traiter planifié" (30-50) / "À surveiller" (15-30) / "Acceptable" (<15)

RÈGLES STRICTES :
- G identique brut et résiduel (gravité ne change pas avec les contrôles)
- Ob > Or (les contrôles réduisent toujours l'occurrence)
- Justification obligatoire pour chaque score
- Si pas de détection dans les données : méthode = F*G, ignorer D
- Si détection mentionnée : méthode = F*G*D

Retourne UNIQUEMENT un JSON valide."""

JSON_FORMAT_AGENT3 = """{
  "methode_utilisee": "F*G",
  "detection_trouvee": false,
  "evaluations": [
    {
      "mode_defaillance_id": 1,
      "operation": "OP-01 — Nom",
      "mode_defaillance": "Description du défaut",
      "gravite": 8,
      "justification_g": "Impact grave sur le client : retour produit",
      "occurrence_brut": 6,
      "justification_o_brut": "Fréquence occasionnelle sans contrôle préventif",
      "detection_brut": null,
      "justification_d_brut": null,
      "risque_brut": 48,
      "niveau_risque_brut": "Orange",
      "occurrence_residuel": 3,
      "justification_o_res": "Contrôle préventif réduit la fréquence",
      "detection_residuel": null,
      "justification_d_res": null,
      "risque_residuel": 24,
      "niveau_risque_residuel": "Jaune",
      "statut_priorite": "À surveiller",
      "justification_priorite": "Risque résiduel modéré, surveillance suffisante",
      "tendance": "Amélioration"
    }
  ],
  "synthese": {
    "total_evalues": 10,
    "a_traiter_immediatement": 1,
    "a_traiter_planifie": 3,
    "a_surveiller": 4,
    "acceptables": 2,
    "risque_brut_max": 80,
    "risque_residuel_max": 48,
    "reduction_globale": "40%"
  }
}"""


async def _run_agent3(
    db: AsyncSession,
    modes: list,
    nc_context: str,
    modele_a1: dict,
    pp_id: int,
    nom_produit: str,
    methode_preference: str
):
    """Générateur SSE Agent 3 — 7 étapes"""

    yield _sse("progress", step=1, total=7,
               message="Étape 1 : Analyse des données disponibles pour déterminer la méthode...")

    # Vérifier si la détection est mentionnée dans les données
    detection_dans_donnees = False
    for m in modes:
        if m.get("controles_detection") or m.get("couverture_controle") == "OK":
            detection_dans_donnees = True
            break
    if modele_a1.get("process", {}).get("operations"):
        for op in modele_a1["process"]["operations"]:
            if op.get("controles_detectifs") and len(op["controles_detectifs"]) > 0:
                detection_dans_donnees = True
                break

    methode = "F*G*D" if detection_dans_donnees else "F*G"
    if methode_preference == "F*G":
        methode = "F*G"
    elif methode_preference == "F*G*D":
        methode = "F*G*D"

    yield _sse("info", message=f"Méthode sélectionnée : {methode} (détection {'trouvée' if detection_dans_donnees else 'non trouvée'} dans les données)")

    yield _sse("progress", step=2, total=7, message="Étape 2 : Préparation du contexte d'évaluation...")

    modes_str = json.dumps([{
        "id": m.get("id"),
        "operation": m.get("operation"),
        "mode_defaillance": m.get("mode_defaillance"),
        "type": m.get("type_defaillance"),
        "categorie": m.get("categorie_defaillance"),
        "effets": m.get("effets", ""),
        "causes": {
            "main_oeuvre": m.get("cause_main_oeuvre", ""),
            "machine": m.get("cause_machine", ""),
            "methode": m.get("cause_methode", ""),
        },
        "controles_existants": m.get("controles_detection", ""),
        "couverture": m.get("couverture_controle", "absente"),
        "f_initial": m.get("frequence"),
        "g_initial": m.get("gravite"),
        "c_initial": m.get("criticite"),
    } for m in modes], ensure_ascii=False, indent=2)

    prompt = f"""Évalue les risques AMDEC pour : {nom_produit}
Méthode : {methode}
Détection disponible dans les données : {detection_dans_donnees}

MODES DE DÉFAILLANCE À ÉVALUER :
{modes_str[:5000]}

{"NC HISTORIQUES (données terrain) :" + chr(10) + nc_context if nc_context else ""}

OPÉRATIONS ET CONTRÔLES (Agent 1) :
{json.dumps(modele_a1.get("process", {}).get("operations", [])[:5], ensure_ascii=False)[:2000]}

INSTRUCTIONS ÉTAPE PAR ÉTAPE :
1. G basée sur EFFETS (sécurité > client > coût) — identique brut/résiduel
2. Ob : probabilité SANS contrôles (basée sur nature cause + historique NC)
3. {"Db : capacité de détection AVANT contrôles (élevée = mauvaise détection)" if methode == "F*G*D" else "Pas de D (données insuffisantes)"}
4. Risque Brut = G × Ob {"× Db" if methode == "F*G*D" else ""}
5. Or réduit par contrôles préventifs existants (Or < Ob toujours)
6. {"Dr réduit par contrôles détectifs (Dr < Db toujours)" if methode == "F*G*D" else ""}
7. Statut selon risque résiduel : >50=immédiat, 30-50=planifié, 15-30=surveiller, <15=acceptable

FORMAT ATTENDU :
{JSON_FORMAT_AGENT3}

JSON UNIQUEMENT."""

    yield _sse("progress", step=3, total=7, message=f"Étape 3 : Évaluation G/O{'D' if methode == 'F*G*D' else ''} par llama3.2...")

    full = ""
    try:
        async with httpx.AsyncClient(timeout=360) as client:
            async with client.stream(
                "POST", f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_AGENT3},
                        {"role": "user", "content": prompt}
                    ],
                    "stream": True,
                    "options": {"temperature": 0.1, "num_predict": 5000}
                }
            ) as resp:
                count = 0
                async for line in resp.aiter_lines():
                    if not line: continue
                    try:
                        chunk = json.loads(line)
                        full += chunk.get("message", {}).get("content", "")
                        count += 1
                        if count % 200 == 0:
                            yield _sse("progress", step=4, total=7,
                                       message=f"Calcul risques bruts/résiduels... ({len(full)} car.)")
                        if chunk.get("done"): break
                    except Exception: continue
    except Exception as e:
        yield _sse("error", message=f"Erreur llama3.2 : {e}")
        return

    yield _sse("progress", step=5, total=7, message="Étape 5 : Structuration + calcul risques...")

    resultat = _parse(full)
    evaluations = resultat.get("evaluations", [])

    if not evaluations:
        yield _sse("error", message="Aucune évaluation générée.")
        return

    yield _sse("progress", step=6, total=7,
               message=f"Étape 6 : Priorisation + sauvegarde {len(evaluations)} évaluations...")

    import datetime
    audit = {
        "methode": methode,
        "detection_disponible": detection_dans_donnees,
        "nb_evalues": len(evaluations),
        "timestamp": datetime.datetime.now().isoformat(),
        "modele": settings.ollama_model,
    }

    saved = []
    for ev in evaluations:
        try:
            g   = max(1, min(10, int(ev.get("gravite", 5))))
            ob  = max(1, min(10, int(ev.get("occurrence_brut", 5))))
            or_ = max(1, min(10, int(ev.get("occurrence_residuel", ob))))
            db_ = ev.get("detection_brut")
            dr_ = ev.get("detection_residuel")

            if methode == "F*G*D" and db_:
                db_  = max(1, min(10, int(db_)))
                rb   = g * ob * db_
                if dr_:
                    dr_ = max(1, min(10, int(dr_)))
                    rr  = g * or_ * dr_
                else:
                    rr = g * or_
            else:
                db_ = None
                dr_ = None
                rb  = g * ob
                rr  = g * or_

            statut = _statut_priorite(rr, rb)
            tendance = "Amélioration" if rr < rb else ("Aggravation" if rr > rb else "Stable")

            mode_id = ev.get("mode_defaillance_id")

            obj = EvaluationRisque(
                mode_defaillance_id    = mode_id,
                produit_process_id     = pp_id,
                produit                = nom_produit,
                operation              = str(ev.get("operation", "")),
                mode_defaillance       = str(ev.get("mode_defaillance", "")),
                methode_calcul         = methode,
                detection_disponible   = detection_dans_donnees,
                gravite                = g,
                justification_g        = str(ev.get("justification_g", "")),
                occurrence_brut        = ob,
                justification_o_brut   = str(ev.get("justification_o_brut", "")),
                detection_brut         = db_,
                justification_d_brut   = str(ev.get("justification_d_brut", "") or ""),
                risque_brut            = rb,
                niveau_risque_brut     = _niveau(rb),
                occurrence_residuel    = or_,
                justification_o_res    = str(ev.get("justification_o_res", "")),
                detection_residuel     = dr_,
                justification_d_res    = str(ev.get("justification_d_res", "") or ""),
                risque_residuel        = rr,
                niveau_risque_residuel = _niveau(rr),
                statut_priorite        = statut,
                justification_priorite = str(ev.get("justification_priorite", "")),
                tendance               = tendance,
                statut_validation      = "à_valider",
                source_donnees         = "Agent 2 + Agent 1" + (" + NC PostgreSQL" if nc_context else ""),
                audit_trail            = json.dumps(audit, ensure_ascii=False),
            )
            db.add(obj)
            saved.append({
                "operation": obj.operation,
                "mode_defaillance": obj.mode_defaillance,
                "methode": methode,
                "gravite": g,
                "occurrence_brut": ob, "detection_brut": db_, "risque_brut": rb,
                "niveau_risque_brut": _niveau(rb),
                "occurrence_residuel": or_, "detection_residuel": dr_, "risque_residuel": rr,
                "niveau_risque_residuel": _niveau(rr),
                "statut_priorite": statut,
                "tendance": tendance,
                "justification_g": ev.get("justification_g", ""),
                "justification_priorite": ev.get("justification_priorite", ""),
            })
        except Exception as e:
            logger.error(f"Sauvegarde évaluation : {e}")

    try:
        await db.commit()
        # Indexer dans RAG
        try:
            from app.rag.rag_service import index_chunks
            rag_texts = [
                f"Évaluation risque {nom_produit} | Op: {s['operation']} | Mode: {s['mode_defaillance']} | "
                f"Risque brut={s['risque_brut']} | Résiduel={s['risque_residuel']} | Statut: {s['statut_priorite']}"
                for s in saved
            ]
            chunks = ["\n".join(rag_texts[i:i+5]) for i in range(0, len(rag_texts), 5)]
            index_chunks(chunks, f"Agent3-{nom_produit}", pp_id)
        except Exception as e:
            logger.warning(f"RAG Agent3 : {e}")
    except Exception as e:
        logger.error(f"Commit Agent3 : {e}")

    yield _sse("progress", step=7, total=7, message="Terminé !")
    yield _sse("done",
               evaluations=saved,
               synthese=resultat.get("synthese", {}),
               methode=methode,
               audit_trail=audit,
               message=f"Agent 3 : {len(saved)} évaluations de risques générées")


@router.post("/stream/{pp_id}")
async def agent3_stream(
    pp_id: int,
    methode: str = Form("auto"),  # auto / F*G / F*G*D
    db: AsyncSession = Depends(get_db),
):
    """Agent 3 — SSE depuis modes de défaillance Agent 2"""
    r = await db.execute(select(ProduitProcess).where(ProduitProcess.id == pp_id))
    pp = r.scalar_one_or_none()
    if not pp:
        raise HTTPException(404, f"Produit #{pp_id} introuvable")

    # Récupérer les modes de défaillance Agent 2
    r2 = await db.execute(
        select(ModeDefaillance)
        .where(ModeDefaillance.produit_process_id == pp_id)
        .order_by(ModeDefaillance.criticite.desc())
    )
    modes_db = r2.scalars().all()

    if not modes_db:
        raise HTTPException(404, "Aucun mode de défaillance pour ce produit. Lancez d'abord l'Agent 2.")

    modes = [{
        "id": m.id, "operation": m.operation, "mode_defaillance": m.mode_defaillance,
        "type_defaillance": m.type_defaillance, "categorie_defaillance": m.categorie_defaillance,
        "effets": m.effets, "cause_main_oeuvre": m.cause_main_oeuvre,
        "cause_machine": m.cause_machine, "cause_methode": m.cause_methode,
        "controles_detection": m.controles_detection, "couverture_controle": m.couverture_controle,
        "frequence": m.frequence, "gravite": m.gravite, "criticite": m.criticite,
    } for m in modes_db]

    modele_a1 = json.loads(pp.analyse_ia) if pp.analyse_ia else {}

    # NC en base
    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(8)
        )).scalars().all()
        if ncs:
            nc_context = "\n".join(
                f"- {n.nc} | Cause: {n.cause or '?'} | IPR={n.ipr}"
                for n in ncs
            )
    except Exception:
        pass

    async def gen():
        async for chunk in _run_agent3(db, modes, nc_context, modele_a1,
                                        pp_id, pp.nom_produit, methode):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/")
async def list_evaluations(db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(EvaluationRisque).order_by(desc(EvaluationRisque.risque_residuel)).limit(500)
    )
    return [{
        "id": e.id,
        "produit_process_id": e.produit_process_id,
        "produit": e.produit,
        "operation": e.operation,
        "mode_defaillance": e.mode_defaillance,
        "methode_calcul": e.methode_calcul,
        "gravite": e.gravite,
        "occurrence_brut": e.occurrence_brut,
        "detection_brut": e.detection_brut,
        "risque_brut": e.risque_brut,
        "niveau_risque_brut": e.niveau_risque_brut,
        "occurrence_residuel": e.occurrence_residuel,
        "detection_residuel": e.detection_residuel,
        "risque_residuel": e.risque_residuel,
        "niveau_risque_residuel": e.niveau_risque_residuel,
        "statut_priorite": e.statut_priorite,
        "tendance": e.tendance,
        "statut_validation": e.statut_validation,
        "justification_g": e.justification_g,
        "justification_priorite": e.justification_priorite,
    } for e in r.scalars().all()]


@router.get("/par-produit/{pp_id}")
async def evaluations_par_produit(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(EvaluationRisque)
        .where(EvaluationRisque.produit_process_id == pp_id)
        .order_by(desc(EvaluationRisque.risque_residuel))
    )
    return [{
        "id": e.id, "operation": e.operation, "mode_defaillance": e.mode_defaillance,
        "methode_calcul": e.methode_calcul, "gravite": e.gravite,
        "occurrence_brut": e.occurrence_brut, "detection_brut": e.detection_brut,
        "risque_brut": e.risque_brut, "niveau_risque_brut": e.niveau_risque_brut,
        "occurrence_residuel": e.occurrence_residuel, "detection_residuel": e.detection_residuel,
        "risque_residuel": e.risque_residuel, "niveau_risque_residuel": e.niveau_risque_residuel,
        "statut_priorite": e.statut_priorite, "tendance": e.tendance,
        "statut_validation": e.statut_validation,
        "justification_g": e.justification_g,
        "justification_priorite": e.justification_priorite,
    } for e in r.scalars().all()]


@router.get("/matrice-criticite/{pp_id}")
async def matrice_criticite(pp_id: int, db: AsyncSession = Depends(get_db)):
    """Matrice de criticité 10×10 pour visualisation"""
    r = await db.execute(
        select(EvaluationRisque).where(EvaluationRisque.produit_process_id == pp_id)
    )
    evals = r.scalars().all()
    matrice = {}
    for e in evals:
        key = f"{e.gravite}_{e.occurrence_residuel}"
        if key not in matrice:
            matrice[key] = []
        matrice[key].append({
            "mode": e.mode_defaillance[:40],
            "risque": e.risque_residuel,
            "statut": e.statut_priorite,
        })
    return matrice


@router.put("/{eval_id}/valider")
async def valider_eval(eval_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
    e = r.scalar_one_or_none()
    if not e: raise HTTPException(404, "Introuvable")
    e.statut_validation = "validé"
    await db.commit()
    return {"ok": True}


@router.put("/{eval_id}")
async def update_eval(eval_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
    e = r.scalar_one_or_none()
    if not e: raise HTTPException(404, "Introuvable")
    for k, v in data.items():
        if hasattr(e, k): setattr(e, k, v)
    # Recalculer risques si scores modifiés
    if any(k in data for k in ["gravite", "occurrence_brut", "detection_brut"]):
        g = e.gravite or 5
        ob = e.occurrence_brut or 5
        db_ = e.detection_brut
        rb = g * ob * db_ if db_ else g * ob
        e.risque_brut = rb
        e.niveau_risque_brut = _niveau(rb)
    if any(k in data for k in ["gravite", "occurrence_residuel", "detection_residuel"]):
        g = e.gravite or 5
        or_ = e.occurrence_residuel or 3
        dr = e.detection_residuel
        rr = g * or_ * dr if dr else g * or_
        e.risque_residuel = rr
        e.niveau_risque_residuel = _niveau(rr)
        e.statut_priorite = _statut_priorite(rr, e.risque_brut or rr)
    await db.commit()
    return {"ok": True}


@router.delete("/{eval_id}")
async def delete_eval(eval_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(EvaluationRisque).where(EvaluationRisque.id == eval_id))
    e = r.scalar_one_or_none()
    if not e: raise HTTPException(404, "Introuvable")
    await db.delete(e)
    await db.commit()
    return {"ok": True}

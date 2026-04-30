"""
Agent 2 — Défauts/Causes/Effets AMDEC
6 étapes cahier des charges :
1. Génération défauts par CTQ × Opération
2. Causes 6M par croisement défaut ↔ paramètres ↔ ressources
3. Effets : produit / client / entreprise / conformité
4. Contrôles existants + trous de couverture
5. Déduplification + normalisation
6. Validation assistée
"""
import json, logging
from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from collections import defaultdict
from app.db.database import get_db
from app.models.all_models import ModeDefaillance, ProduitProcess, NonConformite
from app.core.config import get_settings
import httpx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent2", tags=["Agent2"])
settings = get_settings()

SYSTEM = """Tu es un expert AMDEC Processus ISO 9001:2015.
Mission : transformer le modèle Produit-Process en une table AMDEC exhaustive Défauts-Causes-Effets.

ÉTAPES OBLIGATOIRES :
1. Pour chaque CTQ × opération : génère TOUS les défauts typiques
2. Causes 6M précises (jamais "erreur humaine" → préciser exactement)
3. Effets sur 4 niveaux : produit, client, entreprise, conformité
4. Contrôles existants + signaler les trous de couverture
5. Supprimer doublons, harmoniser vocabulaire
6. Marquer incertitudes "À confirmer"

F (1-10) × G (1-10) = C :
≤15=Vert(Faible) | 16-30=Jaune(Modérée) | 31-50=Orange(Élevée) | >50=Rouge(Critique)

TYPE : Fonctionnel / Dimensionnel / Esthétique / Performance / Sécurité / Process / Réglementaire
CATÉGORIE : Critique / Majeure / Mineure
Minimum 2-3 défauts par opération. JSON UNIQUEMENT."""

JSON_FORMAT = """{
  "defauts": [
    {
      "operation": "OP-01 — Nom",
      "operation_numero": 1,
      "ctq_liee": "CTQ-01 — Désignation",
      "defaut": "Description précise standardisée",
      "type_defaut": "Fonctionnel",
      "categorie": "Majeure",
      "effets": {
        "produit": "Rebut / retouche",
        "client": "Réclamation / retour",
        "entreprise": "Coût non-qualité",
        "conformite": "Non-conformité ISO 8.7"
      },
      "causes_6m": {
        "main_oeuvre": "Cause précise opérateur",
        "machine": "Cause précise équipement",
        "methode": "Cause précise méthode/instruction",
        "matiere": "Cause précise matière",
        "milieu": "Cause précise environnement",
        "mesure": "Cause précise contrôle"
      },
      "controles_existants": {
        "preventifs": ["contrôle préventif"],
        "detectifs": ["contrôle détectif"],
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
      "actions_correctives": ["AC précise et réalisable"],
      "actions_preventives": ["AP recommandée"],
      "responsable": "Service responsable",
      "delai": "2 semaines",
      "incertitudes": "À confirmer terrain"
    }
  ],
  "audit_trail": {
    "sources": ["Agent 1", "NC PostgreSQL"],
    "hypotheses": ["Hypothèse 1"],
    "doublons_supprimes": 0,
    "version": "1.0"
  },
  "synthese": {
    "total_defauts": 10,
    "rouge": 1, "orange": 3, "jaune": 4, "vert": 2,
    "criticite_max": 54,
    "criticite_moyenne": 28.5,
    "operations_a_risque": ["OP-03"],
    "defauts_sans_controle": ["défaut X"],
    "recommandations": ["Action 1"]
  }
}"""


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
    return {"defauts": [], "synthese": {}, "audit_trail": {}}


def _criticite(f: int, g: int) -> dict:
    c = f * g
    if c > 50:   niv = "Rouge"
    elif c > 30: niv = "Orange"
    elif c > 15: niv = "Jaune"
    else:        niv = "Vert"
    return {"criticite": c, "niveau": niv}


async def _run_agent2(db, modele_a1, contexte_extra, focalisation, nom_produit, pp_id):
    yield _sse("progress", step=1, total=6, message="Étape 1 : Collecte données terrain...")

    nc_context = ""
    try:
        ncs = (await db.execute(
            select(NonConformite).order_by(desc(NonConformite.ipr)).limit(10)
        )).scalars().all()
        if ncs:
            nc_context = "\n".join(
                f"- {n.nc} | Cause: {n.cause or '?'} | Effet: {n.effet or '?'}"
                for n in ncs
            )
    except Exception:
        pass

    ops   = modele_a1.get("process", {}).get("operations", [])
    ctqs  = modele_a1.get("ctq", [])
    matrice = modele_a1.get("matrice_op_ctq", {})

    yield _sse("progress", step=2, total=6,
               message=f"Étape 2 : Génération {len(ops)} opérations × {len(ctqs)} CTQ...")

    prompt = f"""AMDEC Processus — {nom_produit} | Focalisation : {focalisation}

OPÉRATIONS :
{json.dumps(ops, ensure_ascii=False, indent=2)[:3000]}

CTQ :
{json.dumps(ctqs, ensure_ascii=False, indent=2)[:1000]}

MATRICE OP ↔ CTQ :
{json.dumps(matrice, ensure_ascii=False)[:500]}

{"NC HISTORIQUES:" + chr(10) + nc_context if nc_context else ""}
{"CONTEXTE:" + chr(10) + contexte_extra if contexte_extra else ""}

Génère l'analyse AMDEC complète selon les 6 étapes.
Minimum 2 défauts par opération. NC historiques = défauts avérés.

FORMAT :
{JSON_FORMAT}

JSON UNIQUEMENT."""

    yield _sse("progress", step=3, total=6, message="Étape 3 : Analyse llama3.2...")

    full = ""
    try:
        async with httpx.AsyncClient(timeout=360) as client:
            async with client.stream(
                "POST", f"{settings.ollama_base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM},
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
                        full += chunk.get("message", {}).get("content", "")
                        count += 1
                        if count % 300 == 0:
                            yield _sse("progress", step=3, total=6,
                                       message=f"Génération... ({len(full)} car.)")
                        if chunk.get("done"): break
                    except Exception: continue
    except Exception as e:
        yield _sse("error", message=f"Erreur llama3.2 : {e}")
        return

    yield _sse("progress", step=4, total=6, message="Étapes 4-5 : Structuration + déduplification...")

    resultat = _parse(full)
    defauts  = resultat.get("defauts", [])

    if not defauts:
        yield _sse("error", message="Aucun défaut généré. Vérifiez la modélisation Agent 1.")
        return

    # Étape 5 — Déduplification
    seen, uniques = set(), []
    for d in defauts:
        key = (str(d.get("operation", ""))[:60], str(d.get("defaut", ""))[:60])
        if key not in seen:
            seen.add(key)
            uniques.append(d)
    doublons = len(defauts) - len(uniques)
    defauts  = uniques

    sources = ["Agent 1 (modèle Produit-Process)"]
    if nc_context: sources.append("NC PostgreSQL (terrain)")
    if contexte_extra: sources.append("Contexte utilisateur")

    audit = resultat.get("audit_trail", {
        "sources": sources,
        "hypotheses": [],
        "doublons_supprimes": doublons,
        "version": "1.0"
    })
    audit["doublons_supprimes"] = doublons

    yield _sse("progress", step=5, total=6,
               message=f"Étape 6 : Sauvegarde {len(defauts)} défauts (dont {doublons} doublons supprimés)...")

    for d in defauts:
        try:
            f_val = max(1, min(10, int(d.get("frequence", 5))))
            g_val = max(1, min(10, int(d.get("gravite",   8))))
            calc  = _criticite(f_val, g_val)
            effets = d.get("effets", {})
            c6m    = d.get("causes_6m", {})
            ctrl   = d.get("controles_existants", {})

            f_res = d.get("frequence_residuelle")
            g_res = d.get("gravite_residuelle")
            c_res = int(f_res) * int(g_res) if f_res and g_res else None

            # Effets JSON safe
            effets_json = json.dumps({
                "produit":    str(effets.get("produit",    "")),
                "client":     str(effets.get("client",     "")),
                "entreprise": str(effets.get("entreprise", "")),
                "conformite": str(effets.get("conformite", "")),
            }, ensure_ascii=False)

            # Contrôles détectifs
            det_list = ctrl.get("detectifs", [])
            controle_det = str(det_list[0]) if det_list else ""

            db.add(ModeDefaillance(
                produit_process_id    = pp_id,
                produit               = nom_produit,
                operation             = str(d.get("operation", "")),
                operation_numero      = d.get("operation_numero"),
                ctq                   = str(d.get("ctq_liee", "")),
                mode_defaillance      = str(d.get("defaut", "")),
                type_defaillance      = str(d.get("type_defaut", "")),
                categorie_defaillance = str(d.get("categorie", "")),
                effets                = effets_json,
                causes                = str(c6m),
                cause_main_oeuvre     = str(c6m.get("main_oeuvre", "")),
                cause_machine         = str(c6m.get("machine",     "")),
                cause_methode         = str(c6m.get("methode",     "")),
                cause_matiere         = str(c6m.get("matiere",     "")),
                cause_milieu          = str(c6m.get("milieu",      "")),
                cause_mesure          = str(c6m.get("mesure",      "")),
                frequence             = f_val,
                gravite               = g_val,
                criticite             = calc["criticite"],
                niveau_criticite      = calc["niveau"],
                frequence_residuelle  = f_res,
                gravite_residuelle    = g_res,
                criticite_residuelle  = c_res,
                controles_detection   = controle_det,
                couverture_controle   = str(ctrl.get("couverture", "absente")),
                actions_correctives   = json.dumps(d.get("actions_correctives", []), ensure_ascii=False),
                actions_preventives   = json.dumps(d.get("actions_preventives", []), ensure_ascii=False),
                responsable_action    = str(d.get("responsable", "")),
                delai_action          = str(d.get("delai", "")),
                statut_validation     = "à_valider",
                source_donnees        = ", ".join(sources),
                commentaire_ia        = json.dumps(audit, ensure_ascii=False),
            ))
        except Exception as e:
            logger.error(f"Sauvegarde défaut : {e}")

    try:
        await db.commit()
        # Indexation RAG
        try:
            from app.rag.rag_service import index_chunks
            rag_txt = f"AMDEC {nom_produit} :\n" + "\n".join(
                f"Op:{d.get('operation','')} | Défaut:{d.get('defaut','')} | "
                f"Causes:{d.get('causes_6m',{})}"
                for d in defauts
            )
            chunks = [rag_txt[i:i+700] for i in range(0, len(rag_txt), 600)]
            index_chunks(chunks, f"Agent2-{nom_produit}", pp_id)
        except Exception as e:
            logger.warning(f"RAG Agent2 : {e}")
    except Exception as e:
        logger.error(f"Commit Agent2 : {e}")

    yield _sse("progress", step=6, total=6, message="Terminé !")
    yield _sse("done",
               defauts=defauts,
               synthese=resultat.get("synthese", {}),
               audit_trail=audit,
               message=f"Agent 2 : {len(defauts)} défauts analysés")


@router.post("/stream")
async def agent2_stream(
    agent1_id:     str = Form(...),
    contexte_texte:str = Form(""),
    focalisation:  str = Form("equilibre"),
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
        raise HTTPException(404, f"Modélisation #{pp_id} introuvable")

    modele = json.loads(pp.analyse_ia) if pp.analyse_ia else {}
    if not modele.get("process", {}).get("operations"):
        raise HTTPException(400, "Modélisation Agent 1 sans opérations. Relancez l'Agent 1.")

    async def gen():
        async for chunk in _run_agent2(db, modele, contexte_texte, focalisation,
                                        pp.nom_produit, pp_id):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/")
async def list_modes(db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(ModeDefaillance).order_by(desc(ModeDefaillance.criticite)).limit(500)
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
            "effet_client":  effets.get("client",  ""),
            "effet_entreprise": effets.get("entreprise", ""),
            "effet_conformite": effets.get("conformite", ""),
            "cause_main_oeuvre": m.cause_main_oeuvre,
            "cause_machine":     m.cause_machine,
            "cause_methode":     m.cause_methode,
            "cause_matiere":     m.cause_matiere,
            "cause_milieu":      m.cause_milieu,
            "cause_mesure":      m.cause_mesure,
            "frequence": m.frequence,
            "gravite":   m.gravite,
            "criticite": m.criticite,
            "niveau_criticite": m.niveau_criticite,
            "frequence_residuelle": m.frequence_residuelle,
            "gravite_residuelle":   m.gravite_residuelle,
            "criticite_residuelle": m.criticite_residuelle,
            "controles_detection":  m.controles_detection,
            "couverture_controle":  m.couverture_controle,
            "actions_correctives":  m.actions_correctives,
            "actions_preventives":  m.actions_preventives,
            "responsable_action":   m.responsable_action,
            "delai_action":         m.delai_action,
            "statut_validation":    m.statut_validation,
            "source_donnees":       m.source_donnees,
        })
    return result


@router.get("/par-produit/{pp_id}")
async def modes_par_produit(pp_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(ModeDefaillance)
        .where(ModeDefaillance.produit_process_id == pp_id)
        .order_by(desc(ModeDefaillance.criticite))
    )
    result = []
    for m in r.scalars().all():
        effets = {}
        try: effets = json.loads(m.effets or "{}")
        except Exception: pass
        result.append({
            "id": m.id, "operation": m.operation, "operation_numero": m.operation_numero,
            "ctq": m.ctq, "mode_defaillance": m.mode_defaillance,
            "type_defaillance": m.type_defaillance,
            "categorie_defaillance": m.categorie_defaillance,
            "effets": m.effets,
            "effet_produit": effets.get("produit",""),
            "effet_client":  effets.get("client",""),
            "effet_entreprise": effets.get("entreprise",""),
            "effet_conformite": effets.get("conformite",""),
            "cause_main_oeuvre": m.cause_main_oeuvre,
            "cause_machine": m.cause_machine, "cause_methode": m.cause_methode,
            "cause_matiere": m.cause_matiere, "cause_milieu": m.cause_milieu,
            "cause_mesure":  m.cause_mesure,
            "frequence": m.frequence, "gravite": m.gravite, "criticite": m.criticite,
            "niveau_criticite": m.niveau_criticite,
            "frequence_residuelle": m.frequence_residuelle,
            "gravite_residuelle":   m.gravite_residuelle,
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
            moy = sum(crits) / len(crits)
            moy_r = sum(crit_res) / len(crit_res)
            reduc = f"{round((1 - moy_r / moy) * 100)}%" if moy > 0 else "—"
        result.append({
            "operation":       ms[0].operation,
            "operation_numero":ms[0].operation_numero,
            "produit":         ms[0].produit,
            "nb_modes":        len(ms),
            "criticite_max":   max(crits) if crits else 0,
            "criticite_moyenne": round(sum(crits)/len(crits), 1) if crits else 0,
            "nb_rouge":   sum(1 for m in ms if m.niveau_criticite == "Rouge"),
            "nb_orange":  sum(1 for m in ms if m.niveau_criticite == "Orange"),
            "nb_jaune":   sum(1 for m in ms if m.niveau_criticite == "Jaune"),
            "nb_vert":    sum(1 for m in ms if m.niveau_criticite == "Vert"),
            "nb_critiques": sum(1 for m in ms if (m.criticite or 0) > 50),
            "criticite_res_max": max(crit_res) if crit_res else None,
            "criticite_res_moy": round(sum(crit_res)/len(crit_res), 1) if crit_res else None,
            "reduction_risque": reduc,
        })
    return result


@router.put("/{mode_id}/valider")
async def valider_mode(mode_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance).where(ModeDefaillance.id == mode_id))
    m = r.scalar_one_or_none()
    if not m: raise HTTPException(404, "Introuvable")
    m.statut_validation = "validé"
    await db.commit()
    return {"ok": True}


@router.put("/{mode_id}")
async def update_mode(mode_id: int, data: dict, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance).where(ModeDefaillance.id == mode_id))
    m = r.scalar_one_or_none()
    if not m: raise HTTPException(404, "Introuvable")
    for k, v in data.items():
        if hasattr(m, k): setattr(m, k, v)
    if "frequence" in data or "gravite" in data:
        calc = _criticite(m.frequence or 5, m.gravite or 8)
        m.criticite = calc["criticite"]
        m.niveau_criticite = calc["niveau"]
    await db.commit()
    return {"ok": True}


@router.delete("/{mode_id}")
async def delete_mode(mode_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ModeDefaillance).where(ModeDefaillance.id == mode_id))
    m = r.scalar_one_or_none()
    if not m: raise HTTPException(404, "Introuvable")
    await db.delete(m); await db.commit()
    return {"ok": True}

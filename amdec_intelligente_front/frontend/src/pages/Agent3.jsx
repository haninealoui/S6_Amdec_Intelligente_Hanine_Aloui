import React, { useEffect, useCallback, useState } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

// ── Couleurs
const NC = { Rouge: "#c0392b", Orange: "#d35400", Jaune: "#b7950b", Vert: "#1e8449" };
const NB = { Rouge: "#fde8e8", Orange: "#fdebd0", Jaune: "#fef9e7", Vert: "#e8f8f0" };
const NB_BORDER = { Rouge: "#e74c3c", Orange: "#e67e22", Jaune: "#f0b429", Vert: "#27ae60" };
const nC = (n) => NC[n] || "#555";
const nB = (n) => NB[n] || "#f5f5f5";
const nBorder = (n) => NB_BORDER[n] || "#ccc";

const STATUT_COLOR = {
  A_traiter_immediatement: "#c0392b", A_traiter_planifie: "#d35400",
  A_surveiller: "#b7950b", Acceptable: "#1e8449",
  "À traiter immédiatement": "#c0392b", "À traiter planifié": "#d35400",
  "À surveiller": "#b7950b", "Acceptable (justifié)": "#1e8449",
};
const STATUT_HELP = {
  A_traiter_immediatement: "Risque > 50 — Action urgente cette semaine",
  A_traiter_planifie: "Risque 30-50 — Planifier dans le mois",
  A_surveiller: "Risque 15-30 — Surveillance mensuelle",
  Acceptable: "Risque < 15 — Accepté sous surveillance",
  "À traiter immédiatement": "Risque > 50 — Action urgente cette semaine",
  "À traiter planifié": "Risque 30-50 — Planifier dans le mois",
  "À surveiller": "Risque 15-30 — Surveillance mensuelle",
  "Acceptable (justifié)": "Risque < 15 — Accepté sous surveillance",
};

function getStatutLabel(s) {
  return {
    A_traiter_immediatement: "À traiter immédiatement",
    A_traiter_planifie: "À traiter planifié",
    A_surveiller: "À surveiller",
    Acceptable: "Acceptable (justifié)",
    "À traiter immédiatement": "À traiter immédiatement",
    "À traiter planifié": "À traiter planifié",
    "À surveiller": "À surveiller",
    "Acceptable (justifié)": "Acceptable (justifié)",
  }[s] || s || "—";
}

function isStatut(e, type) {
  const s = e?.statut_priorite || "";
  switch (type) {
    case "immediat":   return s === "A_traiter_immediatement" || s === "À traiter immédiatement";
    case "planifie":   return s === "A_traiter_planifie"      || s === "À traiter planifié";
    case "surveiller": return s === "A_surveiller"            || s === "À surveiller";
    case "acceptable": return s === "Acceptable"              || s?.startsWith("Acceptable");
    default:           return false;
  }
}

function nivFromScore(v, methode = "F*G") {
  const n = parseInt(v) || 0;
  if (methode === "F*G*D") {
    if (n > 200) return "Rouge";
    if (n > 100) return "Orange";
    if (n > 50)  return "Jaune";
    return "Vert";
  }
  if (n > 50) return "Rouge";
  if (n > 30) return "Orange";
  if (n > 15) return "Jaune";
  return "Vert";
}

function safeInt(val) {
  if (val === "" || val === null || val === undefined) return null;
  const n = parseInt(val);
  return isNaN(n) ? null : Math.max(1, Math.min(10, n));
}

// ── Sous-composants

function FormulaDisplay({ g, ob, db, or_, dr, methode }) {
  const G  = parseInt(g)  || 0;
  const Ob = parseInt(ob) || 0;
  const Db = parseInt(db) || 0;
  const Or = parseInt(or_) || 0;
  const Dr = parseInt(dr)  || 0;
  const useFGD = (methode === "F*G*D" || methode === "F×G×D") && Db > 0 && Dr > 0;
  const brut     = useFGD ? G * Ob * Db : G * Ob;
  const residuel = useFGD ? G * Or * Dr : G * Or;
  const nBrut = nivFromScore(brut, methode);
  const nRes  = nivFromScore(residuel, methode);
  if (!G || !Ob) return null;
  return (
    <div style={{ padding: "8px 12px", background: "var(--bg)", borderRadius: 6, fontSize: 12, marginTop: 8 }}>
      <div style={{ fontWeight: 600, marginBottom: 6, color: "#1a2e3b" }}>
        Formule : {useFGD ? "F×G×D" : "F×G"}
      </div>
      <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
        <span style={{ color: "#1a2e3b" }}>
          Brut : <strong>{G}</strong>×<strong>{Ob}</strong>{useFGD && <>×<strong>{Db}</strong></>}
          {" = "}<strong style={{ color: nC(nBrut), fontSize: 14 }}>{brut}</strong>
          <span style={{ padding: "1px 6px", borderRadius: 3, background: nB(nBrut), color: nC(nBrut), fontSize: 10, marginLeft: 5, fontWeight: 700 }}>{nBrut}</span>
        </span>
        <span style={{ color: "#aaa", fontSize: 18 }}>→</span>
        <span style={{ color: "#1a2e3b" }}>
          Résiduel : <strong>{G}</strong>×<strong>{Or}</strong>{useFGD && <>×<strong>{Dr}</strong></>}
          {" = "}<strong style={{ color: nC(nRes), fontSize: 14 }}>{residuel}</strong>
          <span style={{ padding: "1px 6px", borderRadius: 3, background: nB(nRes), color: nC(nRes), fontSize: 10, marginLeft: 5, fontWeight: 700 }}>{nRes}</span>
        </span>
        {brut > 0 && residuel < brut && (
          <span style={{ color: "#1e8449", fontWeight: 700 }}>↘ -{Math.round((1 - residuel / brut) * 100)}%</span>
        )}
      </div>
    </div>
  );
}

// Modal pour la cellule matrice cliquée
function MatriceModal({ modes, score, g, or_, methode, onClose }) {
  const n = nivFromScore(score, methode);
  return (
    <div style={{
      position: "fixed", inset: 0, background: "rgba(0,0,0,0.45)",
      zIndex: 1000, display: "flex", alignItems: "center", justifyContent: "center",
    }} onClick={onClose}>
      <div style={{
        background: "white", borderRadius: 10, padding: 24, maxWidth: 640,
        width: "90%", maxHeight: "80vh", overflowY: "auto",
        boxShadow: "0 8px 32px rgba(0,0,0,0.2)",
        border: `2px solid ${nBorder(n)}`,
      }} onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
          <div>
            <div style={{ fontSize: 14, fontWeight: 700, color: "#1a2e3b" }}>
              Cellule G={g} × Or={or_} = <span style={{ color: nC(n), fontSize: 18 }}>{score}</span>
              <span style={{ marginLeft: 8, padding: "2px 8px", borderRadius: 4, background: nB(n), color: nC(n), fontSize: 11, fontWeight: 700 }}>{n}</span>
            </div>
            <div style={{ fontSize: 12, color: "var(--text-light)", marginTop: 3 }}>
              {modes.length} mode(s) de défaillance à ce niveau
            </div>
          </div>
          <button onClick={onClose} style={{ background: "none", border: "none", fontSize: 18, cursor: "pointer", color: "#7f8c8d" }}>✕</button>
        </div>

        {modes.length === 0 ? (
          <div style={{ color: "var(--text-light)", fontSize: 13 }}>Aucun mode à ce niveau de risque.</div>
        ) : modes.map((m, i) => (
          <div key={i} style={{
            marginBottom: 12, padding: "10px 14px", background: nB(n),
            borderRadius: 6, border: `1px solid ${nBorder(n)}`,
          }}>
            <div style={{ fontWeight: 600, color: "#1a2e3b", marginBottom: 4, fontSize: 13 }}>
              {m.mode_defaillance}
            </div>
            <div style={{ fontSize: 11, color: "#1a5276", marginBottom: 6 }}>{m.operation}</div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, fontSize: 11 }}>
              {[
                ["Gravité",        `G = ${m.gravite}`, m.justification_g],
                ["Occurrence brute", `Ob = ${m.occurrence_brut}`, m.justification_o_brut],
                ["Occurrence résid.", `Or = ${m.occurrence_residuel}`, m.justification_o_res],
                m.detection_brut ? ["Détection brute", `Db = ${m.detection_brut}`, m.justification_d_brut] : null,
                m.detection_residuel ? ["Détection résid.", `Dr = ${m.detection_residuel}`, m.justification_d_res] : null,
              ].filter(Boolean).map(([label, val, just]) => (
                <div key={label} style={{ padding: "4px 7px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)" }}>
                  <strong style={{ color: "#1a2e3b" }}>{label} : {val}</strong>
                  {just && <div style={{ color: "#555", marginTop: 2, fontStyle: "italic" }}>{just}</div>}
                </div>
              ))}
            </div>
            {m.justification_priorite && (
              <div style={{ marginTop: 6, padding: "4px 8px", background: "white", borderRadius: 4, fontSize: 11, color: "#7d6608", border: "0.5px solid #f0b429" }}>
                <strong>Justification priorité :</strong> {m.justification_priorite}
              </div>
            )}
            {m.efficacite_controles && (
              <div style={{ marginTop: 4, padding: "4px 8px", background: "#eafaf1", borderRadius: 4, fontSize: 11, color: "#1e8449" }}>
                <strong>Efficacité contrôles :</strong> {m.efficacite_controles}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// COMPOSANT PRINCIPAL
// ─────────────────────────────────────────────────────────────────────────────
export default function Agent3({ state, setState }) {
  const {
    loading, progress, error, tab,
    evaluations = [], evalBase = [],
    synthese, auditTrail,
    agent1Id = "", methode = "auto", methodeUsed = "",
  } = state;

  const [modeles,       setModeles]       = useState([]);
  const [expanded,      setExpanded]      = useState(null);
  const [editing,       setEditing]       = useState(null);
  const [editData,      setEditData]      = useState({});
  const [matriceModal,  setMatriceModal]  = useState(null); // {score, g, or_, modes}
  const [vuesDecision,  setVuesDecision]  = useState(null);
  const [activeVue,     setActiveVue]     = useState(null); // "top"|"forts_g"|"controles"
  const [confirmDelete, setConfirmDelete] = useState(null); // id à supprimer

  const upd = useCallback((p) => setState((prev) => ({ ...prev, ...p })), [setState]);

  useEffect(() => {
    fetch(`${API}/api/agent1/`)
      .then((r) => r.json())
      .then((d) => setModeles(Array.isArray(d) ? d : []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (agent1Id) loadByProduct(agent1Id);
  }, [agent1Id]); // eslint-disable-line

  const loadByProduct = async (ppId) => {
    try {
      const data = await fetch(`${API}/api/agent3/par-produit/${ppId}`).then((r) => r.json());
      upd({ evalBase: Array.isArray(data) ? data : [] });
    } catch {}
  };

  const loadVuesDecisionnelles = async (ppId) => {
    try {
      const data = await fetch(`${API}/api/agent3/vues-decisionnelles/${ppId}`).then((r) => r.json());
      setVuesDecision(data);
    } catch {}
  };

  // ── Lancer l'Agent 3
  const lancer = async (forceReeval = false) => {
    if (!agent1Id) { upd({ error: "Sélectionnez un produit/process." }); return; }
    upd({
      error: "", loading: true, evaluations: [], synthese: null, auditTrail: null,
      progress: { step: 0, total: 7, message: "Démarrage..." },
    });
    const fd = new FormData();
    fd.append("methode", methode);
    fd.append("force_reeval", forceReeval ? "true" : "false");

    try {
      const res = await fetch(`${API}/api/agent3/stream/${agent1Id}`, { method: "POST", body: fd });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        throw new Error(e.detail || `Erreur ${res.status}`);
      }
      const reader = res.body.getReader();
      const dec    = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const lines = buf.split("\n"); buf = lines.pop();
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const ev = JSON.parse(line.slice(6));
            if (ev.type === "progress") upd({ progress: { step: ev.step, total: ev.total, message: ev.message } });
            if (ev.type === "done") {
              upd({ evaluations: ev.evaluations || [], synthese: ev.synthese || null, auditTrail: ev.audit_trail || null, methodeUsed: ev.methode || "", loading: false, tab: "resultats" });
              loadByProduct(agent1Id);
              loadVuesDecisionnelles(agent1Id);
            }
            if (ev.type === "error") upd({ error: ev.message, loading: false });
          } catch {}
        }
      }
    } catch (e) { upd({ error: e.message, loading: false }); }
  };

  // ── Actualiser (recharge sans relancer le LLM)
  const actualiser = async () => {
    if (!agent1Id) return;
    await loadByProduct(agent1Id);
    await loadVuesDecisionnelles(agent1Id);
  };

  // ── Réévaluer après enrichissement Agent 1
  const reevaluer = () => lancer(true);

  // ── Valider
  const valider = async (id) => {
    await fetch(`${API}/api/agent3/${id}/valider`, { method: "PUT" });
    upd({ evalBase: evalBase.map((e) => e.id === id ? { ...e, statut_validation: "valide" } : e) });
  };

  // ── Supprimer
  const supprimer = async (id) => {
    const res = await fetch(`${API}/api/agent3/${id}`, { method: "DELETE" });
    if (res.ok) {
      upd({ evalBase: evalBase.filter((e) => e.id !== id) });
      if (expanded === id) setExpanded(null);
    }
    setConfirmDelete(null);
  };

  // ── Sauvegarder modification
  const sauvegarderEdit = async (id) => {
    const payload = {
      gravite:             safeInt(editData.gravite),
      occurrence_brut:     safeInt(editData.occurrence_brut),
      detection_brut:      safeInt(editData.detection_brut),
      occurrence_residuel: safeInt(editData.occurrence_residuel),
      detection_residuel:  safeInt(editData.detection_residuel),
    };
    const clean = Object.fromEntries(Object.entries(payload).filter(([, v]) => v !== undefined));
    try {
      const res = await fetch(`${API}/api/agent3/${id}`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(clean),
      });
      if (!res.ok) { const err = await res.json().catch(() => ({})); upd({ error: err.detail || `Erreur PUT ${res.status}` }); return; }
      const updated = await res.json();
      upd({
        evalBase: evalBase.map((e) => e.id === id ? {
          ...e, ...clean,
          risque_brut:            updated.risque_brut,
          risque_residuel:        updated.risque_residuel,
          niveau_risque_brut:     updated.niveau_brut,
          niveau_risque_residuel: updated.niveau_residuel,
          statut_priorite:        updated.statut_priorite,
          statut_priorite_label:  updated.statut_priorite_label,
          tendance:               updated.tendance,
        } : e),
      });
      setEditing(null); setEditData({});
    } catch (err) { upd({ error: err.message }); }
  };

  // ── Données
  const display   = evaluations.length > 0 ? evaluations : evalBase;
  const pct       = progress?.total > 0 ? Math.round((progress.step / progress.total) * 100) : 0;
  const selM      = modeles.find((m) => String(m.id) === String(agent1Id));
  const nbImm     = display.filter((e) => isStatut(e, "immediat")).length;
  const nbPlan    = display.filter((e) => isStatut(e, "planifie")).length;
  const nbSurv    = display.filter((e) => isStatut(e, "surveiller")).length;
  const nbAcc     = display.filter((e) => isStatut(e, "acceptable")).length;
  const rMax      = display.length ? Math.max(...display.map((e) => e.risque_residuel || 0)) : 0;
  const rBrutMax  = display.length ? Math.max(...display.map((e) => e.risque_brut || 0)) : 0;
  const methCur   = methodeUsed || (display[0]?.methode_calcul) || "F*G";

  const liveCalc = editing && editData.gravite && editData.occurrence_brut ? (() => {
    const g = parseInt(editData.gravite) || 0, ob = parseInt(editData.occurrence_brut) || 0;
    const db = parseInt(editData.detection_brut) || 0, or_ = parseInt(editData.occurrence_residuel) || 0, dr = parseInt(editData.detection_residuel) || 0;
    const mc = display.find((e) => e.id === editing)?.methode_calcul || "F*G";
    const useFGD = mc === "F*G*D" && db > 0 && dr > 0;
    return { brut: useFGD ? g*ob*db : g*ob, residuel: useFGD ? g*or_*dr : g*or_, useFGD, mc };
  })() : null;

  // ─── ONGLET SAISIE
  const renderSaisie = () => (
    <div className="panel">
      {error && <div className="alert alert-error" style={{ marginBottom: 12 }}><strong>Erreur : </strong>{error}</div>}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
        <div className="form-group" style={{ gridColumn: "1/-1" }}>
          <label>Produit / Process *</label>
          <select value={agent1Id} onChange={(e) => {
            upd({ agent1Id: e.target.value, evaluations: [], evalBase: [], synthese: null });
            if (e.target.value) { loadByProduct(e.target.value); loadVuesDecisionnelles(e.target.value); }
          }}>
            <option value="">— Sélectionner —</option>
            {modeles.map((m) => (
              <option key={m.id} value={m.id}>#{m.id} — {m.nom_produit} ({m.nb_operations} op., {m.nb_ctq} CTQ)</option>
            ))}
          </select>
          {selM && (
            <div style={{ marginTop: 6, padding: "6px 10px", background: "var(--bg)", borderRadius: 5, fontSize: 12, color: "#1a2e3b" }}>
              <strong>Opérations :</strong> {selM.operations_noms?.join(", ") || "—"}
            </div>
          )}
        </div>
        <div className="form-group">
          <label>Méthode de calcul</label>
          <select value={methode} onChange={(e) => upd({ methode: e.target.value })}>
            <option value="auto">Auto — F×G ou F×G×D selon données</option>
            <option value="F*G">Forcer F×G (2 facteurs)</option>
            <option value="F*G*D">Forcer F×G×D (3 facteurs avec Db et Dr)</option>
          </select>
        </div>
      </div>
      
      {loading && (
        <div style={{ marginTop: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
            <span style={{ color: "var(--text-light)" }}>{progress?.message}</span>
            <span style={{ fontWeight: 500 }}>{pct}%</span>
          </div>
          <div className="progress-bar"><div className="progress-fill" style={{ width: `${pct}%` }} /></div>
        </div>
      )}
      <div style={{ marginTop: 16, display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button className="btn btn-primary" onClick={() => lancer(false)} disabled={loading || !agent1Id}>
          {loading ? <><span className="spinner" />Évaluation...</> : "Lancer l'Agent 3"}
        </button>
        {evalBase.length > 0 && (
          <button className="btn btn-outline" onClick={reevaluer} disabled={loading || !agent1Id}
            title="Supprime les anciennes évaluations et relance avec les données enrichies de l'Agent 1">
            ↺ Réévaluer (après enrichissement Agent 2)
          </button>
        )}
      </div>
    </div>
  );

  // ─── ONGLET RÉSULTATS
  const renderResultats = () => (
    <div>
      {/* Synthèse */}
      {(synthese || display.length > 0) && (
        <div className="panel" style={{ marginBottom: 16 }}>
          <div className="panel-title">
            Synthèse — Évaluation des Risques
            {methodeUsed && <span style={{ fontSize: 11, fontWeight: 400, marginLeft: 8, color: "var(--text-light)" }}>Formule : {methodeUsed}</span>}
            {auditTrail && <span style={{ fontSize: 11, fontWeight: 400, marginLeft: 8, color: "#aaa" }}>| Sources : {(auditTrail.sources || []).join(", ")}</span>}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 12, marginBottom: 12 }}>
            {[
              ["Risque Brut max",     rBrutMax,                                                        nivFromScore(rBrutMax, methCur),     "G×Ob — avant contrôles"],
              ["Risque Résiduel max", rMax,                                                            nivFromScore(rMax, methCur),         "G×Or — après contrôles"],
              ["Réduction globale",  rBrutMax > 0 ? `${Math.round((1-rMax/rBrutMax)*100)}%` : "—",   "Vert",                              "Efficacité des contrôles existants"],
            ].map(([l, v, n, sub]) => (
              <div key={l} style={{ padding: "10px 14px", background: nB(n), borderRadius: 8, border: `1.5px solid ${nC(n)}` }}>
                <div style={{ fontSize: 11, color: nC(n), fontWeight: 600, marginBottom: 4 }}>{l}</div>
                <div style={{ fontSize: 22, fontWeight: 700, color: nC(n) }}>{v}</div>
                <div style={{ fontSize: 10, color: nC(n) }}>{sub}</div>
              </div>
            ))}
          </div>
          <div className="cards-row">
            {[["À traiter immédiatement", nbImm, "red"], ["À traiter planifié", nbPlan, "orange"], ["À surveiller", nbSurv, "blue"], ["Acceptable", nbAcc, "green"]].map(([l, v, c]) => (
              <div key={l} className="card"><div className="card-label">{l}</div><div className={`card-value ${c}`}>{v}</div></div>
            ))}
          </div>

          {/* Vues décisionnelles */}
          {vuesDecision && (
            <div style={{ marginTop: 12, borderTop: "1px solid var(--border)", paddingTop: 12 }}>
              <div style={{ fontSize: 12, fontWeight: 600, color: "#1a2e3b", marginBottom: 8 }}>
                Vues décisionnelles :
                {[["top", "Top 5 risques résiduels"], ["forts_g", "Défauts fort G (≥8)"], ["controles", "Fortement contrôlés"]].map(([k, l]) => (
                  <button key={k} className={`btn btn-sm ${activeVue === k ? "btn-primary" : "btn-outline"}`}
                    style={{ marginLeft: 8, fontSize: 11 }}
                    onClick={() => setActiveVue(activeVue === k ? null : k)}>
                    {l}
                  </button>
                ))}
              </div>
              {activeVue === "top" && (
                <div>{(vuesDecision.top_risques || []).map((e, i) => (
                  <div key={i} style={{ padding: "5px 10px", background: nB(e.niveau_risque_residuel), borderRadius: 5, marginBottom: 4, fontSize: 12, display: "flex", justifyContent: "space-between" }}>
                    <span style={{ color: "#1a2e3b", fontWeight: 500 }}>{i+1}. {e.mode_defaillance?.substring(0,70)}</span>
                    <span style={{ color: nC(e.niveau_risque_residuel), fontWeight: 700 }}>Résiduel = {e.risque_residuel}</span>
                  </div>
                ))}</div>
              )}
              {activeVue === "forts_g" && (
                <div>{(vuesDecision.forts_g || []).map((e, i) => (
                  <div key={i} style={{ padding: "5px 10px", background: "#fde8e8", borderRadius: 5, marginBottom: 4, fontSize: 12, display: "flex", justifyContent: "space-between" }}>
                    <span style={{ color: "#1a2e3b", fontWeight: 500 }}>{i+1}. {e.mode_defaillance?.substring(0,70)}</span>
                    <span style={{ color: "#c0392b", fontWeight: 700 }}>G = {e.gravite}</span>
                  </div>
                ))}</div>
              )}
              {activeVue === "controles" && (
                <div>{(vuesDecision.fortement_controles || []).map((e, i) => {
                  const b = e.risque_brut || 0, r = e.risque_residuel || 0;
                  const pct_ = b > 0 ? Math.round((1 - r/b)*100) : 0;
                  return (
                    <div key={i} style={{ padding: "5px 10px", background: "#eafaf1", borderRadius: 5, marginBottom: 4, fontSize: 12, display: "flex", justifyContent: "space-between" }}>
                      <span style={{ color: "#1a2e3b", fontWeight: 500 }}>{i+1}. {e.mode_defaillance?.substring(0,60)}</span>
                      <span style={{ color: "#1e8449", fontWeight: 700 }}>{b} → {r} (-{pct_}%)</span>
                    </div>
                  );
                })}</div>
              )}
            </div>
          )}

          {/* Recommandations */}
          {synthese?.recommandations?.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <div style={{ fontSize: 12, fontWeight: 600, color: "#1a5276", marginBottom: 4 }}>Recommandations :</div>
              {synthese.recommandations.map((r, i) => (
                <div key={i} style={{ padding: "4px 10px", background: "#eaf2fb", borderRadius: 4, marginBottom: 3, fontSize: 12, color: "#1a5276", borderLeft: "3px solid #2471a3" }}>{r}</div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Navigation produit + bouton actualiser */}
      <div style={{ marginBottom: 10, display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
        <span style={{ fontSize: 12, fontWeight: 500, color: "var(--text-light)" }}>Produit :</span>
        {modeles.map((m) => (
          <button key={m.id} className={`btn btn-sm ${String(agent1Id) === String(m.id) ? "btn-primary" : "btn-outline"}`}
            onClick={() => { upd({ agent1Id: String(m.id), evaluations: [] }); loadByProduct(m.id); loadVuesDecisionnelles(m.id); }}>
            {m.nom_produit}
          </button>
        ))}
        <button className="btn btn-outline btn-sm" style={{ marginLeft: "auto" }} onClick={actualiser}>
          ↻ Actualiser
        </button>
      </div>

      {/* Table */}
      <div className="table-wrap">
        <div className="table-header">
          <span className="table-title">AMDEC Évaluée ({display.length})</span>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th style={{ width: 36 }}>N°</th>
                <th>Opération</th>
                <th style={{ minWidth: 180 }}>Mode de défaillance</th>
                <th style={{ textAlign: "center" }} title="Gravité">G</th>
                <th style={{ textAlign: "center", background: "#fff0f0" }} title="Occurrence brute">Ob</th>
                <th style={{ textAlign: "center", background: "#fff0f0" }} title="Détection brute">Db</th>
                <th style={{ textAlign: "center", background: "#fde8e8", color: "#c0392b" }} title="Risque Brut">⚡ Brut</th>
                <th style={{ textAlign: "center", background: "#f0fff0" }} title="Occurrence résiduelle">Or</th>
                <th style={{ textAlign: "center", background: "#f0fff0" }} title="Détection résiduelle">Dr</th>
                <th style={{ textAlign: "center", background: "#e8f8f0", color: "#1e8449" }} title="Risque Résiduel">✓ Résiduel</th>
                <th>Niveau</th>
                <th>Statut Priorité</th>
                <th>Tendance</th>
                <th>Formule</th>
                <th>Validation</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {display.length === 0 ? (
                <tr><td colSpan={16} className="no-data">
                  {agent1Id ? "Lancez l'Agent 3 pour évaluer les risques" : "Sélectionnez un produit"}
                </td></tr>
              ) : display.map((e, i) => {
                const isExp = expanded === (e.id || i);
                const isEd  = editing  === (e.id || i);
                const nRes  = e.niveau_risque_residuel || nivFromScore(e.risque_residuel, e.methode_calcul);
                const nBrut = e.niveau_risque_brut     || nivFromScore(e.risque_brut, e.methode_calcul);
                const statCol = STATUT_COLOR[e.statut_priorite] || "#666";
                const numOrdre = e.numero_ordre || i + 1;

                return (
                  <React.Fragment key={e.id || i}>
                    <tr onClick={() => !isEd && setExpanded(isExp ? null : (e.id || i))}
                      style={{ cursor: "pointer", background: isExp ? "#f8faff" : (i%2===0 ? "white" : "#fafbfc") }}>
                      <td style={{ textAlign: "center", color: "#7f8c8d", fontSize: 11 }}>{numOrdre}</td>
                      <td><small style={{ color: "#1a2e3b" }}>{e.operation}</small></td>
                      <td style={{ maxWidth: 200 }}><small style={{ color: "#1a2e3b", fontWeight: 600 }}>{e.mode_defaillance}</small></td>
                      <td style={{ textAlign: "center", fontWeight: 700, color: "#1a2e3b" }}>{e.gravite ?? "—"}</td>
                      <td style={{ textAlign: "center", fontWeight: 600, color: "#c0392b", background: "#fff8f8" }}>{e.occurrence_brut ?? "—"}</td>
                      <td style={{ textAlign: "center", color: e.detection_brut ? "#d35400" : "var(--text-light)", background: "#fff8f8" }}>{e.detection_brut ?? "—"}</td>
                      <td style={{ textAlign: "center", fontWeight: 700, color: nC(nBrut), background: nB(nBrut) }}>{e.risque_brut ?? "—"}</td>
                      <td style={{ textAlign: "center", fontWeight: 600, color: "#1e8449", background: "#f8fff8" }}>{e.occurrence_residuel ?? "—"}</td>
                      <td style={{ textAlign: "center", color: e.detection_residuel ? "#27ae60" : "var(--text-light)", background: "#f8fff8" }}>{e.detection_residuel ?? "—"}</td>
                      <td style={{ textAlign: "center", fontWeight: 700, color: nC(nRes), background: nB(nRes) }}>{e.risque_residuel ?? "—"}</td>
                      <td><span style={{ padding: "2px 7px", borderRadius: 4, fontSize: 11, fontWeight: 700, background: nB(nRes), color: nC(nRes) }}>{nRes}</span></td>
                      <td>
                        <span title={STATUT_HELP[e.statut_priorite] || ""} style={{ padding: "2px 6px", borderRadius: 4, fontSize: 10, fontWeight: 600, cursor: "help", whiteSpace: "nowrap", background: statCol + "22", color: statCol, border: `1px solid ${statCol}` }}>
                          {getStatutLabel(e.statut_priorite)}
                        </span>
                      </td>
                      <td style={{ fontSize: 11 }}>
                        {(e.tendance === "Amelioration" || e.tendance === "Amélioration")
                          ? <span style={{ color: "#1e8449", fontWeight: 600 }}>↘ Amélioré</span>
                          : e.tendance === "Aggravation"
                          ? <span style={{ color: "#c0392b", fontWeight: 600 }}>↗ Aggravé</span>
                          : <span style={{ color: "#666" }}>→ Stable</span>}
                      </td>
                      <td><span style={{ fontSize: 9, padding: "1px 5px", borderRadius: 3, background: "#eaf2fb", color: "#1a5276", fontWeight: 600 }}>{e.methode_calcul || "F×G"}</span></td>
                      <td>{(e.statut_validation === "valide" || e.statut_validation === "validé")
                        ? <span className="badge badge-green">✓ Validé</span>
                        : <span className="badge badge-orange">A valider</span>}
                      </td>
                      <td onClick={(ev) => ev.stopPropagation()}>
                        <div style={{ display: "flex", gap: 3 }}>
                          {e.id && e.statut_validation !== "valide" && e.statut_validation !== "validé" && (
                            <button className="btn btn-sm" style={{ background: "#d5f5e3", color: "#1e8449", padding: "2px 6px", fontSize: 10 }} onClick={() => valider(e.id)}>✓</button>
                          )}
                          {e.id && (
                            <button className="btn btn-outline btn-sm" style={{ padding: "2px 6px", fontSize: 10 }}
                              onClick={() => { setEditing(e.id || i); setEditData({ gravite: e.gravite ?? "", occurrence_brut: e.occurrence_brut ?? "", detection_brut: e.detection_brut ?? "", occurrence_residuel: e.occurrence_residuel ?? "", detection_residuel: e.detection_residuel ?? "" }); }}>
                              Mod.
                            </button>
                          )}
                          {e.id && (
                            <button className="btn btn-sm" style={{ background: "#fde8e8", color: "#c0392b", padding: "2px 6px", fontSize: 10 }}
                              onClick={() => setConfirmDelete(e.id)}>
                              ✕
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>

                    {/* Édition */}
                    {isEd && e.id && (
                      <tr><td colSpan={16} style={{ background: "#fffde7", padding: 14 }}>
                        <div style={{ fontWeight: 600, marginBottom: 8, fontSize: 12, color: "#1a2e3b" }}>Modifier — recalcul en temps réel</div>
                        <div style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap", marginBottom: 10 }}>
                          {[["gravite","G","#1a2e3b"],["occurrence_brut","Ob","#c0392b"],["detection_brut","Db","#d35400"],["occurrence_residuel","Or","#1e8449"],["detection_residuel","Dr","#27ae60"]].map(([k,label,color]) => (
                            <div key={k} className="form-group" style={{ minWidth: 80 }}>
                              <label style={{ color }}>{label} (1-10)</label>
                              <input type="number" min={1} max={10} value={editData[k] ?? ""} style={{ width: 60 }}
                                onChange={(ev) => setEditData((p) => ({ ...p, [k]: ev.target.value }))} />
                            </div>
                          ))}
                        </div>
                        {liveCalc && <FormulaDisplay g={editData.gravite} ob={editData.occurrence_brut} db={editData.detection_brut} or_={editData.occurrence_residuel} dr={editData.detection_residuel} methode={e.methode_calcul || "F*G"} />}
                        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                          <button className="btn btn-primary btn-sm" onClick={() => sauvegarderEdit(e.id)}>Recalculer &amp; Sauvegarder</button>
                          <button className="btn btn-outline btn-sm" onClick={() => { setEditing(null); setEditData({}); }}>Annuler</button>
                        </div>
                      </td></tr>
                    )}

                    {/* Détail étendu */}
                    {isExp && !isEd && (
                      <tr><td colSpan={16} style={{ background: "#f8faff", padding: 16 }}>
                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 16, fontSize: 12 }}>
                          <div>
                            <div style={{ fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>Justifications G / Ob / Or</div>
                            {[
                              [`G = ${e.gravite}`, e.justification_g],
                              [`Ob = ${e.occurrence_brut} — brute`, e.justification_o_brut],
                              e.detection_brut ? [`Db = ${e.detection_brut}`, e.justification_d_brut] : null,
                              [`Or = ${e.occurrence_residuel} — résiduelle`, e.justification_o_res],
                              e.detection_residuel ? [`Dr = ${e.detection_residuel}`, e.justification_d_res] : null,
                            ].filter(Boolean).filter(([,v]) => v).map(([l, v]) => (
                              <div key={l} style={{ marginBottom: 5, padding: "4px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)", color: "#1a2e3b" }}>
                                <strong>{l} :</strong> {v}
                              </div>
                            ))}
                          </div>
                          <div>
                            <div style={{ fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>Risque Brut → Résiduel</div>
                            <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 8 }}>
                              <div style={{ textAlign: "center" }}>
                                <div style={{ padding: "6px 12px", borderRadius: 6, background: nB(nBrut), color: nC(nBrut), fontWeight: 700, fontSize: 18, border: `1.5px solid ${nC(nBrut)}` }}>{e.risque_brut}</div>
                                <div style={{ fontSize: 9, color: nC(nBrut), marginTop: 2 }}>BRUT</div>
                              </div>
                              <span style={{ color: "#aaa", fontSize: 20 }}>→</span>
                              <div style={{ textAlign: "center" }}>
                                <div style={{ padding: "6px 12px", borderRadius: 6, background: nB(nRes), color: nC(nRes), fontWeight: 700, fontSize: 18, border: `1.5px solid ${nC(nRes)}` }}>{e.risque_residuel}</div>
                                <div style={{ fontSize: 9, color: nC(nRes), marginTop: 2 }}>RÉSIDUEL</div>
                              </div>
                              {e.risque_brut > 0 && e.risque_residuel < e.risque_brut && (
                                <span style={{ color: "#1e8449", fontWeight: 700, fontSize: 13 }}>↘ -{Math.round((1-e.risque_residuel/e.risque_brut)*100)}%</span>
                              )}
                            </div>
                            {e.justification_priorite && (
                              <div style={{ padding: "5px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)", color: "#1a2e3b", marginBottom: 6 }}>{e.justification_priorite}</div>
                            )}
                            {e.efficacite_controles && (
                              <div style={{ padding: "4px 8px", background: "#eafaf1", borderRadius: 4, fontSize: 11, color: "#1e8449" }}>
                                <strong>Efficacité contrôles :</strong> {e.efficacite_controles}
                              </div>
                            )}
                          </div>
                          <div>
                            <div style={{ fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>Formule et Traçabilité</div>
                            <FormulaDisplay g={e.gravite} ob={e.occurrence_brut} db={e.detection_brut} or_={e.occurrence_residuel} dr={e.detection_residuel} methode={e.methode_calcul || "F*G"} />
                            <div style={{ marginTop: 8, fontSize: 11, color: "#1a2e3b" }}>
                              Tendance :{" "}
                              {(e.tendance === "Amelioration" || e.tendance === "Amélioration") ? <span style={{ color: "#1e8449" }}>↘ Amélioration</span>
                                : e.tendance === "Aggravation" ? <span style={{ color: "#c0392b" }}>↗ Aggravation</span>
                                : <span style={{ color: "#666" }}>→ Stable</span>}
                            </div>
                            <div style={{ marginTop: 4, fontSize: 11, color: "var(--text-light)" }}>
                              Méthode : {e.methode_calcul} | Source : {e.source_donnees || "Agent 2 + Agent 1"}
                            </div>
                            {e.ctq_liee && <div style={{ marginTop: 4, fontSize: 11, color: "#1a5276" }}>CTQ : {e.ctq_liee}</div>}
                            {e.statut_validation !== "valide" && e.statut_validation !== "validé" && (
                              <div style={{ marginTop: 8, padding: "5px 8px", background: "#fff3cd", borderRadius: 4, fontSize: 11, color: "#7d6608" }}>Validez avant l'Agent 4.</div>
                            )}
                          </div>
                        </div>
                      </td></tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );

  // ─── ONGLET MATRICE — cliquable avec modal et justifications
  const renderMatrice = () => {
    const methodeMatrice = methodeUsed || display[0]?.methode_calcul || "F*G";
    return (
      <div className="panel">
        <div className="panel-title">Matrice de Criticité — Risque Résiduel (G × Or)</div>
        <div style={{ fontSize: 12, color: "var(--text-light)", marginBottom: 10 }}>
          Cliquez sur une cellule pour voir les modes et leurs justifications.
        </div>
        <div style={{ overflowX: "auto" }}>
          <table style={{ fontSize: 11, borderCollapse: "collapse", minWidth: 500 }}>
            <thead>
              <tr>
                <th style={{ padding: "6px 10px", border: "1px solid var(--border)", background: "#1a2e4a", color: "white", fontWeight: 700 }}>G \ Or</th>
                {[1,2,3,4,5,6,7,8,9,10].map((o) => (
                  <th key={o} style={{ padding: "6px 8px", border: "1px solid var(--border)", background: "#1a2e4a", color: "white", textAlign: "center", fontWeight: 700 }}>{o}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[10,9,8,7,6,5,4,3,2,1].map((g) => (
                <tr key={g}>
                  <td style={{ padding: "6px 10px", border: "1px solid var(--border)", fontWeight: 700, background: "#f0f4f8", color: "#1a2e3b", textAlign: "center" }}>{g}</td>
                  {[1,2,3,4,5,6,7,8,9,10].map((o) => {
                    const score  = g * o;
                    const n      = nivFromScore(score, methodeMatrice);
                    const modes_ = display.filter((e) => e.gravite === g && e.occurrence_residuel === o);
                    const hasData = modes_.length > 0;
                    return (
                      <td key={o}
                        onClick={() => hasData && setMatriceModal({ score, g, or_: o, modes: modes_ })}
                        style={{
                          padding: "6px 6px", border: "1px solid var(--border)",
                          background: hasData ? nB(n) : `${nB(n)}80`,
                          textAlign: "center",
                          cursor: hasData ? "pointer" : "default",
                          fontWeight: hasData ? 700 : 400,
                          transition: "filter 0.15s",
                          filter: hasData ? "none" : "opacity(0.7)",
                        }}
                        title={hasData ? modes_.map((m) => m.mode_defaillance).join("\n") : ""}
                        onMouseEnter={(ev) => hasData && (ev.currentTarget.style.filter = "brightness(0.92)")}
                        onMouseLeave={(ev) => (ev.currentTarget.style.filter = hasData ? "none" : "opacity(0.7)")}
                      >
                        <div style={{ color: nC(n), fontSize: 11, fontWeight: hasData ? 700 : 400 }}>{score}</div>
                        {hasData && (
                          <div style={{ fontSize: 9, color: nC(n), marginTop: 1, fontWeight: 700 }}>({modes_.length})</div>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div style={{ marginTop: 10, fontSize: 11, display: "flex", gap: 12, flexWrap: "wrap" }}>
          {[["Vert","≤ 15"], ["Jaune","16-30"], ["Orange","31-50"], ["Rouge","> 50"]].map(([n, l]) => (
            <span key={n} style={{ display: "flex", alignItems: "center", gap: 4 }}>
              <span style={{ width: 12, height: 12, background: nB(n), border: `1px solid ${nC(n)}`, display: "inline-block", borderRadius: 2 }} />
              <span style={{ color: nC(n), fontWeight: 500 }}>{n} {l}</span>
            </span>
          ))}
          <span style={{ color: "var(--text-light)", marginLeft: 8 }}>Cases colorées = modes présents — cliquez pour les détails</span>
        </div>
        {display.length === 0 && (
          <div style={{ marginTop: 12, color: "var(--text-light)", fontSize: 13 }}>Lancez l'Agent 3 pour remplir la matrice.</div>
        )}
      </div>
    );
  };

  // ─── RENDER
  return (
    <div>
      <div className="page-title">Agent 3 — Évaluation des Risques AMDEC</div>

      {loading && (
        <div className="alert alert-info" style={{ marginBottom: 12 }}>
          <strong>Évaluation en cours...</strong> Vous pouvez naviguer librement.
        </div>
      )}

      {/* Onglets */}
      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        {[["saisie","Paramétrage"], ["resultats",`Évaluations (${evalBase.length})`], ["matrice","Matrice criticité"]].map(([k,l]) => (
          <button key={k} className={`btn btn-sm ${tab === k ? "btn-primary" : "btn-outline"}`} onClick={() => upd({ tab: k })}>{l}</button>
        ))}
      </div>

      {tab === "saisie"    && renderSaisie()}
      {tab === "resultats" && renderResultats()}
      {tab === "matrice"   && renderMatrice()}

      {/* Modal matrice */}
      {matriceModal && (
        <MatriceModal {...matriceModal} methode={methodeUsed || "F*G"} onClose={() => setMatriceModal(null)} />
      )}

      {/* Dialog confirmation suppression */}
      {confirmDelete && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.4)", zIndex: 999, display: "flex", alignItems: "center", justifyContent: "center" }}>
          <div style={{ background: "white", borderRadius: 10, padding: 28, maxWidth: 380, width: "90%", boxShadow: "0 8px 32px rgba(0,0,0,0.2)" }}>
            <div style={{ fontSize: 15, fontWeight: 700, color: "#1a2e3b", marginBottom: 10 }}>Confirmer la suppression</div>
            <div style={{ fontSize: 13, color: "#555", marginBottom: 20 }}>
              Supprimer cette évaluation ? L'action est irréversible.
            </div>
            <div style={{ display: "flex", gap: 10 }}>
              <button className="btn btn-primary" style={{ background: "#c0392b", borderColor: "#c0392b" }} onClick={() => supprimer(confirmDelete)}>Supprimer</button>
              <button className="btn btn-outline" onClick={() => setConfirmDelete(null)}>Annuler</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
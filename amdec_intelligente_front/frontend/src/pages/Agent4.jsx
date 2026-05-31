import React, { useEffect, useCallback } from "react";

// ── URL API centralisée — évite tout problème CORS
const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

// Affichage "Produit N — nom" avec numero sequentiel du backend (pas l'ID BD)
function labelProduit(m) {
  const num = m.numero_affichage || m.id;
  return `Produit ${num} — ${m.nom_produit} (${m.nb_operations} operations)`;
}

// ── Constantes visuelles
const STATUT_COLOR = {
  "En attente": "#7f8c9a",
  "En cours":   "#2471a3",
  "Réalisée":   "#1e8449",
  "Vérifiée":   "#1e8449",
  "Clôturée":   "#27ae60",
  "Bloquée":    "#c0392b",
};
const PRIORITE_LABEL = { 1: "Urgent", 2: "Important", 3: "Normal" };
const PRIORITE_COLOR = { 1: "#c0392b", 2: "#d35400", 3: "#7f8c9a" };
const NC = { Rouge: "#c0392b", Orange: "#d35400", Jaune: "#b7950b", Vert: "#1e8449" };
const NB = { Rouge: "#fde8e8", Orange: "#fdebd0", Jaune: "#fef9e7", Vert: "#e8f8f0" };
const nC = (n) => NC[n] || "#555";

// ── Compatibilité double format statuts Agent 3
function isStatutImm(s) {
  return s === "A_traiter_immediatement" || s === "À traiter immédiatement";
}
function isStatutPlan(s) {
  return s === "A_traiter_planifie" || s === "À traiter planifié";
}

// ── Calcul niveau risque selon méthode
function niv(v, methode) {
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
  return isNaN(n) ? null : n;
}

// ── Labels d'affichage
function typeLabel(t) {
  return {
    Preventive:            "Préventive",
    Corrective:            "Corrective",
    Detection:             "Détection",
    Amelioration_continue: "Amélioration continue",
    Préventive:            "Préventive",
    Détection:             "Détection",
  }[t] || t || "—";
}

function typeBadgeClass(t) {
  if (t === "Preventive" || t === "Préventive") return "badge-green";
  if (t === "Corrective") return "badge-orange";
  if (t === "Detection"  || t === "Détection")  return "badge-blue";
  if (t === "Amelioration_continue") return "badge-gray";
  return "badge-gray";
}

function strategieLabel(s) {
  return {
    Reduire_occurrence:    "Réduire occurrence",
    Ameliorer_detection:   "Améliorer détection",
    Eliminer_defaut:       "Éliminer défaut",
    Accepter_surveillance: "Accepter / Surveillance",
  }[s] || s || "—";
}

// ── Flèche risque avant→après avec % réduction
function RisqueArrow({ avant, apres, methode }) {
  if (!avant && !apres) return <span style={{ color: "var(--text-light)", fontSize: 11 }}>—</span>;
  const nAvant = niv(avant, methode);
  const nApres = niv(apres, methode);
  if (!apres) return <span style={{ fontWeight: 700, color: nC(nAvant), fontSize: 11 }}>{avant}</span>;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 4, fontSize: 11 }}>
      {avant && <span style={{ fontWeight: 700, color: nC(nAvant) }}>{avant}</span>}
      {avant && <span style={{ color: "#aaa" }}>→</span>}
      <span style={{ fontWeight: 700, color: nC(nApres) }}>{apres}</span>
      {avant && apres < avant && (
        <span style={{ color: "#1e8449", fontWeight: 700, fontSize: 10 }}>
          -{Math.round((1 - apres / avant) * 100)}%
        </span>
      )}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
export default function Agent4({ state, setState }) {
  const {
    loading, progress, error, tab,
    newActions = [], actionsBase = [],
    synthese, bord, evals = [],
    selectedPPId = "",
  } = state;

  const [modeles,  setModeles]  = React.useState([]);
  const [expanded, setExpanded] = React.useState(null);
  const [editing,  setEditing]  = React.useState(null);
  const [editData, setEditData] = React.useState({});
  const [retards,  setRetards]  = React.useState([]);
  const [saving,   setSaving]   = React.useState(false);

  const upd = useCallback((p) => setState((prev) => ({ ...prev, ...p })), [setState]);

  // ── Chargement liste produits
  useEffect(() => {
    fetch(`${API}/api/agent1/`)
      .then((r) => r.json())
      .then((d) => setModeles(Array.isArray(d) ? d : []))
      .catch(() => {});
  }, []);

  // ── Chargement données produit sélectionné
  useEffect(() => {
    if (selectedPPId) chargerDonnees(selectedPPId);
  }, [selectedPPId]); // eslint-disable-line

  // ── Détection retards
  useEffect(() => {
    const r = actionsBase.filter(
      (a) => a.echeance && new Date(a.echeance) < new Date() &&
             !["Clôturée", "Vérifiée"].includes(a.statut)
    );
    setRetards(r);
  }, [actionsBase]);

  // ── Chargement données — URL complète avec API prefix (fix CORS)
  const chargerDonnees = async (ppId) => {
    if (!ppId) return;
    try {
      const [acts, b, evs] = await Promise.all([
        fetch(`${API}/api/agent4/par-produit/${ppId}`)
          .then((r) => r.json()).catch(() => []),
        fetch(`${API}/api/agent4/tableau-de-bord/${ppId}`)
          .then((r) => r.json()).catch(() => ({})),
        fetch(`${API}/api/agent3/par-produit/${ppId}`)
          .then((r) => r.json()).catch(() => []),
      ]);
      upd({
        actionsBase: Array.isArray(acts) ? acts : [],
        bord:        b || {},
        evals:       Array.isArray(evs) ? evs : [],
        error:       "",
      });
    } catch (e) {
      console.error("chargerDonnees:", e);
      upd({ error: `Erreur chargement: ${e.message}` });
    }
  };

  // ── Lancer Agent 4 (streaming SSE)
  const lancer = async () => {
    if (!selectedPPId) { upd({ error: "Sélectionnez un produit/process." }); return; }
    upd({
      error: "", loading: true, newActions: [], synthese: null,
      progress: { step: 0, total: 6, message: "Démarrage de l'analyse..." },
    });
    try {
      const res = await fetch(`${API}/api/agent4/stream/${selectedPPId}`, {
        method: "POST",
        body: new FormData(),
      });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        throw new Error(e?.detail || `Erreur ${res.status}`);
      }
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const lines = buf.split("\n");
        buf = lines.pop();
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const ev = JSON.parse(line.slice(6));
            if (ev.type === "progress")
              upd({ progress: { step: ev.step, total: ev.total, message: ev.message } });
            if (ev.type === "done") {
              upd({
                newActions: ev.actions || [],
                synthese: ev.synthese || null,
                loading: false,
                tab: "resultats",
              });
              chargerDonnees(selectedPPId);
            }
            if (ev.type === "error") upd({ error: ev.message, loading: false });
          } catch { /* ignore malformed SSE */ }
        }
      }
    } catch (e) {
      upd({ error: e.message, loading: false });
    }
  };

  // ── Mise à jour action — PUT vers l'API (fix CORS : même origin, même port)
  const mettreAJour = async (id, data) => {
    if (!id) return;
    setSaving(true);
    upd({ error: "" });
    try {
      // Nettoyer les valeurs entières — jamais "" vers INTEGER côté BD
      const clean = { ...data };
      ["avancement", "occurrence_apres_action", "detection_apres_action"].forEach((k) => {
        if (k in clean) clean[k] = safeInt(clean[k]);
      });
      // Retirer les clés internes React (préfixe _ et champs non-modèle)
      const IGNORER = [
        "_gravite", "_risqueAvant", "_methode",
        "numero_ordre", "id", "produit_process_id",
        "mode_defaillance_id", "evaluation_risque_id",
        "risque_residuel_avant", "decision_si_insuffisant",
        "created_at", "nc_recommandee", "norme_applicable",
        "statut_priorite_agent3",
      ];
      IGNORER.forEach((k) => delete clean[k]);

      const res = await fetch(`${API}/api/agent4/${id}`, {
        method:  "PUT",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify(clean),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        upd({ error: err.detail || `Erreur PUT ${res.status}` });
        setSaving(false);
        return;
      }
      const updated = await res.json();

      // Mise à jour locale immédiate sans rechargement complet
      upd({
        actionsBase: actionsBase.map((a) =>
          a.id === id
            ? {
                ...a,
                ...clean,
                risque_residuel_apres: updated.risque_residuel_apres,
                niveau_apres_action:   updated.niveau_apres_action,
                decision_finale:       updated.decision_finale,
                statut:                updated.statut || clean.statut || a.statut,
                avancement:            updated.avancement ?? clean.avancement ?? a.avancement,
              }
            : a
        ),
      });
      setEditing(null);
      setEditData({});
    } catch (e) {
      console.error("mettreAJour:", e);
      upd({ error: `Erreur réseau lors de la sauvegarde: ${e.message}` });
    } finally {
      setSaving(false);
    }
  };

  // ── Supprimer
  const supprimer = async (id) => {
    if (!window.confirm("Supprimer cette action ?")) return;
    try {
      const res = await fetch(`${API}/api/agent4/${id}`, { method: "DELETE" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      upd({ actionsBase: actionsBase.filter((a) => a.id !== id) });
    } catch (e) {
      upd({ error: `Erreur suppression: ${e.message}` });
    }
  };

  // ── Relancer Agent 4 apres enrichissement Agent 1->2->3
  const relancerAgent4 = async () => {
    if (!selectedPPId) return;
    upd({
      error: "", loading: true, newActions: [], synthese: null,
      progress: { step: 0, total: 6, message: "Relance Agent 4 apres mise a jour Agent 3..." },
    });
    try {
      const res = await fetch(`${API}/api/agent4/reevaluer/${selectedPPId}`, {
        method: "POST",
      });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        throw new Error(e?.detail || `Erreur ${res.status}`);
      }
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const lines = buf.split("\n");
        buf = lines.pop();
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const ev = JSON.parse(line.slice(6));
            if (ev.type === "progress")
              upd({ progress: { step: ev.step, total: ev.total, message: ev.message } });
            if (ev.type === "done") {
              upd({ newActions: ev.actions || [], synthese: ev.synthese || null, loading: false, tab: "resultats" });
              chargerDonnees(selectedPPId);
            }
            if (ev.type === "error") upd({ error: ev.message, loading: false });
          } catch {}
        }
      }
    } catch (e) {
      upd({ error: e.message, loading: false });
    }
  };

  // ── Données calculées
  const display   = newActions.length > 0 ? newActions : actionsBase;
  const pct       = progress?.total > 0 ? Math.round((progress.step / progress.total) * 100) : 0;
  const selM      = modeles.find((m) => String(m.id) === String(selectedPPId));
  const nbImm     = evals.filter((e) => isStatutImm(e.statut_priorite)).length;
  const nbPlan    = evals.filter((e) => isStatutPlan(e.statut_priorite)).length;
  const rMax      = evals.length ? Math.max(...evals.map((e) => e.risque_residuel || 0)) : 0;
  const avgAvanc  = display.length
    ? Math.round(display.reduce((s, a) => s + (a.avancement || 0), 0) / display.length)
    : 0;

  // ── Recalcul live dans le formulaire édition
  const liveG   = safeInt(editData._gravite) || 8;
  const liveOr  = safeInt(editData.occurrence_apres_action);
  const liveDr  = safeInt(editData.detection_apres_action);
  const liveMeth = editData._methode || "F*G";
  const liveRR   = liveOr
    ? (liveMeth === "F*G*D" && liveDr ? liveG * liveOr * liveDr : liveG * liveOr)
    : null;
  const liveNiv  = liveRR != null ? niv(liveRR, liveMeth) : null;

  // ─── ONGLET SAISIE / PARAMÉTRAGE
  const renderSaisie = () => (
    <div className="panel">
      {error && (
        <div className="alert alert-error" style={{ marginBottom: 12 }}>
          <strong>Erreur : </strong>{error}
        </div>
      )}

      <div className="form-group">
        <label>Produit / Process à piloter *</label>
        <select
          value={selectedPPId}
          onChange={(e) => {
            upd({ selectedPPId: e.target.value, newActions: [], actionsBase: [], evals: [], error: "" });
            if (e.target.value) chargerDonnees(e.target.value);
          }}
        >
          <option value="">— Sélectionner un produit/process —</option>
          {modeles.map((m) => (
            <option key={m.id} value={m.id}>
              {labelProduit(m)}
            </option>
          ))}
        </select>
        {modeles.length === 0 && (
          <div className="alert alert-warning" style={{ marginTop: 6 }}>
            Aucun produit/process disponible. Lancez d'abord les Agents 1, 2 et 3.
          </div>
        )}
      </div>

      {/* Résumé Agent 3 */}
      {selM && evals.length > 0 && (
        <div style={{ marginBottom: 14 }}>
          <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8, color: "var(--text-light)" }}>
            Résumé évaluations Agent 3 — {selM.nom_produit}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 8 }}>
            {[
              ["Évaluations A3",     evals.length, "blue"],
              ["Traiter immédiat.",  nbImm,         "red"],
              ["Traiter planifié",   nbPlan,        "orange"],
              ["Risque max",         rMax,          "orange"],
            ].map(([l, v, c]) => (
              <div key={l} className="card" style={{ padding: "8px 12px" }}>
                <div className="card-label">{l}</div>
                <div className={`card-value ${c}`} style={{ fontSize: 18 }}>{v}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {selM && evals.length === 0 && (
        <div className="alert alert-warning" style={{ marginBottom: 12 }}>
          Aucune évaluation Agent 3 trouvée pour ce produit. Lancez l'Agent 3 avant l'Agent 4.
        </div>
      )}

      {/* Tableau de bord actions existantes */}
      {bord && actionsBase.length > 0 && (
        <div style={{ marginBottom: 14 }}>
          <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6, color: "var(--text-light)" }}>
            Avancement global du plan d'actions : {bord.avg_avancement ?? avgAvanc}%
          </div>
          <div style={{ height: 8, background: "#e8ecf0", borderRadius: 4, marginBottom: 10 }}>
            <div style={{
              height: "100%",
              width: `${bord.avg_avancement ?? avgAvanc}%`,
              background: (bord.avg_avancement ?? avgAvanc) >= 100 ? "#1e8449" : "#2471a3",
              borderRadius: 4, transition: "width 0.5s",
            }} />
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 8 }}>
            {[
              ["En attente",  bord.en_attente,  "orange"],
              ["En cours",    bord.en_cours,    "blue"],
              ["Réalisées",   bord.realisee,    "green"],
              ["En retard",   bord.en_retard,   "red"],
              ["Audits prop.",bord.audits_proposes, "orange"],
            ].map(([l, v, c]) => (
              <div key={l} className="card" style={{ padding: "8px 12px" }}>
                <div className="card-label">{l}</div>
                <div className={`card-value ${c}`} style={{ fontSize: 18 }}>{v || 0}</div>
              </div>
            ))}
          </div>
          {/* Réduction risque */}
          {bord.risque_moyen_avant > 0 && (
            <div style={{ marginTop: 8, padding: "6px 12px", background: "#e8f8f0", borderRadius: 4, fontSize: 12 }}>
              <strong>Réduction risque moyenne :</strong>{" "}
              <span style={{ color: nC(niv(bord.risque_moyen_avant)), fontWeight: 700 }}>{bord.risque_moyen_avant}</span>
              {" → "}
              <span style={{ color: nC(niv(bord.risque_moyen_apres)), fontWeight: 700 }}>{bord.risque_moyen_apres}</span>
              {bord.risque_moyen_avant > 0 && bord.risque_moyen_apres > 0 && (
                <span style={{ color: "#1e8449", marginLeft: 6, fontWeight: 700 }}>
                  -{Math.round((1 - bord.risque_moyen_apres / bord.risque_moyen_avant) * 100)}%
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {/* Guide opérationnel CDC */}
      <div className="alert alert-info" style={{ marginBottom: 14, fontSize: 12 }}>
        <strong>Guide CDC :</strong>
        <br />• <strong>Préventive</strong>  réduit l'occurrence (agit sur la cause)
        <br />• <strong>Corrective</strong>  traite l'effet (réaction à un défaut survenu)
        <br />• <strong>Détection</strong>  améliore la détection (capteur ...)
        <br />• <strong>Amélioration continue</strong>  optimisation long terme
        <br /><br />
        <strong>Avancement :</strong> Saisi manuellement 0-100% → passage automatique "En attente" → "En cours" → "Réalisée"
        <br />
        <strong>Réévaluation :</strong> Recalcul automatique risque résiduel + décision assistée 
      </div>

      {loading && (
        <div style={{ marginTop: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
            <span style={{ color: "var(--text-light)" }}>{progress?.message}</span>
            <span style={{ fontWeight: 500 }}>{pct}%</span>
          </div>
          <div className="progress-bar">
            <div className="progress-fill" style={{ width: `${pct}%` }} />
          </div>
          <div style={{ fontSize: 11, color: "var(--text-light)", marginTop: 4 }}>
            Étape {progress?.step}/{progress?.total} — Analyse IA dynamique en cours...
          </div>
        </div>
      )}

      <div style={{ marginTop: 16 }}>
        <button
          className="btn btn-primary"
          onClick={lancer}
          disabled={loading || !selectedPPId || evals.length === 0}
        >
          {loading
            ? <><span className="spinner" /> Génération du plan d'actions...</>
            : "Lancer l'Agent 4 "
          }
        </button>
        {/* Bouton Relancer Agent 4 apres enrichissement Agent 1/2/3 */}
        {actionsBase.length > 0 && !loading && (
          <button
            className="btn btn-outline"
            style={{ marginLeft: 10 }}
            onClick={relancerAgent4}
            disabled={loading || !selectedPPId || evals.length === 0}
          >
            ↺ Réévaluer (après enrichissement Agent 3)
          </button>
        )}
      </div>
    </div>
  );

  // ─── ONGLET RÉSULTATS
  const renderResultats = () => (
    <div>
      {/* Synthèse */}
      {(synthese || (bord && actionsBase.length > 0)) && (
        <div className="panel" style={{ marginBottom: 16 }}>
          <div className="panel-title">Synthèse — Plan d'actions AMDEC</div>
          <div className="cards-row">
            {[
              ["Total actions",     synthese?.total_actions    || actionsBase.length,                                                          "blue"],
              ["Préventives",       synthese?.preventives      || actionsBase.filter(a => a.type_action==="Preventive"||a.type_action==="Préventive").length, "green"],
              ["Correctives",       synthese?.correctives      || actionsBase.filter(a => a.type_action==="Corrective").length,                 "orange"],
              ["Détection",         synthese?.detection        || actionsBase.filter(a => a.type_action==="Detection"||a.type_action==="Détection").length, "blue"],
              ["Audits proposés",   actionsBase.filter(a=>a.audit_propose).length,                                                             "orange"],
              ["NC recommandées",   synthese?.nc_recommandees  || actionsBase.filter(a=>a.nc_recommandee).length,                              "red"],
              ["Urgentes (P1)",     synthese?.urgentes         || actionsBase.filter(a=>a.priorite===1).length,                                "red"],
            ].map(([l, v, c]) => (
              <div key={l} className="card">
                <div className="card-label">{l}</div>
                <div className={`card-value ${c}`}>{v}</div>
              </div>
            ))}
          </div>

          {synthese?.reduction_risque_attendue && (
            <div style={{ marginTop: 10, fontSize: 13, color: "#1a2e3b" }}>
              <strong>Réduction risque attendue :</strong>{" "}
              <span style={{ color: "#1e8449", fontWeight: 700, fontSize: 15 }}>
                {synthese.reduction_risque_attendue}
              </span>
            </div>
          )}

          {/* Normes appliquées (dynamique depuis données réelles) */}
          {synthese?.normes_appliquees?.length > 0 && (
            <div style={{ marginTop: 8, display: "flex", gap: 6, flexWrap: "wrap" }}>
              <span style={{ fontSize: 11, color: "var(--text-light)" }}>Normes :</span>
              {synthese.normes_appliquees.map((n, i) => (
                <span key={i} style={{
                  fontSize: 10, padding: "2px 7px", borderRadius: 10,
                  background: "#eaf2fb", color: "#1a5276", fontWeight: 600,
                }}>
                  {n}
                </span>
              ))}
            </div>
          )}

          {synthese?.recommandations_pilotage?.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <div style={{ fontSize: 12, fontWeight: 600, color: "#1a5276", marginBottom: 4 }}>
                Recommandations de pilotage :
              </div>
              {synthese.recommandations_pilotage.map((r, i) => (
                <div key={i} style={{
                  padding: "4px 10px", background: "#eaf2fb", borderRadius: 4,
                  marginBottom: 3, fontSize: 12, color: "#1a5276",
                  borderLeft: "3px solid #2471a3",
                }}>
                  {r}
                </div>
              ))}
            </div>
          )}

          {synthese?.defauts_acceptes_surveillance?.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <div style={{ fontSize: 12, fontWeight: 600, color: "#b7950b", marginBottom: 4 }}>
                Défauts acceptés sous surveillance (justifiés) :
              </div>
              {synthese.defauts_acceptes_surveillance.map((d, i) => (
                <div key={i} style={{
                  padding: "3px 10px", background: "#fef9e7", borderRadius: 4,
                  marginBottom: 3, fontSize: 12, color: "#7d6608",
                }}>
                  • {d}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Table actions */}
      <div className="table-wrap">
        <div className="table-header">
          <span className="table-title">Plan d'actions AMDEC ({display.length})</span>
          {/* ── Bouton Actualiser — fix CORS : appelle chargerDonnees avec API URL complète */}
          <button
            className="btn btn-outline btn-sm"
            onClick={() => {
              if (selectedPPId) {
                upd({ error: "" });
                chargerDonnees(selectedPPId);
              } else {
                upd({ error: "Sélectionnez d'abord un produit/process." });
              }
            }}
            disabled={!selectedPPId}
          >
            Actualiser
          </button>
        </div>

        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th style={{ width: 36 }}>#</th>
                <th>Opération</th>
                <th style={{ minWidth: 160 }}>Mode de défaillance</th>
                <th>Stratégie</th>
                <th>Type</th>
                <th style={{ minWidth: 200 }}>Description action</th>
                <th style={{ minWidth: 140 }}>Cause ciblée (6M)</th>
                <th>Responsable</th>
                <th>Échéance</th>
                <th title="1=Urgent | 2=Important | 3=Normal">Priorité</th>
                <th>Effort</th>
                <th title="Risque résiduel Avant → Après action">Avant→Après</th>
                <th title="Norme ISO applicable">Norme</th>
                <th>Statut</th>
                <th style={{ minWidth: 80 }}>Avancement</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {display.length === 0 ? (
                <tr>
                  <td colSpan={16} className="no-data">
                    {evals.length === 0
                      ? "Lancez l'Agent 3 pour évaluer les risques, puis l'Agent 4."
                      : "Cliquez sur 'Lancer l'Agent 4' pour générer le plan d'actions."
                    }
                  </td>
                </tr>
              ) : display.map((a, i) => {
                const keyId  = a.id || i;
                const isExp  = expanded === keyId;
                const isEd   = editing  === keyId;
                const retard = a.echeance && new Date(a.echeance) < new Date() &&
                               !["Clôturée", "Vérifiée"].includes(a.statut);
                const evLie  = evals.find((e) => e.id === a.evaluation_risque_id);
                // Numérotation séquentielle propre — basé sur l'index dans la liste ordonnée
                // Numérotation séquentielle : toujours i+1 (ordre d'affichage réel)
                const numOrdre = i + 1;
                const methode  = evLie?.methode_calcul || "F*G";

                return (
                  <React.Fragment key={keyId}>
                    <tr
                      onClick={() => !isEd && setExpanded(isExp ? null : keyId)}
                      style={{
                        cursor: "pointer",
                        background: isExp
                          ? "#f0f8ff"
                          : retard
                          ? "#fff8f8"
                          : (i % 2 === 0 ? "white" : "#fafbfc"),
                      }}
                    >
                      <td style={{ color: "#7f8c8d", fontSize: 11, textAlign: "center" }}>
                        {numOrdre}
                      </td>
                      <td><small style={{ color: "#1a2e3b" }}>{a.operation}</small></td>
                      <td style={{ maxWidth: 180 }}>
                        <small style={{ color: "#1a2e3b", fontWeight: 600 }}>{a.mode_defaillance}</small>
                      </td>
                      <td>
                        <span style={{
                          fontSize: 10, padding: "2px 6px", borderRadius: 3,
                          background: "#eaf2fb", color: "#1a5276", fontWeight: 600,
                        }}>
                          {strategieLabel(a.strategie)}
                        </span>
                      </td>
                      <td>
                        <span className={`badge ${typeBadgeClass(a.type_action)}`} style={{ fontSize: 10 }}>
                          {typeLabel(a.type_action)}
                        </span>
                      </td>
                      <td style={{ maxWidth: 220 }}>
                        <small style={{ color: "#1a2e3b" }}>{a.description_action}</small>
                      </td>
                      <td style={{ maxWidth: 150 }}>
                        <small style={{ color: "#555" }}>{a.cause_ciblee || "—"}</small>
                      </td>
                      <td><small style={{ color: "#1a2e3b" }}>{a.responsable}</small></td>
                      <td style={{ whiteSpace: "nowrap" }}>
                        <small style={{
                          color: retard ? "#c0392b" : "#1a2e3b",
                          fontWeight: retard ? 700 : 400,
                        }}>
                          {a.echeance || "—"}{retard && " [RETARD]"}
                        </small>
                      </td>
                      <td>
                        <span style={{
                          fontSize: 10, padding: "2px 6px", borderRadius: 3, fontWeight: 600,
                          background: (PRIORITE_COLOR[a.priorite] || "#666") + "22",
                          color: PRIORITE_COLOR[a.priorite] || "#666",
                        }}>
                          {PRIORITE_LABEL[a.priorite] || "—"}
                        </span>
                      </td>
                      <td><small style={{ color: "#1a2e3b" }}>{a.effort_estime}</small></td>
                      <td>
                        <RisqueArrow
                          avant={evLie?.risque_residuel || a.risque_residuel_avant}
                          apres={a.risque_residuel_apres}
                          methode={methode}
                        />
                      </td>
                      <td>
                        {a.norme_applicable ? (
                          <span style={{
                            fontSize: 9, padding: "2px 5px", borderRadius: 3,
                            background: "#e8f4f8", color: "#1a5276", fontWeight: 600,
                            whiteSpace: "nowrap",
                          }}>
                            {a.norme_applicable.split(" §")[0]}
                          </span>
                        ) : <span style={{ color: "#ccc", fontSize: 10 }}>—</span>}
                      </td>
                      <td>
                        <span style={{
                          fontSize: 10, padding: "2px 6px", borderRadius: 3, fontWeight: 600,
                          background: (STATUT_COLOR[a.statut] || "#666") + "22",
                          color: STATUT_COLOR[a.statut] || "#666",
                        }}>
                          {a.statut}
                        </span>
                      </td>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: 5, minWidth: 75 }}>
                          <div style={{ flex: 1, height: 5, background: "var(--border)", borderRadius: 3 }}>
                            <div style={{
                              height: "100%",
                              width: `${a.avancement || 0}%`,
                              background: (a.avancement || 0) >= 100 ? "#27ae60" : "#2471a3",
                              borderRadius: 3,
                            }} />
                          </div>
                          <span style={{ fontSize: 10, fontWeight: 600, color: "#1a2e3b" }}>
                            {a.avancement || 0}%
                          </span>
                        </div>
                      </td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div style={{ display: "flex", gap: 3 }}>
                          {a.id && (
                            <button
                              className="btn btn-outline btn-sm"
                              style={{ padding: "2px 6px", fontSize: 10 }}
                              onClick={() => {
                                setEditing(keyId);
                                setEditData({
                                  statut:                  a.statut || "En attente",
                                  avancement:              a.avancement ?? 0,
                                  commentaire:             a.commentaire || "",
                                  occurrence_apres_action: a.occurrence_apres_action ?? "",
                                  detection_apres_action:  a.detection_apres_action  ?? "",
                                  _gravite:                evLie?.gravite || 8,
                                  _risqueAvant:            evLie?.risque_residuel || a.risque_residuel_avant || null,
                                  _methode:                methode,
                                });
                              }}
                            >
                              Modifier
                            </button>
                          )}
                          {a.id && (
                            <button
                              className="btn btn-sm"
                              style={{ background: "#fde8e8", color: "#c0392b", padding: "2px 6px", fontSize: 10 }}
                              onClick={() => supprimer(a.id)}
                            >
                              Suppr.
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>

                    {/* ── Ligne édition (Suivi & Réévaluation CDC §4 Étape 6) */}
                    {isEd && a.id && (
                      <tr>
                        <td colSpan={16} style={{ background: "#fffde7", padding: 14 }}>
                          <div style={{ fontWeight: 600, marginBottom: 8, fontSize: 13, color: "#1a2e3b" }}>
                            Suivi action — Réévaluation automatique post-action (CDC §4 Étape 6)
                          </div>
                          <div style={{
                            display: "grid",
                            gridTemplateColumns: "1fr 1fr 1fr 1fr 1fr",
                            gap: 10, alignItems: "end", marginBottom: 10,
                          }}>
                            <div className="form-group">
                              <label>Statut</label>
                              <select
                                value={editData.statut || ""}
                                onChange={(e) => setEditData((p) => ({ ...p, statut: e.target.value }))}
                              >
                                {["En attente","En cours","Réalisée","Vérifiée","Clôturée","Bloquée"].map((s) => (
                                  <option key={s}>{s}</option>
                                ))}
                              </select>
                            </div>
                            <div className="form-group">
                              <label title="Saisi manuellement par l'opérateur responsable">
                                Avancement (%)
                                <span style={{ fontSize: 9, color: "#888", marginLeft: 4 }}>manuel</span>
                              </label>
                              <input
                                type="number" min={0} max={100}
                                value={editData.avancement ?? 0}
                                onChange={(e) => {
                                  const val = Math.min(100, Math.max(0, parseInt(e.target.value) || 0));
                                  setEditData((p) => ({ ...p, avancement: val }));
                                }}
                              />
                            </div>
                            <div className="form-group">
                              <label title="Or après action — déclenche la réévaluation automatique du risque résiduel">
                                Or après action (1-10)
                                <span style={{ fontSize: 9, color: "#c0392b", marginLeft: 4 }}>* réévalue</span>
                              </label>
                              <input
                                type="number" min={1} max={10}
                                value={editData.occurrence_apres_action ?? ""}
                                placeholder="1–10"
                                onChange={(e) => setEditData((p) => ({ ...p, occurrence_apres_action: e.target.value }))}
                              />
                            </div>
                            <div className="form-group">
                              <label title="Dr après action — optionnel (si méthode F*G*D)">
                                Dr après action
                                <span style={{ fontSize: 9, color: "#888", marginLeft: 4 }}>
                                  {editData._methode === "F*G*D" ? "requis F*G*D" : "optionnel"}
                                </span>
                              </label>
                              <input
                                type="number" min={1} max={10}
                                value={editData.detection_apres_action ?? ""}
                                placeholder={editData._methode === "F*G*D" ? "requis" : "optionnel"}
                                onChange={(e) => setEditData((p) => ({ ...p, detection_apres_action: e.target.value }))}
                              />
                            </div>
                            <div className="form-group">
                              <label>Commentaire opérateur</label>
                              <input
                                value={editData.commentaire || ""}
                                placeholder="Commentaire libre..."
                                onChange={(e) => setEditData((p) => ({ ...p, commentaire: e.target.value }))}
                              />
                            </div>
                          </div>

                          {/* Recalcul live (CDC §4 Étape 6 — réévaluation automatique) */}
                          {liveRR !== null && (
                            <div style={{
                              marginBottom: 10, padding: "8px 12px",
                              background: NB[liveNiv] || "#e8f8f0", borderRadius: 6,
                              fontSize: 12, color: "#1a2e3b",
                              border: `1px solid ${nC(liveNiv)}`,
                            }}>
                              <strong>Recalcul automatique CDC §4 Étape 6 :</strong>{" "}
                              Avant : <strong style={{ color: nC(niv(editData._risqueAvant, editData._methode)) }}>
                                {editData._risqueAvant || "?"}
                              </strong>
                              {" → "}
                              Après : <strong style={{ color: nC(liveNiv), fontSize: 14 }}>{liveRR}</strong>
                              {" = "}
                              <span style={{ fontWeight: 600, color: nC(liveNiv) }}>{liveNiv}</span>
                              <span style={{ color: "var(--text-light)", marginLeft: 8 }}>
                                G={editData._gravite} × Or={editData.occurrence_apres_action}
                                {editData.detection_apres_action ? ` × Dr=${editData.detection_apres_action}` : ""}
                                {" ["}méthode {editData._methode}{"]"}
                              </span>
                              {editData._risqueAvant && liveRR < editData._risqueAvant && (
                                <span style={{ color: "#1e8449", marginLeft: 10, fontWeight: 700 }}>
                                  -{Math.round((1 - liveRR / editData._risqueAvant) * 100)}% de reduction
                                </span>
                              )}
                            </div>
                          )}

                          <div style={{ fontSize: 11, color: "var(--text-light)", marginBottom: 10 }}>
                            <strong>Avancement :</strong> Saisi manuellement par l'opérateur (0→100%)
                            — passage automatique "En attente"→"En cours"→"Réalisée" selon valeur.
                            <br />
                            <strong>Réévaluation :</strong> Or_après déclenche le recalcul automatique
                            (G×Or_après [{editData._methode}]) et la décision assistée.
                          </div>

                          <div style={{ display: "flex", gap: 8 }}>
                            {/* ── Bouton Sauvegarder — fix CORS : appelle mettreAJour avec URL complète */}
                            <button
                              className="btn btn-primary btn-sm"
                              onClick={() => mettreAJour(a.id, editData)}
                              disabled={saving}
                            >
                              {saving
                                ? <><span className="spinner" /> Sauvegarde...</>
                                : "Sauvegarder & Réévaluer"
                              }
                            </button>
                            <button
                              className="btn btn-outline btn-sm"
                              onClick={() => { setEditing(null); setEditData({}); }}
                              disabled={saving}
                            >
                              Annuler
                            </button>
                          </div>
                        </td>
                      </tr>
                    )}

                    {/* ── Détail étendu (vue complète action) */}
                    {isExp && !isEd && (
                      <tr>
                        <td colSpan={16} style={{ background: "#f0f8ff", padding: 14 }}>
                          <div style={{
                            display: "grid",
                            gridTemplateColumns: "1fr 1fr 1fr",
                            gap: 14, fontSize: 12,
                          }}>

                            {/* Détail action */}
                            <div>
                              <div style={{ fontWeight: 600, marginBottom: 6, color: "#1a2e3b" }}>
                                Détail action
                              </div>
                              {[
                                ["Objectif",           a.objectif_action],
                                ["Défaut ciblé",       a.defaut_cible],
                                ["Cause ciblée (6M)",  a.cause_ciblee],
                                ["Stratégie",          strategieLabel(a.strategie)],
                                ["Justification",      a.justification_strategie],
                                ["KPI efficacité",     a.kpi_efficacite],
                                ["Effort estimé",      a.effort_estime],
                                ["Norme ISO",          a.norme_applicable],
                              ].filter(([, v]) => v).map(([l, v]) => (
                                <div key={l} style={{
                                  marginBottom: 4, padding: "4px 8px",
                                  background: "white", borderRadius: 3,
                                  border: "0.5px solid var(--border)", color: "#1a2e3b",
                                }}>
                                  <strong>{l} :</strong> {v}
                                </div>
                              ))}
                            </div>

                            {/* Réévaluation post-action (CDC §4 Étape 6) */}
                            <div>
                              <div style={{ fontWeight: 600, marginBottom: 6, color: "#1a2e3b" }}>
                                Réévaluation post-action (CDC §4 Étape 6)
                              </div>
                              <div style={{
                                marginBottom: 8, padding: "6px 8px",
                                background: "white", borderRadius: 4,
                                border: "0.5px solid var(--border)",
                              }}>
                                <div style={{ fontSize: 11, color: "var(--text-light)", marginBottom: 4 }}>
                                  Risque résiduel : Avant → Cible → Après action
                                </div>
                                <RisqueArrow
                                  avant={evLie?.risque_residuel || a.risque_residuel_avant}
                                  apres={a.risque_residuel_apres}
                                  methode={methode}
                                />
                              </div>
                              {[
                                ["Or cible",           a.occurrence_apres_action],
                                ["Dr cible",           a.detection_apres_action],
                                ["Méthode calcul",     methode],
                                ["KPI efficacité",     a.kpi_efficacite],
                              ].filter(([, v]) => v).map(([l, v]) => (
                                <div key={l} style={{
                                  marginBottom: 4, padding: "3px 8px",
                                  background: "white", borderRadius: 3,
                                  border: "0.5px solid var(--border)", color: "#1a2e3b",
                                }}>
                                  <strong>{l} :</strong> {v}
                                </div>
                              ))}
                              {a.risque_residuel_apres && (
                                <div style={{
                                  padding: "5px 8px", borderRadius: 4,
                                  background: NB[niv(a.risque_residuel_apres, methode)] || "#f5f5f5",
                                  border: `1px solid ${nC(niv(a.risque_residuel_apres, methode))}`,
                                }}>
                                  <strong>Risque après action :</strong>{" "}
                                  <span style={{
                                    color: nC(niv(a.risque_residuel_apres, methode)),
                                    fontWeight: 700,
                                  }}>
                                    {a.risque_residuel_apres} ({niv(a.risque_residuel_apres, methode)})
                                  </span>
                                </div>
                              )}
                              {a.decision_finale && (
                                <div style={{
                                  marginTop: 6, padding: "5px 8px",
                                  background: "#f0f4ff", borderRadius: 4,
                                  fontWeight: 600, color: "#1a2e3b",
                                }}>
                                  {a.decision_finale}
                                </div>
                              )}
                              {a.decision_si_insuffisant && (
                                <div style={{
                                  marginTop: 4, padding: "4px 8px",
                                  background: "#fef9e7", borderRadius: 4,
                                  fontSize: 11, color: "#7d6608",
                                }}>
                                  <strong>Si insuffisant :</strong> {a.decision_si_insuffisant}
                                </div>
                              )}
                            </div>

                            {/* Suivi & Audit (CDC §4 Étape 5) */}
                            <div>
                              <div style={{ fontWeight: 600, marginBottom: 6, color: "#1a2e3b" }}>
                                Suivi & Audit (CDC §4 Étape 5)
                              </div>
                              {a.audit_propose ? (
                                <div style={{
                                  marginBottom: 6, padding: "6px 8px",
                                  background: "#fef3cd", borderRadius: 4, color: "#7d6608",
                                }}>
                                  <strong>Audit proposé :</strong>{" "}
                                  {a.type_audit || "Type à définir"}
                                </div>
                              ) : (
                                <div style={{
                                  color: "var(--text-light)", fontSize: 11, marginBottom: 8,
                                }}>
                                  Aucun audit proposé pour cette action.
                                </div>
                              )}
                              {a.nc_recommandee && (
                                <div style={{
                                  marginBottom: 6, padding: "5px 8px",
                                  background: "#fde8e8", borderRadius: 4, color: "#c0392b",
                                  fontSize: 11, fontWeight: 600,
                                }}>
                                  NC recommandée (défaut récurrent ou G >= 9)
                                </div>
                              )}
                              <div style={{
                                marginBottom: 4, padding: "3px 8px",
                                background: "white", borderRadius: 3,
                                border: "0.5px solid var(--border)", color: "#1a2e3b",
                              }}>
                                <strong>Statut :</strong>{" "}
                                <span style={{ color: STATUT_COLOR[a.statut] || "#555" }}>
                                  {a.statut}
                                </span>{" "}
                                | <strong>Avancement :</strong> {a.avancement || 0}%
                              </div>
                              {a.commentaire && (
                                <div style={{
                                  padding: "6px 8px", background: "white",
                                  borderRadius: 4, border: "0.5px solid var(--border)",
                                  fontSize: 11, color: "#1a2e3b",
                                }}>
                                  <strong>Commentaire :</strong> {a.commentaire}
                                </div>
                              )}
                              {a.statut_priorite_agent3 && (
                                <div style={{
                                  marginTop: 4, padding: "3px 8px",
                                  background: "#f8f9fa", borderRadius: 3,
                                  fontSize: 10, color: "#7f8c9a",
                                }}>
                                  Statut Agent 3 : {a.statut_priorite_agent3}
                                </div>
                              )}
                              {retards.some((r) => r.id === a.id) && (
                                <div style={{
                                  marginTop: 6, padding: "5px 8px",
                                  background: "#fde8e8", borderRadius: 4,
                                  fontSize: 11, color: "#c0392b", fontWeight: 600,
                                }}>
                                  Action en retard — échéance {a.echeance} dépassée
                                </div>
                              )}
                            </div>
                          </div>
                        </td>
                      </tr>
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

  // ─── RENDER PRINCIPAL
  return (
    <div>
      <div className="page-title">Agent 4 — Traitement &amp; Pilotage AMDEC</div>

      {loading && (
        <div className="alert alert-info" style={{ marginBottom: 12 }}>
          <strong>Génération du plan d'actions en cours...</strong>{" "}
          Analyse dynamique basée sur les données réelles Agent 1, 2 & 3.
        </div>
      )}

      {error && !loading && (
        <div className="alert alert-error" style={{ marginBottom: 12 }}>
          {error}
        </div>
      )}

      {retards.length > 0 && (
        <div className="alert alert-error" style={{ marginBottom: 12 }}>
          <strong>{retards.length} action(s) en retard :</strong>{" "}
          {retards.slice(0, 3).map((a) => `${a.operation} — ${a.echeance}`).join(" | ")}
          {retards.length > 3 && ` et ${retards.length - 3} autre(s)...`}
        </div>
      )}

      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        <button
          className={`btn btn-sm ${tab === "saisie" ? "btn-primary" : "btn-outline"}`}
          onClick={() => upd({ tab: "saisie" })}
        >
          Parametrage
        </button>
        <button
          className={`btn btn-sm ${tab === "resultats" ? "btn-primary" : "btn-outline"}`}
          onClick={() => upd({ tab: "resultats" })}
        >
          Plan d'actions {actionsBase.length > 0 && `(${actionsBase.length})`}
        </button>
      </div>

      {tab === "saisie"    && renderSaisie()}
      {tab === "resultats" && renderResultats()}
    </div>
  );
}
import React, { useState, useEffect, useCallback } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

// Affichage "Produit N — nom" avec numero sequentiel du backend
function labelProduit(m) {
  const num = m.numero_affichage || m.id;
  return `Produit ${num} — ${m.nom_produit}`;
}

const NIVEAU_COLOR = { Rouge: "#c0392b", Orange: "#d35400", Jaune: "#b7950b", Vert: "#1e8449" };
const NIVEAU_BG    = { Rouge: "#fde8e8", Orange: "#fdebd0", Jaune: "#fef9e7", Vert: "#e8f8f0" };
const STATUT_COLOR = {
  "A_traiter_immediatement": "#c0392b",
  "A_traiter_planifie":      "#d35400",
  "A_surveiller":            "#b7950b",
  "Acceptable":              "#1e8449",
  "A traiter immediatement": "#c0392b",
  "A traiter planifie":      "#d35400",
  "A surveiller":            "#b7950b",
};

const nC = (n) => NIVEAU_COLOR[n] || "#333";
const nB = (n) => NIVEAU_BG[n]    || "#f5f5f5";

const VUES = [
  { key: "amdec",      label: "AMDEC seul" },
  { key: "evaluation", label: "+ Evaluation A3" },
  { key: "actions",    label: "+ Plan A4" },
  { key: "tout",       label: "Vue complete" },
];

function statutLabel(s) {
  return {
    "A_traiter_immediatement": "A traiter immediatement",
    "A_traiter_planifie":      "A traiter planifie",
    "A_surveiller":            "A surveiller",
    "Acceptable":              "Acceptable",
  }[s] || s || "—";
}

export default function AmdecTable() {
  const [modeles,    setModeles]    = useState([]);
  const [selectedPP, setSelectedPP] = useState(null);
  const [modes,      setModes]      = useState([]);
  const [evals,      setEvals]      = useState([]);
  const [actions,    setActions]    = useState([]);
  const [loading,    setLoading]    = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [expanded,   setExpanded]   = useState(null);
  const [filterOp,   setFilterOp]   = useState("");
  const [filterNiv,  setFilterNiv]  = useState("");
  const [vue,        setVue]        = useState("tout");
  const [error,      setError]      = useState("");

  // Charger la liste des produits
  useEffect(() => {
    fetch(`${API}/api/agent1/`)
      .then((r) => r.json())
      .then((d) => setModeles(Array.isArray(d) ? d : []))
      .catch(() => setModeles([]));
  }, []);

  // Charger données d'un produit
  const charger = useCallback(async (pp, silent = false) => {
    if (!silent) {
      setLoading(true);
      setModes([]);
      setEvals([]);
      setActions([]);
      setFilterOp("");
      setFilterNiv("");
      setExpanded(null);
      setError("");
    } else {
      setRefreshing(true);
    }
    setSelectedPP(pp);

    try {
      const [m, e, a] = await Promise.all([
        fetch(`${API}/api/agent2/par-produit/${pp.id}`).then((r) => r.json()).catch(() => []),
        fetch(`${API}/api/agent3/par-produit/${pp.id}`).then((r) => r.json()).catch(() => []),
        fetch(`${API}/api/agent4/par-produit/${pp.id}`).then((r) => r.json()).catch(() => []),
      ]);
      setModes(Array.isArray(m) ? m : []);
      setEvals(Array.isArray(e) ? e : []);
      setActions(Array.isArray(a) ? a : []);

      if (e.length > 0 && a.length > 0) setVue("tout");
      else if (e.length > 0) setVue("evaluation");
      else setVue("amdec");
    } catch (err) {
      setError(`Erreur chargement: ${err.message}`);
    }

    if (!silent) setLoading(false);
    else setRefreshing(false);
  }, []);

  const validerMode = async (modeId) => {
    try {
      await fetch(`${API}/api/agent2/${modeId}/valider`, { method: "PUT" });
      setModes((prev) =>
        prev.map((m) => m.id === modeId ? { ...m, statut_validation: "valide" } : m)
      );
    } catch (err) {
      setError(`Erreur validation: ${err.message}`);
    }
  };

  const lignes = modes.map((m) => ({
    ...m,
    eval: evals.find(
      (e) => e.mode_defaillance_id === m.id ||
             (e.operation === m.operation && e.mode_defaillance === m.mode_defaillance)
    ),
    action: actions.find(
      (a) => a.mode_defaillance_id === m.id ||
             (a.operation === m.operation && a.mode_defaillance === m.mode_defaillance)
    ),
  }));

  const operations = [...new Set(lignes.map((l) => l.operation))];

  const filtered = lignes
    .filter((l) => !filterOp  || l.operation === filterOp)
    .filter((l) => !filterNiv || l.niveau_criticite === filterNiv);

  const showEval   = (vue === "evaluation" || vue === "actions" || vue === "tout") && evals.length > 0;
  const showAction = (vue === "actions"    || vue === "tout")                       && actions.length > 0;

  const exportCSV = () => {
    const headers = [
      "N", "Operation", "Mode defaillance", "Type", "Categorie", "CTQ",
      "Effet produit", "Effet client", "Causes 6M",
      "F", "G", "C=FxG", "Niveau C", "F'", "G'", "C'",
    ];
    if (showEval) {
      headers.push("G(A3)", "Ob", "Db", "Risque Brut", "Or", "Dr", "Risque Residuel", "Statut Priorite");
    }
    if (showAction) {
      headers.push("Action A4", "Type Action", "Responsable", "Echeance", "Avancement%", "Statut");
    }
    headers.push("Validation");

    const rows = filtered.map((l, i) => {
      let ep = "", ec = "";
      try { const ef = JSON.parse(l.effets || "{}"); ep = ef.produit || ""; ec = ef.client || ""; }
      catch {}
      const causes = [l.cause_machine, l.cause_methode, l.cause_main_oeuvre]
        .filter(Boolean).join(" | ");
      const row = [
        i + 1, l.operation, l.mode_defaillance, l.type_defaillance,
        l.categorie_defaillance, l.ctq, ep, ec, causes,
        l.frequence, l.gravite, l.criticite, l.niveau_criticite,
        l.frequence_residuelle, l.gravite_residuelle, l.criticite_residuelle,
      ];
      if (showEval) {
        row.push(
          l.eval?.gravite, l.eval?.occurrence_brut, l.eval?.detection_brut,
          l.eval?.risque_brut, l.eval?.occurrence_residuel, l.eval?.detection_residuel,
          l.eval?.risque_residuel, l.eval?.statut_priorite
        );
      }
      if (showAction) {
        row.push(
          l.action?.description_action, l.action?.type_action,
          l.action?.responsable, l.action?.echeance,
          l.action?.avancement, l.action?.statut
        );
      }
      row.push(l.statut_validation === "valide" ? "Valide" : "A valider");
      return row.map((v) => `"${String(v ?? "")}"`).join(",");
    });

    const csv = [headers.join(","), ...rows].join("\n");
    const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `AMDEC_${selectedPP?.nom_produit || "export"}_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div>
      <div className="page-title">Tableau AMDEC Processus</div>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: 12 }}>
          {error}
        </div>
      )}

      {/* Sélection produit */}
      <div className="panel" style={{ marginBottom: 12 }}>
        <div style={{ fontSize: 13, fontWeight: 500, marginBottom: 10 }}>
          Selectionner le produit / process
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {modeles.length === 0 && (
            <div style={{ color: "var(--text-light)", fontSize: 13 }}>
              Aucun produit modelise. Lancez l'Agent 1.
            </div>
          )}
          {modeles.map((pp) => (
            <button
              key={pp.id}
              className={`btn btn-sm ${selectedPP?.id === pp.id ? "btn-primary" : "btn-outline"}`}
              onClick={() => charger(pp)}
            >
              {labelProduit(pp)}
            </button>
          ))}
        </div>
      </div>

      {selectedPP && (
        <>
          {/* En-tête produit + bouton Actualiser */}
          <div className="panel" style={{ marginBottom: 12, padding: "10px 16px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 12, fontSize: 12, flex: 1 }}>
                <div><strong>Produit:</strong> {selectedPP.nom_produit}</div>
                <div><strong>Famille:</strong> {selectedPP.famille || "—"}</div>
                <div>
                  <strong>Modes A2:</strong>{" "}
                  <span style={{ color: "#2471a3", fontWeight: 700 }}>{modes.length}</span>
                </div>
                <div>
                  <strong>Evaluations A3:</strong>{" "}
                  <span style={{ color: evals.length > 0 ? "#d35400" : "#aaa", fontWeight: 700 }}>
                    {evals.length}
                  </span>
                </div>
                <div>
                  <strong>Actions A4:</strong>{" "}
                  <span style={{ color: actions.length > 0 ? "#1e8449" : "#aaa", fontWeight: 700 }}>
                    {actions.length}
                  </span>
                </div>
              </div>
              {/* BOUTON ACTUALISER — fix : recharge les 3 agents sans reset complet */}
              <button
                className="btn btn-outline btn-sm"
                onClick={() => charger(selectedPP, true)}
                disabled={refreshing || loading}
                style={{ marginLeft: 16, whiteSpace: "nowrap" }}
              >
                {refreshing ? "Actualisation..." : "Actualiser"}
              </button>
            </div>
          </div>

          {/* Filtres et vues */}
          <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap", alignItems: "center" }}>
            {VUES.map(({ key, label }) => {
              const disabled =
                ((key === "evaluation" || key === "tout") && evals.length === 0) ||
                (key === "actions" && actions.length === 0);
              return (
                <button
                  key={key}
                  className={`btn btn-sm ${vue === key ? "btn-primary" : "btn-outline"}`}
                  onClick={() => !disabled && setVue(key)}
                  disabled={disabled}
                >
                  {label}
                </button>
              );
            })}
            <select value={filterOp} onChange={(e) => setFilterOp(e.target.value)} style={{ minWidth: 200 }}>
              <option value="">Toutes les operations</option>
              {operations.map((op) => <option key={op} value={op}>{op}</option>)}
            </select>
            <select value={filterNiv} onChange={(e) => setFilterNiv(e.target.value)}>
              <option value="">Tous les niveaux</option>
              {["Rouge", "Orange", "Jaune", "Vert"].map((n) => <option key={n}>{n}</option>)}
            </select>
            <span style={{ fontSize: 12, color: "var(--text-light)" }}>
              {filtered.length} ligne(s)
            </span>
            <button className="btn btn-outline btn-sm" onClick={exportCSV} style={{ marginLeft: "auto" }}>
              Export CSV
            </button>
          </div>

          {loading ? (
            <div style={{ padding: 30, textAlign: "center", color: "var(--text-light)" }}>
              <span className="spinner" /> Chargement...
            </div>
          ) : (
            <div className="table-wrap">
              <div className="table-header">
                <span className="table-title">
                  AMDEC Processus — {selectedPP.nom_produit}
                  {showEval   && <span style={{ fontSize: 11, fontWeight: 400, marginLeft: 8, color: "#d35400" }}>+ Agent 3</span>}
                  {showAction && <span style={{ fontSize: 11, fontWeight: 400, marginLeft: 4, color: "#1e8449" }}>+ Agent 4</span>}
                </span>
              </div>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      {["N", "Operation", "Mode defaillance", "Type", "Categ.", "CTQ", "Effets", "Causes 6M"].map((h) => (
                        <th key={h} style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, whiteSpace: "nowrap" }}>{h}</th>
                      ))}
                      <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, textAlign: "center" }}>F</th>
                      <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, textAlign: "center" }}>G</th>
                      <th style={{ backgroundColor: "#243554", color: "white", fontSize: 10, textAlign: "center", fontWeight: 700 }}>C=FxG</th>
                      <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Niveau</th>
                      {showEval && (
                        <>
                          <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, textAlign: "center", borderLeft: "2px solid #d35400" }}>Risque Brut</th>
                          <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, textAlign: "center" }}>Risque Resid.</th>
                          <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Statut Priorite</th>
                        </>
                      )}
                      {showAction && (
                        <>
                          <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, borderLeft: "2px solid #1e8449" }}>Action A4</th>
                          <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Type</th>
                          <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Resp.</th>
                          <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, textAlign: "center" }}>Avanc.</th>
                        </>
                      )}
                      <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, textAlign: "center" }}>F'</th>
                      <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, textAlign: "center" }}>G'</th>
                      <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10, textAlign: "center" }}>C'</th>
                      <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Validation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.length === 0 ? (
                      <tr>
                        <td colSpan={24} className="no-data">
                          {modes.length === 0
                            ? "Lancez l'Agent 2 pour ce produit"
                            : "Aucun resultat avec ces filtres"}
                        </td>
                      </tr>
                    ) : (
                      filtered.map((l, i) => {
                        let ep = "", ec = "";
                        try {
                          const ef = JSON.parse(l.effets || "{}");
                          ep = ef.produit || "";
                          ec = ef.client  || "";
                        } catch {}
                        const causes = [
                          l.cause_machine     && `Machine: ${l.cause_machine.substring(0, 25)}`,
                          l.cause_methode     && `Meth: ${l.cause_methode.substring(0, 25)}`,
                          l.cause_main_oeuvre && `MO: ${l.cause_main_oeuvre.substring(0, 25)}`,
                        ].filter(Boolean);
                        let acs = [];
                        try { acs = JSON.parse(l.actions_correctives || "[]"); } catch {}
                        const isExp = expanded === l.id;

                        return (
                          <React.Fragment key={l.id || i}>
                            <tr
                              onClick={() => setExpanded(isExp ? null : l.id)}
                              style={{ cursor: "pointer", background: isExp ? "#f0f4ff" : (i % 2 === 0 ? "white" : "#fafbfc") }}
                            >
                              {/* NUMEROTATION SEQUENTIELLE : toujours i+1, jamais operation_numero */}
                              <td style={{ color: "#7f8c8d", fontFamily: "monospace", fontSize: 11, textAlign: "center" }}>
                                {i + 1}
                              </td>
                              <td style={{ maxWidth: 120 }}>
                                <small style={{ color: "#1a2e3b" }}><strong>{l.operation}</strong></small>
                              </td>
                              <td style={{ maxWidth: 160 }}>
                                <small style={{ color: "#1a2e3b" }}>{l.mode_defaillance}</small>
                              </td>
                              <td>
                                <span className="badge badge-blue" style={{ fontSize: 9 }}>
                                  {l.type_defaillance || "—"}
                                </span>
                              </td>
                              <td>
                                <span
                                  className={`badge ${l.categorie_defaillance === "Critique" ? "badge-red" : l.categorie_defaillance === "Majeure" ? "badge-orange" : "badge-gray"}`}
                                  style={{ fontSize: 9 }}
                                >
                                  {l.categorie_defaillance || "—"}
                                </span>
                              </td>
                              <td><small style={{ color: "#1a5276" }}>{l.ctq || "—"}</small></td>
                              <td style={{ maxWidth: 130 }}>
                                <small>
                                  {ep && <div style={{ color: "#1a2e3b" }}>{ep.substring(0, 40)}</div>}
                                  {ec && <div style={{ color: "#555" }}>{ec.substring(0, 40)}</div>}
                                </small>
                              </td>
                              <td style={{ maxWidth: 140 }}>
                                <small style={{ color: "#1a2e3b" }}>
                                  {causes.slice(0, 2).map((c, j) => <div key={j}>- {c}</div>)}
                                </small>
                              </td>
                              <td style={{ textAlign: "center", fontWeight: 700, color: "#1a2e3b" }}>{l.frequence || "—"}</td>
                              <td style={{ textAlign: "center", fontWeight: 700, color: "#1a2e3b" }}>{l.gravite || "—"}</td>
                              <td style={{ textAlign: "center", fontWeight: 700, color: nC(l.niveau_criticite), background: nB(l.niveau_criticite) }}>
                                {l.criticite || "—"}
                              </td>
                              <td>
                                <span style={{ padding: "2px 5px", borderRadius: 3, fontSize: 9, fontWeight: 600, background: nB(l.niveau_criticite), color: nC(l.niveau_criticite) }}>
                                  {l.niveau_criticite || "—"}
                                </span>
                              </td>

                              {showEval && (
                                <>
                                  <td style={{ textAlign: "center", fontWeight: 700, color: l.eval ? nC(l.eval.niveau_risque_brut) : "#aaa" }}>
                                    {l.eval?.risque_brut ?? "—"}
                                  </td>
                                  <td style={{ textAlign: "center", fontWeight: 700, color: l.eval ? nC(l.eval.niveau_risque_residuel) : "#aaa" }}>
                                    {l.eval?.risque_residuel ?? "—"}
                                  </td>
                                  <td>
                                    {l.eval?.statut_priorite ? (
                                      <span style={{ padding: "2px 5px", borderRadius: 3, fontSize: 9, fontWeight: 600, background: (STATUT_COLOR[l.eval.statut_priorite] || "#666") + "22", color: STATUT_COLOR[l.eval.statut_priorite] || "#666" }}>
                                        {statutLabel(l.eval.statut_priorite)}
                                      </span>
                                    ) : <span style={{ color: "#aaa", fontSize: 10 }}>—</span>}
                                  </td>
                                </>
                              )}

                              {showAction && (
                                <>
                                  <td style={{ maxWidth: 140 }}>
                                    <small style={{ color: "#1a2e3b" }}>{l.action?.description_action?.substring(0, 45) || "—"}</small>
                                  </td>
                                  <td>
                                    {l.action?.type_action && (
                                      <span className={`badge ${l.action.type_action === "Preventive" || l.action.type_action === "Preventive" ? "badge-green" : l.action.type_action === "Corrective" ? "badge-orange" : "badge-blue"}`} style={{ fontSize: 9 }}>
                                        {l.action.type_action}
                                      </span>
                                    )}
                                  </td>
                                  <td><small style={{ color: "#1a2e3b" }}>{l.action?.responsable || "—"}</small></td>
                                  <td style={{ textAlign: "center" }}>
                                    {l.action ? (
                                      <div style={{ display: "flex", alignItems: "center", gap: 4, minWidth: 55 }}>
                                        <div style={{ flex: 1, height: 5, background: "var(--border)", borderRadius: 3 }}>
                                          <div style={{ height: "100%", width: `${l.action.avancement || 0}%`, background: (l.action.avancement || 0) >= 100 ? "#27ae60" : "#2471a3", borderRadius: 3 }} />
                                        </div>
                                        <span style={{ fontSize: 9, fontWeight: 600, color: "#1a2e3b" }}>{l.action.avancement || 0}%</span>
                                      </div>
                                    ) : "—"}
                                  </td>
                                </>
                              )}

                              <td style={{ textAlign: "center", color: "#1a2e3b" }}>{l.frequence_residuelle || "—"}</td>
                              <td style={{ textAlign: "center", color: "#1a2e3b" }}>{l.gravite_residuelle || "—"}</td>
                              <td style={{ textAlign: "center", fontWeight: 700, color: "#1a2e3b" }}>{l.criticite_residuelle || "—"}</td>
                              <td onClick={(e) => e.stopPropagation()}>
                                {l.statut_validation === "valide" ? (
                                  <span className="badge badge-green" style={{ fontSize: 9 }}>Valide</span>
                                ) : (
                                  <button
                                    className="btn btn-sm"
                                    style={{ background: "#fef9e7", color: "#b7950b", border: "1px solid #f1c40f", padding: "2px 6px", fontSize: 9 }}
                                    onClick={() => validerMode(l.id)}
                                  >
                                    A valider
                                  </button>
                                )}
                              </td>
                            </tr>

                            {/* Ligne de detail etendu */}
                            {isExp && (
                              <tr>
                                <td colSpan={24} style={{ background: "#f0f4ff", padding: 14 }}>
                                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 14, fontSize: 12 }}>
                                    {/* Causes 6M */}
                                    <div>
                                      <div style={{ fontWeight: 600, marginBottom: 6, color: "#1a2e3b" }}>Causes 6M completes</div>
                                      {[
                                        ["Main d'oeuvre", l.cause_main_oeuvre],
                                        ["Machine",       l.cause_machine],
                                        ["Methode",       l.cause_methode],
                                        ["Matiere",       l.cause_matiere],
                                        ["Milieu",        l.cause_milieu],
                                        ["Mesure",        l.cause_mesure],
                                      ].filter(([, v]) => v).map(([label, val]) => (
                                        <div key={label} style={{ marginBottom: 4, padding: "3px 6px", background: "white", borderRadius: 3, border: "0.5px solid var(--border)", color: "#1a2e3b" }}>
                                          <strong>{label}:</strong> {val}
                                        </div>
                                      ))}
                                    </div>
                                    {/* Effets + Evaluation A3 */}
                                    <div>
                                      <div style={{ fontWeight: 600, marginBottom: 6, color: "#1a2e3b" }}>Effets + Evaluation A3</div>
                                      {[["Produit", ep], ["Client", ec]].filter(([, v]) => v).map(([label, val]) => (
                                        <div key={label} style={{ marginBottom: 4, padding: "3px 6px", background: "white", borderRadius: 3, border: "0.5px solid var(--border)", color: "#1a2e3b" }}>
                                          <strong>{label}:</strong> {val}
                                        </div>
                                      ))}
                                      {l.eval && (
                                        <div style={{ marginTop: 6, padding: "5px 8px", background: "#fff3cd", borderRadius: 4, fontSize: 11, color: "#7d6608" }}>
                                          <strong>Justification A3:</strong> {l.eval.justification_priorite}
                                        </div>
                                      )}
                                      {l.eval && (
                                        <div style={{ marginTop: 4, fontSize: 11, color: "#1a2e3b" }}>
                                          <strong>Methode:</strong> {l.eval.methode_calcul} |{" "}
                                          <strong>Brut:</strong>{" "}
                                          <span style={{ color: nC(l.eval.niveau_risque_brut), fontWeight: 700 }}>{l.eval.risque_brut}</span>
                                          {" -> "}
                                          <strong>Resid.:</strong>{" "}
                                          <span style={{ color: nC(l.eval.niveau_risque_residuel), fontWeight: 700 }}>{l.eval.risque_residuel}</span>
                                        </div>
                                      )}
                                    </div>
                                    {/* Controles + Plan A4 */}
                                    <div>
                                      <div style={{ fontWeight: 600, marginBottom: 6, color: "#1a2e3b" }}>Controles + Plan A4</div>
                                      {l.controles_detection && (
                                        <div style={{ marginBottom: 4, padding: "3px 6px", background: "white", borderRadius: 3, border: "0.5px solid var(--border)", color: "#1a2e3b" }}>
                                          <strong>Detection:</strong> {l.controles_detection}
                                        </div>
                                      )}
                                      {acs.slice(0, 3).map((a, j) => (
                                        <div key={j} style={{ marginBottom: 3, padding: "3px 6px", background: "#d5f5e3", borderRadius: 3, color: "#1e8449" }}>
                                          - {a}
                                        </div>
                                      ))}
                                      {l.action && (
                                        <div style={{ marginTop: 6, padding: "6px 8px", background: "#d6eaf8", borderRadius: 4, fontSize: 11, color: "#1a5276" }}>
                                          <strong>Plan A4:</strong> {l.action.description_action}<br />
                                          <strong>Responsable:</strong> {l.action.responsable} | <strong>Echeance:</strong> {l.action.echeance}<br />
                                          <strong>Statut:</strong> {l.action.statut} ({l.action.avancement}%)
                                          {l.action.risque_residuel_apres && (
                                            <>
                                              <br /><strong>Risque apres action:</strong>{" "}
                                              <span style={{ color: nC(l.action.niveau_apres_action), fontWeight: 700 }}>
                                                {l.action.risque_residuel_apres} ({l.action.niveau_apres_action})
                                              </span>
                                            </>
                                          )}
                                        </div>
                                      )}
                                    </div>
                                  </div>
                                </td>
                              </tr>
                            )}
                          </React.Fragment>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
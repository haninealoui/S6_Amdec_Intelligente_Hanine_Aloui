import React, { useState, useEffect } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

const NC = { Rouge:"#c0392b", Orange:"#d35400", Jaune:"#d4ac0d", Vert:"#1e8449" };
const NB = { Rouge:"#fde8e8", Orange:"#fdebd0", Jaune:"#fef9e7", Vert:"#e8f8f0" };
const niveauColor = n => NC[n] || "#666";
const niveauBg    = n => NB[n] || "#f5f5f5";

const STATUT_COLOR = {
  "À traiter immédiatement": "#c0392b",
  "À traiter planifié":      "#d35400",
  "À surveiller":            "#d4ac0d",
  "Acceptable (justifié)":   "#1e8449",
};

export default function AmdecTable() {
  const [modeles,   setModeles]   = useState([]);
  const [selectedPP,setSelectedPP]= useState(null);
  const [modes,     setModes]     = useState([]);
  const [evals,     setEvals]     = useState([]);
  const [expanded,  setExpanded]  = useState(null);
  const [loading,   setLoading]   = useState(false);
  const [filterOp,  setFilterOp]  = useState("");
  const [filterNiv, setFilterNiv] = useState("");

  useEffect(() => {
    fetch(`${API}/api/agent1/`).then(r => r.json()).then(setModeles).catch(() => {});
  }, []);

  const chargerProduit = async (pp) => {
    setSelectedPP(pp);
    setLoading(true);
    setModes([]); setEvals([]);
    try {
      const [m, e] = await Promise.all([
        fetch(`${API}/api/agent2/par-produit/${pp.id}`).then(r => r.json()).catch(() => []),
        fetch(`${API}/api/agent3/par-produit/${pp.id}`).then(r => r.json()).catch(() => []),
      ]);
      setModes(m);
      setEvals(e);
    } catch {}
    setLoading(false);
  };

  // Fusionner modes + évaluations
  const lignes = modes.map(m => {
    const ev = evals.find(e => e.mode_defaillance === m.mode_defaillance && e.operation === m.operation);
    return { ...m, eval: ev || null };
  });

  const operations = [...new Set(lignes.map(l => l.operation))];
  const filtered = lignes
    .filter(l => !filterOp  || l.operation === filterOp)
    .filter(l => !filterNiv || l.niveau_criticite === filterNiv);

  const exportCSV = () => {
    const headers = ["Opération","Mode défaillance","Type","Catégorie","CTQ","Effets","Causes 6M",
                     "F","G","C=F×G","Niveau","F résid.","G résid.","C' résid.",
                     "G(Agent3)","Ob","Db","Risque Brut","Or","Dr","Risque Résid.","Statut priorité",
                     "Contrôles","Actions correctives"];
    const rows = filtered.map(l => {
      let effets = "";
      try { const e = JSON.parse(l.effets||"{}"); effets = [e.produit,e.client,e.entreprise].filter(Boolean).join(" | "); } catch {}
      const causes = [l.cause_machine,l.cause_methode,l.cause_main_oeuvre].filter(Boolean).join(" | ");
      return [
        l.operation, l.mode_defaillance, l.type_defaillance, l.categorie_defaillance, l.ctq,
        effets, causes, l.frequence, l.gravite, l.criticite, l.niveau_criticite,
        l.frequence_residuelle, l.gravite_residuelle, l.criticite_residuelle,
        l.eval?.gravite, l.eval?.occurrence_brut, l.eval?.detection_brut, l.eval?.risque_brut,
        l.eval?.occurrence_residuel, l.eval?.detection_residuel, l.eval?.risque_residuel,
        l.eval?.statut_priorite, l.controles_detection,
        (() => { try { return JSON.parse(l.actions_correctives||"[]").join(" | "); } catch { return ""; } })(),
      ].map(v => `"${String(v ?? "").replace(/"/g,'""')}"`).join(",");
    });
    const csv = [headers.join(","), ...rows].join("\n");
    const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = `AMDEC_${selectedPP?.nom_produit || "export"}.csv`;
    a.click(); URL.revokeObjectURL(url);
  };

  return (
    <div>
      <div className="page-title">Tableau AMDEC Processus</div>

      {/* Sélection produit */}
      <div className="panel" style={{ marginBottom: 12 }}>
        <div style={{ fontSize: 13, fontWeight: 500, marginBottom: 10 }}>Sélectionner le produit / process</div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {modeles.length === 0 && (
            <div style={{ color: "var(--text-light)", fontSize: 13 }}>
              Aucun produit. Lancez l'Agent 1 pour commencer.
            </div>
          )}
          {modeles.map(pp => (
            <button key={pp.id}
              className={`btn btn-sm ${selectedPP?.id === pp.id ? "btn-primary" : "btn-outline"}`}
              onClick={() => chargerProduit(pp)}>
              #{pp.id} — {pp.nom_produit}
            </button>
          ))}
        </div>
      </div>

      {selectedPP && (
        <>
          {/* En-tête comme l'Excel */}
          <div className="panel" style={{ marginBottom: 12, padding: "12px 16px" }}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, fontSize: 12 }}>
              <div><strong>Produit :</strong> {selectedPP.nom_produit}</div>
              <div><strong>Famille :</strong> {selectedPP.famille || "—"}</div>
              <div><strong>Source :</strong> {selectedPP.source || "—"}</div>
              <div><strong>Modes analysés :</strong> {modes.length}</div>
              <div><strong>Évaluations Agent 3 :</strong> {evals.length}</div>
              <div><strong>Date :</strong> {new Date().toLocaleDateString("fr-FR")}</div>
            </div>
          </div>

          {/* Filtres */}
          <div style={{ display: "flex", gap: 10, marginBottom: 12, alignItems: "center", flexWrap: "wrap" }}>
            <select value={filterOp} onChange={e => setFilterOp(e.target.value)} style={{ minWidth: 200 }}>
              <option value="">Toutes les opérations</option>
              {operations.map(op => <option key={op} value={op}>{op}</option>)}
            </select>
            <select value={filterNiv} onChange={e => setFilterNiv(e.target.value)}>
              <option value="">Tous les niveaux</option>
              {["Rouge","Orange","Jaune","Vert"].map(n => <option key={n} value={n}>{n}</option>)}
            </select>
            <span style={{ fontSize: 12, color: "var(--text-light)" }}>{filtered.length} ligne(s)</span>
            <button className="btn btn-outline btn-sm" onClick={exportCSV} style={{ marginLeft: "auto" }}>
              Export CSV
            </button>
          </div>

          {loading ? (
            <div style={{ padding: 30, textAlign: "center", color: "var(--text-light)" }}>
              <span className="spinner" />  Chargement...
            </div>
          ) : (
            <div className="table-wrap">
              <div className="table-header">
                <span className="table-title">
                  AMDEC Processus — {selectedPP.nom_produit}
                  {evals.length > 0 && <span style={{ fontSize: 11, fontWeight: 400, marginLeft: 8, color: "var(--text-light)" }}>(avec évaluation Agent 3)</span>}
                </span>
              </div>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr style={{ background: "#1a2e4a", color: "white" }}>
                      <th style={{ color:"white" }}>N°</th>
                      <th style={{ color:"white" }}>Opération</th>
                      <th style={{ color:"white" }}>Mode de défaillance</th>
                      <th style={{ color:"white" }}>Type</th>
                      <th style={{ color:"white" }}>Catégorie</th>
                      <th style={{ color:"white" }}>CTQ</th>
                      <th style={{ color:"white" }}>Effets potentiels</th>
                      <th style={{ color:"white" }}>Cause(s) racine(s)</th>
                      <th style={{ color:"white", textAlign:"center" }}>F</th>
                      <th style={{ color:"white", textAlign:"center" }}>G</th>
                      <th style={{ color:"white", textAlign:"center" }}>C=F×G</th>
                      <th style={{ color:"white" }}>Niveau</th>
                      {evals.length > 0 && <>
                        <th style={{ color:"white", textAlign:"center" }}>Risque Brut</th>
                        <th style={{ color:"white", textAlign:"center" }}>Risque Résid.</th>
                        <th style={{ color:"white" }}>Statut Priorité</th>
                      </>}
                      <th style={{ color:"white" }}>Actions correctives</th>
                      <th style={{ color:"white", textAlign:"center" }}>F'</th>
                      <th style={{ color:"white", textAlign:"center" }}>G'</th>
                      <th style={{ color:"white", textAlign:"center" }}>C'</th>
                      <th style={{ color:"white" }}>Statut</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.length === 0 ? (
                      <tr><td colSpan={20} className="no-data">
                        {modes.length === 0
                          ? "Lancez l'Agent 2 pour ce produit pour voir l'AMDEC"
                          : "Aucun résultat avec ces filtres"}
                      </td></tr>
                    ) : filtered.map((l, i) => {
                      let effetProduit = "", effetClient = "";
                      try {
                        const ef = JSON.parse(l.effets || "{}");
                        effetProduit = ef.produit || "";
                        effetClient  = ef.client  || "";
                      } catch {}
                      const causes6m = [
                        l.cause_machine     && `Machine: ${l.cause_machine}`,
                        l.cause_methode     && `Méthode: ${l.cause_methode}`,
                        l.cause_main_oeuvre && `MO: ${l.cause_main_oeuvre}`,
                        l.cause_matiere     && `Matière: ${l.cause_matiere}`,
                        l.cause_milieu      && `Milieu: ${l.cause_milieu}`,
                        l.cause_mesure      && `Mesure: ${l.cause_mesure}`,
                      ].filter(Boolean);

                      let actions = [];
                      try { actions = JSON.parse(l.actions_correctives || "[]"); } catch {}

                      const isExp = expanded === l.id;

                      return (
                        <React.Fragment key={l.id || i}>
                          <tr onClick={() => setExpanded(isExp ? null : l.id)}
                            style={{ cursor: "pointer", background: isExp ? "#f0f4ff" : undefined }}>
                            <td style={{ fontFamily: "monospace", fontSize: 11 }}>{l.operation_numero || i+1}</td>
                            <td style={{ maxWidth: 150 }}><small><strong>{l.operation}</strong></small></td>
                            <td style={{ maxWidth: 180 }}><small>{l.mode_defaillance}</small></td>
                            <td><span className="badge badge-blue" style={{ fontSize: 10 }}>{l.type_defaillance || "—"}</span></td>
                            <td>
                              <span className={`badge ${l.categorie_defaillance === "Critique" ? "badge-red" : l.categorie_defaillance === "Majeure" ? "badge-orange" : "badge-gray"}`}
                                style={{ fontSize: 10 }}>
                                {l.categorie_defaillance || "—"}
                              </span>
                            </td>
                            <td><small style={{ color: "#1a5276" }}>{l.ctq || "—"}</small></td>
                            <td style={{ maxWidth: 160 }}>
                              <small>
                                {effetProduit && <div>📦 {effetProduit.substring(0, 50)}</div>}
                                {effetClient  && <div>👥 {effetClient.substring(0, 50)}</div>}
                              </small>
                            </td>
                            <td style={{ maxWidth: 160 }}>
                              <small>{causes6m.slice(0, 2).map((c, j) => <div key={j}>• {c.substring(0, 50)}</div>)}</small>
                            </td>
                            <td style={{ textAlign:"center", fontWeight:700 }}>{l.frequence || "—"}</td>
                            <td style={{ textAlign:"center", fontWeight:700 }}>{l.gravite || "—"}</td>
                            <td style={{ textAlign:"center", fontWeight:700,
                              color: niveauColor(l.niveau_criticite),
                              background: niveauBg(l.niveau_criticite) }}>
                              {l.criticite || "—"}
                            </td>
                            <td>
                              <span style={{ padding:"2px 6px", borderRadius:3, fontSize:10, fontWeight:600,
                                background:niveauBg(l.niveau_criticite), color:niveauColor(l.niveau_criticite) }}>
                                {l.niveau_criticite || "—"}
                              </span>
                            </td>
                            {evals.length > 0 && <>
                              <td style={{ textAlign:"center", fontWeight:700,
                                color: l.eval ? niveauColor(l.eval.niveau_risque_brut) : "var(--text-light)" }}>
                                {l.eval?.risque_brut || "—"}
                              </td>
                              <td style={{ textAlign:"center", fontWeight:700,
                                color: l.eval ? niveauColor(l.eval.niveau_risque_residuel) : "var(--text-light)" }}>
                                {l.eval?.risque_residuel || "—"}
                              </td>
                              <td>
                                {l.eval?.statut_priorite ? (
                                  <span style={{ padding:"2px 6px", borderRadius:3, fontSize:9, fontWeight:600,
                                    background:(STATUT_COLOR[l.eval.statut_priorite]||"#1e8449")+"22",
                                    color: STATUT_COLOR[l.eval.statut_priorite]||"#1e8449" }}>
                                    {l.eval.statut_priorite}
                                  </span>
                                ) : <span style={{ color:"var(--text-light)", fontSize:10 }}>—</span>}
                              </td>
                            </>}
                            <td style={{ maxWidth: 160 }}>
                              <small>{actions.slice(0, 2).map((a, j) => <div key={j}>• {a.substring(0, 50)}</div>)}</small>
                            </td>
                            <td style={{ textAlign:"center" }}>{l.frequence_residuelle || "—"}</td>
                            <td style={{ textAlign:"center" }}>{l.gravite_residuelle || "—"}</td>
                            <td style={{ textAlign:"center", fontWeight:700 }}>{l.criticite_residuelle || "—"}</td>
                            <td>
                              <span className={`badge ${l.statut_validation === "validé" ? "badge-green" : "badge-orange"}`}
                                style={{ fontSize: 10 }}>
                                {l.statut_validation === "validé" ? "Validé" : "À valider"}
                              </span>
                            </td>
                          </tr>

                          {isExp && (
                            <tr>
                              <td colSpan={20} style={{ background: "#f0f4ff", padding: 14 }}>
                                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 14, fontSize: 12 }}>
                                  <div>
                                    <div style={{ fontWeight: 600, marginBottom: 6 }}>Causes 6M complètes</div>
                                    {[
                                      ["Main d'œuvre", l.cause_main_oeuvre],
                                      ["Machine",      l.cause_machine],
                                      ["Méthode",      l.cause_methode],
                                      ["Matière",      l.cause_matiere],
                                      ["Milieu",       l.cause_milieu],
                                      ["Mesure",       l.cause_mesure],
                                    ].filter(([,v])=>v).map(([label,val]) => (
                                      <div key={label} style={{ marginBottom:4, padding:"3px 6px", background:"white", borderRadius:3, border:"0.5px solid var(--border)" }}>
                                        <strong>{label} :</strong> {val}
                                      </div>
                                    ))}
                                  </div>
                                  <div>
                                    <div style={{ fontWeight: 600, marginBottom: 6 }}>Effets complets</div>
                                    {[
                                      ["Produit",    (() => { try { return JSON.parse(l.effets||"{}").produit; } catch { return ""; } })()],
                                      ["Client",     (() => { try { return JSON.parse(l.effets||"{}").client; } catch { return ""; } })()],
                                      ["Entreprise", (() => { try { return JSON.parse(l.effets||"{}").entreprise; } catch { return ""; } })()],
                                      ["Conformité", (() => { try { return JSON.parse(l.effets||"{}").conformite; } catch { return ""; } })()],
                                    ].filter(([,v])=>v).map(([label,val]) => (
                                      <div key={label} style={{ marginBottom:4, padding:"3px 6px", background:"white", borderRadius:3, border:"0.5px solid var(--border)" }}>
                                        <strong>{label} :</strong> {val}
                                      </div>
                                    ))}
                                    <div style={{ marginTop: 6 }}>
                                      <strong>Contrôles :</strong> {l.controles_detection || "—"}
                                      <br /><strong>Couverture :</strong>{" "}
                                      <span className={`badge ${l.couverture_controle==="OK"?"badge-green":l.couverture_controle==="partielle"?"badge-orange":"badge-red"}`}
                                        style={{ fontSize: 10 }}>{l.couverture_controle || "absente"}</span>
                                    </div>
                                  </div>
                                  <div>
                                    <div style={{ fontWeight: 600, marginBottom: 6 }}>Actions correctives / préventives</div>
                                    {actions.map((a, j) => (
                                      <div key={j} style={{ marginBottom:4, padding:"3px 6px", background:"white", borderRadius:3, border:"0.5px solid #1e8449" }}>
                                        ✓ {a}
                                      </div>
                                    ))}
                                    {l.responsable_action && (
                                      <div style={{ marginTop: 6, fontSize: 11, color: "var(--text-light)" }}>
                                        Responsable : {l.responsable_action}
                                        {l.delai_action && ` | Délai : ${l.delai_action}`}
                                      </div>
                                    )}
                                    {l.eval && (
                                      <div style={{ marginTop: 8, padding: "6px 8px", background: "#fff3cd", borderRadius: 4 }}>
                                        <strong>Agent 3 :</strong> {l.eval.justification_priorite || "—"}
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
          )}
        </>
      )}
    </div>
  );
}

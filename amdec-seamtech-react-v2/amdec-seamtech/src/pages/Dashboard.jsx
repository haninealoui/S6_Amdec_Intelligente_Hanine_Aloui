import React, { useState, useEffect, useCallback } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

const NC = { Rouge:"#c0392b", Orange:"#d35400", Jaune:"#d4ac0d", Vert:"#1e8449" };
const NB = { Rouge:"#fde8e8", Orange:"#fdebd0", Jaune:"#fef9e7", Vert:"#e8f8f0" };
const niveauColor = n => NC[n] || "#666";
const niveauBg    = n => NB[n] || "#f5f5f5";

function KpiCard({ label, value, sub, color, onClick }) {
  return (
    <div className="card" onClick={onClick}
      style={{ cursor: onClick ? "pointer" : "default" }}
      onMouseEnter={e => onClick && (e.currentTarget.style.boxShadow = "0 2px 10px rgba(0,0,0,0.1)")}
      onMouseLeave={e => (e.currentTarget.style.boxShadow = "")}>
      <div className="card-label">{label}</div>
      <div className={`card-value ${color}`}>{value ?? "—"}</div>
      {sub && <div style={{ fontSize: 10, color: "var(--text-light)", marginTop: 2 }}>{sub}</div>}
    </div>
  );
}

export default function Dashboard({ onNavigate }) {
  const [modeles,    setModeles]    = useState([]);
  const [modes,      setModes]      = useState([]);
  const [evals,      setEvals]      = useState([]);
  const [synthese,   setSynthese]   = useState([]);
  const [selectedPP, setSelectedPP] = useState(null);
  const [loading,    setLoading]    = useState(true);

  const charger = useCallback(async () => {
    setLoading(true);
    const [m, md, ev, syn] = await Promise.all([
      fetch(`${API}/api/agent1/`).then(r => r.json()).catch(() => []),
      fetch(`${API}/api/agent2/`).then(r => r.json()).catch(() => []),
      fetch(`${API}/api/agent3/`).then(r => r.json()).catch(() => []),
      fetch(`${API}/api/agent2/dashboard-synthese`).then(r => r.json()).catch(() => []),
    ]);
    setModeles(m);
    setModes(md);
    setEvals(ev);
    setSynthese(syn);
    setLoading(false);
  }, []);

  useEffect(() => { charger(); }, [charger]);

  const modesFiltres = selectedPP ? modes.filter(m => m.produit_process_id === selectedPP.id) : modes;
  const evalsFiltres = selectedPP ? evals.filter(e => e.produit_process_id === selectedPP.id) : evals;
  const synFiltres   = selectedPP ? synthese.filter(s => s.produit === selectedPP.nom_produit) : synthese;

  // KPIs globaux
  const totalModes   = modesFiltres.length;
  const totalEvals   = evalsFiltres.length;
  const nbRouge      = modesFiltres.filter(m => m.niveau_criticite === "Rouge").length;
  const nbOrange     = modesFiltres.filter(m => m.niveau_criticite === "Orange").length;
  const nbImmediatement = evalsFiltres.filter(e => e.statut_priorite === "À traiter immédiatement").length;
  const nbPlanifie   = evalsFiltres.filter(e => e.statut_priorite === "À traiter planifié").length;
  const nbSansCtrl   = modesFiltres.filter(m => m.couverture_controle === "absente").length;
  const critMax      = modesFiltres.length ? Math.max(...modesFiltres.map(m => m.criticite || 0)) : 0;
  const residuelMax  = evalsFiltres.length ? Math.max(...evalsFiltres.map(e => e.risque_residuel || 0)) : 0;

  if (loading) return <div style={{ padding: 40, color: "var(--text-light)" }}>Chargement...</div>;

  return (
    <div>
      <div className="page-title">Vue d'ensemble — AMDEC Produit / Process</div>

      {/* Filtre par produit */}
      <div style={{ display: "flex", gap: 8, marginBottom: 16, flexWrap: "wrap", alignItems: "center" }}>
        <span style={{ fontSize: 12, color: "var(--text-light)", fontWeight: 500 }}>Produit :</span>
        <button
          className={`btn btn-sm ${!selectedPP ? "btn-primary" : "btn-outline"}`}
          onClick={() => setSelectedPP(null)}>
          Tous ({modeles.length})
        </button>
        {modeles.map(pp => (
          <button key={pp.id}
            className={`btn btn-sm ${selectedPP?.id === pp.id ? "btn-primary" : "btn-outline"}`}
            onClick={() => setSelectedPP(pp)}>
            {pp.nom_produit}
          </button>
        ))}
      </div>

      {/* Section vide — invite à commencer */}
      {modeles.length === 0 && (
        <div className="panel" style={{ textAlign: "center", padding: 40 }}>
          <div style={{ fontSize: 32, marginBottom: 12 }}>🚀</div>
          <div style={{ fontSize: 15, fontWeight: 500, marginBottom: 8 }}>Bienvenue sur AMDEC Intelligent</div>
          <div style={{ fontSize: 13, color: "var(--text-light)", marginBottom: 16 }}>
            Commencez par modéliser un produit/process avec l'Agent 1
          </div>
          <button className="btn btn-primary" onClick={() => onNavigate && onNavigate("agent1")}>
            Lancer l'Agent 1
          </button>
        </div>
      )}

      {/* KPIs globaux — 2 rangées */}
      {modeles.length > 0 && (
        <>
          {/* Rangée 1 — Agents */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 12, marginBottom: 12 }}>
            <KpiCard label="Produits modélisés (Agent 1)" value={modeles.length} color="blue"
              sub="Cliquez pour aller à l'Agent 1"
              onClick={() => onNavigate && onNavigate("agent1")} />
            <KpiCard label="Modes de défaillance (Agent 2)" value={totalModes} color="blue"
              sub="Cliquez pour voir l'Agent 2"
              onClick={() => onNavigate && onNavigate("agent2")} />
            <KpiCard label="Évaluations risques (Agent 3)" value={totalEvals} color="blue"
              sub={totalEvals === 0 ? "Agent 3 non lancé" : "Cliquez pour voir"}
              onClick={() => onNavigate && onNavigate("agent3")} />
            <KpiCard label="Sans contrôle détectif" value={nbSansCtrl} color="red"
              sub="Trous de couverture identifiés" />
          </div>

          {/* Rangée 2 — Risques */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 12, marginBottom: 16 }}>
            <KpiCard label="Rouge — C > 50" value={nbRouge} color="red"
              sub="Criticité initiale" />
            <KpiCard label="Orange — C 31-50" value={nbOrange} color="orange"
              sub="Criticité initiale" />
            <KpiCard label="À traiter immédiatement" value={nbImmediatement} color="red"
              sub="Risque résiduel Agent 3" />
            <KpiCard label="À traiter planifié" value={nbPlanifie} color="orange"
              sub="Risque résiduel Agent 3" />
            <KpiCard label="Risque résiduel max" value={residuelMax || critMax || "—"} color="orange"
              sub={residuelMax > 0 ? "Agent 3" : "Agent 2 (C initial)"} />
          </div>
        </>
      )}

      {/* Tableau synthèse par opération */}
      {synFiltres.length > 0 && (
        <div className="table-wrap" style={{ marginBottom: 16 }}>
          <div className="table-header">
            <span className="table-title">
              Synthèse AMDEC par opération
              {selectedPP && ` — ${selectedPP.nom_produit}`}
            </span>
            <button className="btn btn-outline btn-sm" onClick={charger}>↻ Actualiser</button>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>N°</th><th>Produit</th><th>Opération</th>
                  <th>Nb modes</th><th>C initiale max</th><th>C initiale moy.</th>
                  <th style={{ color: "#c0392b" }}>Rouge</th>
                  <th style={{ color: "#d35400" }}>Orange</th>
                  <th>Jaune</th><th>Vert</th>
                  <th>C' résid. max</th><th>C' résid. moy.</th><th>Réduction</th>
                </tr>
              </thead>
              <tbody>
                {synFiltres.map((row, i) => (
                  <tr key={i} onClick={() => onNavigate && onNavigate("agent2")}
                    style={{ cursor: "pointer" }}>
                    <td>{row.operation_numero || i + 1}</td>
                    <td><small>{row.produit}</small></td>
                    <td><strong style={{ fontSize: 12 }}>{row.operation}</strong></td>
                    <td style={{ textAlign: "center" }}>{row.nb_modes}</td>
                    <td style={{ textAlign: "center", fontWeight: 700,
                      color: niveauColor(row.criticite_max > 50 ? "Rouge" : row.criticite_max > 30 ? "Orange" : row.criticite_max > 15 ? "Jaune" : "Vert") }}>
                      {row.criticite_max}
                    </td>
                    <td style={{ textAlign: "center" }}>{row.criticite_moyenne}</td>
                    <td style={{ textAlign: "center" }}>
                      {row.nb_rouge > 0 ? <span className="badge badge-red">{row.nb_rouge}</span> : <span style={{ color: "#ccc" }}>0</span>}
                    </td>
                    <td style={{ textAlign: "center" }}>
                      {row.nb_orange > 0 ? <span className="badge badge-orange">{row.nb_orange}</span> : <span style={{ color: "#ccc" }}>0</span>}
                    </td>
                    <td style={{ textAlign: "center" }}>{row.nb_jaune || 0}</td>
                    <td style={{ textAlign: "center" }}>{row.nb_vert || 0}</td>
                    <td style={{ textAlign: "center" }}>{row.criticite_res_max ?? "—"}</td>
                    <td style={{ textAlign: "center" }}>{row.criticite_res_moy ?? "—"}</td>
                    <td style={{ textAlign: "center", fontWeight: 600, color: "#1e8449" }}>
                      {row.reduction_risque || "—"}
                    </td>
                  </tr>
                ))}
                <tr style={{ background: "var(--bg)", fontWeight: 600, fontSize: 12 }}>
                  <td colSpan={3}>TOTAL / ENSEMBLE DU PROCESSUS</td>
                  <td style={{ textAlign: "center" }}>{synFiltres.reduce((s,r) => s + (r.nb_modes||0), 0)}</td>
                  <td style={{ textAlign: "center" }}>{critMax}</td>
                  <td colSpan={8}></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Top risques résiduels si Agent 3 lancé */}
      {evalsFiltres.length > 0 && (
        <div className="table-wrap">
          <div className="table-header">
            <span className="table-title">Top Risques Résiduels — Priorisation Agent 3</span>
            <button className="btn btn-outline btn-sm" onClick={() => onNavigate && onNavigate("agent3")}>
              Voir tout
            </button>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>#</th><th>Opération</th><th>Mode de défaillance</th>
                  <th>Risque Brut</th><th>Risque Résiduel</th><th>Statut Priorité</th><th>Tendance</th>
                </tr>
              </thead>
              <tbody>
                {evalsFiltres
                  .sort((a, b) => (b.risque_residuel || 0) - (a.risque_residuel || 0))
                  .slice(0, 8)
                  .map((e, i) => (
                    <tr key={e.id || i}>
                      <td>{i + 1}</td>
                      <td><small>{e.operation}</small></td>
                      <td style={{ maxWidth: 200 }}><small><strong>{e.mode_defaillance}</strong></small></td>
                      <td style={{ textAlign: "center", fontWeight: 700, color: niveauColor(e.niveau_risque_brut) }}>
                        {e.risque_brut}
                      </td>
                      <td style={{ textAlign: "center", fontWeight: 700, color: niveauColor(e.niveau_risque_residuel) }}>
                        {e.risque_residuel}
                      </td>
                      <td>
                        <span style={{
                          padding: "2px 8px", borderRadius: 4, fontSize: 10, fontWeight: 600,
                          background: ({ "À traiter immédiatement":"#c0392b","À traiter planifié":"#d35400","À surveiller":"#d4ac0d" }[e.statut_priorite]||"#1e8449") + "22",
                          color: { "À traiter immédiatement":"#c0392b","À traiter planifié":"#d35400","À surveiller":"#d4ac0d" }[e.statut_priorite]||"#1e8449",
                        }}>{e.statut_priorite}</span>
                      </td>
                      <td style={{ fontSize: 11 }}>
                        {e.tendance === "Amélioration" && <span style={{ color:"#1e8449" }}>↘</span>}
                        {e.tendance === "Aggravation"  && <span style={{ color:"#c0392b" }}>↗</span>}
                        {e.tendance === "Stable"       && <span style={{ color:"#666" }}>→</span>}
                        {" "}{e.tendance}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

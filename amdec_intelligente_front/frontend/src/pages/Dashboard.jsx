import React, { useState, useEffect, useCallback } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";
const NC = { Rouge: "#c0392b", Orange: "#d35400", Jaune: "#b7950b", Vert: "#1e8449" };
const NB = { Rouge: "#fde8e8", Orange: "#fdebd0", Jaune: "#fef9e7", Vert: "#e8f8f0" };
const nC = (n) => NC[n] || "#555";
const nB = (n) => NB[n] || "#f5f5f5";

// ── Statuts Agent 3 — compatibilité valeurs internes ET labels affichage
const STATUT_PRIORITE_LABELS = {
  "A_traiter_immediatement": "immédiat",
  "A_traiter_planifie":      "planifié",
  "A_surveiller":            "surveiller",
  "Acceptable":              "acceptable",
  // Anciens enregistrements avec accents
  "À traiter immédiatement": "immédiat",
  "À traiter planifié":      "planifié",
  "À surveiller":            "surveiller",
  "Acceptable (justifié)":   "acceptable",
};

function isStatut(e, type) {
  const s = e?.statut_priorite || "";
  switch (type) {
    case "immediat":
      return s === "A_traiter_immediatement" || s === "À traiter immédiatement";
    case "planifie":
      return s === "A_traiter_planifie" || s === "À traiter planifié";
    case "surveiller":
      return s === "A_surveiller" || s === "À surveiller";
    case "acceptable":
      return s === "Acceptable" || s?.startsWith("Acceptable");
    default:
      return false;
  }
}

function MiniBar({ label, value, max, color }) {
  const pct = max > 0 ? Math.round((value / max) * 100) : 0;
  return (
    <div style={{ marginBottom: 8 }}>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, marginBottom: 3 }}>
        <span style={{ color: "#1a2e3b" }}>{label}</span>
        <span style={{ fontWeight: 600, color }}>{value}</span>
      </div>
      <div style={{ height: 6, background: "#e8ecf0", borderRadius: 4 }}>
        <div style={{
          height: "100%", width: `${pct}%`,
          background: color, borderRadius: 4,
          transition: "width 0.5s",
        }} />
      </div>
    </div>
  );
}

function Donut({ data, size = 100 }) {
  const total = data.reduce((s, d) => s + d.value, 0);
  if (!total) return (
    <div style={{
      width: size, height: size, borderRadius: "50%",
      background: "#e8ecf0", display: "flex",
      alignItems: "center", justifyContent: "center",
      fontSize: 11, color: "var(--text-light)",
    }}>
      Vide
    </div>
  );
  let offset = 0;
  const r = 38, cx = 50, cy = 50, circ = 2 * Math.PI * r;
  return (
    <svg width={size} height={size} viewBox="0 0 100 100">
      {data.map((d, i) => {
        const pct  = d.value / total;
        const dash = pct * circ;
        const gap  = circ - dash;
        const el = (
          <circle
            key={i} cx={cx} cy={cy} r={r}
            fill="none" stroke={d.color} strokeWidth={18}
            strokeDasharray={`${dash} ${gap}`}
            strokeDashoffset={-offset * circ}
            style={{ transform: "rotate(-90deg)", transformOrigin: "50% 50%" }}
          />
        );
        offset += pct;
        return el;
      })}
      <circle cx={cx} cy={cy} r={29} fill="white" />
      <text
        x={cx} y={cy + 1}
        textAnchor="middle" dominantBaseline="middle"
        fontSize={14} fontWeight={700} fill="#1a2e3b"
      >
        {total}
      </text>
    </svg>
  );
}

// ── Composant principal — export default unique
export default function Dashboard({ onNavigate }) {
  const [modeles,  setModeles]  = useState([]);
  const [modes,    setModes]    = useState([]);
  const [evals,    setEvals]    = useState([]);
  const [actions,  setActions]  = useState([]);
  const [synthese, setSynthese] = useState([]);
  const [selPP,    setSelPP]    = useState(null);
  const [loading,  setLoading]  = useState(true);

  const charger = useCallback(async () => {
    setLoading(true);
    try {
      const [m, md, ev, syn, acts] = await Promise.all([
        fetch(`${API}/api/agent1/`).then((r) => r.json()).catch(() => []),
        fetch(`${API}/api/agent2/`).then((r) => r.json()).catch(() => []),
        fetch(`${API}/api/agent3/`).then((r) => r.json()).catch(() => []),
        fetch(`${API}/api/agent2/dashboard-synthese`).then((r) => r.json()).catch(() => []),
        fetch(`${API}/api/agent4/`).then((r) => r.json()).catch(() => []),
      ]);
      setModeles(Array.isArray(m)    ? m    : []);
      setModes(Array.isArray(md)     ? md   : []);
      setEvals(Array.isArray(ev)     ? ev   : []);
      setSynthese(Array.isArray(syn) ? syn  : []);
      setActions(Array.isArray(acts) ? acts : []);
    } catch {}
    setLoading(false);
  }, []);

  useEffect(() => { charger(); }, [charger]);

  // ── Filtrage par produit sélectionné
  const mF = selPP ? modes.filter((m) => m.produit_process_id === selPP.id)   : modes;
  const eF = selPP ? evals.filter((e) => e.produit_process_id === selPP.id)   : evals;
  const aF = selPP ? actions.filter((a) => a.produit_process_id === selPP.id) : actions;

  // ── Métriques Agent 2
  const nbRouge  = mF.filter((m) => m.niveau_criticite === "Rouge").length;
  const nbOrange = mF.filter((m) => m.niveau_criticite === "Orange").length;
  const nbJaune  = mF.filter((m) => m.niveau_criticite === "Jaune").length;
  const nbVert   = mF.filter((m) => m.niveau_criticite === "Vert").length;
  const critMax  = mF.length ? Math.max(...mF.map((m) => m.criticite || 0)) : 0;

  // ── Métriques Agent 3 — compatibilité double format statut_priorite
  const nbImm  = eF.filter((e) => isStatut(e, "immediat")).length;
  const nbPlan = eF.filter((e) => isStatut(e, "planifie")).length;
  const nbSurv = eF.filter((e) => isStatut(e, "surveiller")).length;
  const nbAcc  = eF.filter((e) => isStatut(e, "acceptable")).length;
  const rMax   = eF.length ? Math.max(...eF.map((e) => e.risque_residuel || 0)) : 0;

  // ── Métriques Agent 4
  const now       = new Date();
  const nbAttente = aF.filter((a) => a.statut === "En attente").length;
  const nbCours   = aF.filter((a) => a.statut === "En cours").length;
  const nbReal    = aF.filter((a) => ["Réalisée", "Vérifiée", "Clôturée"].includes(a.statut)).length;
  const nbRetard  = aF.filter((a) =>
    a.echeance &&
    new Date(a.echeance) < now &&
    !["Clôturée", "Vérifiée"].includes(a.statut)
  ).length;
  const nbPrev = aF.filter((a) => a.type_action === "Préventive").length;
  const nbCorr = aF.filter((a) => a.type_action === "Corrective").length;
  const nbDet  = aF.filter((a) => a.type_action === "Détection").length;

  const avgAvancement = aF.length
    ? Math.round(aF.reduce((s, a) => s + (a.avancement || 0), 0) / aF.length)
    : 0;

  const topRisques = [...eF]
    .sort((a, b) => (b.risque_residuel || 0) - (a.risque_residuel || 0))
    .slice(0, 5);

  const topActions = [...aF]
    .sort((a, b) => (a.priorite || 2) - (b.priorite || 2))
    .slice(0, 5);

  // ── États de chargement et vide
  if (loading) return (
    <div style={{ padding: 40, color: "var(--text-light)", textAlign: "center" }}>
      <span className="spinner" /> Chargement...
    </div>
  );

  if (modeles.length === 0) return (
    <div>
      <div className="page-title">Vue d'ensemble — AMDEC Intelligente</div>
      <div className="panel" style={{ textAlign: "center", padding: 48 }}>
        <div style={{ fontSize: 15, fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>
          Bienvenue sur AMDEC Intelligente
        </div>
        <div style={{ fontSize: 13, color: "var(--text-light)", marginBottom: 20 }}>
          Commencez par modéliser un produit ou process avec l'Agent 1
        </div>
        <button
          className="btn btn-primary"
          onClick={() => onNavigate && onNavigate("agent1")}
        >
          Lancer l'Agent 1
        </button>
      </div>
    </div>
  );

  const nivFromScore = (v) =>
    v > 50 ? "Rouge" : v > 30 ? "Orange" : v > 15 ? "Jaune" : "Vert";

  return (
    <div>
      <div className="page-title">Vue d'ensemble — AMDEC Intelligente</div>

      {/* ── Filtre produit */}
      <div style={{ display: "flex", gap: 8, marginBottom: 16, flexWrap: "wrap", alignItems: "center" }}>
        <button
          className={`btn btn-sm ${!selPP ? "btn-primary" : "btn-outline"}`}
          onClick={() => setSelPP(null)}
        >
          Tous ({modeles.length})
        </button>
        {modeles.map((pp) => (
          <button
            key={pp.id}
            className={`btn btn-sm ${selPP?.id === pp.id ? "btn-primary" : "btn-outline"}`}
            onClick={() => setSelPP(pp)}
          >
            {pp.nom_produit}
          </button>
        ))}
        <button
          className="btn btn-outline btn-sm"
          onClick={charger}
          style={{ marginLeft: "auto" }}
        >
          ↻ Actualiser
        </button>
      </div>

      {/* ── KPI 4 agents */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 12, marginBottom: 16 }}>
        {[
          { label: "Produits modélisés",  value: modeles.length, sub: "Agent 1", nav: "agent1" },
          { label: "Modes de défaillance", value: mF.length,      sub: "Agent 2", nav: "agent2" },
          { label: "Évaluations risques",  value: eF.length,      sub: "Agent 3", nav: "agent3" },
          { label: "Actions planifiées",   value: aF.length,      sub: "Agent 4", nav: "agent4" },
        ].map(({ label, value, sub, nav }) => (
          <div
            key={label}
            className="card"
            style={{ cursor: "pointer" }}
            onClick={() => onNavigate && onNavigate(nav)}
          >
            <div className="card-label">{label}</div>
            <div className="card-value blue">{value}</div>
            <div style={{ fontSize: 10, color: "var(--text-light)", marginTop: 3 }}>{sub}</div>
          </div>
        ))}
      </div>

      {/* ── Panneaux A2 / A3 / A4 */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginBottom: 16 }}>

        {/* Agent 2 — Criticité */}
        <div className="panel">
          <div className="panel-title">Criticité A2 — Distribution</div>
          <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
            <Donut size={100} data={[
              { value: nbRouge,  color: "#c0392b" },
              { value: nbOrange, color: "#d35400" },
              { value: nbJaune,  color: "#b7950b" },
              { value: nbVert,   color: "#1e8449" },
            ]} />
            <div style={{ flex: 1 }}>
              {[
                ["Rouge > 50",  nbRouge,  "#c0392b"],
                ["Orange 31-50",nbOrange, "#d35400"],
                ["Jaune 16-30", nbJaune,  "#b7950b"],
                ["Vert ≤ 15",   nbVert,   "#1e8449"],
              ].map(([l, v, c]) => (
                <MiniBar key={l} label={l} value={v} max={mF.length || 1} color={c} />
              ))}
            </div>
          </div>
          <div style={{ marginTop: 8, fontSize: 11, color: "var(--text-light)" }}>
            Criticité max:{" "}
            <strong style={{ color: nC(nivFromScore(critMax)) }}>{critMax}</strong>
          </div>
        </div>

        {/* Agent 3 — Risques résiduels */}
        <div className="panel">
          <div className="panel-title">Risques Résiduels A3 — Priorités</div>
          {eF.length === 0 ? (
            <div style={{ color: "var(--text-light)", fontSize: 12, marginTop: 8 }}>
              Lancez l'Agent 3
            </div>
          ) : (
            <>
              <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
                <Donut size={100} data={[
                  { value: nbImm,  color: "#c0392b" },
                  { value: nbPlan, color: "#d35400" },
                  { value: nbSurv, color: "#b7950b" },
                  { value: nbAcc,  color: "#1e8449" },
                ]} />
                <div style={{ flex: 1 }}>
                  {[
                    ["Immédiat",   nbImm,  "#c0392b"],
                    ["Planifié",   nbPlan, "#d35400"],
                    ["Surveiller", nbSurv, "#b7950b"],
                    ["Acceptable", nbAcc,  "#1e8449"],
                  ].map(([l, v, c]) => (
                    <MiniBar key={l} label={l} value={v} max={eF.length || 1} color={c} />
                  ))}
                </div>
              </div>
              <div style={{ marginTop: 8, fontSize: 11, color: "var(--text-light)" }}>
                Risque résiduel max:{" "}
                <strong style={{ color: nC(nivFromScore(rMax)) }}>{rMax}</strong>
              </div>
            </>
          )}
        </div>

        {/* Agent 4 — Plan d'actions */}
        <div className="panel">
          <div className="panel-title">Plan d'Actions A4 — Avancement</div>
          {aF.length === 0 ? (
            <div style={{ color: "var(--text-light)", fontSize: 12, marginTop: 8 }}>
              Lancez l'Agent 4
            </div>
          ) : (
            <>
              <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 12 }}>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 11, color: "var(--text-light)", marginBottom: 3 }}>
                    Avancement global
                  </div>
                  <div style={{ height: 8, background: "#e8ecf0", borderRadius: 4 }}>
                    <div style={{
                      height: "100%", width: `${avgAvancement}%`,
                      background: "#2471a3", borderRadius: 4,
                      transition: "width 0.5s",
                    }} />
                  </div>
                  <div style={{ fontSize: 11, fontWeight: 700, color: "#2471a3", marginTop: 3 }}>
                    {avgAvancement}%
                  </div>
                </div>
              </div>
              {[
                ["Préventives", nbPrev, "#1e8449"],
                ["Correctives", nbCorr, "#d35400"],
                ["Détection",   nbDet,  "#2471a3"],
              ].map(([l, v, c]) => (
                <MiniBar key={l} label={l} value={v} max={aF.length || 1} color={c} />
              ))}
              {nbRetard > 0 && (
                <div style={{
                  marginTop: 8, padding: "4px 8px",
                  background: "#fde8e8", borderRadius: 4,
                  fontSize: 11, color: "#c0392b", fontWeight: 600,
                }}>
                  ⚠ {nbRetard} action(s) en retard
                </div>
              )}
              <div style={{ marginTop: 4, display: "flex", gap: 8, fontSize: 11 }}>
                {[
                  ["En attente", nbAttente, "#7f8c9a"],
                  ["En cours",   nbCours,   "#2471a3"],
                  ["Réalisées",  nbReal,    "#1e8449"],
                ].map(([l, v, c]) => (
                  <span key={l} style={{ color: c }}>
                    <strong>{v}</strong> {l}
                  </span>
                ))}
              </div>
            </>
          )}
        </div>
      </div>

      {/* ── Top risques + top actions */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 16 }}>

        {/* Top 5 risques résiduels */}
        <div className="panel">
          <div className="panel-title" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            Top 5 Risques Résiduels
            <button
              className="btn btn-outline btn-sm"
              onClick={() => onNavigate && onNavigate("agent3")}
              style={{ fontSize: 10 }}
            >
              Voir tout
            </button>
          </div>
          {topRisques.length === 0 ? (
            <div style={{ color: "var(--text-light)", fontSize: 12, marginTop: 8 }}>
              Lancez l'Agent 3
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8 }}>
              {topRisques.map((e, i) => {
                const statLabel = STATUT_PRIORITE_LABELS[e.statut_priorite] || e.statut_priorite || "";
                return (
                  <div
                    key={e.id || i}
                    style={{
                      display: "flex", alignItems: "center", gap: 8,
                      padding: "6px 8px", background: "var(--bg)", borderRadius: 5,
                    }}
                  >
                    <span style={{
                      width: 18, height: 18, borderRadius: "50%",
                      background: nB(e.niveau_risque_residuel),
                      color: nC(e.niveau_risque_residuel),
                      fontSize: 10, fontWeight: 700,
                      display: "flex", alignItems: "center", justifyContent: "center",
                      flexShrink: 0,
                    }}>
                      {i + 1}
                    </span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{
                        fontSize: 11, fontWeight: 600, color: "#1a2e3b",
                        whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis",
                      }}>
                        {e.mode_defaillance}
                      </div>
                      <div style={{ fontSize: 10, color: "var(--text-light)" }}>{e.operation}</div>
                    </div>
                    <div style={{ textAlign: "right", flexShrink: 0 }}>
                      <div style={{ fontWeight: 700, fontSize: 13, color: nC(e.niveau_risque_residuel) }}>
                        {e.risque_residuel}
                      </div>
                      <div style={{ fontSize: 9, color: "var(--text-light)" }}>{statLabel}</div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Top 5 actions prioritaires */}
        <div className="panel">
          <div className="panel-title" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            Actions Prioritaires
            <button
              className="btn btn-outline btn-sm"
              onClick={() => onNavigate && onNavigate("agent4")}
              style={{ fontSize: 10 }}
            >
              Voir tout
            </button>
          </div>
          {topActions.length === 0 ? (
            <div style={{ color: "var(--text-light)", fontSize: 12, marginTop: 8 }}>
              Lancez l'Agent 4
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8 }}>
              {topActions.map((a, i) => {
                const retard =
                  a.echeance &&
                  new Date(a.echeance) < now &&
                  !["Clôturée", "Vérifiée"].includes(a.statut);
                return (
                  <div
                    key={a.id || i}
                    style={{
                      padding: "6px 8px",
                      background: retard ? "#fff8f8" : "var(--bg)",
                      borderRadius: 5,
                      borderLeft: `3px solid ${
                        a.type_action === "Préventive" ? "#1e8449"
                          : a.type_action === "Corrective" ? "#d35400"
                          : "#2471a3"
                      }`,
                    }}
                  >
                    <div style={{
                      fontSize: 11, fontWeight: 600, color: "#1a2e3b",
                      marginBottom: 2, overflow: "hidden",
                      textOverflow: "ellipsis", whiteSpace: "nowrap",
                    }}>
                      {a.description_action}
                    </div>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10 }}>
                      <span style={{ color: "var(--text-light)" }}>{a.responsable}</span>
                      <span style={{
                        color: retard ? "#c0392b" : "var(--text-light)",
                        fontWeight: retard ? 700 : 400,
                      }}>
                        {a.echeance || "—"}{retard && " ⚠"}
                      </span>
                    </div>
                    <div style={{ marginTop: 4, height: 4, background: "#e8ecf0", borderRadius: 2 }}>
                      <div style={{
                        height: "100%",
                        width: `${a.avancement || 0}%`,
                        background: (a.avancement || 0) >= 100 ? "#1e8449" : "#2471a3",
                        borderRadius: 2,
                      }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* ── Synthèse par opération Agent 2 */}
      {synthese.length > 0 && (
        <div className="panel">
          <div className="panel-title">Synthèse par opération — Agent 2</div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>N°</th>
                  <th>Produit</th>
                  <th>Opération</th>
                  <th style={{ textAlign: "center" }}>Modes</th>
                  <th style={{ textAlign: "center", color: "#c0392b" }}>Rouge</th>
                  <th style={{ textAlign: "center", color: "#d35400" }}>Orange</th>
                  <th style={{ textAlign: "center" }}>Jaune</th>
                  <th style={{ textAlign: "center" }}>Vert</th>
                  <th style={{ textAlign: "center" }}>C max</th>
                  <th style={{ textAlign: "center" }}>C moy.</th>
                  <th style={{ textAlign: "center", color: "#1e8449" }}>Réduction</th>
                </tr>
              </thead>
              <tbody>
                {synthese.slice(0, 8).map((row, i) => (
                  <tr
                    key={i}
                    style={{ cursor: "pointer" }}
                    onClick={() => onNavigate && onNavigate("agent2")}
                  >
                    <td style={{ color: "#1a2e3b" }}>{row.operation_numero || i + 1}</td>
                    <td><small style={{ color: "#1a2e3b" }}>{row.produit}</small></td>
                    <td><strong style={{ fontSize: 12, color: "#1a2e3b" }}>{row.operation}</strong></td>
                    <td style={{ textAlign: "center", fontWeight: 600, color: "#1a2e3b" }}>
                      {row.nb_modes}
                    </td>
                    <td style={{ textAlign: "center" }}>
                      {row.nb_rouge > 0
                        ? <span className="badge badge-red">{row.nb_rouge}</span>
                        : <span style={{ color: "#ccc" }}>0</span>}
                    </td>
                    <td style={{ textAlign: "center" }}>
                      {row.nb_orange > 0
                        ? <span className="badge badge-orange">{row.nb_orange}</span>
                        : <span style={{ color: "#ccc" }}>0</span>}
                    </td>
                    <td style={{ textAlign: "center", color: "#1a2e3b" }}>{row.nb_jaune || 0}</td>
                    <td style={{ textAlign: "center", color: "#1a2e3b" }}>{row.nb_vert || 0}</td>
                    <td style={{
                      textAlign: "center", fontWeight: 700,
                      color: nC(nivFromScore(row.criticite_max)),
                    }}>
                      {row.criticite_max}
                    </td>
                    <td style={{ textAlign: "center", color: "#1a2e3b" }}>{row.criticite_moyenne}</td>
                    <td style={{ textAlign: "center", fontWeight: 600, color: "#1e8449" }}>
                      {row.reduction_risque || "—"}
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
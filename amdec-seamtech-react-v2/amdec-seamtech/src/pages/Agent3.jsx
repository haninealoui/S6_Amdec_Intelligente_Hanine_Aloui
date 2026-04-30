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

function BadgeStatut({ s }) {
  return (
    <span style={{
      padding: "2px 8px", borderRadius: 4, fontSize: 10, fontWeight: 600,
      background: STATUT_COLOR[s] + "22", color: STATUT_COLOR[s] || "#666",
      border: `1px solid ${STATUT_COLOR[s] || "#ccc"}`,
      whiteSpace: "nowrap",
    }}>{s || "—"}</span>
  );
}

function BadgeNiveau({ n }) {
  return (
    <span style={{
      padding: "2px 8px", borderRadius: 4, fontSize: 11, fontWeight: 700,
      background: niveauBg(n), color: niveauColor(n),
    }}>{n || "—"}</span>
  );
}

export default function Agent3() {
  const [modeles,     setModeles]     = useState([]);
  const [agent1Id,    setAgent1Id]    = useState("");
  const [methode,     setMethode]     = useState("auto");
  const [loading,     setLoading]     = useState(false);
  const [progress,    setProgress]    = useState({ step: 0, total: 7, message: "" });
  const [evaluations, setEvaluations] = useState([]);
  const [evalBase,    setEvalBase]    = useState([]);
  const [synthese,    setSynthese]    = useState(null);
  const [auditTrail,  setAuditTrail]  = useState(null);
  const [expanded,    setExpanded]    = useState(null);
  const [editing,     setEditing]     = useState(null);
  const [editData,    setEditData]    = useState({});
  const [error,       setError]       = useState("");
  const [tab,         setTab]         = useState("saisie");
  const [methodeUsed, setMethodeUsed] = useState("");

  useEffect(() => {
    fetch(`${API}/api/agent1/`).then(r => r.json()).then(setModeles).catch(() => {});
    chargerBase();
  }, []);

  const chargerBase = async () => {
    try {
      setEvalBase(await (await fetch(`${API}/api/agent3/`)).json());
    } catch {}
  };

  const chargerParProduit = async (ppId) => {
    try {
      setEvalBase(await (await fetch(`${API}/api/agent3/par-produit/${ppId}`)).json());
    } catch {}
  };

  const lancer = async () => {
    if (!agent1Id) { setError("Sélectionnez un produit/process."); return; }
    setError(""); setLoading(true); setEvaluations([]); setSynthese(null);
    setProgress({ step: 0, total: 7, message: "Démarrage..." });

    const fd = new FormData();
    fd.append("methode", methode);

    try {
      const res = await fetch(`${API}/api/agent3/stream/${agent1Id}`, { method: "POST", body: fd });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        throw new Error(e.detail || `Erreur ${res.status}`);
      }

      const reader = res.body.getReader();
      const dec = new TextDecoder();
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
            if (ev.type === "progress") setProgress({ step: ev.step, total: ev.total, message: ev.message });
            if (ev.type === "info") setProgress(p => ({ ...p, message: ev.message }));
            if (ev.type === "done") {
              setEvaluations(ev.evaluations || []);
              setSynthese(ev.synthese || null);
              setAuditTrail(ev.audit_trail || null);
              setMethodeUsed(ev.methode || "");
              setTab("resultats");
              chargerParProduit(agent1Id);
            }
            if (ev.type === "error") setError(ev.message);
          } catch {}
        }
      }
    } catch (e) { setError(e.message); }
    setLoading(false);
  };

  const valider = async (id) => {
    await fetch(`${API}/api/agent3/${id}/valider`, { method: "PUT" });
    chargerBase();
  };

  const sauvegarderEdit = async (id) => {
    await fetch(`${API}/api/agent3/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(editData),
    });
    setEditing(null);
    chargerBase();
  };

  const display = evaluations.length > 0 ? evaluations : evalBase;
  const pct = progress.total > 0 ? Math.round((progress.step / progress.total) * 100) : 0;
  const selectedModele = modeles.find(m => String(m.id) === String(agent1Id));

  // Stats rapides
  const nbImmediatement = display.filter(e => e.statut_priorite === "À traiter immédiatement").length;
  const nbPlanifie      = display.filter(e => e.statut_priorite === "À traiter planifié").length;
  const nbSurveiller    = display.filter(e => e.statut_priorite === "À surveiller").length;
  const nbAcceptable    = display.filter(e => e.statut_priorite?.startsWith("Acceptable")).length;
  const residuelMax     = display.length ? Math.max(...display.map(e => e.risque_residuel || 0)) : 0;

  return (
    <div>
      <div className="page-title">Agent 3 — Évaluation des Risques AMDEC</div>

      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        <button className={`btn btn-sm ${tab === "saisie"    ? "btn-primary" : "btn-outline"}`} onClick={() => setTab("saisie")}>Paramétrage</button>
        <button className={`btn btn-sm ${tab === "resultats" ? "btn-primary" : "btn-outline"}`} onClick={() => setTab("resultats")}>
          Évaluations {evalBase.length > 0 && `(${evalBase.length})`}
        </button>
        <button className={`btn btn-sm ${tab === "matrice"   ? "btn-primary" : "btn-outline"}`} onClick={() => setTab("matrice")}>Matrice criticité</button>
      </div>

      {tab === "saisie" && (
        <div className="panel">
          {error && <div className="alert alert-error" style={{ marginBottom: 12 }}>{error}</div>}

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div className="form-group" style={{ gridColumn: "1/-1" }}>
              <label>Produit / Process à évaluer *</label>
              <select value={agent1Id} onChange={e => { setAgent1Id(e.target.value); if (e.target.value) chargerParProduit(e.target.value); }}>
                <option value="">— Sélectionner —</option>
                {modeles.map(m => (
                  <option key={m.id} value={m.id}>
                    #{m.id} — {m.nom_produit} ({m.nb_operations} opérations)
                  </option>
                ))}
              </select>
              {modeles.length === 0 && (
                <div className="alert alert-warning" style={{ marginTop: 6 }}>
                  Aucun produit. Lancez d'abord l'Agent 1 puis l'Agent 2.
                </div>
              )}
            </div>

            <div className="form-group">
              <label>Méthode de calcul</label>
              <select value={methode} onChange={e => setMethode(e.target.value)}>
                <option value="auto">Auto — F×G ou F×G×D selon données disponibles</option>
                <option value="F*G">Forcer F×G (Fréquence × Gravité)</option>
                <option value="F*G*D">Forcer F×G×D (si détection connue)</option>
              </select>
              <div style={{ fontSize: 11, color: "var(--text-light)", marginTop: 4 }}>
                En mode Auto : si des contrôles détectifs sont identifiés dans Agent 1/2, la méthode F×G×D est utilisée. Sinon F×G.
              </div>
            </div>

            {selectedModele && (
              <div style={{ fontSize: 12, padding: "8px 12px", background: "var(--bg)", borderRadius: 6 }}>
                <strong>Opérations :</strong> {selectedModele.operations_noms?.join(", ") || "—"}
              </div>
            )}
          </div>

          {loading && (
            <div style={{ marginTop: 16 }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
                <span style={{ color: "var(--text-light)" }}>{progress.message}</span>
                <span style={{ fontWeight: 500 }}>{pct}%</span>
              </div>
              <div className="progress-bar"><div className="progress-fill" style={{ width: `${pct}%` }} /></div>
            </div>
          )}

          <div style={{ marginTop: 16 }}>
            <button className="btn btn-primary" onClick={lancer} disabled={loading || !agent1Id}>
              {loading ? <><span className="spinner" />Évaluation en cours...</> : "Lancer l'Agent 3"}
            </button>
          </div>
        </div>
      )}

      {tab === "resultats" && (
        <div>
          {/* Synthèse */}
          {(synthese || display.length > 0) && (
            <div className="panel" style={{ marginBottom: 16 }}>
              <div className="panel-title">
                Synthèse — Évaluation des Risques
                {methodeUsed && <span style={{ fontSize: 11, fontWeight: 400, marginLeft: 8, color: "var(--text-light)" }}>Méthode : {methodeUsed}</span>}
              </div>
              <div className="cards-row">
                {[
                  ["À traiter immédiatement", nbImmediatement, "red"],
                  ["À traiter planifié",      nbPlanifie,      "orange"],
                  ["À surveiller",            nbSurveiller,    "blue"],
                  ["Acceptable",              nbAcceptable,    "green"],
                  ["Risque résiduel max",     residuelMax,     "red"],
                ].map(([l, v, c]) => (
                  <div key={l} className="card">
                    <div className="card-label">{l}</div>
                    <div className={`card-value ${c}`}>{v}</div>
                  </div>
                ))}
              </div>

              {auditTrail && (
                <div style={{ marginTop: 8, fontSize: 11, color: "var(--text-light)" }}>
                  Méthode : {auditTrail.methode} | Détection disponible : {auditTrail.detection_disponible ? "Oui" : "Non"} | {auditTrail.timestamp?.slice(0, 19)}
                </div>
              )}
            </div>
          )}

          {/* Table AMDEC évaluée */}
          <div className="table-wrap">
            <div className="table-header">
              <span className="table-title">AMDEC Évaluée — Risque Brut vs Résiduel ({display.length})</span>
              <button className="btn btn-outline btn-sm" onClick={chargerBase}>Actualiser</button>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Opération</th>
                    <th>Mode de défaillance</th>
                    <th>G</th>
                    <th>Ob</th>
                    <th>Db</th>
                    <th>Risque Brut</th>
                    <th>Or</th>
                    <th>Dr</th>
                    <th>Risque Résid.</th>
                    <th>Niveau</th>
                    <th>Statut Priorité</th>
                    <th>Tendance</th>
                    <th>Validation</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {display.length === 0 ? (
                    <tr><td colSpan={14} className="no-data">Lancez l'Agent 3 pour évaluer les risques</td></tr>
                  ) : display.map((e, i) => {
                    const isExp = expanded === (e.id || i);
                    const isEd  = editing  === (e.id || i);
                    return (
                      <React.Fragment key={e.id || i}>
                        <tr onClick={() => !isEd && setExpanded(isExp ? null : (e.id || i))}
                          style={{ cursor: "pointer", background: isExp ? "#f8faff" : undefined }}>
                          <td><small>{e.operation}</small></td>
                          <td style={{ maxWidth: 180 }}><small><strong>{e.mode_defaillance}</strong></small></td>
                          <td style={{ textAlign: "center", fontWeight: 700 }}>{e.gravite || "—"}</td>
                          <td style={{ textAlign: "center" }}>{e.occurrence_brut || "—"}</td>
                          <td style={{ textAlign: "center", color: "var(--text-light)" }}>{e.detection_brut || "—"}</td>
                          <td style={{ textAlign: "center", fontWeight: 700, color: niveauColor(e.niveau_risque_brut) }}>
                            {e.risque_brut || "—"}
                          </td>
                          <td style={{ textAlign: "center" }}>{e.occurrence_residuel || "—"}</td>
                          <td style={{ textAlign: "center", color: "var(--text-light)" }}>{e.detection_residuel || "—"}</td>
                          <td style={{ textAlign: "center", fontWeight: 700, color: niveauColor(e.niveau_risque_residuel) }}>
                            {e.risque_residuel || "—"}
                          </td>
                          <td><BadgeNiveau n={e.niveau_risque_residuel} /></td>
                          <td><BadgeStatut s={e.statut_priorite} /></td>
                          <td style={{ fontSize: 11 }}>
                            {e.tendance === "Amélioration"  && <span style={{ color: "#1e8449" }}>↘ {e.tendance}</span>}
                            {e.tendance === "Aggravation"   && <span style={{ color: "#c0392b" }}>↗ {e.tendance}</span>}
                            {e.tendance === "Stable"        && <span style={{ color: "#666" }}>→ {e.tendance}</span>}
                          </td>
                          <td>
                            {e.statut_validation === "validé"
                              ? <span className="badge badge-green">Validé</span>
                              : <span className="badge badge-orange">À valider</span>}
                          </td>
                          <td onClick={ev => ev.stopPropagation()}>
                            <div style={{ display: "flex", gap: 3 }}>
                              {e.id && e.statut_validation !== "validé" && (
                                <button className="btn btn-sm"
                                  style={{ background: "#d5f5e3", color: "#1e8449", padding: "2px 6px", fontSize: 10 }}
                                  onClick={() => valider(e.id)}>Valider</button>
                              )}
                              {e.id && (
                                <button className="btn btn-outline btn-sm" style={{ padding: "2px 6px", fontSize: 10 }}
                                  onClick={() => {
                                    setEditing(e.id || i);
                                    setEditData({
                                      gravite: e.gravite,
                                      occurrence_brut: e.occurrence_brut,
                                      detection_brut: e.detection_brut,
                                      occurrence_residuel: e.occurrence_residuel,
                                      detection_residuel: e.detection_residuel,
                                    });
                                  }}>Modifier</button>
                              )}
                            </div>
                          </td>
                        </tr>

                        {isEd && e.id && (
                          <tr>
                            <td colSpan={14} style={{ background: "#fffde7", padding: 12 }}>
                              <div style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
                                {[
                                  ["gravite", "G"], ["occurrence_brut", "Ob"], ["detection_brut", "Db"],
                                  ["occurrence_residuel", "Or"], ["detection_residuel", "Dr"],
                                ].map(([k, label]) => (
                                  <div key={k} className="form-group" style={{ minWidth: 70 }}>
                                    <label style={{ fontSize: 11 }}>{label} (1-10)</label>
                                    <input type="number" min={1} max={10} value={editData[k] || ""}
                                      style={{ width: 60 }}
                                      onChange={ev => setEditData(p => ({ ...p, [k]: parseInt(ev.target.value) || null }))} />
                                  </div>
                                ))}
                                <button className="btn btn-primary btn-sm" onClick={() => sauvegarderEdit(e.id)}>Sauvegarder</button>
                                <button className="btn btn-outline btn-sm" onClick={() => setEditing(null)}>Annuler</button>
                              </div>
                              <div style={{ fontSize: 11, color: "var(--text-light)", marginTop: 6 }}>
                                Risque brut = G × Ob {editData.detection_brut ? `× Db = ${(editData.gravite||0)*(editData.occurrence_brut||0)*(editData.detection_brut||0)}` : `= ${(editData.gravite||0)*(editData.occurrence_brut||0)}`}
                                {" | "}
                                Risque résiduel = G × Or {editData.detection_residuel ? `× Dr = ${(editData.gravite||0)*(editData.occurrence_residuel||0)*(editData.detection_residuel||0)}` : `= ${(editData.gravite||0)*(editData.occurrence_residuel||0)}`}
                              </div>
                            </td>
                          </tr>
                        )}

                        {isExp && !isEd && (
                          <tr>
                            <td colSpan={14} style={{ background: "#f8faff", padding: 16 }}>
                              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, fontSize: 12 }}>
                                <div>
                                  <div style={{ fontWeight: 600, marginBottom: 6 }}>Justifications G/O/D</div>
                                  <div style={{ marginBottom: 5, padding: "4px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)" }}>
                                    <strong>G={e.gravite} :</strong> {e.justification_g || "—"}
                                  </div>
                                  {e.justification_o_brut && (
                                    <div style={{ marginBottom: 5, padding: "4px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)" }}>
                                      <strong>Ob={e.occurrence_brut} (brut) :</strong> {e.justification_o_brut}
                                    </div>
                                  )}
                                  {e.justification_o_res && (
                                    <div style={{ padding: "4px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)" }}>
                                      <strong>Or={e.occurrence_residuel} (résid.) :</strong> {e.justification_o_res}
                                    </div>
                                  )}
                                </div>
                                <div>
                                  <div style={{ fontWeight: 600, marginBottom: 6 }}>Priorité & Recommandation</div>
                                  <div style={{ padding: "4px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)", marginBottom: 6 }}>
                                    <BadgeStatut s={e.statut_priorite} />
                                    <div style={{ marginTop: 4 }}>{e.justification_priorite || "—"}</div>
                                  </div>
                                  <div style={{ display: "flex", gap: 12, fontSize: 11 }}>
                                    <div>
                                      <strong>Brut :</strong>{" "}
                                      <span style={{ color: niveauColor(e.niveau_risque_brut), fontWeight: 700 }}>
                                        {e.risque_brut} ({e.niveau_risque_brut})
                                      </span>
                                    </div>
                                    <div>
                                      <strong>Résiduel :</strong>{" "}
                                      <span style={{ color: niveauColor(e.niveau_risque_residuel), fontWeight: 700 }}>
                                        {e.risque_residuel} ({e.niveau_risque_residuel})
                                      </span>
                                    </div>
                                  </div>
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
      )}

      {tab === "matrice" && (
        <div className="panel">
          <div className="panel-title">Matrice de Criticité — Risque Résiduel (G × O résiduel)</div>
          <div style={{ overflowX: "auto" }}>
            <table style={{ fontSize: 11, borderCollapse: "collapse", minWidth: 500 }}>
              <thead>
                <tr>
                  <th style={{ padding: "4px 8px", border: "1px solid var(--border)", background: "var(--bg)" }}>G \ O</th>
                  {[1,2,3,4,5,6,7,8,9,10].map(o => (
                    <th key={o} style={{ padding: "4px 8px", border: "1px solid var(--border)", background: "var(--bg)", textAlign: "center" }}>{o}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[10,9,8,7,6,5,4,3,2,1].map(g => (
                  <tr key={g}>
                    <td style={{ padding: "4px 8px", border: "1px solid var(--border)", fontWeight: 700, background: "var(--bg)" }}>{g}</td>
                    {[1,2,3,4,5,6,7,8,9,10].map(o => {
                      const score = g * o;
                      const niv = score > 50 ? "Rouge" : score > 30 ? "Orange" : score > 15 ? "Jaune" : "Vert";
                      const modes = display.filter(e => e.gravite === g && e.occurrence_residuel === o);
                      return (
                        <td key={o} style={{
                          padding: "4px 6px", border: "1px solid var(--border)",
                          background: niveauBg(niv), textAlign: "center",
                          cursor: modes.length > 0 ? "pointer" : "default",
                          fontWeight: modes.length > 0 ? 700 : 400,
                        }}
                          title={modes.map(m => m.mode_defaillance).join("\n")}>
                          <div style={{ color: niveauColor(niv), fontSize: 10 }}>{score}</div>
                          {modes.length > 0 && (
                            <div style={{ fontSize: 9, color: niveauColor(niv) }}>({modes.length})</div>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div style={{ marginTop: 8, fontSize: 11, display: "flex", gap: 12 }}>
            {[["Vert","≤15"],["Jaune","16-30"],["Orange","31-50"],["Rouge",">50"]].map(([n,l]) => (
              <span key={n} style={{ display: "flex", alignItems: "center", gap: 4 }}>
                <span style={{ width: 10, height: 10, background: niveauBg(n), border: `1px solid ${niveauColor(n)}`, display: "inline-block" }} />
                <span style={{ color: niveauColor(n) }}>{n} {l}</span>
              </span>
            ))}
            <span style={{ color: "var(--text-light)" }}>— (n) = nombre de modes sur cette case</span>
          </div>
        </div>
      )}
    </div>
  );
}

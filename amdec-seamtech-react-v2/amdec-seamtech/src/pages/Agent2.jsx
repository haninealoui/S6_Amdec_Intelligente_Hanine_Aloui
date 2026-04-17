import React, { useState, useEffect } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

const iprColor = v => !v ? "inherit" : v > 200 ? "#c0392b" : v > 100 ? "#d68910" : v > 50 ? "#2471a3" : "#1e8449";
const BadgeIPR = ({ p }) => {
  const cls = { CRITIQUE:"badge-red", ÉLEVÉ:"badge-orange", MOYEN:"badge-blue", FAIBLE:"badge-green" }[p] || "badge-gray";
  return <span className={`badge ${cls}`}>{p || "—"}</span>;
};
const BadgeCouv = ({ c }) => (
  <span className={`badge ${{ OK:"badge-green", partielle:"badge-orange" }[c] || "badge-red"}`}>{c || "absente"}</span>
);

export default function Agent2() {
  const [modeles, setModeles] = useState([]);
  const [agent1Id, setAgent1Id] = useState("");
  const [contexte, setContexte] = useState("");
  const [focalisation, setFocalisation] = useState("equilibre");
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState({ step: 0, total: 6, message: "" });
  const [defauts, setDefauts] = useState([]);
  const [synthese, setSynthese] = useState(null);
  const [auditTrail, setAuditTrail] = useState(null);
  const [defautsBase, setDefautsBase] = useState([]);
  const [expanded, setExpanded] = useState(null);
  const [editing, setEditing] = useState(null);
  const [editData, setEditData] = useState({});
  const [error, setError] = useState("");
  const [tab, setTab] = useState("saisie");

  useEffect(() => {
    fetch(`${API}/api/agent1/`).then(r => r.json()).then(setModeles).catch(() => {});
    chargerBase();
  }, []);

  const chargerBase = async () => {
    try { setDefautsBase(await (await fetch(`${API}/api/agent2/`)).json()); } catch {}
  };

  const lancer = async () => {
    if (!agent1Id) { setError("Sélectionnez une modélisation Agent 1."); return; }
    setError(""); setLoading(true); setDefauts([]); setSynthese(null);
    setProgress({ step: 0, total: 6, message: "Démarrage..." });

    const fd = new FormData();
    fd.append("agent1_id", agent1Id);
    fd.append("contexte_texte", contexte);
    fd.append("utiliser_nc_base", "true");
    fd.append("niveau", "standard");
    fd.append("focalisation", focalisation);

    try {
      const res = await fetch(`${API}/api/agent2/stream`, { method: "POST", body: fd });
      if (!res.ok) throw new Error(`Erreur ${res.status}`);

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
            if (ev.type === "done") {
              setDefauts(ev.defauts || []); setSynthese(ev.synthese || null);
              setAuditTrail(ev.audit_trail || null); setTab("resultats"); chargerBase();
            }
            if (ev.type === "error") setError(ev.message);
          } catch {}
        }
      }
    } catch (e) { setError(e.message); }
    setLoading(false);
  };

  const valider = async (id) => {
    await fetch(`${API}/api/agent2/${id}/valider`, { method: "PUT" });
    chargerBase();
  };

  const supprimer = async (id) => {
    if (!window.confirm("Supprimer ?")) return;
    await fetch(`${API}/api/agent2/${id}`, { method: "DELETE" });
    chargerBase();
    setDefautsBase(prev => prev.filter(d => d.id !== id));
  };

  const sauvegarderEdit = async (id) => {
    await fetch(`${API}/api/agent2/${id}`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(editData),
    });
    setEditing(null); chargerBase();
  };

  const display = defauts.length > 0 ? defauts : defautsBase;
  const pct = progress.total > 0 ? Math.round((progress.step / progress.total) * 100) : 0;
  const selectedModele = modeles.find(m => String(m.id) === String(agent1Id));

  return (
    <div>
      <div className="page-title">Agent 2 — Défauts / Causes / Effets</div>

      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        <button className={`btn btn-sm ${tab === "saisie" ? "btn-primary" : "btn-outline"}`} onClick={() => setTab("saisie")}>Paramétrage</button>
        <button className={`btn btn-sm ${tab === "resultats" ? "btn-primary" : "btn-outline"}`} onClick={() => setTab("resultats")}>
          Résultats {defautsBase.length > 0 && `(${defautsBase.length})`}
        </button>
      </div>

      {tab === "saisie" && (
        <div className="panel">
          {error && <div className="alert alert-error" style={{ marginBottom: 12 }}>{error}</div>}

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div className="form-group" style={{ gridColumn: "1/-1" }}>
              <label>Modélisation Agent 1 — sélectionnez le produit / process à analyser *</label>
              <select value={agent1Id} onChange={e => setAgent1Id(e.target.value)}>
                <option value="">— Sélectionner —</option>
                {modeles.map(m => (
                  <option key={m.id} value={m.id}>
                    #{m.id} — {m.nom_produit} ({m.nb_operations} opérations, {m.nb_ctq} CTQ)
                  </option>
                ))}
              </select>
              {modeles.length === 0 && (
                <div className="alert alert-warning" style={{ marginTop: 8 }}>
                  Aucune modélisation Agent 1 disponible. Commencez par l'Agent 1.
                </div>
              )}
              {selectedModele && (
                <div style={{ marginTop: 6, padding: "8px 12px", background: "var(--bg)", borderRadius: 6, fontSize: 12 }}>
                  <strong>Opérations :</strong> {selectedModele.operations_noms?.join(", ") || "—"}
                  <br /><strong>CTQ :</strong> {selectedModele.ctq_noms?.join(", ") || "—"}
                </div>
              )}
            </div>

            <div className="form-group">
              <label>Focalisation</label>
              <select value={focalisation} onChange={e => setFocalisation(e.target.value)}>
                <option value="equilibre">Équilibré — Produit + Process</option>
                <option value="produit">Produit (dimensions, esthétique, performance)</option>
                <option value="process">Process (réglages, séquences, paramètres)</option>
              </select>
            </div>

            <div className="form-group">
              <label>Contexte additionnel (optionnel)</label>
              <textarea rows={2} value={contexte} onChange={e => setContexte(e.target.value)} />
            </div>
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
              {loading ? <><span className="spinner" />Analyse en cours...</> : "Lancer l'Agent 2"}
            </button>
          </div>
        </div>
      )}

      {tab === "resultats" && (
        <div>
          {synthese && (
            <div className="panel" style={{ marginBottom: 16 }}>
              <div className="panel-title">Synthèse</div>
              <div className="cards-row">
                {[
                  ["Total défauts", synthese.total_defauts || display.length, "blue"],
                  ["Critiques", synthese.critiques || display.filter(d => (d.ipr || 0) > 200).length, "red"],
                  ["Élevés", synthese.eleves || 0, "orange"],
                  ["À valider", defautsBase.filter(d => d.statut_validation === "à_valider").length, "orange"],
                ].map(([label, val, cls]) => (
                  <div key={label} className="card">
                    <div className="card-label">{label}</div>
                    <div className={`card-value ${cls}`}>{val}</div>
                  </div>
                ))}
              </div>
              {synthese.zones_sans_controle?.length > 0 && (
                <div style={{ marginTop: 10 }}>
                  <div style={{ fontSize: 12, fontWeight: 500, marginBottom: 4 }}>Zones sans contrôle détectif</div>
                  {synthese.zones_sans_controle.map((z, i) => (
                    <div key={i} className="alert alert-warning" style={{ marginBottom: 4, padding: "6px 10px" }}>{z}</div>
                  ))}
                </div>
              )}
              {synthese.recommandations_prioritaires?.length > 0 && (
                <div style={{ marginTop: 10 }}>
                  <div style={{ fontSize: 12, fontWeight: 500, marginBottom: 4 }}>Recommandations prioritaires</div>
                  {synthese.recommandations_prioritaires.map((r, i) => (
                    <div key={i} style={{ fontSize: 12, padding: "3px 0", borderBottom: "1px solid var(--border)" }}>• {r}</div>
                  ))}
                </div>
              )}
              {auditTrail && (
                <div style={{ marginTop: 10, fontSize: 11, color: "var(--text-light)" }}>
                  Sources : {auditTrail.sources?.join(", ")} — {auditTrail.timestamp?.slice(0, 19)}
                </div>
              )}
            </div>
          )}

          <div className="table-wrap">
            <div className="table-header">
              <span className="table-title">Analyse Défauts / Causes 6M / Effets ({display.length})</span>
              <button className="btn btn-outline btn-sm" onClick={chargerBase}>Actualiser</button>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>#</th><th>Opération</th><th>CTQ</th><th>Défaut</th><th>Type</th>
                    <th>Cause principale</th><th>Effet produit</th><th>Couverture</th>
                    <th>G</th><th>O</th><th>D</th><th>IPR</th><th>Priorité</th><th>Validation</th><th></th>
                  </tr>
                </thead>
                <tbody>
                  {display.length === 0 ? (
                    <tr><td colSpan={15} className="no-data">Lancez l'Agent 2 pour générer l'analyse</td></tr>
                  ) : display.map((d, i) => {
                    const ipr = d.ipr || d.scores?.ipr || 0;
                    const g   = d.gravite    || d.scores?.gravite;
                    const o   = d.occurrence || d.scores?.occurrence;
                    const det = d.detection  || d.scores?.detection;
                    const pri = d.priorite   || d.scores?.priorite;
                    const causePrincipale = d.cause_machine || d.cause_methode || d.cause_main_oeuvre || "";
                    const isExp = expanded === (d.id || i);
                    const isEd  = editing  === (d.id || i);

                    return (
                      <React.Fragment key={d.id || i}>
                        <tr onClick={() => !isEd && setExpanded(isExp ? null : (d.id || i))}
                          style={{ cursor: "pointer", background: isExp ? "#f8faff" : undefined }}>
                          <td>{i + 1}</td>
                          <td><small>{d.operation || "—"}</small></td>
                          <td><small style={{ color: "#1a5276" }}>{d.ctq || "—"}</small></td>
                          <td style={{ maxWidth: 180 }}><small><strong>{d.defaut}</strong></small></td>
                          <td><span className={`badge ${d.type_defaut === "Produit" ? "badge-orange" : "badge-blue"}`}>{d.type_defaut || "—"}</span></td>
                          <td style={{ maxWidth: 150 }}><small>{causePrincipale.substring(0, 60) || "—"}</small></td>
                          <td style={{ maxWidth: 150 }}><small>{(d.effet_produit || "").substring(0, 60) || "—"}</small></td>
                          <td><BadgeCouv c={d.couverture_controle} /></td>
                          <td style={{ textAlign: "center", fontWeight: 600 }}>{g || "—"}</td>
                          <td style={{ textAlign: "center", fontWeight: 600 }}>{o || "—"}</td>
                          <td style={{ textAlign: "center", fontWeight: 600 }}>{det || "—"}</td>
                          <td style={{ textAlign: "center", fontWeight: 700, color: iprColor(ipr) }}>{ipr || "—"}</td>
                          <td><BadgeIPR p={pri} /></td>
                          <td>
                            {d.statut_validation === "validé"
                              ? <span className="badge badge-green">Validé</span>
                              : <span className="badge badge-orange">À valider</span>}
                          </td>
                          <td onClick={e => e.stopPropagation()}>
                            <div style={{ display: "flex", gap: 4 }}>
                              {d.id && d.statut_validation !== "validé" && (
                                <button className="btn btn-sm" style={{ background: "#d5f5e3", color: "#1e8449", padding: "2px 6px", fontSize: 10 }}
                                  onClick={() => valider(d.id)}>Valider</button>
                              )}
                              {d.id && (
                                <button className="btn btn-outline btn-sm" style={{ padding: "2px 6px", fontSize: 10 }}
                                  onClick={() => { setEditing(d.id || i); setEditData({ gravite: d.gravite, occurrence: d.occurrence, detection: d.detection }); }}>
                                  Modifier
                                </button>
                              )}
                              {d.id && (
                                <button className="btn btn-sm" style={{ background: "#fde8e8", color: "#c0392b", padding: "2px 6px", fontSize: 10 }}
                                  onClick={() => supprimer(d.id)}>Supprimer</button>
                              )}
                            </div>
                          </td>
                        </tr>

                        {isEd && d.id && (
                          <tr>
                            <td colSpan={15} style={{ background: "#fffde7", padding: 12 }}>
                              <div style={{ display: "flex", gap: 16, alignItems: "flex-end" }}>
                                {[["gravite","G"],["occurrence","O"],["detection","D"]].map(([k,label]) => (
                                  <div key={k} className="form-group" style={{ minWidth: 80 }}>
                                    <label>{label} (1–10)</label>
                                    <input type="number" min={1} max={10} value={editData[k] || ""} style={{ width: 60 }}
                                      onChange={e => setEditData(p => ({ ...p, [k]: parseInt(e.target.value) }))} />
                                  </div>
                                ))}
                                <button className="btn btn-primary btn-sm" onClick={() => sauvegarderEdit(d.id)}>Sauvegarder</button>
                                <button className="btn btn-outline btn-sm" onClick={() => setEditing(null)}>Annuler</button>
                              </div>
                            </td>
                          </tr>
                        )}

                        {isExp && !isEd && (
                          <tr>
                            <td colSpan={15} style={{ background: "#f8faff", padding: 16 }}>
                              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 16, fontSize: 12 }}>
                                <div>
                                  <div style={{ fontWeight: 600, marginBottom: 8 }}>Causes 6M</div>
                                  {[
                                    ["Main d'œuvre", d.cause_main_oeuvre],
                                    ["Machine",      d.cause_machine],
                                    ["Méthode",      d.cause_methode],
                                    ["Matière",      d.cause_matiere],
                                    ["Milieu",       d.cause_milieu],
                                    ["Mesure",       d.cause_mesure],
                                  ].filter(([,v]) => v).map(([label, val]) => (
                                    <div key={label} style={{ marginBottom: 5, padding: "4px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)" }}>
                                      <strong>{label} :</strong> {val}
                                    </div>
                                  ))}
                                </div>
                                <div>
                                  <div style={{ fontWeight: 600, marginBottom: 8 }}>Effets</div>
                                  {[
                                    ["Produit",    d.effet_produit],
                                    ["Client",     d.effet_client],
                                    ["Entreprise", d.effet_entreprise],
                                    ["Conformité", d.effet_conformite],
                                  ].filter(([,v]) => v).map(([label, val]) => (
                                    <div key={label} style={{ marginBottom: 5, padding: "4px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)" }}>
                                      <strong>{label} :</strong> {val}
                                    </div>
                                  ))}
                                </div>
                                <div>
                                  <div style={{ fontWeight: 600, marginBottom: 8 }}>Contrôles</div>
                                  {(() => { try { return JSON.parse(d.controles_preventifs || "[]").map((c,j) => <div key={j}>• {c}</div>); } catch { return null; } })()}
                                  {(() => { try { return JSON.parse(d.controles_detectifs  || "[]").map((c,j) => <div key={j}>• {c}</div>); } catch { return null; } })()}
                                  {d.incertitudes && (
                                    <div style={{ marginTop: 8, padding: "5px 8px", background: "#fef3cd", borderRadius: 4, fontSize: 11 }}>
                                      À confirmer : {d.incertitudes}
                                    </div>
                                  )}
                                  <div style={{ marginTop: 8, fontSize: 11, color: "var(--text-light)" }}>Source : {d.source_donnees}</div>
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
    </div>
  );
}

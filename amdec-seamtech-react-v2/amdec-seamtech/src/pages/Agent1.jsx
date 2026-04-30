import React, { useState, useRef, useEffect } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

const EMPTY = {
  nom_produit: "", famille: "", variantes: "", fonctions: "",
  exigences_client: "", exigences_normatives: "",
  operations: "", equipements: "", parametres: "", controles: "",
  nc_observees: "", causes_connues: "", effets: "", source_nc: "",
};

export default function Agent1() {
  const [form,       setForm]       = useState(EMPTY);
  const [fichiers,   setFichiers]   = useState([]);
  const [avecFichier,setAvecFichier]= useState(false);
  const [loading,    setLoading]    = useState(false);
  const [progress,   setProgress]   = useState({ step:0, total:5, message:"" });
  const [liste,      setListe]      = useState([]);
  const [selected,   setSelected]   = useState(null);
  const [tab,        setTab]        = useState("saisie");
  const [error,      setError]      = useState("");
  const [enrichirId, setEnrichirId] = useState(null);
  const fileRef = useRef();
  const set = k => e => setForm(f => ({ ...f, [k]: e.target.value }));

  useEffect(() => { chargerListe(); }, []);

  const chargerListe = async () => {
    try { setListe(await (await fetch(`${API}/api/agent1/`)).json()); } catch {}
  };

  const chargerDetail = async (id) => {
    try {
      const d = await (await fetch(`${API}/api/agent1/${id}`)).json();
      setSelected(d); setTab("resultats");
    } catch {}
  };

  const supprimer = async (id, e) => {
    e.stopPropagation();
    if (!window.confirm("Supprimer cette modélisation et toutes ses données (modes de défaillance, évaluations) ?")) return;
    await fetch(`${API}/api/agent1/${id}`, { method: "DELETE" });
    chargerListe();
    if (selected?.id === id) setSelected(null);
  };

  const lancer = async () => {
    if (!form.nom_produit.trim() && fichiers.length === 0) {
      setError("Renseignez le nom du produit ou uploadez au moins un fichier."); return;
    }
    setError(""); setLoading(true);
    setProgress({ step:0, total:5, message:"Démarrage..." });

    const fd = new FormData();
    let endpoint = "";

    if (enrichirId) {
      endpoint = `/api/agent1/enrichir/${enrichirId}`;
      fichiers.forEach(f => fd.append("files", f));
      fd.append("operations",   form.operations);
      fd.append("equipements",  form.equipements);
      fd.append("controles",    form.controles);
      fd.append("nc_observees", form.nc_observees);
    } else if (avecFichier && fichiers.length > 0) {
      endpoint = "/api/agent1/stream-fichier";
      fichiers.forEach(f => fd.append("files", f));
      Object.entries(form).forEach(([k, v]) => fd.append(k, v));
    } else {
      endpoint = "/api/agent1/stream-formulaire";
      Object.entries(form).forEach(([k, v]) => fd.append(k, v));
    }

    try {
      const res = await fetch(`${API}${endpoint}`, { method: "POST", body: fd });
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
            if (ev.type === "progress") setProgress({ step:ev.step, total:ev.total, message:ev.message });
            if (ev.type === "done") {
              chargerListe();
              if (ev.modele?._id) chargerDetail(ev.modele._id);
              setTab("resultats");
              setForm(EMPTY); setFichiers([]); setAvecFichier(false); setEnrichirId(null);
            }
            if (ev.type === "error") setError(ev.message);
          } catch {}
        }
      }
    } catch (e) { setError(e.message); }
    setLoading(false);
  };

  const pct = progress.total > 0 ? Math.round((progress.step / progress.total) * 100) : 0;
  const m   = selected?.modele;

  const renderHistory = (val) => {
    if (!val) return null;
    if (typeof val === "string") return <div>• {val}</div>;
    if (typeof val === "object") {
      return <div>• {JSON.stringify(val)}</div>;
    }
    return <div>• {String(val)}</div>;
  };

  return (
    <div>
      <div className="page-title">Agent 1 — Modélisation Produit / Process</div>

      <div style={{ display:"flex", gap:8, marginBottom:16 }}>
        <button className={`btn btn-sm ${tab==="saisie"?"btn-primary":"btn-outline"}`} onClick={() => setTab("saisie")}>Saisie</button>
        <button className={`btn btn-sm ${tab==="resultats"?"btn-primary":"btn-outline"}`} onClick={() => setTab("resultats")}>
          Résultats {liste.length > 0 && `(${liste.length})`}
        </button>
      </div>

      {tab === "saisie" && (
        <div className="panel">
          {error && <div className="alert alert-error" style={{ marginBottom:12 }}>{error}</div>}

          {/* Enrichissement */}
          {liste.length > 0 && (
            <div className="form-group" style={{ marginBottom:14 }}>
              <label>Enrichir une modélisation existante (même produit / machine)</label>
              <select value={enrichirId || ""} onChange={e => setEnrichirId(e.target.value || null)}>
                <option value="">Nouvelle modélisation</option>
                {liste.map(pp => <option key={pp.id} value={pp.id}>#{pp.id} — {pp.nom_produit}</option>)}
              </select>
              {enrichirId && (
                <div className="alert alert-info" style={{ marginTop:6, padding:"6px 10px" }}>
                  Les nouvelles données seront fusionnées avec la modélisation #{enrichirId}
                </div>
              )}
            </div>
          )}

          {/* Toggle fichier */}
          <div style={{ display:"flex", gap:8, marginBottom:14, alignItems:"center" }}>
            <label style={{ display:"flex", alignItems:"center", gap:6, fontSize:13, cursor:"pointer" }}>
              <input type="checkbox" checked={avecFichier} onChange={e => setAvecFichier(e.target.checked)} style={{ width:"auto" }} />
              Inclure des fichiers (gamme, plan de contrôle, rapport d'audit, spécification — plusieurs acceptés)
            </label>
          </div>

          {/* Zone upload */}
          {avecFichier && (
            <div>
              <div onClick={() => fileRef.current?.click()} className="upload-zone" style={{ marginBottom:8 }}>
                <input ref={fileRef} type="file" accept=".xlsx,.csv,.pdf" multiple style={{ display:"none" }}
                  onChange={e => setFichiers(prev => [...prev, ...Array.from(e.target.files)])} />
                {fichiers.length === 0
                  ? <span style={{ color:"var(--text-light)" }}>Cliquez pour sélectionner (xlsx, csv, pdf) — plusieurs fichiers acceptés</span>
                  : <span><strong>{fichiers.length} fichier(s) sélectionné(s)</strong></span>}
              </div>
              {fichiers.map((f, i) => (
                <div key={i} style={{ display:"flex", justifyContent:"space-between", fontSize:12, padding:"3px 8px", background:"var(--bg)", borderRadius:4, marginBottom:3 }}>
                  <span>{f.name} — {(f.size/1024).toFixed(0)} KB</span>
                  <button style={{ border:"none", background:"none", color:"var(--danger)", cursor:"pointer" }}
                    onClick={() => setFichiers(p => p.filter((_,j) => j !== i))}>✕</button>
                </div>
              ))}
            </div>
          )}

          {/* Formulaire */}
          <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:12 }}>
            <div className="form-group">
              <label>Nom du produit / machine *</label>
              <input value={form.nom_produit} onChange={set("nom_produit")} />
            </div>
            <div className="form-group">
              <label>Famille</label>
              <input value={form.famille} onChange={set("famille")} />
            </div>
            <div className="form-group">
              <label>Variantes</label>
              <input value={form.variantes} onChange={set("variantes")} />
            </div>
            <div className="form-group">
              <label>Fonctions principales</label>
              <input value={form.fonctions} onChange={set("fonctions")} />
            </div>
            <div className="form-group">
              <label>Exigences client</label>
              <textarea rows={2} value={form.exigences_client} onChange={set("exigences_client")} />
            </div>
            <div className="form-group">
              <label>Exigences normatives</label>
              <textarea rows={2} value={form.exigences_normatives} onChange={set("exigences_normatives")} />
            </div>
            <div className="form-group" style={{ gridColumn:"1/-1" }}>
              <label>Opérations du process</label>
              <textarea rows={2} value={form.operations} onChange={set("operations")} />
            </div>
            <div className="form-group">
              <label>Équipements / machines</label>
              <textarea rows={2} value={form.equipements} onChange={set("equipements")} />
            </div>
            <div className="form-group">
              <label>Paramètres clés</label>
              <textarea rows={2} value={form.parametres} onChange={set("parametres")} />
            </div>
            <div className="form-group" style={{ gridColumn:"1/-1" }}>
              <label>Contrôles existants</label>
              <textarea rows={2} value={form.controles} onChange={set("controles")} />
            </div>
            <div className="form-group" style={{ gridColumn:"1/-1" }}>
              <label>NC / défauts observés (données terrain)</label>
              <textarea rows={2} value={form.nc_observees} onChange={set("nc_observees")} />
            </div>
            <div className="form-group">
              <label>Causes connues</label>
              <textarea rows={2} value={form.causes_connues} onChange={set("causes_connues")} />
            </div>
            <div className="form-group">
              <label>Effets constatés</label>
              <textarea rows={2} value={form.effets} onChange={set("effets")} />
            </div>
            <div className="form-group">
              <label>Source des données</label>
              <input value={form.source_nc} onChange={set("source_nc")} />
            </div>
          </div>

          {loading && (
            <div style={{ marginTop:16 }}>
              <div style={{ display:"flex", justifyContent:"space-between", fontSize:12, marginBottom:4 }}>
                <span style={{ color:"var(--text-light)" }}>{progress.message}</span>
                <span style={{ fontWeight:500 }}>{pct}%</span>
              </div>
              <div className="progress-bar"><div className="progress-fill" style={{ width:`${pct}%` }} /></div>
            </div>
          )}

          <div style={{ marginTop:16, display:"flex", gap:8 }}>
            <button className="btn btn-primary" onClick={lancer} disabled={loading}>
              {loading
                ? <><span className="spinner" />Analyse en cours...</>
                : enrichirId ? "Enrichir la modélisation" : "Lancer l'Agent 1"}
            </button>
            <button className="btn btn-outline" onClick={() => { setForm(EMPTY); setFichiers([]); setAvecFichier(false); setEnrichirId(null); setError(""); }}>
              Réinitialiser
            </button>
          </div>
        </div>
      )}

      {tab === "resultats" && (
        <div>
          {/* Liste modélisations */}
          {liste.length > 0 && (
            <div className="table-wrap" style={{ marginBottom:16 }}>
              <div className="table-header">
                <span className="table-title">Modélisations enregistrées ({liste.length})</span>
              </div>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr><th>ID</th><th>Produit / Machine</th><th>Famille</th><th>Opérations</th><th>CTQ</th><th>Source</th><th>Date</th><th></th></tr>
                  </thead>
                  <tbody>
                    {liste.map(pp => (
                      <tr key={pp.id} onClick={() => chargerDetail(pp.id)}
                        style={{ cursor:"pointer", background:selected?.id===pp.id?"#eaf2fb":undefined }}>
                        <td><small style={{ fontFamily:"monospace" }}>#{pp.id}</small></td>
                        <td><strong>{pp.nom_produit}</strong></td>
                        <td><small>{pp.famille || "—"}</small></td>
                        <td>
                          <span style={{ fontWeight:600 }}>{pp.nb_operations}</span>
                          {pp.operations_noms?.length > 0 && (
                            <div style={{ fontSize:10, color:"var(--text-light)" }}>
                              {pp.operations_noms.slice(0,3).join(", ")}{pp.operations_noms.length>3?"...":""}
                            </div>
                          )}
                        </td>
                        <td>
                          <span style={{ fontWeight:600 }}>{pp.nb_ctq}</span>
                          {pp.ctq_noms?.length > 0 && (
                            <div style={{ fontSize:10, color:"var(--text-light)" }}>
                              {pp.ctq_noms.slice(0,2).join(", ")}{pp.ctq_noms.length>2?"...":""}
                            </div>
                          )}
                        </td>
                        <td><small>{pp.source}</small></td>
                        <td><small>{pp.created_at ? new Date(pp.created_at).toLocaleDateString("fr-FR") : "—"}</small></td>
                        <td onClick={e => e.stopPropagation()}>
                          <div style={{ display:"flex", gap:4 }}>
                            <button className="btn btn-outline btn-sm" style={{ fontSize:10, padding:"2px 8px" }}
                              onClick={() => { setEnrichirId(String(pp.id)); setAvecFichier(true); setTab("saisie"); }}>
                              Enrichir
                            </button>
                            <button className="btn btn-sm" style={{ background:"#fde8e8", color:"var(--danger)", padding:"2px 8px", fontSize:10 }}
                              onClick={e => supprimer(pp.id, e)}>Supprimer</button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Détail modélisation */}
          {m && (
            <div>
              <div className="panel">
                <div className="panel-title">{m.produit?.nom || selected?.nom_produit}</div>
                {m.produit?.description && (
                  <div style={{ fontSize:13, color:"var(--text-light)", marginBottom:10 }}>{m.produit.description}</div>
                )}
                <div style={{ display:"grid", gridTemplateColumns:"repeat(4,1fr)", gap:12 }}>
                  <div className="card"><div className="card-label">Famille</div><div style={{ fontWeight:600, marginTop:4 }}>{m.produit?.famille || "—"}</div></div>
                  <div className="card"><div className="card-label">CTQ</div><div className="card-value blue">{m.ctq?.length || 0}</div></div>
                  <div className="card"><div className="card-label">Opérations</div><div className="card-value blue">{m.process?.operations?.length || 0}</div></div>
                  <div className="card"><div className="card-label">Zones à risque</div><div className="card-value orange">{m.zones_risque?.length || 0}</div></div>
                </div>
                {m.produit?.fonctions?.length > 0 && (
                  <div style={{ marginTop:10, fontSize:13 }}><strong>Fonctions :</strong> {m.produit.fonctions.join(" — ")}</div>
                )}
                {m.exigences?.client?.length > 0 && (
                  <div style={{ marginTop:4, fontSize:13 }}><strong>Exigences client :</strong> {m.exigences.client.join(", ")}</div>
                )}
                {m.exigences?.normatives?.length > 0 && (
                  <div style={{ marginTop:4, fontSize:13 }}><strong>Normes :</strong> {m.exigences.normatives.join(", ")}</div>
                )}
              </div>

              {/* CTQ */}
              {m.ctq?.length > 0 && (
                <div className="table-wrap" style={{ marginBottom:16 }}>
                  <div className="table-header"><span className="table-title">CTQ — Caractéristiques Critiques</span></div>
                  <table>
                    <thead><tr><th>Réf.</th><th>Désignation</th><th>Spécification</th><th>Unité</th><th>Critique</th></tr></thead>
                    <tbody>
                      {m.ctq.map((c,i) => (
                        <tr key={i}>
                          <td><span className="badge badge-blue">{c.id}</span></td>
                          <td><strong>{c.designation}</strong></td>
                          <td>{c.specification}</td>
                          <td>{c.unite || "—"}</td>
                          <td>{c.critique ? <span className="badge badge-red">Oui</span> : <span className="badge badge-gray">Non</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Opérations */}
              {m.process?.operations?.length > 0 && (
                <div className="table-wrap" style={{ marginBottom:16 }}>
                  <div className="table-header"><span className="table-title">Opérations du Process</span></div>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Réf.</th><th>Opération</th><th>CTQ impactées</th>
                          <th>Équipements</th><th>Paramètres clés</th>
                          <th>Contrôles</th><th>Causes / Effets / Réclamations</th>
                          <th>Fréquence panne</th>
                        </tr>
                      </thead>
                      <tbody>
                        {m.process.operations.map((op,i) => (
                          <tr key={i}>
                            <td><span className="badge badge-blue">{op.id}</span></td>
                            <td>
                              <strong>{op.nom}</strong>
                              {op.description && <div style={{ fontSize:11, color:"var(--text-light)" }}>{op.description}</div>}
                            </td>
                            <td>{op.ctq_impactees?.map(c => <span key={c} className="badge badge-orange" style={{ marginRight:3 }}>{c}</span>)}</td>
                            <td><small>{op.equipements?.join(", ") || "—"}</small></td>
                            <td><small>{op.parametres_cles?.map((p,j) => <div key={j}>• {p}</div>) || "—"}</small></td>
                            <td>
                              <small>
                                {op.controles_preventifs?.map((c,j) => <div key={j} style={{ color:var_green }}>▶ {c}</div>)}
                                {op.controles_detectifs?.map((c,j)  => <div key={j} style={{ color:"#2471a3" }}>◉ {c}</div>)}
                              </small>
                            </td>
                            <td>
                              <small>
                                {op.causes_connues?.length>0 && <div><strong>Causes:</strong> {op.causes_connues.join(", ")}</div>}
                                {op.effets_observes?.length>0 && <div><strong>Effets:</strong> {op.effets_observes.join(", ")}</div>}
                                {op.reclamations_clients?.length>0 && <div style={{ color:"var(--danger)" }}><strong>Réclamations:</strong> {op.reclamations_clients.join(", ")}</div>}
                                {op.actions_correctives?.length>0 && <div style={{ color:"var(--success)" }}><strong>AC:</strong> {op.actions_correctives.join(", ")}</div>}
                              </small>
                            </td>
                            <td>
                              <small>
                                {op.frequence_panne || "—"}
                                {op.temps_retour_panne && <div>Retour: {op.temps_retour_panne}</div>}
                              </small>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Historique */}
              {m.historique && Object.values(m.historique).some(v => Array.isArray(v) && v.length > 0) && (
                <div className="panel" style={{ marginBottom:16 }}>
                  <div className="panel-title">Historique — Audits / Incidents / NC récurrentes</div>
                  <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:12, fontSize:12 }}>
                    {m.historique.audits?.length > 0 && (
                      <div><strong>Audits :</strong>{m.historique.audits.map((a,i) => <div key={i}>{renderHistory(a)}</div>)}</div>
                    )}
                    {m.historique.incidents?.length > 0 && (
                      <div><strong>Incidents :</strong>{m.historique.incidents.map((a,i) => <div key={i}>{renderHistory(a)}</div>)}</div>
                    )}
                    {m.historique.nc_historiques?.length > 0 && (
                      <div><strong>NC récurrentes :</strong>{m.historique.nc_historiques.map((a,i) => <div key={i}>{renderHistory(a)}</div>)}</div>
                    )}
                    {m.historique.tendances?.length > 0 && (
                      <div><strong>Tendances :</strong>{m.historique.tendances.map((a,i) => <div key={i}>{renderHistory(a)}</div>)}</div>
                    )}
                  </div>
                </div>
              )}

              {/* Matrice */}
              {m.matrice_op_ctq && Object.keys(m.matrice_op_ctq).length > 0 && (
                <div className="table-wrap" style={{ marginBottom:16 }}>
                  <div className="table-header"><span className="table-title">Matrice Opération ↔ CTQ</span></div>
                  <table>
                    <thead><tr><th>Opération</th><th>CTQ impactées</th></tr></thead>
                    <tbody>
                      {Object.entries(m.matrice_op_ctq).map(([op,ctqs]) => (
                        <tr key={op}>
                          <td><span className="badge badge-blue">{op}</span></td>
                          <td>{(Array.isArray(ctqs)?ctqs:[]).map(c => <span key={c} className="badge badge-orange" style={{ marginRight:3 }}>{c}</span>)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Zones à risque */}
              {m.zones_risque?.length > 0 && (
                <div className="panel">
                  <div className="panel-title">Zones à risque identifiées</div>
                  {m.zones_risque.map((z,i) => <div key={i} className="alert alert-warning" style={{ marginBottom:6 }}>{typeof z==="object"?JSON.stringify(z):z}</div>)}
                </div>
              )}

              {/* Synthèse */}
              {m.synthese && (
                <div className="panel">
                  <div className="panel-title">Synthèse</div>
                  <p style={{ fontSize:13, lineHeight:1.7 }}>{typeof m.synthese==="object"?JSON.stringify(m.synthese):m.synthese}</p>
                  <div style={{ marginTop:10, fontSize:12, color:"var(--text-light)" }}>
                    ID #{selected?.id} — Disponible dans l'Agent 2 via la liste déroulante
                  </div>
                </div>
              )}
            </div>
          )}

          {!m && liste.length === 0 && (
            <div style={{ textAlign:"center", padding:40, color:"var(--text-light)", fontSize:13 }}>
              Aucune modélisation. Allez dans "Saisie" pour lancer l'Agent 1.
            </div>
          )}
        </div>
      )}
    </div>
  );
}

const var_green = "#1e8449";

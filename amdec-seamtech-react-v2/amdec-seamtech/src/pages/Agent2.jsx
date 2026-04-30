import React, { useState, useEffect } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";
const NC  = { Rouge:"#c0392b", Orange:"#d35400", Jaune:"#d4ac0d", Vert:"#1e8449" };
const NB  = { Rouge:"#fde8e8", Orange:"#fdebd0", Jaune:"#fef9e7", Vert:"#e8f8f0" };
const niveauColor = n => NC[n] || "#666";
const niveauBg    = n => NB[n] || "#f9f9f9";
const BadgeNiveau = ({ n }) => (
  <span style={{ padding:"2px 7px", borderRadius:4, fontSize:11, fontWeight:600,
    background:niveauBg(n), color:niveauColor(n) }}>{n || "—"}</span>
);
const BadgeCouv = ({ c }) => (
  <span className={`badge ${{OK:"badge-green",partielle:"badge-orange"}[c]||"badge-red"}`}>{c||"absente"}</span>
);

export default function Agent2() {
  const [modeles,      setModeles]      = useState([]);
  const [agent1Id,     setAgent1Id]     = useState("");
  const [contexte,     setContexte]     = useState("");
  const [focalisation, setFocalisation] = useState("equilibre");
  const [loading,      setLoading]      = useState(false);
  const [progress,     setProgress]     = useState({ step:0, total:6, message:"" });
  const [defauts,      setDefauts]      = useState([]);
  const [synthese,     setSynthese]     = useState(null);
  const [auditTrail,   setAuditTrail]   = useState(null);
  const [modesBase,    setModesBase]    = useState([]);
  const [expanded,     setExpanded]     = useState(null);
  const [editing,      setEditing]      = useState(null);
  const [editData,     setEditData]     = useState({});
  const [error,        setError]        = useState("");
  const [tab,          setTab]          = useState("saisie");

  useEffect(() => {
    fetch(`${API}/api/agent1/`).then(r => r.json()).then(setModeles).catch(() => {});
    chargerBase();
  }, []);

  const chargerBase = async () => {
    try { setModesBase(await (await fetch(`${API}/api/agent2/`)).json()); } catch {}
  };

  const chargerParProduit = async (ppId) => {
    try { setModesBase(await (await fetch(`${API}/api/agent2/par-produit/${ppId}`)).json()); } catch {}
  };

  const lancer = async () => {
    if (!agent1Id) { setError("Sélectionnez une modélisation Agent 1."); return; }
    setError(""); setLoading(true); setDefauts([]); setSynthese(null);
    setProgress({ step:0, total:6, message:"Démarrage..." });

    const fd = new FormData();
    fd.append("agent1_id",     agent1Id);
    fd.append("contexte_texte",contexte);
    fd.append("focalisation",  focalisation);

    try {
      const res = await fetch(`${API}/api/agent2/stream`, { method:"POST", body:fd });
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
        buf += dec.decode(value, { stream:true });
        const lines = buf.split("\n"); buf = lines.pop();
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const ev = JSON.parse(line.slice(6));
            if (ev.type === "progress") setProgress({ step:ev.step, total:ev.total, message:ev.message });
            if (ev.type === "done") {
              setDefauts(ev.defauts || []); setSynthese(ev.synthese || null);
              setAuditTrail(ev.audit_trail || null);
              setTab("resultats"); chargerParProduit(agent1Id);
            }
            if (ev.type === "error") setError(ev.message);
          } catch {}
        }
      }
    } catch (e) { setError(e.message); }
    setLoading(false);
  };

  const valider = async (id) => {
    await fetch(`${API}/api/agent2/${id}/valider`, { method:"PUT" });
    chargerBase();
  };

  const supprimer = async (id) => {
    if (!window.confirm("Supprimer ce mode de défaillance ?")) return;
    await fetch(`${API}/api/agent2/${id}`, { method:"DELETE" });
    chargerBase(); setModesBase(p => p.filter(m => m.id !== id));
  };

  const sauvegarderEdit = async (id) => {
    await fetch(`${API}/api/agent2/${id}`, {
      method:"PUT", headers:{"Content-Type":"application/json"},
      body: JSON.stringify(editData),
    });
    setEditing(null); chargerBase();
  };

  const display = defauts.length > 0 ? defauts : modesBase;
  const pct     = progress.total > 0 ? Math.round((progress.step / progress.total) * 100) : 0;
  const sel     = modeles.find(m => String(m.id) === String(agent1Id));

  return (
    <div>
      <div className="page-title">Agent 2 — Défauts / Causes / Effets</div>

      <div style={{ display:"flex", gap:8, marginBottom:16 }}>
        <button className={`btn btn-sm ${tab==="saisie"?"btn-primary":"btn-outline"}`} onClick={() => setTab("saisie")}>Paramétrage</button>
        <button className={`btn btn-sm ${tab==="resultats"?"btn-primary":"btn-outline"}`} onClick={() => setTab("resultats")}>
          Analyse AMDEC {modesBase.length > 0 && `(${modesBase.length} modes)`}
        </button>
      </div>

      {tab === "saisie" && (
        <div className="panel">
          {error && <div className="alert alert-error" style={{ marginBottom:12 }}>{error}</div>}

          <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:12 }}>
            <div className="form-group" style={{ gridColumn:"1/-1" }}>
              <label>Produit / Process à analyser (Agent 1) *</label>
              <select value={agent1Id} onChange={e => { setAgent1Id(e.target.value); if(e.target.value) chargerParProduit(e.target.value); }}>
                <option value="">— Sélectionner —</option>
                {modeles.map(m => (
                  <option key={m.id} value={m.id}>
                    #{m.id} — {m.nom_produit} ({m.nb_operations} opérations, {m.nb_ctq} CTQ)
                  </option>
                ))}
              </select>
              {modeles.length === 0 && (
                <div className="alert alert-warning" style={{ marginTop:6 }}>Lancez d'abord l'Agent 1.</div>
              )}
              {sel && (
                <div style={{ marginTop:6, padding:"8px 12px", background:"var(--bg)", borderRadius:6, fontSize:12 }}>
                  <strong>Opérations :</strong> {sel.operations_noms?.join(", ") || "—"}
                  <br /><strong>CTQ :</strong> {sel.ctq_noms?.join(", ") || "—"}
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
            <div style={{ marginTop:16 }}>
              <div style={{ display:"flex", justifyContent:"space-between", fontSize:12, marginBottom:4 }}>
                <span style={{ color:"var(--text-light)" }}>{progress.message}</span>
                <span style={{ fontWeight:500 }}>{pct}%</span>
              </div>
              <div className="progress-bar"><div className="progress-fill" style={{ width:`${pct}%` }} /></div>
            </div>
          )}

          <div style={{ marginTop:16 }}>
            <button className="btn btn-primary" onClick={lancer} disabled={loading || !agent1Id}>
              {loading ? <><span className="spinner" />Génération AMDEC...</> : "Lancer l'Agent 2"}
            </button>
          </div>
        </div>
      )}

      {tab === "resultats" && (
        <div>
          {/* Synthèse */}
          {(synthese || display.length > 0) && (
            <div className="panel" style={{ marginBottom:16 }}>
              <div className="panel-title">Synthèse AMDEC — Agent 2</div>
              <div className="cards-row">
                {[
                  ["Total défauts",       synthese?.total_defauts || display.length, "blue"],
                  ["Rouge > 50",          synthese?.rouge  || display.filter(d=>(d.criticite||(d.frequence*d.gravite))>50).length, "red"],
                  ["Orange 31-50",        synthese?.orange || 0, "orange"],
                  ["Jaune 16-30",         synthese?.jaune  || 0, "blue"],
                  ["Vert ≤ 15",           synthese?.vert   || 0, "green"],
                  ["Criticité max",        synthese?.criticite_max || Math.max(...display.map(d=>d.criticite||(d.frequence||0)*(d.gravite||0)),0), "red"],
                ].map(([l,v,c]) => (
                  <div key={l} className="card"><div className="card-label">{l}</div><div className={`card-value ${c}`}>{v}</div></div>
                ))}
              </div>
              {synthese?.operations_a_risque?.length > 0 && (
                <div style={{ marginTop:10 }}>
                  <div style={{ fontSize:12, fontWeight:500, marginBottom:4 }}>Opérations à risque prioritaires</div>
                  {synthese.operations_a_risque.map((op,i) => (
                    <div key={i} className="alert alert-warning" style={{ marginBottom:4, padding:"5px 10px" }}>{op}</div>
                  ))}
                </div>
              )}
              {auditTrail && (
                <div style={{ marginTop:8, fontSize:11, color:"var(--text-light)" }}>
                  Sources : {(auditTrail.sources || []).join(", ")} | Doublons supprimés : {auditTrail.doublons_supprimes || 0}
                </div>
              )}
            </div>
          )}

          {/* Table AMDEC */}
          <div className="table-wrap">
            <div className="table-header">
              <span className="table-title">Table AMDEC — Modes de Défaillance ({display.length})</span>
              <button className="btn btn-outline btn-sm" onClick={chargerBase}>Actualiser</button>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>N°</th><th>Opération</th><th>CTQ</th><th>Mode de défaillance</th>
                    <th>Type</th><th>Catégorie</th><th>Cause principale</th><th>Effet produit</th>
                    <th>Couverture</th><th>F</th><th>G</th><th>C=F×G</th><th>Niveau</th>
                    <th>C' résid.</th><th>Validation</th><th></th>
                  </tr>
                </thead>
                <tbody>
                  {display.length === 0 ? (
                    <tr><td colSpan={16} className="no-data">Lancez l'Agent 2 pour générer l'analyse AMDEC</td></tr>
                  ) : display.map((d, i) => {
                    const isBD    = !!d.id;
                    const critVal = isBD ? d.criticite : (d.frequence||0)*(d.gravite||0);
                    const critRes = isBD ? d.criticite_residuelle : d.criticite_residuelle;
                    const niv     = isBD ? d.niveau_criticite : (critVal>50?"Rouge":critVal>30?"Orange":critVal>15?"Jaune":"Vert");
                    let effetProd = "";
                    try {
                      const ef = d.effets ? (typeof d.effets === "string" ? JSON.parse(d.effets) : d.effets) : {};
                      effetProd = ef.produit || d.effet_produit || "";
                    } catch { effetProd = d.effet_produit || ""; }
                    const causePrincipale = d.cause_machine || d.cause_methode || d.cause_main_oeuvre ||
                                           d.causes_6m?.machine || d.causes_6m?.methode || "";
                    const isExp = expanded === (d.id || i);
                    const isEd  = editing  === (d.id || i);

                    return (
                      <React.Fragment key={d.id || i}>
                        <tr onClick={() => !isEd && setExpanded(isExp ? null : (d.id || i))}
                          style={{ cursor:"pointer", background:isExp?"#f8faff":undefined }}>
                          <td>{d.operation_numero || i+1}</td>
                          <td><small>{d.operation || "—"}</small></td>
                          <td><small style={{ color:"#1a5276" }}>{d.ctq || d.ctq_liee || "—"}</small></td>
                          <td style={{ maxWidth:180 }}><small><strong>{d.mode_defaillance || d.defaut}</strong></small></td>
                          <td><span className="badge badge-blue">{d.type_defaillance || d.type_defaut || "—"}</span></td>
                          <td>
                            <span className={`badge ${d.categorie_defaillance==="Critique"||d.categorie==="Critique"?"badge-red":d.categorie_defaillance==="Majeure"||d.categorie==="Majeure"?"badge-orange":"badge-gray"}`}>
                              {d.categorie_defaillance || d.categorie || "—"}
                            </span>
                          </td>
                          <td style={{ maxWidth:150 }}><small>{causePrincipale.substring(0,60) || "—"}</small></td>
                          <td style={{ maxWidth:150 }}><small>{effetProd.substring(0,60) || "—"}</small></td>
                          <td><BadgeCouv c={d.couverture_controle || d.controles_existants?.couverture} /></td>
                          <td style={{ textAlign:"center", fontWeight:600 }}>{d.frequence || "—"}</td>
                          <td style={{ textAlign:"center", fontWeight:600 }}>{d.gravite || "—"}</td>
                          <td style={{ textAlign:"center", fontWeight:700, color:niveauColor(niv), background:niveauBg(niv) }}>
                            {critVal || "—"}
                          </td>
                          <td><BadgeNiveau n={niv} /></td>
                          <td style={{ textAlign:"center", fontWeight:600 }}>{critRes || "—"}</td>
                          <td>
                            {d.statut_validation === "validé"
                              ? <span className="badge badge-green">Validé</span>
                              : <span className="badge badge-orange">À valider</span>}
                          </td>
                          <td onClick={e => e.stopPropagation()}>
                            <div style={{ display:"flex", gap:3 }}>
                              {d.id && d.statut_validation !== "validé" && (
                                <button className="btn btn-sm" style={{ background:"#d5f5e3", color:"#1e8449", padding:"2px 6px", fontSize:10 }}
                                  onClick={() => valider(d.id)}>Valider</button>
                              )}
                              {d.id && (
                                <button className="btn btn-outline btn-sm" style={{ padding:"2px 6px", fontSize:10 }}
                                  onClick={() => { setEditing(d.id||i); setEditData({ frequence:d.frequence, gravite:d.gravite }); }}>
                                  Modifier
                                </button>
                              )}
                              {d.id && (
                                <button className="btn btn-sm" style={{ background:"#fde8e8", color:"var(--danger)", padding:"2px 6px", fontSize:10 }}
                                  onClick={() => supprimer(d.id)}>✕</button>
                              )}
                            </div>
                          </td>
                        </tr>

                        {isEd && d.id && (
                          <tr>
                            <td colSpan={16} style={{ background:"#fffde7", padding:12 }}>
                              <div style={{ display:"flex", gap:16, alignItems:"flex-end" }}>
                                {[["frequence","F (1-10)"],["gravite","G (1-10)"]].map(([k,label]) => (
                                  <div key={k} className="form-group" style={{ minWidth:90 }}>
                                    <label>{label}</label>
                                    <input type="number" min={1} max={10} value={editData[k]||""} style={{ width:65 }}
                                      onChange={e => setEditData(p => ({...p,[k]:parseInt(e.target.value)}))} />
                                  </div>
                                ))}
                                <div style={{ fontSize:13, fontWeight:600 }}>
                                  C = {(editData.frequence||0)*(editData.gravite||0)}
                                </div>
                                <button className="btn btn-primary btn-sm" onClick={() => sauvegarderEdit(d.id)}>Sauvegarder</button>
                                <button className="btn btn-outline btn-sm" onClick={() => setEditing(null)}>Annuler</button>
                              </div>
                            </td>
                          </tr>
                        )}

                        {isExp && !isEd && (
                          <tr>
                            <td colSpan={16} style={{ background:"#f8faff", padding:16 }}>
                              <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr 1fr", gap:16, fontSize:12 }}>
                                <div>
                                  <div style={{ fontWeight:600, marginBottom:8 }}>Causes 6M</div>
                                  {[
                                    ["Main d'œuvre", d.cause_main_oeuvre || d.causes_6m?.main_oeuvre],
                                    ["Machine",      d.cause_machine     || d.causes_6m?.machine],
                                    ["Méthode",      d.cause_methode     || d.causes_6m?.methode],
                                    ["Matière",      d.cause_matiere     || d.causes_6m?.matiere],
                                    ["Milieu",       d.cause_milieu      || d.causes_6m?.milieu],
                                    ["Mesure",       d.cause_mesure      || d.causes_6m?.mesure],
                                  ].filter(([,v])=>v).map(([label,val]) => (
                                    <div key={label} style={{ marginBottom:5, padding:"4px 8px", background:"white", borderRadius:4, border:"0.5px solid var(--border)" }}>
                                      <strong>{label} :</strong> {val}
                                    </div>
                                  ))}
                                </div>
                                <div>
                                  <div style={{ fontWeight:600, marginBottom:8 }}>Effets</div>
                                  {(() => {
                                    let ef = {};
                                    try { ef = d.effets ? (typeof d.effets==="string"?JSON.parse(d.effets):d.effets) : {}; } catch {}
                                    return [
                                      ["Produit",    ef.produit    || d.effet_produit],
                                      ["Client",     ef.client     || d.effet_client],
                                      ["Entreprise", ef.entreprise || d.effet_entreprise],
                                      ["Conformité", ef.conformite || d.effet_conformite],
                                    ].filter(([,v])=>v).map(([label,val]) => (
                                      <div key={label} style={{ marginBottom:5, padding:"4px 8px", background:"white", borderRadius:4, border:"0.5px solid var(--border)" }}>
                                        <strong>{label} :</strong> {val}
                                      </div>
                                    ));
                                  })()}
                                </div>
                                <div>
                                  <div style={{ fontWeight:600, marginBottom:8 }}>Contrôles & Actions</div>
                                  {d.controles_detection && (
                                    <div style={{ marginBottom:6 }}><strong>Détection :</strong> {d.controles_detection}</div>
                                  )}
                                  {(() => {
                                    try {
                                      const ac = JSON.parse(d.actions_correctives || "[]");
                                      return ac.length > 0 && (
                                        <div style={{ marginBottom:6 }}>
                                          <strong>Actions correctives :</strong>
                                          {ac.map((a,j) => <div key={j}>• {a}</div>)}
                                        </div>
                                      );
                                    } catch { return null; }
                                  })()}
                                  {(() => {
                                    try {
                                      const ap = JSON.parse(d.actions_preventives || "[]");
                                      return ap.length > 0 && (
                                        <div>
                                          <strong>Actions préventives :</strong>
                                          {ap.map((a,j) => <div key={j}>• {a}</div>)}
                                        </div>
                                      );
                                    } catch { return null; }
                                  })()}
                                  {(d.responsable_action || d.delai_action) && (
                                    <div style={{ marginTop:6, fontSize:11, color:"var(--text-light)" }}>
                                      {d.responsable_action && <span>Resp : {d.responsable_action}</span>}
                                      {d.delai_action && <span style={{ marginLeft:8 }}>Délai : {d.delai_action}</span>}
                                    </div>
                                  )}
                                  <div style={{ marginTop:8, fontSize:11, color:"var(--text-light)" }}>
                                    Source : {d.source_donnees}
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
    </div>
  );
}

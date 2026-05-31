import React, { useRef, useEffect } from "react";
const API = process.env.REACT_APP_API_URL || "http://localhost:8000";
const EMPTY = {
  nom_produit:"",famille:"",variantes:"",fonctions:"",
  exigences_client:"",exigences_normatives:"",operations:"",
  equipements:"",parametres:"",controles:"",
  nc_observees:"",causes_connues:"",effets:"",source_nc:""
};

// ─── Helpers ─────────────────────────────────────────────────

function toStr(val) {
  if (val === null || val === undefined) return "";
  if (typeof val === "boolean") return val ? "Oui" : "Non";
  if (typeof val === "number") return String(val);
  if (typeof val === "string") return val.trim();
  if (Array.isArray(val)) return val.map(toStr).filter(Boolean).join(", ");
  if (typeof val === "object") {
    if (val.date && (val.description || val.description_complete)) {
      const date = toStr(val.date);
      const desc = toStr(val.description || val.description_complete || "");
      return [date, desc].filter(Boolean).join(" - ");
    }
    if (val.code && val.description) {
      return `${toStr(val.code)} - ${toStr(val.description || "")}`;
    }
    if (val.date && val.resultat) {
      const parts = [toStr(val.date), toStr(val.resultat), toStr(val.observations || "")].filter(s => s && !isEmpty(s));
      return parts.join(" — ");
    }
    const parts = Object.values(val).map(toStr).filter(Boolean);
    return parts.join(" - ");
  }
  return String(val);
}

function isEmpty(v) {
  if (v === null || v === undefined) return true;
  const s = toStr(v).toLowerCase().trim();
  return s === "" || s === "—" || s === "-" || s === "non spécifié"
      || s === "information non disponible" || s === "informations non disponibles"
      || s === "n/a" || s === "null" || s === "undefined" || s === "à compléter";
}

function cleanList(arr) {
  if (!Array.isArray(arr)) return [];
  return arr.map(toStr).filter(s => !isEmpty(s));
}

function formatDate(dateStr) {
  if (!dateStr) return "";
  const s = toStr(dateStr).trim();
  if (/^\d{2}\/\d{2}\/\d{4}$/.test(s)) return s;
  try {
    const d = new Date(s);
    if (!isNaN(d.getTime())) return d.toLocaleDateString("fr-FR");
  } catch {}
  return s;
}

function renderHistItem(item) {
  const s = toStr(item);
  if (isEmpty(s)) return null;
  const match = s.match(/^(\d{4}-\d{2}-\d{2})\s*[-–]\s*(.+)$/);
  if (match) {
    const date = formatDate(match[1]);
    return `${date} - ${match[2].trim()}`;
  }
  return s;
}

function renderAudit(a) {
  if (!a) return null;
  if (typeof a === "string") return isEmpty(a) ? null : a;
  if (typeof a === "object") {
    const date = formatDate(a.date || "");
    const res = toStr(a.resultat || "");
    const obs = toStr(a.observations || "");
    const parts = [date, res, obs].filter(s => s && !isEmpty(s));
    return parts.length ? parts.join(" — ") : null;
  }
  return toStr(a);
}

export default function Agent1({ state, setState }) {
  const { loading, progress, error, tab, liste, selected, enrichirId, fichiers } = state;
  const [form, setFormLocal] = React.useState(EMPTY);
  const [avecFichier, setAvec] = React.useState(false);
  const fileRef = useRef();
  const set = k => e => setFormLocal(f => ({ ...f, [k]: e.target.value }));
  const upd = p => setState(prev => ({ ...prev, ...p }));

  useEffect(() => { if (liste.length === 0) chargerListe(); }, []);

  const chargerListe = async () => {
    try {
      const data = await (await fetch(`${API}/api/agent1/`)).json();
      upd({ liste: Array.isArray(data) ? data : [] });
    } catch {}
  };

  const chargerDetail = async id => {
    try {
      const d = await (await fetch(`${API}/api/agent1/${id}`)).json();
      upd({ selected: d, tab: "resultats" });
    } catch {}
  };

  const supprimer = async (id, e) => {
    e.stopPropagation();
    if (!window.confirm("Supprimer cette modélisation et toutes ses données ?")) return;
    await fetch(`${API}/api/agent1/${id}`, { method: "DELETE" });
    // Recharger la liste → les numero_affichage se recalculent automatiquement
    chargerListe();
    if (selected?.id === id) upd({ selected: null });
  };

  const lancer = async () => {
    if (!form.nom_produit.trim() && fichiers.length === 0) {
      upd({ error: "Renseignez le nom du produit ou uploadez au moins un fichier." }); return;
    }
    upd({ error: "", loading: true, progress: { step: 0, total: 6, message: "Demarrage..." } });
    const fd = new FormData();
    let endpoint = "";

    if (enrichirId) {
      endpoint = `/api/agent1/enrichir/${enrichirId}`;
      fichiers.forEach(f => fd.append("files", f));
      fd.append("operations", form.operations);
      fd.append("equipements", form.equipements);
      fd.append("controles", form.controles);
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
        throw new Error(e.detail || e.error || `Erreur ${res.status}`);
      }
      const reader = res.body.getReader(), dec = new TextDecoder();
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
              chargerListe(); // Recharge avec numero_affichage recalcules
              if (ev.modele?._id) chargerDetail(ev.modele._id);
              upd({ tab: "resultats", loading: false });
              setFormLocal(EMPTY); setAvec(false);
              upd({ fichiers: [], enrichirId: null });
            }
            if (ev.type === "error") upd({ error: ev.message, loading: false });
          } catch {}
        }
      }
    } catch (e) { upd({ error: e.message, loading: false }); }
  };

  const pct = (progress?.total || 0) > 0 ? Math.round(((progress?.step || 0) / progress.total) * 100) : 0;
  const m = selected?.modele;

  // ── Saisie ───────────────────────────────────────────────

  const renderSaisie = () => (
    <div className="panel">
      {error && <div className="alert alert-error" style={{ marginBottom: 12 }}>{error}</div>}

      {/* Select enrichissement : affiche "Produit N — nom" avec numero_affichage */}
      {liste.length > 0 && (
        <div className="form-group" style={{ marginBottom: 14 }}>
          <label>Enrichir une modélisation existante (meme produit / machine)</label>
          <select value={enrichirId || ""} onChange={e => upd({ enrichirId: e.target.value || null })}>
            <option value="">Nouvelle modélisation</option>
            {liste.map(pp => (
              <option key={pp.id} value={pp.id}>
                {/* numero_affichage vient du backend (1, 2, 3...) recalcule apres chaque suppression */}
                Produit {pp.numero_affichage || pp.id} — {pp.nom_produit}
              </option>
            ))}
          </select>
        </div>
      )}

      <div style={{ display: "flex", gap: 8, marginBottom: 14, alignItems: "center" }}>
        <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, cursor: "pointer" }}>
          <input type="checkbox" checked={avecFichier} onChange={e => setAvec(e.target.checked)} style={{ width: "auto" }} />
          Inclure des fichiers (gamme, plan de controle, rapport d'audit, specification)
        </label>
      </div>

      {avecFichier && (
        <div style={{ marginBottom: 14 }}>
          <div onClick={() => fileRef.current?.click()} className="upload-zone" style={{ marginBottom: 8 }}>
            <input ref={fileRef} type="file"
              accept=".xlsx,.xls,.csv,.pdf,.docx,.doc,.txt,.json"
              multiple style={{ display: "none" }}
              onChange={e => upd({ fichiers: [...fichiers, ...Array.from(e.target.files)] })} />
            {fichiers.length === 0
              ? <span style={{ color: "var(--text-light)" }}>Cliquez pour selectionner (xlsx, csv, pdf, docx, txt)</span>
              : <span><strong>{fichiers.length} fichier(s) selectionne(s)</strong></span>}
          </div>
          {fichiers.map((f, i) => (
            <div key={i} style={{ display: "flex", justifyContent: "space-between", fontSize: 12, padding: "3px 8px", background: "var(--bg)", borderRadius: 4, marginBottom: 3 }}>
              <span>{f.name} — {(f.size / 1024).toFixed(0)} KB</span>
              <button style={{ border: "none", background: "none", color: "var(--danger)", cursor: "pointer" }}
                onClick={() => upd({ fichiers: fichiers.filter((_, j) => j !== i) })}>x</button>
            </div>
          ))}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
        <div className="form-group"><label>Nom du produit / machine *</label><input value={form.nom_produit} onChange={set("nom_produit")} /></div>
        <div className="form-group"><label>Famille</label><input value={form.famille} onChange={set("famille")} /></div>
        <div className="form-group"><label>Variantes</label><input value={form.variantes} onChange={set("variantes")} /></div>
        <div className="form-group"><label>Fonctions principales</label><input value={form.fonctions} onChange={set("fonctions")} /></div>
        <div className="form-group"><label>Exigences client</label><textarea rows={2} value={form.exigences_client} onChange={set("exigences_client")} /></div>
        <div className="form-group"><label>Exigences normatives</label><textarea rows={2} value={form.exigences_normatives} onChange={set("exigences_normatives")} /></div>
        <div className="form-group" style={{ gridColumn: "1/-1" }}><label>Operations du process</label><textarea rows={2} value={form.operations} onChange={set("operations")} /></div>
        <div className="form-group"><label>Equipements / machines</label><textarea rows={2} value={form.equipements} onChange={set("equipements")} /></div>
        <div className="form-group"><label>Parametres cles</label><textarea rows={2} value={form.parametres} onChange={set("parametres")} /></div>
        <div className="form-group" style={{ gridColumn: "1/-1" }}><label>Controles existants</label><textarea rows={2} value={form.controles} onChange={set("controles")} /></div>
        <div className="form-group" style={{ gridColumn: "1/-1" }}><label>NC / defauts observes</label><textarea rows={2} value={form.nc_observees} onChange={set("nc_observees")} /></div>
        <div className="form-group"><label>Causes connues</label><textarea rows={2} value={form.causes_connues} onChange={set("causes_connues")} /></div>
        <div className="form-group"><label>Effets constates</label><textarea rows={2} value={form.effets} onChange={set("effets")} /></div>
        <div className="form-group"><label>Source des donnees</label><input value={form.source_nc} onChange={set("source_nc")} /></div>
      </div>

      {loading && (
        <div style={{ marginTop: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
            <span style={{ color: "var(--text-light)" }}>{progress?.message}</span>
            <span style={{ fontWeight: 500 }}>{pct}%</span>
          </div>
          <div className="progress-bar"><div className="progress-fill" style={{ width: `${pct}%` }} /></div>
        </div>
      )}

      <div style={{ marginTop: 16, display: "flex", gap: 8 }}>
        <button className="btn btn-primary" onClick={lancer} disabled={loading}>
          {loading ? <><span className="spinner" />Analyse en cours...</> : enrichirId ? "Enrichir la modelisation" : "Lancer l'Agent 1"}
        </button>
        <button className="btn btn-outline" onClick={() => { setFormLocal(EMPTY); setAvec(false); upd({ fichiers: [], enrichirId: null, error: "" }); }}>
          Reinitialiser
        </button>
      </div>
    </div>
  );

  // ── Liste ────────────────────────────────────────────────

  const renderListe = () => (
    <div className="table-wrap" style={{ marginBottom: 16 }}>
      <div className="table-header">
        <span className="table-title">Modelisations enregistrees ({liste.length})</span>
        <button className="btn btn-outline btn-sm" onClick={chargerListe}>Actualiser</button>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>N</th>
              <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Produit</th>
              <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Famille</th>
              <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Operations</th>
              <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>CTQ</th>
              <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Source</th>
              <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Date</th>
              <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}></th>
            </tr>
          </thead>
          <tbody>
            {liste.map(pp => (
              <tr key={pp.id} onClick={() => chargerDetail(pp.id)}
                  style={{ cursor: "pointer", background: selected?.id === pp.id ? "#eaf2fb" : undefined }}>
                <td>
                  {/* Affiche "Produit N" avec numero_affichage sequentiel du backend */}
                  <small style={{ fontWeight: 600, color: "#1a2e3b" }}>
                    Produit {pp.numero_affichage || pp.id}
                  </small>
                </td>
                <td><strong style={{ color: "#1a2e3b" }}>{pp.nom_produit}</strong></td>
                <td><small style={{ color: "#1a2e3b" }}>{pp.famille || "—"}</small></td>
                <td>
                  <span style={{ fontWeight: 600, color: "#1a2e3b" }}>{pp.nb_operations}</span>
                  {cleanList(pp.operations_noms).length > 0 && (
                    <div style={{ fontSize: 10, color: "var(--text-light)" }}>
                      {cleanList(pp.operations_noms).slice(0, 3).join(", ")}{pp.operations_noms.length > 3 ? "..." : ""}
                    </div>
                  )}
                </td>
                <td>
                  <span style={{ fontWeight: 600, color: "#1a2e3b" }}>{pp.nb_ctq}</span>
                  {cleanList(pp.ctq_noms).length > 0 && (
                    <div style={{ fontSize: 10, color: "var(--text-light)" }}>
                      {cleanList(pp.ctq_noms).slice(0, 2).join(", ")}{pp.ctq_noms.length > 2 ? "..." : ""}
                    </div>
                  )}
                </td>
                <td><small style={{ color: "#1a2e3b" }}>{pp.source}</small></td>
                <td><small style={{ color: "#1a2e3b" }}>{pp.created_at ? new Date(pp.created_at).toLocaleDateString("fr-FR") : "—"}</small></td>
                <td onClick={e => e.stopPropagation()}>
                  <div style={{ display: "flex", gap: 4 }}>
                    <button className="btn btn-outline btn-sm" style={{ fontSize: 10, padding: "2px 8px" }}
                      onClick={() => { upd({ enrichirId: String(pp.id) }); setAvec(true); upd({ tab: "saisie" }); }}>
                      Enrichir
                    </button>
                    <button className="btn btn-sm" style={{ background: "#fde8e8", color: "var(--danger)", padding: "2px 8px", fontSize: 10 }}
                      onClick={e => supprimer(pp.id, e)}>
                      Supprimer
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );

  // ── Modèle détail ─────────────────────────────────────────

  const renderModele = () => {
    if (!m) return null;
    const exig = m.exigences || {};
    const normatives = cleanList(exig.normatives);
    const clientExig = cleanList(exig.client);
    const reglements = cleanList(exig.reglementaires);
    const securite   = cleanList(exig.securite);

    return (
      <div>
        <div className="panel" style={{ marginBottom: 16 }}>
          <div className="panel-title">{toStr(m.produit?.nom) || selected?.nom_produit}</div>
          {!isEmpty(m.produit?.description) && (
            <div style={{ fontSize: 13, color: "var(--text-light)", marginBottom: 10 }}>{toStr(m.produit.description)}</div>
          )}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 12 }}>
            <div className="card">
              <div className="card-label">Famille</div>
              <div style={{ fontWeight: 600, marginTop: 4, fontSize: 13, color: "#1a2e3b" }}>
                {!isEmpty(m.produit?.famille) ? toStr(m.produit.famille) : "—"}
              </div>
            </div>
            <div className="card"><div className="card-label">CTQ</div><div className="card-value blue">{m.ctq?.length || 0}</div></div>
            <div className="card"><div className="card-label">Operations</div><div className="card-value blue">{m.process?.operations?.length || 0}</div></div>
            <div className="card"><div className="card-label">Zones a risque</div><div className="card-value orange">{cleanList(m.zones_risque).length}</div></div>
          </div>
          {cleanList(m.produit?.fonctions).length > 0 && (
            <div style={{ marginTop: 10, fontSize: 13, color: "#1a2e3b" }}>
              <strong>Fonctions:</strong> {cleanList(m.produit.fonctions).join(" — ")}
            </div>
          )}
          {clientExig.length > 0 && (
            <div style={{ marginTop: 6, fontSize: 13, color: "#1a2e3b" }}>
              <strong>Exigences client:</strong> {clientExig.join(", ")}
            </div>
          )}
          {normatives.length > 0 && (
            <div style={{ marginTop: 6, fontSize: 13, color: "#1a2e3b" }}>
              <strong>Normes:</strong>{" "}
              {normatives.map((n, i) => (
                <span key={i} className="badge badge-blue" style={{ marginRight: 4, fontSize: 11 }}>{n}</span>
              ))}
            </div>
          )}
          {reglements.length > 0 && (
            <div style={{ marginTop: 6, fontSize: 13, color: "#1a2e3b" }}>
              <strong>Reglementations:</strong> {reglements.join(", ")}
            </div>
          )}
          {securite.length > 0 && (
            <div style={{ marginTop: 6, fontSize: 13, color: "#c0392b" }}>
              <strong>Securite:</strong> {securite.join(", ")}
            </div>
          )}
        </div>

        {/* CTQ */}
        {Array.isArray(m.ctq) && m.ctq.length > 0 && (
          <div className="table-wrap" style={{ marginBottom: 16 }}>
            <div className="table-header"><span className="table-title">CTQ — Caracteristiques Critiques</span></div>
            <table>
              <thead>
                <tr>
                  {["Ref.", "Designation", "Specification", "Unite", "Critique"].map(h => (
                    <th key={h} style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {m.ctq.map((c, i) => {
                  const critique = c.critique === true || c.critique === "true" || c.critique === "Oui";
                  return (
                    <tr key={i}>
                      <td><span className="badge badge-blue">{toStr(c.id) || `CTQ-${i+1}`}</span></td>
                      <td><strong style={{ color: "#1a2e3b" }}>{toStr(c.designation)}</strong></td>
                      <td style={{ color: isEmpty(c.specification) ? "var(--text-light)" : "#1a2e3b" }}>
                        {isEmpty(c.specification) ? "—" : toStr(c.specification)}
                      </td>
                      <td style={{ color: isEmpty(c.unite) ? "var(--text-light)" : "#1a2e3b" }}>
                        {isEmpty(c.unite) ? "—" : toStr(c.unite)}
                      </td>
                      <td>{critique ? <span className="badge badge-red">Oui</span> : <span className="badge badge-gray">Non</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Operations */}
        {Array.isArray(m.process?.operations) && m.process.operations.length > 0 && (
          <div className="table-wrap" style={{ marginBottom: 16 }}>
            <div className="table-header"><span className="table-title">Operations du Process</span></div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    {["Ref.", "Operation", "CTQ", "Equipements", "Parametres", "Controles", "Freq. panne", "Causes / Effets / Actions"].map(h => (
                      <th key={h} style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {m.process.operations.map((op, i) => {
                    const equips  = cleanList(op.equipements);
                    const params  = cleanList(op.parametres_cles);
                    const cPrev   = cleanList(op.controles_preventifs);
                    const cDet    = cleanList(op.controles_detectifs);
                    const causes  = cleanList(op.causes_connues);
                    const effets  = cleanList(op.effets_observes);
                    const recl    = cleanList(op.reclamations_clients);
                    const ac      = cleanList(op.actions_correctives);
                    const ap      = cleanList(op.actions_preventives);
                    const freq    = isEmpty(op.frequence_panne) ? null : toStr(op.frequence_panne);
                    const retour  = isEmpty(op.temps_retour_panne) ? null : toStr(op.temps_retour_panne);
                    return (
                      <tr key={i}>
                        <td><span className="badge badge-blue">{toStr(op.id) || `OP-${i+1}`}</span></td>
                        <td>
                          <strong style={{ color: "#1a2e3b" }}>{toStr(op.nom)}</strong>
                          {!isEmpty(op.description) && (
                            <div style={{ fontSize: 11, color: "var(--text-light)", marginTop: 3, lineHeight: 1.5 }}>
                              {toStr(op.description)}
                            </div>
                          )}
                        </td>
                        <td>
                          {Array.isArray(op.ctq_impactees) && op.ctq_impactees.length > 0
                            ? op.ctq_impactees.map((c, j) => (
                                <span key={j} className="badge badge-orange" style={{ marginRight: 3, marginBottom: 2, display: "inline-block" }}>
                                  {toStr(c)}
                                </span>
                              ))
                            : <span style={{ color: "var(--text-light)", fontStyle: "italic", fontSize: 11 }}>—</span>}
                        </td>
                        <td><small style={{ color: "#1a2e3b" }}>{equips.length > 0 ? equips.map((e, j) => <div key={j}>{e}</div>) : <span style={{ color: "var(--text-light)", fontStyle: "italic" }}>—</span>}</small></td>
                        <td><small style={{ color: "#1a2e3b" }}>{params.length > 0 ? params.map((p, j) => <div key={j}>- {p}</div>) : <span style={{ color: "var(--text-light)", fontStyle: "italic" }}>—</span>}</small></td>
                        <td>
                          <small>
                            {cPrev.map((c, j) => <div key={`p${j}`} style={{ color: "#1e8449" }}>- {c}</div>)}
                            {cDet.map((c, j) => <div key={`d${j}`} style={{ color: "#2471a3" }}>- {c}</div>)}
                            {cPrev.length === 0 && cDet.length === 0 && <span style={{ color: "var(--text-light)", fontStyle: "italic" }}>—</span>}
                          </small>
                        </td>
                        <td>
                          <small>
                            {freq && <div style={{ color: "#1a2e3b" }}>{freq}</div>}
                            {retour && <div style={{ color: "var(--text-light)", marginTop: 2 }}>Retour: {retour}</div>}
                            {!freq && !retour && <span style={{ color: "var(--text-light)", fontStyle: "italic" }}>—</span>}
                          </small>
                        </td>
                        <td>
                          <small>
                            {causes.length > 0 && <div style={{ color: "#1a2e3b" }}><strong>Causes:</strong> {causes.join(", ")}</div>}
                            {effets.length > 0 && <div style={{ color: "#1a2e3b", marginTop: 2 }}><strong>Effets:</strong> {effets.join(", ")}</div>}
                            {recl.length > 0 && <div style={{ color: "var(--danger)", marginTop: 2 }}><strong>Reclamations:</strong> {recl.join(", ")}</div>}
                            {ac.length > 0 && <div style={{ color: "#1e8449", marginTop: 2 }}><strong>AC:</strong> {ac.join(", ")}</div>}
                            {ap.length > 0 && <div style={{ color: "#2471a3", marginTop: 2 }}><strong>AP:</strong> {ap.join(", ")}</div>}
                            {causes.length === 0 && effets.length === 0 && ac.length === 0 && recl.length === 0 && (
                              <span style={{ color: "var(--text-light)", fontStyle: "italic" }}>—</span>
                            )}
                          </small>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Historique */}
        {m.historique && (
          <div className="panel" style={{ marginBottom: 16 }}>
            <div className="panel-title">Historique — Audits / Incidents / NC recurrentes / Tendances</div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, fontSize: 12 }}>
              <div>
                <strong style={{ color: "#1a2e3b" }}>Audits:</strong>
                {(() => {
                  const items = (m.historique.audits || []).map(renderAudit).filter(t => t && !isEmpty(t));
                  return items.length > 0
                    ? items.map((t, i) => <div key={i} style={{ color: "#1a2e3b", marginTop: 3 }}>- {t}</div>)
                    : <div style={{ color: "var(--text-light)", fontStyle: "italic", marginTop: 3 }}>Aucun audit enregistre</div>;
                })()}
              </div>
              <div>
                <strong style={{ color: "#1a2e3b" }}>Incidents:</strong>
                {(() => {
                  const items = (m.historique.incidents || []).map(renderHistItem).filter(t => t && !isEmpty(t));
                  return items.length > 0
                    ? items.map((t, i) => <div key={i} style={{ color: "#1a2e3b", marginTop: 3 }}>- {t}</div>)
                    : <div style={{ color: "var(--text-light)", fontStyle: "italic", marginTop: 3 }}>Aucun incident enregistre</div>;
                })()}
              </div>
              <div>
                <strong style={{ color: "#1a2e3b" }}>NC recurrentes:</strong>
                {(() => {
                  const items = (m.historique.nc_historiques || []).map(renderHistItem).filter(t => t && !isEmpty(t));
                  return items.length > 0
                    ? items.map((t, i) => <div key={i} style={{ color: "#1a2e3b", marginTop: 3 }}>- {t}</div>)
                    : <div style={{ color: "var(--text-light)", fontStyle: "italic", marginTop: 3 }}>Aucune NC recurrente enregistree</div>;
                })()}
              </div>
              <div>
                <strong style={{ color: "#1a2e3b" }}>Tendances:</strong>
                {(() => {
                  const items = (m.historique.tendances || []).map(renderHistItem).filter(t => t && !isEmpty(t));
                  return items.length > 0
                    ? items.map((t, i) => <div key={i} style={{ color: "#1a2e3b", marginTop: 3 }}>- {t}</div>)
                    : <div style={{ color: "var(--text-light)", fontStyle: "italic", marginTop: 3 }}>Aucune tendance identifiee</div>;
                })()}
              </div>
            </div>
          </div>
        )}

        {/* Matrice */}
        {m.matrice_op_ctq && Object.keys(m.matrice_op_ctq).length > 0 && (
          <div className="table-wrap" style={{ marginBottom: 16 }}>
            <div className="table-header"><span className="table-title">Matrice Operation — CTQ</span></div>
            <table>
              <thead>
                <tr>
                  <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>Operation</th>
                  <th style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>CTQ impactees</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(m.matrice_op_ctq).map(([opId, ctqs]) => (
                  <tr key={opId}>
                    <td><span className="badge badge-blue">{opId}</span></td>
                    <td>
                      {(Array.isArray(ctqs) ? ctqs : [ctqs]).filter(c => !isEmpty(c)).map((c, i) => (
                        <span key={i} className="badge badge-orange" style={{ marginRight: 3 }}>{toStr(c)}</span>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Zones a risque */}
        {cleanList(m.zones_risque).length > 0 && (
          <div className="panel" style={{ marginBottom: 16 }}>
            <div className="panel-title">Zones a risque identifiees</div>
            {cleanList(m.zones_risque).map((z, i) => (
              <div key={i} className="alert alert-warning" style={{ marginBottom: 6 }}>{z}</div>
            ))}
          </div>
        )}

        {/* Synthese */}
        {!isEmpty(m.synthese) && (
          <div className="panel">
            <div className="panel-title">Synthese</div>
            <p style={{ fontSize: 13, lineHeight: 1.7, color: "#1a2e3b" }}>{toStr(m.synthese)}</p>
            <div style={{ marginTop: 10, fontSize: 12, color: "var(--text-light)" }}>
              Produit {selected?.numero_affichage || selected?.id} — Disponible dans l'Agent 2 via la liste deroulante
            </div>
          </div>
        )}
      </div>
    );
  };

  return (
    <div>
      <div className="page-title">Agent 1 — Modelisation Produit / Process</div>
      {loading && (
        <div className="alert alert-info" style={{ marginBottom: 12 }}>
          <strong>Analyse en cours...</strong> Vous pouvez naviguer — l'analyse continue en arriere-plan.
        </div>
      )}
      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        <button className={`btn btn-sm ${tab === "saisie" ? "btn-primary" : "btn-outline"}`} onClick={() => upd({ tab: "saisie" })}>Saisie</button>
        <button className={`btn btn-sm ${tab === "resultats" ? "btn-primary" : "btn-outline"}`} onClick={() => upd({ tab: "resultats" })}>
          Resultats {liste.length > 0 && `(${liste.length})`}
        </button>
      </div>
      {tab === "saisie" && renderSaisie()}
      {tab === "resultats" && (
        <div>
          {liste.length > 0 && renderListe()}
          {renderModele()}
          {!m && liste.length === 0 && (
            <div style={{ textAlign: "center", padding: 40, color: "var(--text-light)", fontSize: 13 }}>
              Aucune modelisation. Allez dans "Saisie" pour lancer l'Agent 1.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
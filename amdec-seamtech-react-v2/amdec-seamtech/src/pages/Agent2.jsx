import React, { useState, useEffect } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

const IPR_COLOR = (ipr) => {
  if (!ipr) return "var(--text-light)";
  if (ipr > 200) return "#c0392b";
  if (ipr > 100) return "#d68910";
  if (ipr > 50)  return "#2471a3";
  return "#1e8449";
};

const BADGE_IPR = (p) => {
  const cls = p === "CRITIQUE" ? "badge-red" : p === "ÉLEVÉ" ? "badge-orange" : p === "MOYEN" ? "badge-blue" : "badge-green";
  return <span className={`badge ${cls}`}>{p || "—"}</span>;
};

const BADGE_COUV = (c) => {
  const cls = c === "OK" ? "badge-green" : c === "partielle" ? "badge-orange" : "badge-red";
  return <span className={`badge ${cls}`}>{c || "absente"}</span>;
};

const TABS = [
  { id: "agent1", label: "Depuis Agent 1" },
  { id: "texte", label: "Texte libre" },
  { id: "fichier", label: "Fichier" },
  { id: "nc_base", label: "NC en base" },
  { id: "resultats", label: "Résultats" },
];

export default function Agent2() {
  const [tab, setTab] = useState("agent1");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [modeles, setModeles] = useState([]);
  const [selectedModeleId, setSelectedModeleId] = useState("");
  const [defautsBase, setDefautsBase] = useState([]);
  const [fichier, setFichier] = useState(null);
  const [form, setForm] = useState({ description_produit: "", description_process: "", donnees_terrain: "" });
  const [expandedId, setExpandedId] = useState(null);
  const set = k => e => setForm(f => ({ ...f, [k]: e.target.value }));

  useEffect(() => {
    fetch(`${API}/api/agent1/`).then(r => r.json()).then(setModeles).catch(() => {});
    fetch(`${API}/api/agent2/`).then(r => r.json()).then(setDefautsBase).catch(() => {});
  }, []);

  const lancer = async () => {
    setError(""); setResult(null); setLoading(true);
    try {
      let res;
      if (tab === "agent1") {
        if (!selectedModeleId) throw new Error("Sélectionnez une modélisation Agent 1");
        const r = await fetch(`${API}/api/agent2/depuis-agent1/${selectedModeleId}`, { method: "POST" });
        if (!r.ok) { const e = await r.json().catch(()=>{}); throw new Error(e?.detail || `Erreur ${r.status}`); }
        res = await r.json();
      } else if (tab === "texte") {
        if (!form.description_produit.trim()) throw new Error("Description produit obligatoire");
        const r = await fetch(`${API}/api/agent2/texte`, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(form),
        });
        if (!r.ok) { const e = await r.json().catch(()=>{}); throw new Error(e?.detail || `Erreur ${r.status}`); }
        res = await r.json();
      } else if (tab === "fichier") {
        if (!fichier) throw new Error("Sélectionnez un fichier");
        const form2 = new FormData(); form2.append("file", fichier);
        const r = await fetch(`${API}/api/agent2/fichier`, { method: "POST", body: form2 });
        if (!r.ok) { const e = await r.json().catch(()=>{}); throw new Error(e?.detail || `Erreur ${r.status}`); }
        res = await r.json();
      } else if (tab === "nc_base") {
        const r = await fetch(`${API}/api/agent2/nc-existantes`, { method: "POST" });
        if (!r.ok) { const e = await r.json().catch(()=>{}); throw new Error(e?.detail || `Erreur ${r.status}`); }
        res = await r.json();
      }
      setResult(res);
      fetch(`${API}/api/agent2/`).then(r => r.json()).then(setDefautsBase).catch(() => {});
      setTab("resultats");
    } catch (e) { setError(e.message); }
    setLoading(false);
  };

  const defauts = result?.defauts || [];
  const synthese = result?.synthese || {};

  return (
    <div>
      <div className="page-title">Agent IA 2 — Défauts / Causes / Effets</div>
      <div className="alert alert-info">
        Identifie et structure automatiquement les défauts produit & process, leurs causes (classification 6M) 
        et leurs effets (produit, client, conformité). Évalue G/O/D et calcule l'IPR.
      </div>

      <div className="panel">
        <div style={{ display: "flex", gap: 8, marginBottom: 16, borderBottom: "1px solid var(--border)", paddingBottom: 12, flexWrap: "wrap" }}>
          {TABS.map(t => (
            <button key={t.id} className={`btn ${tab === t.id ? "btn-primary" : "btn-outline"} btn-sm`}
              onClick={() => setTab(t.id)}>{t.label}</button>
          ))}
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        {tab === "agent1" && (
          <div className="form-group">
            <label>Choisissez une modélisation Produit-Process (Agent 1)</label>
            <select value={selectedModeleId} onChange={e => setSelectedModeleId(e.target.value)}>
              <option value="">-- Sélectionner une modélisation --</option>
              {modeles.map(m => <option key={m.id} value={m.id}>#{m.id} — {m.nom_produit} ({m.statut})</option>)}
            </select>
            {modeles.length === 0 && <div className="alert alert-warning" style={{ marginTop: 8 }}>Aucune modélisation Agent 1 disponible — lancez d'abord l'Agent 1</div>}
          </div>
        )}

        {tab === "texte" && (
          <div className="form-grid">
            <div className="form-group" style={{ gridColumn: "1/-1" }}>
              <label>Description du produit</label>
              <textarea rows={3} value={form.description_produit} onChange={set("description_produit")}
                placeholder="Ex: Voile de bateau en polyester, résistance > 500N, dimensions ± 2mm..." />
            </div>
            <div className="form-group" style={{ gridColumn: "1/-1" }}>
              <label>Opérations du process</label>
              <textarea rows={3} value={form.description_process} onChange={set("description_process")}
                placeholder="Ex: 1-Découpe laser, 2-Couture assemblage (machine JUKI), 3-Thermocollage (presse 180°C), 4-Contrôle final..." />
            </div>
            <div className="form-group" style={{ gridColumn: "1/-1" }}>
              <label>Données terrain (NC, incidents, réclamations — optionnel)</label>
              <textarea rows={2} value={form.donnees_terrain} onChange={set("donnees_terrain")}
                placeholder="Ex: NC récurrente sur couture (3/mois), réclamation client sur dimensions (2025-03)..." />
            </div>
          </div>
        )}

        {tab === "fichier" && (
          <div>
            <div className="upload-zone" onClick={() => document.getElementById("ag2-file").click()}
              style={{ padding: 30, textAlign: "center", cursor: "pointer" }}>
              <input id="ag2-file" type="file" style={{ display: "none" }} accept=".xlsx,.csv,.pdf"
                onChange={e => setFichier(e.target.files[0])} />
              <div style={{ fontSize: 32, marginBottom: 8 }}>📋</div>
              <div className="upload-text">
                {fichier ? <strong>{fichier.name}</strong> : <>Rapport qualité, rapport audit, liste NC, fiche de contrôle...</>}
              </div>
              <div style={{ fontSize: 11, color: "var(--text-light)", marginTop: 4 }}>L'Agent 2 extraira automatiquement les défauts et les structurera en AMDEC</div>
            </div>
          </div>
        )}

        {tab === "nc_base" && (
          <div className="alert alert-info">
            L'Agent 2 va analyser les <strong>20 NC les plus critiques</strong> en base PostgreSQL et générer 
            une analyse Défauts-Causes-Effets complète avec classification 6M.
          </div>
        )}

        {tab === "resultats" && defautsBase.length > 0 && !result && (
          <div className="table-scroll">
            <table>
              <thead><tr><th>#</th><th>Opération</th><th>CTQ</th><th>Défaut</th><th>Type</th><th>G</th><th>O</th><th>D</th><th>IPR</th><th>Priorité</th><th>Couverture</th></tr></thead>
              <tbody>
                {defautsBase.map((d, i) => (
                  <tr key={d.id} onClick={() => setExpandedId(expandedId === d.id ? null : d.id)} style={{ cursor: "pointer" }}>
                    <td>{i + 1}</td>
                    <td><small>{d.operation || "—"}</small></td>
                    <td><small>{d.ctq || "—"}</small></td>
                    <td style={{ maxWidth: 200 }}><small>{d.defaut}</small></td>
                    <td><span className="badge badge-blue">{d.type_defaut || "—"}</span></td>
                    <td style={{ textAlign: "center", fontWeight: 700 }}>{d.gravite || "—"}</td>
                    <td style={{ textAlign: "center", fontWeight: 700 }}>{d.occurrence || "—"}</td>
                    <td style={{ textAlign: "center", fontWeight: 700 }}>{d.detection || "—"}</td>
                    <td style={{ textAlign: "center", fontWeight: 700, color: IPR_COLOR(d.ipr) }}>{d.ipr || "—"}</td>
                    <td>{BADGE_IPR(d.priorite)}</td>
                    <td>{BADGE_COUV(d.couverture_controle)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab !== "resultats" && (
          <div style={{ marginTop: 16 }}>
            <button className="btn btn-primary" onClick={lancer} disabled={loading}>
              {loading ? <><span className="spinner" />Analyse Agent 2 en cours...</> : "🔍 Lancer Agent 2"}
            </button>
          </div>
        )}
      </div>

      {result && (
        <div>
          <div className="alert alert-success">{result.message || `${result.nb_defauts} défauts analysés`}</div>

          {synthese && Object.keys(synthese).length > 0 && (
            <div className="panel">
              <div className="panel-title">📊 Synthèse Agent 2</div>
              <div className="cards-row">
                <div className="card"><div className="card-label">Total défauts</div><div className="card-value blue">{synthese.total_defauts || defauts.length}</div></div>
                <div className="card"><div className="card-label">Critiques</div><div className="card-value red">{synthese.critiques || 0}</div></div>
                <div className="card"><div className="card-label">Élevés</div><div className="card-value orange">{synthese.eleves || 0}</div></div>
                <div className="card"><div className="card-label">Moyens</div><div className="card-value blue">{synthese.moyens || 0}</div></div>
                <div className="card"><div className="card-label">Faibles</div><div className="card-value green">{synthese.faibles || 0}</div></div>
              </div>
              {synthese.zones_sans_controle?.length > 0 && (
                <div style={{ marginTop: 10 }}>
                  <strong style={{ fontSize: 12 }}>⚠ Zones sans contrôle :</strong>
                  {synthese.zones_sans_controle.map((z, i) => <div key={i} className="alert alert-warning" style={{ marginTop: 4, padding: "6px 10px" }}>{z}</div>)}
                </div>
              )}
              {synthese.recommandations_prioritaires?.length > 0 && (
                <div style={{ marginTop: 10 }}>
                  <strong style={{ fontSize: 12 }}>✅ Recommandations prioritaires :</strong>
                  {synthese.recommandations_prioritaires.map((r, i) => (
                    <div key={i} style={{ fontSize: 12, padding: "4px 0", borderBottom: "1px solid var(--border)" }}>• {r}</div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="panel">
            <div className="panel-title">🔍 Table AMDEC — Défauts / Causes / Effets</div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>#</th><th>Opération</th><th>CTQ</th><th>Défaut</th><th>Type</th>
                    <th>Causes 6M</th><th>Effets</th><th>Couverture</th>
                    <th>G</th><th>O</th><th>D</th><th>IPR</th><th>Priorité</th>
                  </tr>
                </thead>
                <tbody>
                  {defauts.length === 0
                    ? <tr><td colSpan={13} className="no-data">Aucun défaut généré</td></tr>
                    : defauts.map((d, i) => {
                      const scores = d.scores || {};
                      const ipr = scores.ipr || (scores.gravite * scores.occurrence * scores.detection) || 0;
                      const causes = d.causes || {};
                      const effets = d.effets || {};
                      const ctrl = d.controles_existants || {};
                      return (
                        <React.Fragment key={i}>
                          <tr onClick={() => setExpandedId(expandedId === i ? null : i)} style={{ cursor: "pointer" }}>
                            <td>{i + 1}</td>
                            <td><small>{d.operation || "—"}</small></td>
                            <td><small>{d.ctq || "—"}</small></td>
                            <td style={{ maxWidth: 200 }}><small><strong>{d.defaut}</strong></small></td>
                            <td><span className={`badge ${d.type_defaut === "Produit" ? "badge-orange" : "badge-blue"}`}>{d.type_defaut || "—"}</span></td>
                            <td style={{ maxWidth: 160 }}>
                              <small>
                                {causes.machine && <div>🔧 {causes.machine.substring(0,50)}</div>}
                                {causes.methode && <div>📋 {causes.methode.substring(0,50)}</div>}
                                {causes.main_oeuvre && <div>👤 {causes.main_oeuvre.substring(0,50)}</div>}
                              </small>
                            </td>
                            <td style={{ maxWidth: 160 }}>
                              <small>
                                {effets.produit && <div>📦 {effets.produit.substring(0,40)}</div>}
                                {effets.client && <div>👥 {effets.client.substring(0,40)}</div>}
                              </small>
                            </td>
                            <td>{BADGE_COUV(ctrl.couverture)}</td>
                            <td style={{ textAlign: "center", fontWeight: 700 }}>{scores.gravite || "—"}</td>
                            <td style={{ textAlign: "center", fontWeight: 700 }}>{scores.occurrence || "—"}</td>
                            <td style={{ textAlign: "center", fontWeight: 700 }}>{scores.detection || "—"}</td>
                            <td style={{ textAlign: "center", fontWeight: 700, color: IPR_COLOR(ipr) }}>{ipr || "—"}</td>
                            <td>{BADGE_IPR(scores.priorite)}</td>
                          </tr>
                          {expandedId === i && (
                            <tr>
                              <td colSpan={13} style={{ background: "var(--bg)", padding: 16 }}>
                                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, fontSize: 12 }}>
                                  <div>
                                    <strong>Causes 6M complètes :</strong>
                                    {Object.entries(causes).map(([k, v]) => v && <div key={k} style={{ marginTop: 4 }}>• <em>{k}</em> : {v}</div>)}
                                  </div>
                                  <div>
                                    <strong>Effets complets :</strong>
                                    {effets.produit && <div style={{ marginTop: 4 }}>📦 <em>Produit</em> : {effets.produit}</div>}
                                    {effets.client && <div style={{ marginTop: 4 }}>👥 <em>Client</em> : {effets.client}</div>}
                                    {effets.entreprise && <div style={{ marginTop: 4 }}>🏭 <em>Entreprise</em> : {effets.entreprise}</div>}
                                    {effets.conformite && <div style={{ marginTop: 4 }}>📋 <em>Conformité</em> : {effets.conformite}</div>}
                                  </div>
                                  <div>
                                    <strong>Contrôles :</strong>
                                    {ctrl.preventifs?.map((c, j) => <div key={j} style={{ marginTop: 4 }}>🛡 {c}</div>)}
                                    {ctrl.detectifs?.map((c, j) => <div key={j} style={{ marginTop: 4 }}>🔍 {c}</div>)}
                                    {d.incertitudes && <div style={{ marginTop: 8, color: "var(--warning)" }}>⚠ {d.incertitudes}</div>}
                                  </div>
                                </div>
                              </td>
                            </tr>
                          )}
                        </React.Fragment>
                      );
                    })
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

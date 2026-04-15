import React, { useState, useEffect } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

async function callAgent1(endpoint, data, isFile = false) {
  let res;
  if (isFile) {
    const form = new FormData();
    form.append("file", data);
    res = await fetch(`${API}/api/agent1/${endpoint}`, { method: "POST", body: form });
  } else {
    res = await fetch(`${API}/api/agent1/${endpoint}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
    });
  }
  if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || `Erreur ${res.status}`); }
  return res.json();
}

const TABS = [
  { id: "texte", label: "Texte libre" },
  { id: "formulaire", label: "Formulaire" },
  { id: "fichier", label: "Fichier" },
  { id: "historique", label: "Historique" },
];

export default function Agent1() {
  const [tab, setTab] = useState("formulaire");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [historique, setHistorique] = useState([]);
  const [form, setForm] = useState({
    nom_produit: "", variantes: "", fonctions: "", operations: "",
    equipements: "", controles: "", exigences: "",
  });
  const [texteLibre, setTexteLibre] = useState("");
  const [fichier, setFichier] = useState(null);

  const set = k => e => setForm(f => ({ ...f, [k]: e.target.value }));

  const chargerHistorique = async () => {
    try {
      const r = await fetch(`${API}/api/agent1/`);
      const data = await r.json();
      setHistorique(data);
    } catch {}
  };

  useEffect(() => { chargerHistorique(); }, []);

  const lancer = async () => {
    setError(""); setResult(null); setLoading(true);
    try {
      let res;
      if (tab === "texte") {
        if (!texteLibre.trim()) throw new Error("Veuillez saisir une description");
        res = await callAgent1("texte", { description: texteLibre });
      } else if (tab === "formulaire") {
        if (!form.nom_produit.trim()) throw new Error("Le nom du produit est obligatoire");
        res = await callAgent1("formulaire", form);
      } else if (tab === "fichier") {
        if (!fichier) throw new Error("Veuillez sélectionner un fichier");
        res = await callAgent1("fichier", fichier, true);
      }
      setResult(res);
      chargerHistorique();
    } catch (e) { setError(e.message); }
    setLoading(false);
  };

  const chargerDetail = async (id) => {
    try {
      const r = await fetch(`${API}/api/agent1/${id}`);
      const data = await r.json();
      setResult({ modele: data.modele, id: data.id, message: `Modélisation chargée : ${data.nom_produit}` });
      setTab("formulaire");
    } catch {}
  };

  const m = result?.modele;

  return (
    <div>
      <div className="page-title">Agent IA 1 — Modélisation Produit-Process</div>
      <div className="alert alert-info">
        Établit une représentation structurée du périmètre AMDEC : produit, fonctions, CTQ, opérations, 
        équipements, contrôles et matrice Opération↔CTQ. Base de référence pour l'Agent 2.
      </div>

      <div className="panel">
        <div style={{ display: "flex", gap: 8, marginBottom: 16, borderBottom: "1px solid var(--border)", paddingBottom: 12 }}>
          {TABS.map(t => (
            <button key={t.id} className={`btn ${tab === t.id ? "btn-primary" : "btn-outline"} btn-sm`}
              onClick={() => setTab(t.id)}>{t.label}</button>
          ))}
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        {tab === "texte" && (
          <div className="form-group">
            <label>Décrivez le produit et son process de fabrication en texte libre</label>
            <textarea rows={8} value={texteLibre} onChange={e => setTexteLibre(e.target.value)}
              placeholder="Ex: Nous fabriquons des voiles de bateau en tissu polyester. Le process comprend la découpe au laser, l'assemblage par couture, le thermocollage des renforts, le contrôle dimensionnel final et l'emballage. Les exigences clients principales sont la résistance à la traction > 500N, l'étanchéité aux jointures et les dimensions ± 2mm..." />
          </div>
        )}

        {tab === "formulaire" && (
          <div className="form-grid">
            <div className="form-group">
              <label>Nom du produit *</label>
              <input value={form.nom_produit} onChange={set("nom_produit")} placeholder="Ex: Grande Voile de Bateau" />
            </div>
            <div className="form-group">
              <label>Variantes</label>
              <input value={form.variantes} onChange={set("variantes")} placeholder="Ex: Taille S, M, L / Tissu A, B" />
            </div>
            <div className="form-group" style={{ gridColumn: "1/-1" }}>
              <label>Fonctions principales *</label>
              <textarea rows={2} value={form.fonctions} onChange={set("fonctions")}
                placeholder="Ex: Propulsion du voilier, Résistance aux vents marins, Durabilité aux UV..." />
            </div>
            <div className="form-group" style={{ gridColumn: "1/-1" }}>
              <label>Opérations du process (dans l'ordre) *</label>
              <textarea rows={3} value={form.operations} onChange={set("operations")}
                placeholder="Ex: 1-Réception tissu, 2-Découpe laser, 3-Couture assemblage, 4-Thermocollage renforts, 5-Contrôle dimensionnel, 6-Emballage" />
            </div>
            <div className="form-group">
              <label>Équipements utilisés *</label>
              <textarea rows={2} value={form.equipements} onChange={set("equipements")}
                placeholder="Ex: Table de découpe laser ZEMAT, Machines à coudre industrielles, Presses thermocollage..." />
            </div>
            <div className="form-group">
              <label>Contrôles existants</label>
              <textarea rows={2} value={form.controles} onChange={set("controles")}
                placeholder="Ex: Contrôle réception tissu (visuel), Contrôle dimensional final (mètre), Contrôle étanchéité (test eau)..." />
            </div>
            <div className="form-group" style={{ gridColumn: "1/-1" }}>
              <label>Exigences (client, normatives, réglementaires)</label>
              <textarea rows={2} value={form.exigences} onChange={set("exigences")}
                placeholder="Ex: Résistance traction > 500N (client Decathlon), ISO 9001:2015, Dimensions ± 2mm, Marquage CE..." />
            </div>
          </div>
        )}

        {tab === "fichier" && (
          <div>
            <div className="upload-zone" onClick={() => document.getElementById("ag1-file").click()}
              style={{ padding: 30, textAlign: "center", cursor: "pointer" }}>
              <input id="ag1-file" type="file" style={{ display: "none" }} accept=".xlsx,.csv,.pdf"
                onChange={e => setFichier(e.target.files[0])} />
              <div style={{ fontSize: 32, marginBottom: 8 }}>📁</div>
              <div className="upload-text">
                {fichier ? <strong>{fichier.name}</strong> : <>Glissez ou <strong>cliquez pour parcourir</strong></>}
              </div>
              <div style={{ fontSize: 11, color: "var(--text-light)", marginTop: 4 }}>xlsx, csv, pdf — gammes, plans de contrôle, spécifications...</div>
            </div>
          </div>
        )}

        {tab === "historique" && (
          <div className="table-scroll">
            <table>
              <thead><tr><th>ID</th><th>Produit</th><th>Famille</th><th>Source</th><th>Statut</th><th>Action</th></tr></thead>
              <tbody>
                {historique.length === 0
                  ? <tr><td colSpan={6} className="no-data">Aucune modélisation — lancez l'Agent 1</td></tr>
                  : historique.map(h => (
                    <tr key={h.id}>
                      <td><small style={{ fontFamily: "monospace" }}>#{h.id}</small></td>
                      <td><strong>{h.nom_produit}</strong></td>
                      <td><small>{h.famille || "—"}</small></td>
                      <td><small>{h.source_fichier || "manuel"}</small></td>
                      <td><span className={`badge ${h.statut === "validé" ? "badge-green" : "badge-blue"}`}>{h.statut}</span></td>
                      <td><button className="btn btn-outline btn-sm" onClick={() => chargerDetail(h.id)}>Charger</button></td>
                    </tr>
                  ))
                }
              </tbody>
            </table>
          </div>
        )}

        {tab !== "historique" && (
          <div style={{ marginTop: 16 }}>
            <button className="btn btn-primary" onClick={lancer} disabled={loading}>
              {loading ? <><span className="spinner" />Analyse en cours (llama3.2)...</> : "🚀 Lancer Agent 1"}
            </button>
          </div>
        )}
      </div>

      {result && m && (
        <div>
          <div className="alert alert-success">{result.message}</div>

          <div className="panel">
            <div className="panel-title">📦 Produit modélisé</div>
            <div className="cards-row">
              <div className="card"><div className="card-label">Produit</div><div style={{ fontWeight: 600, marginTop: 4 }}>{m.produit?.nom || "—"}</div></div>
              <div className="card"><div className="card-label">Famille</div><div style={{ marginTop: 4 }}>{m.produit?.famille || "—"}</div></div>
              <div className="card"><div className="card-label">CTQ identifiées</div><div className="card-value blue">{m.ctq?.length || 0}</div></div>
              <div className="card"><div className="card-label">Opérations</div><div className="card-value blue">{m.process?.operations?.length || 0}</div></div>
            </div>
            {m.produit?.variantes?.length > 0 && (
              <div style={{ marginTop: 8 }}><strong>Variantes :</strong> {m.produit.variantes.join(", ")}</div>
            )}
          </div>

          {m.ctq?.length > 0 && (
            <div className="panel">
              <div className="panel-title">🎯 CTQ — Caractéristiques Critiques</div>
              <div className="table-scroll">
                <table>
                  <thead><tr><th>ID</th><th>Désignation</th><th>Spécification</th><th>Unité</th><th>Critique</th></tr></thead>
                  <tbody>
                    {m.ctq.map((c, i) => (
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
            </div>
          )}

          {m.process?.operations?.length > 0 && (
            <div className="panel">
              <div className="panel-title">⚙ Opérations du Process</div>
              {m.process.operations.map((op, i) => (
                <div key={i} style={{ background: "var(--bg)", borderRadius: 8, padding: 12, marginBottom: 10 }}>
                  <div style={{ display: "flex", gap: 10, alignItems: "center", marginBottom: 8 }}>
                    <span className="badge badge-blue">{op.id}</span>
                    <strong>{op.nom}</strong>
                    {op.ctq_impactees?.map(c => <span key={c} className="badge badge-orange">{c}</span>)}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--text-light)", marginBottom: 6 }}>{op.description}</div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8, fontSize: 12 }}>
                    <div><strong>Équipements :</strong> {op.equipements?.join(", ") || "—"}</div>
                    <div><strong>Contrôles préventifs :</strong> {op.controles_preventifs?.join(", ") || "—"}</div>
                    <div><strong>Contrôles détectifs :</strong> {op.controles_detectifs?.join(", ") || "—"}</div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {m.zones_risque?.length > 0 && (
            <div className="panel">
              <div className="panel-title">⚠️ Zones à risque identifiées</div>
              {m.zones_risque.map((z, i) => (
                <div key={i} className="alert alert-warning" style={{ marginBottom: 6 }}>{z}</div>
              ))}
            </div>
          )}

          {m.synthese && (
            <div className="panel">
              <div className="panel-title">📋 Synthèse Agent 1</div>
              <p style={{ fontSize: 13, lineHeight: 1.7 }}>{m.synthese}</p>
              {result.id && (
                <div style={{ marginTop: 12 }}>
                  <button className="btn btn-primary" onClick={() => window.location.href = "#agent2"}>
                    ➡ Passer à l'Agent 2 — Analyse Défauts (id: {result.id})
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

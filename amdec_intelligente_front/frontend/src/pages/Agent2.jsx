import React, { useEffect, useCallback, useState } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

// Palette couleurs dynamique (fallback si config non chargée)
const DEFAULT_NC = { Rouge: "#c0392b", Orange: "#d35400", Jaune: "#b7950b", Vert: "#1e8449" };
const DEFAULT_NB = { Rouge: "#fde8e8", Orange: "#fdebd0", Jaune: "#fef9e7", Vert: "#e8f8f0" };

// Label affichage produit
function labelProduit(m) {
  const num = m.numero_affichage || m.id;
  const famille = m.famille && m.famille !== "À identifier" ? ` [${m.famille}]` : "";
  if (m.amdec_importee && m.nb_modes_amdec > 0) {
    return `Produit ${num} — ${m.nom_produit}${famille} (${m.nb_operations} op., ${m.nb_modes_amdec} modes AMDEC)`;
  }
  return `Produit ${num} — ${m.nom_produit}${famille} (${m.nb_operations} op., ${m.nb_ctq} CTQ)`;
}

// Couleur selon niveau (utilise config si disponible, sinon défaut)
function niveauColor(niv, config) {
  if (config?.niveaux_criticite?.length) {
    const n = config.niveaux_criticite.find(n => n.label === niv);
    if (n) return { text: n.couleur || "#555", bg: n.bg || "#f5f5f5" };
  }
  return { text: DEFAULT_NC[niv] || "#555", bg: DEFAULT_NB[niv] || "#f5f5f5" };
}

// Calculer le niveau depuis une criticité et la config
function calcNiveau(crit, config) {
  if (!crit) return "";
  const niveaux = config?.niveaux_criticite;
  if (niveaux?.length) {
    const sorted = [...niveaux].sort((a, b) => (b.seuil_min || 0) - (a.seuil_min || 0));
    for (const n of sorted) {
      if (crit >= (n.seuil_min || 0)) return n.label;
    }
    return niveaux[niveaux.length - 1]?.label || "Faible";
  }
  if (crit > 50) return "Rouge";
  if (crit > 30) return "Orange";
  if (crit > 15) return "Jaune";
  return "Vert";
}

export default function Agent2({ state, setState }) {
  const {
    loading    = false,
    progress   = { step: 0, total: 6, message: "" },
    error      = "",
    tab        = "saisie",
    defauts    = [],
    synthese   = null,
    auditTrail = null,
    modesBase  = [],
    agent1Id   = "",
  } = state;

  const [modeles,    setModeles]    = useState([]);
  const [expanded,   setExpanded]   = useState(null);
  const [editing,    setEditing]    = useState(null);
  const [editData,   setEditData]   = useState({});
  const [refreshing, setRefreshing] = useState(false);
  const [relancing,  setRelancing]  = useState(false);
  // Config AMDEC du produit sélectionné (paramètres, formule, niveaux)
  const [produitConfig, setProduitConfig] = useState(null);

  const upd = useCallback((p) => setState((prev) => ({ ...prev, ...p })), [setState]);

  // Charger liste produits
  useEffect(() => {
    fetch(`${API}/api/agent1/`)
      .then((r) => r.json())
      .then((d) => setModeles(Array.isArray(d) ? d : []))
      .catch(() => {});
  }, []);

  // Charger modes + config quand produit change
  useEffect(() => {
    if (agent1Id) {
      chargerModes(agent1Id);
      chargerConfigProduit(agent1Id);
    }
  }, [agent1Id]); // eslint-disable-line

  // Charger la config AMDEC du produit sélectionné
  const chargerConfigProduit = useCallback(async (ppId) => {
    if (!ppId) return;
    try {
      const data = await fetch(`${API}/api/agent2/config/${ppId}`).then(r => r.json()).catch(() => null);
      if (data?.config) {
        setProduitConfig(data.config);
      } else {
        // Fallback: lire depuis agent1
        const d1 = await fetch(`${API}/api/agent1/${ppId}`).then(r => r.json()).catch(() => null);
        if (d1?.amdec_config) setProduitConfig(d1.amdec_config);
      }
    } catch {}
  }, []);

  // Charger modes depuis BD
  const chargerModes = useCallback(async (ppId, silent = false) => {
    if (!ppId) return;
    if (silent) setRefreshing(true);
    try {
      const modes = await fetch(`${API}/api/agent2/par-produit/${ppId}`)
        .then((r) => r.json()).catch(() => []);
      upd({ modesBase: Array.isArray(modes) ? modes : [], error: "" });
    } catch (e) {
      upd({ error: `Erreur actualisation: ${e.message}` });
    } finally {
      if (silent) setRefreshing(false);
    }
  }, [upd]);

  // Lecture SSE
  const lireSSE = useCallback(async (res) => {
    const reader = res.body.getReader();
    const dec    = new TextDecoder();
    let buf = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const lines = buf.split("\n");
      buf = lines.pop();
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        try {
          const ev = JSON.parse(line.slice(6));
          if (ev.type === "progress")
            upd({ progress: { step: ev.step, total: ev.total, message: ev.message } });
          if (ev.type === "info")
            upd({ progress: { step: 0, total: 6, message: ev.message } });
          if (ev.type === "done") {
            // Récupérer la config envoyée par le backend
            if (ev.config) setProduitConfig(ev.config);
            upd({
              defauts:    ev.defauts    || [],
              synthese:   ev.synthese   || null,
              auditTrail: ev.audit_trail || null,
              loading:    false,
              tab:        "resultats",
            });
            chargerModes(agent1Id);
          }
          if (ev.type === "error") upd({ error: ev.message, loading: false });
        } catch {}
      }
    }
    upd({ loading: false });
  }, [agent1Id, chargerModes, upd]);

  // Lancer Agent 2
  const lancer = async () => {
    if (!agent1Id) { upd({ error: "Sélectionnez une modélisation Agent 1." }); return; }
    upd({
      error: "", loading: true, defauts: [], synthese: null,
      progress: { step: 0, total: 6, message: "Démarrage..." },
    });
    try {
      const fd = new FormData();
      fd.append("agent1_id", agent1Id);
      const res = await fetch(`${API}/api/agent2/stream`, { method: "POST", body: fd });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        throw new Error(e.detail || `Erreur ${res.status}`);
      }
      await lireSSE(res);
    } catch (e) {
      upd({ error: e.message, loading: false });
    }
  };

  // Relancer
  const relancer = async () => {
    if (!agent1Id) return;
    if (!window.confirm("Relancer l'Agent 2 va supprimer les modes existants et régénérer l'analyse depuis le modèle Agent 1 mis à jour. Continuer ?")) return;
    setRelancing(true);
    upd({
      error: "", loading: true, defauts: [], synthese: null,
      progress: { step: 0, total: 6, message: "Relance Agent 2 après enrichissement Agent 1..." },
    });
    try {
      const res = await fetch(`${API}/api/agent2/reevaluer/${agent1Id}`, { method: "POST" });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        throw new Error(e.detail || `Erreur ${res.status}`);
      }
      await lireSSE(res);
    } catch (e) {
      upd({ error: e.message, loading: false });
    } finally {
      setRelancing(false);
    }
  };

  // Valider mode
  const valider = async (id) => {
    await fetch(`${API}/api/agent2/${id}/valider`, { method: "PUT" });
    upd({ modesBase: modesBase.map((m) => m.id === id ? { ...m, statut_validation: "valide" } : m) });
  };

  // Supprimer mode
  const supprimer = async (id) => {
    if (!window.confirm("Supprimer ce mode de défaillance ?")) return;
    await fetch(`${API}/api/agent2/${id}`, { method: "DELETE" });
    upd({ modesBase: modesBase.filter((m) => m.id !== id) });
  };

  // Sauvegarder édition — dynamique selon config
  const sauvegarderEdit = async (id) => {
    const params = produitConfig?.parametres || [];
    let cotations = {};
    params.forEach(p => {
      if (editData[p.nom_court] !== undefined)
        cotations[p.nom_court] = editData[p.nom_court];
    });

    // Calculer C avec la formule du produit (substitution sécurisée)
    let crit = 0;
    if (produitConfig?.formule && params.length > 0) {
      try {
        // Construire les valeurs par nom_court
        const vals = {};
        params.forEach(p => {
          const v = parseFloat(editData[p.nom_court] ?? editData[p.id] ?? p.min);
          vals[p.nom_court] = isNaN(v) ? p.min : v;
        });
        // Substitution sécurisée: remplacer chaque variable par sa valeur
        let expr = produitConfig.formule;
        // Trier par longueur décroissante pour éviter remplacement partiel (ex: "FG" avant "G")
        const sortedParams = [...params].sort((a,b) => (b.nom_court||"").length - (a.nom_court||"").length);
        sortedParams.forEach(p => {
          // Remplacement exact: F pour éviter de remplacer "F" dans "F_r" etc.
          expr = expr.replace(new RegExp(`\\b${p.nom_court}\\b`, "g"), vals[p.nom_court]);
        });
        const result = Function('"use strict"; return (' + expr + ')')();
        crit = Math.round(result);
        if (isNaN(crit) || !isFinite(crit)) throw new Error("Invalid");
      } catch {
        // Fallback: produit de tous les paramètres
        crit = params.reduce((acc, p) => acc * (parseFloat(editData[p.nom_court] ?? p.min) || p.min), 1);
        crit = Math.round(crit);
      }
    } else {
      crit = (parseInt(editData.frequence) || 5) * (parseInt(editData.gravite) || 8);
    }

    // Préparer le payload — inclure type, categorie, ctq si modifiés
    const payload = {};
    if (params.length > 0) {
      const p0 = params[0]?.nom_court;
      const p1 = params[1]?.nom_court;
      if (p0 && editData[p0] !== undefined) payload.frequence = editData[p0];
      if (p1 && editData[p1] !== undefined) payload.gravite   = editData[p1];
    } else {
      if (editData.frequence) payload.frequence = parseInt(editData.frequence);
      if (editData.gravite)   payload.gravite   = parseInt(editData.gravite);
    }
    payload.cotations_json = JSON.stringify({...cotations, C: crit});
    if (editData._type)      payload.type_defaillance      = editData._type;
    if (editData._categorie) payload.categorie_defaillance = editData._categorie;
    if (editData._ctq)       payload.ctq                   = editData._ctq;

    await fetch(`${API}/api/agent2/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    setEditing(null);
    chargerModes(agent1Id);
  };

  const display  = defauts.length > 0 ? defauts : modesBase;
  const pct      = (progress?.total || 0) > 0 ? Math.round((progress.step / progress.total) * 100) : 0;
  const selM     = modeles.find((m) => String(m.id) === String(agent1Id));
  const params   = produitConfig?.parametres || [];
  const formule  = produitConfig?.formule || "F*G";
  const niveaux  = produitConfig?.niveaux_criticite || [];

  // Paramètre principal F et G (1er et 2e)
  const param1 = params[0] || { nom_court: "F", nom_long: "Fréquence", min: 1, max: 10 };
  const param2 = params[1] || { nom_court: "G", nom_long: "Gravité",   min: 1, max: 10 };

  // Calculer criticité d'un mode affiché
  const getCrit = (d) => {
    if (d.criticite) return d.criticite;
    const f = d.frequence || 0;
    const g = d.gravite || 0;
    return f * g;
  };

  // ── ONGLET SAISIE
  const renderSaisie = () => (
    <div className="panel">
      {error && <div className="alert alert-error" style={{ marginBottom: 12 }}>{error}</div>}

      <div className="form-group">
        <label>Produit / Process à analyser *</label>
        <select
          value={agent1Id}
          onChange={(e) => {
            const newId = e.target.value;
            upd({ agent1Id: newId, defauts: [], modesBase: [], error: "" });
            if (newId) {
              chargerModes(newId);
              chargerConfigProduit(newId);
            } else {
              setProduitConfig(null);
            }
          }}
        >
          <option value="">-- Sélectionner --</option>
          {modeles.map((m) => (
            <option key={m.id} value={m.id}>
              {labelProduit(m)}
              {m.has_amdec_config ? " ✓ Config" : " ⚠ Sans config"}
            </option>
          ))}
        </select>
        {modeles.length === 0 && (
          <div className="alert alert-warning" style={{ marginTop: 6 }}>Lancez d'abord l'Agent 1.</div>
        )}
        {selM && (
          <div style={{ marginTop: 6, padding: "6px 10px", background: "var(--bg)", borderRadius: 5, fontSize: 12, color: "#1a2e3b" }}>
            {selM.famille && selM.famille !== "À identifier" && (
              <div><strong>Famille :</strong> <span style={{color:"var(--primary)"}}>{selM.famille}</span></div>
            )}
            <strong>Opérations :</strong>{" "}
            {selM.operations_noms?.filter(Boolean).length > 0
              ? selM.operations_noms.filter(Boolean).join(", ")
              : selM.amdec_importee ? `${selM.nb_operations} opérations (AMDEC importée)` : "—"
            }
            <br />
            {selM.amdec_importee ? (
              <span style={{color:"var(--primary)", fontWeight:600}}>
                {selM.nb_modes_amdec || 0} modes de défaillance AMDEC disponibles
              </span>
            ) : (
              <span><strong>CTQ :</strong> {selM.ctq_noms?.join(", ") || "—"}</span>
            )}
          </div>
        )}
      </div>

      {/* Config AMDEC du produit (dynamique) */}
      {produitConfig && params.length > 0 && (
        <div style={{ marginBottom: 12, padding: "8px 12px", background: "#eaf2fb", borderRadius: 5, fontSize: 12, borderLeft: "3px solid var(--primary)" }}>
          <strong>Config AMDEC :</strong>{" "}
          <span style={{ fontFamily: "monospace", color: "var(--primary)", fontWeight: 700 }}>C = {formule}</span>
          {" | "}Paramètres :{" "}
          {params.map(p => (
            <span key={p.nom_court} style={{ marginRight: 8 }}>
              <strong>{p.nom_court}</strong> ({p.nom_long}) : {p.min}–{p.max}
            </span>
          ))}
          {niveaux.length > 0 && (
            <div style={{ marginTop: 4, display: "flex", gap: 6, flexWrap: "wrap" }}>
              {[...niveaux].sort((a, b) => (a.seuil_min || 0) - (b.seuil_min || 0)).map((n, i) => (
                <span key={i} style={{
                  padding: "1px 8px", borderRadius: 3, fontSize: 10, fontWeight: 600,
                  background: n.bg || "#f5f5f5", color: n.couleur || "#555",
                  border: `1px solid ${n.couleur || "#ccc"}`,
                }}>
                  {n.label} ({n.seuil_min}–{n.seuil_max || "∞"})
                </span>
              ))}
            </div>
          )}
        </div>
      )}
      {agent1Id && !produitConfig && (
        <div className="alert alert-warning" style={{ marginBottom: 12, fontSize: 12 }}>
          ⚠️ Aucune config AMDEC définie pour ce produit. Configurez d'abord les paramètres dans l'Agent 1 (onglet Paramétrage AMDEC).
        </div>
      )}

      {/* KPI modes existants */}
      {modesBase.length > 0 && selM && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 8 }}>
            {(() => {
              // Niveaux dynamiques selon config
              const n0 = niveaux[0]?.label || "Vert";
              const nMax = niveaux[niveaux.length - 1]?.label || "Rouge";
              const nMid = niveaux[Math.floor(niveaux.length/2)]?.label || "Orange";
              return [
                ["Modes existants",  modesBase.length,                                                                   "blue"],
                [`Critiques (${nMax})`, modesBase.filter(d => d.niveau_criticite === nMax).length,                       "red"],
                [`Moyens (${nMid})`,    modesBase.filter(d => d.niveau_criticite === nMid).length,                       "orange"],
                ["À valider",         modesBase.filter(d => d.statut_validation !== "valide").length,                    "orange"],
              ];
            })().map(([l, v, c]) => (
              <div key={l} className="card" style={{ padding: "8px 12px" }}>
                <div className="card-label">{l}</div>
                <div className={`card-value ${c}`} style={{ fontSize: 18 }}>{v}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {loading && (
        <div style={{ marginTop: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
            <span style={{ color: "var(--text-light)" }}>{progress?.message}</span>
            <span style={{ fontWeight: 500 }}>{pct}%</span>
          </div>
          <div className="progress-bar"><div className="progress-fill" style={{ width: `${pct}%` }} /></div>
        </div>
      )}

      <div style={{ marginTop: 16, display: "flex", gap: 10, flexWrap: "wrap" }}>
        <button className="btn btn-primary" onClick={lancer} disabled={loading || !agent1Id}>
          {loading && !relancing ? <><span className="spinner" /> Génération AMDEC...</> : "Lancer l'Agent 2"}
        </button>
        {modesBase.length > 0 && !loading && (
          <button className="btn btn-outline" onClick={relancer} disabled={loading || !agent1Id}>
            {relancing ? <><span className="spinner" /> Relance...</> : <>↺ Réévaluer (après enrichissement Agent 1)</>}
          </button>
        )}
      </div>
    </div>
  );

  // ── ONGLET RÉSULTATS
  const renderResultats = () => (
    <div>
      {/* Synthèse dynamique */}
      {(synthese || display.length > 0) && (
        <div className="panel" style={{ marginBottom: 16 }}>
          <div className="panel-title">
            Synthèse AMDEC
            {selM && (
              <span style={{ fontSize: 12, fontWeight: 400, marginLeft: 8, color: "var(--text-light)" }}>
                — {labelProduit(selM)}
              </span>
            )}
            {produitConfig && (
              <span style={{ fontSize: 11, fontWeight: 400, marginLeft: 8, color: "var(--primary)", fontFamily: "monospace" }}>
                C = {formule}
              </span>
            )}
          </div>

          {/* KPI par niveau — dynamique selon config */}
          <div className="cards-row">
            {/* Total */}
            <div className="card">
              <div className="card-label">Total</div>
              <div className="card-value blue">{synthese?.total_defauts || display.length}</div>
            </div>
            {/* Niveaux dynamiques */}
            {niveaux.length > 0 ? (
              [...niveaux].sort((a, b) => (b.seuil_min || 0) - (a.seuil_min || 0)).map((n, i) => (
                <div key={i} className="card">
                  <div className="card-label">{n.label} ({n.seuil_min}+)</div>
                  <div style={{
                    fontSize: 24, fontWeight: 700,
                    color: n.couleur || "#555",
                  }}>
                    {display.filter(d => (d.niveau_criticite || calcNiveau(getCrit(d), produitConfig)) === n.label).length}
                  </div>
                </div>
              ))
            ) : (
              // Fallback niveaux par défaut
              [["Rouge > 50", "#c0392b", d => getCrit(d) > 50],
               ["Orange 31-50", "#d35400", d => { const c = getCrit(d); return c > 30 && c <= 50; }],
               ["Jaune 16-30", "#b7950b", d => { const c = getCrit(d); return c > 15 && c <= 30; }],
               ["Vert ≤ 15", "#1e8449", d => getCrit(d) <= 15]
              ].map(([l, couleur, fn]) => (
                <div key={l} className="card">
                  <div className="card-label">{l}</div>
                  <div style={{ fontSize: 24, fontWeight: 700, color: couleur }}>
                    {display.filter(fn).length}
                  </div>
                </div>
              ))
            )}
            {/* C max */}
            <div className="card">
              <div className="card-label">C max</div>
              <div className="card-value red">{Math.max(0, ...display.map(d => getCrit(d)))}</div>
            </div>
          </div>

          {/* Formule utilisée */}
          {produitConfig && (
            <div style={{ marginTop: 8, fontSize: 11, color: "var(--text-light)" }}>
              Formule : <strong style={{ fontFamily: "monospace" }}>{formule}</strong>
              {params.length > 0 && (
                <> | Params : {params.map(p => `${p.nom_court}(${p.min}-${p.max})`).join(" × ")}</>
              )}
            </div>
          )}

          {auditTrail && (
            <div style={{ marginTop: 4, fontSize: 11, color: "var(--text-light)" }}>
              Sources : {(auditTrail.sources || []).join(", ")} | Doublons supprimés : {auditTrail.doublons_supprimes || 0}
            </div>
          )}
        </div>
      )}

      {/* Filtre produit + Actualiser */}
      {modeles.length > 0 && (
        <div style={{ marginBottom: 12, display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
          <span style={{ fontSize: 12, fontWeight: 500, color: "var(--text-light)" }}>Produit :</span>
          {modeles.map((m) => (
            <button
              key={m.id}
              className={`btn btn-sm ${String(agent1Id) === String(m.id) ? "btn-primary" : "btn-outline"}`}
              onClick={() => {
                upd({ agent1Id: String(m.id), defauts: [] });
                chargerModes(m.id);
                chargerConfigProduit(m.id);
              }}
            >
              Produit {m.numero_affichage || m.id}
            </button>
          ))}
          <button
            className="btn btn-outline btn-sm"
            style={{ marginLeft: "auto" }}
            onClick={() => agent1Id && chargerModes(agent1Id, true)}
            disabled={refreshing || !agent1Id}
          >
            {refreshing ? "..." : "Actualiser"}
          </button>
        </div>
      )}

      {/* Table AMDEC */}
      <div className="table-wrap">
        <div className="table-header">
          <span className="table-title">Table AMDEC — Modes de Défaillance ({display.length})</span>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th style={{ width: 36 }}>N</th>
                <th>Opération</th>
                <th>CTQ</th>
                <th style={{ minWidth: 180 }}>Mode de défaillance</th>
                <th>Type</th>
                <th>Catégorie</th>
                <th style={{ minWidth: 140 }}>Cause principale</th>
                <th style={{ minWidth: 130 }}>Effet produit</th>
                {/* Colonnes paramètres dynamiques */}
                {params.length > 0 ? params.map(p => (
                  <th key={p.nom_court} title={`${p.nom_long} (${p.min}-${p.max})`} style={{ textAlign: "center", minWidth: 40 }}>
                    {p.nom_court}
                  </th>
                )) : (
                  <>
                    <th title="Fréquence" style={{ textAlign: "center" }}>F</th>
                    <th title="Gravité" style={{ textAlign: "center" }}>G</th>
                  </>
                )}
                <th title={`C = ${formule}`} style={{ textAlign: "center", minWidth: 60 }}>C</th>
                <th>Niveau</th>
                <th>Validation</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {display.length === 0 ? (
                <tr>
                  <td colSpan={params.length > 0 ? 11 + params.length : 13} className="no-data">
                    {agent1Id ? "Lancez l'Agent 2 pour ce produit." : "Sélectionnez un produit."}
                  </td>
                </tr>
              ) : display.map((d, i) => {
                const critVal = getCrit(d);
                const niv = d.niveau_criticite || calcNiveau(critVal, produitConfig);
                const { text: nC, bg: nB } = niveauColor(niv, produitConfig);

                let ep = "";
                try {
                  const ef = d.effets ? (typeof d.effets === "string" ? JSON.parse(d.effets) : d.effets) : {};
                  ep = ef.produit || d.effet_produit || "";
                } catch { ep = d.effet_produit || ""; }

                const cause = d.cause_machine || d.cause_methode || d.cause_main_oeuvre || "";
                const isExp = expanded === (d.id || i);
                const isEd  = editing  === (d.id || i);

                // Valeurs de cotation du mode
                const cotations = {};
                try { Object.assign(cotations, JSON.parse(d.cotations_json || "{}")); } catch {}

                return (
                  <React.Fragment key={d.id || i}>
                    <tr
                      onClick={() => !isEd && setExpanded(isExp ? null : (d.id || i))}
                      style={{
                        cursor: "pointer",
                        background: isExp ? "#f8faff" : (i % 2 === 0 ? "white" : "#fafbfc"),
                      }}
                    >
                      <td style={{ color: "#7f8c8d", fontSize: 11, textAlign: "center" }}>{i + 1}</td>
                      <td><small style={{ color: "#1a2e3b" }}>{d.operation || "—"}</small></td>
                      <td><small style={{ color: "#1a5276", fontStyle: (d.ctq || d.ctq_liee) ? "normal" : "italic" }}>
                        {d.ctq || d.ctq_liee || "à définir"}
                      </small></td>
                      <td style={{ maxWidth: 180 }}>
                        <small style={{ color: "#1a2e3b" }}><strong>{d.mode_defaillance || d.defaut}</strong></small>
                      </td>
                      <td>
                        <span className={`badge ${
                          d.type_defaillance === "Sécurité" ? "badge-red"
                          : d.type_defaillance === "Réglementaire" ? "badge-orange"
                          : d.type_defaillance === "Process" ? "badge-blue"
                          : d.type_defaillance === "Fonctionnel" ? "badge-green"
                          : "badge-gray"
                        }`} style={{ fontSize: 9 }}>
                          {d.type_defaillance || "—"}
                        </span>
                      </td>
                      <td>
                        <span className={`badge ${
                          d.categorie_defaillance === "Critique" ? "badge-red"
                          : d.categorie_defaillance === "Majeure" ? "badge-orange"
                          : "badge-gray"
                        }`} style={{ fontSize: 9 }}>
                          {d.categorie_defaillance || "—"}
                        </span>
                      </td>
                      <td style={{ maxWidth: 160 }}><small style={{ color: "#1a2e3b" }}>{cause.substring(0, 60) || "—"}</small></td>
                      <td style={{ maxWidth: 150 }}><small style={{ color: "#1a2e3b" }}>{ep.substring(0, 60) || "—"}</small></td>

                      {/* Colonnes paramètres dynamiques */}
                      {params.length > 0 ? params.map(p => (
                        <td key={p.nom_court} style={{ textAlign: "center", fontWeight: 700, color: "#1a2e3b" }}>
                          {cotations[p.nom_court] || d[p.nom_court.toLowerCase()] || (p.nom_court === "F" ? d.frequence : p.nom_court === "G" ? d.gravite : "—") || "—"}
                        </td>
                      )) : (
                        <>
                          <td style={{ textAlign: "center", fontWeight: 700 }}>{d.frequence || "—"}</td>
                          <td style={{ textAlign: "center", fontWeight: 700 }}>{d.gravite || "—"}</td>
                        </>
                      )}

                      <td style={{ textAlign: "center", fontWeight: 700, color: nC, background: nB }}>
                        {critVal || "—"}
                      </td>
                      <td>
                        <span style={{ padding: "2px 7px", borderRadius: 4, fontSize: 11, fontWeight: 700, background: nB, color: nC }}>
                          {niv || "—"}
                        </span>
                      </td>
                      <td>
                        {d.statut_validation === "valide"
                          ? <span className="badge badge-green" style={{ fontSize: 9 }}>Validé</span>
                          : <span className="badge badge-orange" style={{ fontSize: 9 }}>À valider</span>
                        }
                      </td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div style={{ display: "flex", gap: 3 }}>
                          {d.id && d.statut_validation !== "valide" && (
                            <button className="btn btn-sm" style={{ background: "#d5f5e3", color: "#1e8449", padding: "2px 6px", fontSize: 10 }}
                              onClick={() => valider(d.id)}>Valider</button>
                          )}
                          {d.id && (
                            <button className="btn btn-outline btn-sm" style={{ padding: "2px 6px", fontSize: 10 }}
                              onClick={() => {
                                setEditing(d.id || i);
                                // Init editData avec les valeurs actuelles du mode
                                const initEdit = {};
                                params.forEach(p => {
                                  initEdit[p.nom_court] = cotations[p.nom_court] || d[p.nom_court.toLowerCase()] || (p.nom_court === "F" ? d.frequence : p.nom_court === "G" ? d.gravite : Math.round((p.min + p.max) / 2));
                                });
                                if (params.length === 0) {
                                  initEdit.frequence = d.frequence;
                                  initEdit.gravite = d.gravite;
                                }
                                setEditData(initEdit);
                              }}>Modifier</button>
                          )}
                          {d.id && (
                            <button className="btn btn-sm" style={{ background: "#fde8e8", color: "#c0392b", padding: "2px 6px", fontSize: 10 }}
                              onClick={() => supprimer(d.id)}>Suppr.</button>
                          )}
                        </div>
                      </td>
                    </tr>

                    {/* Ligne édition — paramètres DYNAMIQUES selon config */}
                    {isEd && d.id && (
                      <tr>
                        <td colSpan={params.length > 0 ? 11 + params.length : 13} style={{ background: "#fffde7", padding: 12 }}>
                          <div style={{ fontWeight: 600, marginBottom: 8, fontSize: 12, color: "#1a2e3b" }}>
                            Modifier — {d.operation?.split(" | ")[0]} | {d.mode_defaillance?.substring(0,40)}
                          </div>
                          {/* Ligne 1: Champs texte */}
                          <div style={{ display: "flex", gap: 12, marginBottom: 10, flexWrap: "wrap" }}>
                            <div className="form-group" style={{ minWidth: 160 }}>
                              <label>Type de défaillance</label>
                              <select value={editData._type || d.type_defaillance || ""} onChange={e => setEditData(p => ({...p, _type: e.target.value}))}>
                                {["Fonctionnel","Dimensionnel","Esthétique","Performance","Sécurité","Process","Réglementaire"].map(t => <option key={t}>{t}</option>)}
                              </select>
                            </div>
                            <div className="form-group" style={{ minWidth: 120 }}>
                              <label>Catégorie</label>
                              <select value={editData._categorie || d.categorie_defaillance || ""} onChange={e => setEditData(p => ({...p, _categorie: e.target.value}))}>
                                {["Critique","Majeure","Mineure"].map(t => <option key={t}>{t}</option>)}
                              </select>
                            </div>
                            <div className="form-group" style={{ flex: 1, minWidth: 180 }}>
                              <label>CTQ liée</label>
                              <input value={editData._ctq || d.ctq || ""} placeholder="ex: CTQ-01 — Qualité soudure"
                                onChange={e => setEditData(p => ({...p, _ctq: e.target.value}))} />
                            </div>
                          </div>
                          {/* Ligne 2: Cotations dynamiques */}
                          <div style={{ fontWeight: 600, fontSize: 11, color: "#1a2e3b", marginBottom: 6 }}>
                            Cotations (C = {formule}) :
                          </div>
                          <div style={{ display: "flex", gap: 16, alignItems: "flex-end", flexWrap: "wrap" }}>
                            {params.length > 0 ? params.map(p => (
                              <div key={p.nom_court} className="form-group" style={{ minWidth: 100 }}>
                                <label>{p.nom_court} — {p.nom_long} ({p.min}-{p.max})</label>
                                <input
                                  type="number"
                                  min={p.min} max={p.max}
                                  value={editData[p.nom_court] ?? ""}
                                  style={{ width: 70 }}
                                  onChange={(e) => setEditData(prev => ({ ...prev, [p.nom_court]: parseInt(e.target.value) || p.min }))}
                                />
                              </div>
                            )) : (
                              [["frequence", `${param1.nom_court} — ${param1.nom_long}`, param1.min, param1.max],
                               ["gravite",   `${param2.nom_court} — ${param2.nom_long}`, param2.min, param2.max]
                              ].map(([k, label, mn, mx]) => (
                                <div key={k} className="form-group" style={{ minWidth: 100 }}>
                                  <label>{label} ({mn}-{mx})</label>
                                  <input type="number" min={mn} max={mx} value={editData[k] || ""}
                                    style={{ width: 70 }}
                                    onChange={(e) => setEditData(p => ({ ...p, [k]: parseInt(e.target.value) }))} />
                                </div>
                              ))
                            )}
                            {/* Afficher criticité calculée en temps réel */}
                            <div style={{ fontSize: 13, fontWeight: 700, color: "var(--primary)", minWidth: 80 }}>
                              C = {(() => {
                                try {
                                  if (params.length > 0 && produitConfig?.formule) {
                                    const sortedP = [...params].sort((a,b) => (b.nom_court||"").length - (a.nom_court||"").length);
                                    let expr = produitConfig.formule;
                                    sortedP.forEach(p => {
                                      const v = parseFloat(editData[p.nom_court] ?? p.min) || p.min;
                                      expr = expr.replace(new RegExp(`\b${p.nom_court}\b`, "g"), v);
                                    });
                                    const r = Function('"use strict"; return (' + expr + ')')();
                                    return Math.round(r);
                                  }
                                  return (parseInt(editData.frequence) || 0) * (parseInt(editData.gravite) || 0);
                                } catch { return "?"; }
                              })()}
                            </div>
                            <button className="btn btn-primary btn-sm" onClick={() => sauvegarderEdit(d.id)}>Sauvegarder</button>
                            <button className="btn btn-outline btn-sm" onClick={() => setEditing(null)}>Annuler</button>
                          </div>
                        </td>
                      </tr>
                    )}

                    {/* Détail étendu */}
                    {isExp && !isEd && (
                      <tr>
                        <td colSpan={params.length > 0 ? 11 + params.length : 13} style={{ background: "#f8faff", padding: 16 }}>
                          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 16, fontSize: 12 }}>
                            {/* Causes 6M */}
                            <div>
                              <div style={{ fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>Causes 6M</div>
                              {[
                                ["Main-d'œuvre", d.cause_main_oeuvre],
                                ["Machine",      d.cause_machine],
                                ["Méthode",      d.cause_methode],
                                ["Matière",      d.cause_matiere],
                                ["Milieu",       d.cause_milieu],
                                ["Mesure",       d.cause_mesure],
                              ].filter(([, v]) => v && String(v).trim() && String(v) !== "None").map(([l, v]) => (
                                <div key={l} style={{ marginBottom: 5, padding: "4px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)", color: "#1a2e3b" }}>
                                  <span style={{ display:"inline-block", minWidth:90, fontWeight:700, color:"var(--primary)" }}>{l}</span>
                                  <span style={{ color:"#1a2e3b" }}>{String(v).split(" | ").map((s,i) => <div key={i} style={{paddingLeft:8}}>• {s}</div>)}</span>
                                </div>
                              ))}
                              {![d.cause_main_oeuvre, d.cause_machine, d.cause_methode, d.cause_matiere, d.cause_milieu, d.cause_mesure].some(v => v && String(v).trim()) && (
                                <div style={{color:"var(--text-light)", fontSize:11, fontStyle:"italic"}}>
                                  Relancez l'analyse pour remplir les causes 6M.
                                </div>
                              )}
                            </div>

                            {/* Effets 4 niveaux */}
                            <div>
                              <div style={{ fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>Effets</div>
                              {(() => {
                                let ef = {};
                                try { ef = d.effets ? (typeof d.effets === "string" ? JSON.parse(d.effets) : d.effets) : {}; } catch {}
                                return [
                                  ["Produit",    ef.produit    || d.effet_produit],
                                  ["Client",     ef.client     || d.effet_client],
                                  ["Entreprise", ef.entreprise || d.effet_entreprise],
                                  ["Conformité", ef.conformite || d.effet_conformite],
                                ].filter(([, v]) => v).map(([l, v]) => (
                                  <div key={l} style={{ marginBottom: 5, padding: "4px 8px", background: "white", borderRadius: 4, border: "0.5px solid var(--border)", color: "#1a2e3b" }}>
                                    <strong>{l} :</strong> {v}
                                  </div>
                                ));
                              })()}
                            </div>

                            {/* Contrôles et Actions */}
                            <div>
                              <div style={{ fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>Contrôles et Actions</div>

                              {d.controles_detection && (
                                <div style={{ marginBottom: 6, color: "#1a2e3b" }}>
                                  <strong>Contrôles détectifs :</strong>{" "}
                                  {d.controles_detection}
                                </div>
                              )}
                              {(() => {
                                try {
                                  const ac = JSON.parse(d.actions_correctives || "[]");
                                  return ac.length > 0 && (
                                    <div style={{ marginBottom: 6 }}>
                                      <strong style={{ color: "#1a2e3b" }}>Correctives :</strong>
                                      {ac.map((a, j) => <div key={j} style={{ color: "#1a2e3b", paddingLeft: 8 }}>- {a}</div>)}
                                    </div>
                                  );
                                } catch { return null; }
                              })()}
                              {(() => {
                                try {
                                  const ap = JSON.parse(d.actions_preventives || "[]");
                                  return ap.length > 0 && (
                                    <div style={{ marginBottom: 6 }}>
                                      <strong style={{ color: "#1a2e3b" }}>Préventives :</strong>
                                      {ap.map((a, j) => <div key={j} style={{ color: "#1a2e3b", paddingLeft: 8 }}>- {a}</div>)}
                                    </div>
                                  );
                                } catch { return null; }
                              })()}
                              {d.responsable_action && (
                                <div style={{ marginTop: 6, padding: "3px 8px", background: "#eaf2fb", borderRadius: 3, fontSize: 11, color: "#1a5276" }}>
                                  <strong>Responsable :</strong> {d.responsable_action}
                                  {d.delai_action && <> | <strong>Délai :</strong> {d.delai_action}</>}
                                </div>
                              )}
                              {/* Cotations détaillées */}
                              {(() => {
                                try {
                                  const cots = JSON.parse(d.cotations_json || "{}");
                                  const keys = Object.keys(cots).filter(k => !k.endsWith("_r") && k !== "C");
                                  if (keys.length === 0) return null;
                                  return (
                                    <div style={{ marginTop: 8, padding: "4px 8px", background: "#f8faff", borderRadius: 3, fontSize: 11 }}>
                                      <strong>Cotations :</strong>{" "}
                                      {keys.map(k => `${k}=${cots[k]}`).join(" × ")} = {cots.C}
                                      {Object.keys(cots).some(k => k.endsWith("_r")) && (
                                        <> | Résiduelles : {keys.map(k => `${k}'=${cots[k+"_r"] || "—"}`).join(" × ")} = {cots.C_r}</>
                                      )}
                                    </div>
                                  );
                                } catch { return null; }
                              })()}
                              {d.statut_validation !== "valide" && (
                                <div style={{ marginTop: 8, padding: "5px 8px", background: "#fff3cd", borderRadius: 4, fontSize: 11, color: "#7d6608" }}>
                                  Validez avant l'Agent 3 pour confirmer l'analyse.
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
    </div>
  );

  return (
    <div>
      <div className="page-title">Agent 2 — Défauts / Causes / Effets</div>
      {loading && (
        <div className="alert alert-info" style={{ marginBottom: 12 }}>
          <strong>Analyse AMDEC en cours...</strong> Vous pouvez naviguer librement.
        </div>
      )}
      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        <button className={`btn btn-sm ${tab === "saisie" ? "btn-primary" : "btn-outline"}`}
          onClick={() => upd({ tab: "saisie" })}>Paramétrage</button>
        <button className={`btn btn-sm ${tab === "resultats" ? "btn-primary" : "btn-outline"}`}
          onClick={() => upd({ tab: "resultats" })}>
          Analyse AMDEC {modesBase.length > 0 && `(${modesBase.length} modes)`}
        </button>
      </div>
      {tab === "saisie"    && renderSaisie()}
      {tab === "resultats" && renderResultats()}
    </div>
  );
}
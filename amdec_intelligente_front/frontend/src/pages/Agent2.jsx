import React, { useEffect, useCallback } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";
const NC = { Rouge: "#c0392b", Orange: "#d35400", Jaune: "#b7950b", Vert: "#1e8449" };
const NB = { Rouge: "#fde8e8", Orange: "#fdebd0", Jaune: "#fef9e7", Vert: "#e8f8f0" };

// Label affichage dans la liste deroulante : "Produit 1 — Nom (N op., N CTQ)"
function labelProduit(m) {
  const num = m.numero_affichage || m.id;
  return `Produit ${num} — ${m.nom_produit} (${m.nb_operations} op., ${m.nb_ctq} CTQ)`;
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

  const [modeles,    setModeles]    = React.useState([]);
  const [expanded,   setExpanded]   = React.useState(null);
  const [editing,    setEditing]    = React.useState(null);
  const [editData,   setEditData]   = React.useState({});
  const [refreshing, setRefreshing] = React.useState(false);
  const [relancing,  setRelancing]  = React.useState(false);

  const upd = useCallback((p) => setState((prev) => ({ ...prev, ...p })), [setState]);

  // Charger liste produits avec numero_affichage du backend
  useEffect(() => {
    fetch(`${API}/api/agent1/`)
      .then((r) => r.json())
      .then((d) => setModeles(Array.isArray(d) ? d : []))
      .catch(() => {});
  }, []);

  // Charger modes BD quand produit change
  useEffect(() => {
    if (agent1Id) chargerModes(agent1Id);
  }, [agent1Id]); // eslint-disable-line

  // Charger modes depuis la BD (sans relancer l'IA)
  const chargerModes = useCallback(async (ppId, silent = false) => {
    if (!ppId) return;
    if (silent) setRefreshing(true);
    try {
      const modes = await fetch(`${API}/api/agent2/par-produit/${ppId}`)
        .then((r) => r.json())
        .catch(() => []);
      upd({ modesBase: Array.isArray(modes) ? modes : [], error: "" });
    } catch (e) {
      upd({ error: `Erreur actualisation: ${e.message}` });
    } finally {
      if (silent) setRefreshing(false);
    }
  }, [upd]);

  // Lecture SSE commune (stream + reevaluer partagent la meme logique)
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

  // Lancer Agent 2 (premiere analyse)
  const lancer = async () => {
    if (!agent1Id) { upd({ error: "Selectionnez une modelisation Agent 1." }); return; }
    upd({
      error: "", loading: true, defauts: [], synthese: null,
      progress: { step: 0, total: 6, message: "Demarrage..." },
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

  // Relancer Agent 2 apres enrichissement Agent 1 (supprime anciens modes + regenere)
  const relancer = async () => {
    if (!agent1Id) return;
    if (!window.confirm(
      "Relancer l'Agent 2 va supprimer les modes existants et regenerer l'analyse depuis le modele Agent 1 mis a jour. Continuer ?"
    )) return;
    setRelancing(true);
    upd({
      error: "", loading: true, defauts: [], synthese: null,
      progress: { step: 0, total: 6, message: "Relance Agent 2 apres enrichissement Agent 1..." },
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

  // Valider un mode
  const valider = async (id) => {
    await fetch(`${API}/api/agent2/${id}/valider`, { method: "PUT" });
    upd({ modesBase: modesBase.map((m) => m.id === id ? { ...m, statut_validation: "valide" } : m) });
  };

  // Supprimer un mode
  const supprimer = async (id) => {
    if (!window.confirm("Supprimer ce mode de defaillance ?")) return;
    await fetch(`${API}/api/agent2/${id}`, { method: "DELETE" });
    upd({ modesBase: modesBase.filter((m) => m.id !== id) });
  };

  // Sauvegarder edition F/G
  const sauvegarderEdit = async (id) => {
    await fetch(`${API}/api/agent2/${id}`, {
      method:  "PUT",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify(editData),
    });
    setEditing(null);
    chargerModes(agent1Id);
  };

  const display = defauts.length > 0 ? defauts : modesBase;
  const pct     = (progress?.total || 0) > 0
    ? Math.round((progress.step / progress.total) * 100) : 0;

  // Produit selectionne (avec numero_affichage)
  const selM = modeles.find((m) => String(m.id) === String(agent1Id));

  // ── ONGLET PARAMETRAGE
  const renderSaisie = () => (
    <div className="panel">
      {error && (
        <div className="alert alert-error" style={{ marginBottom: 12 }}>{error}</div>
      )}

      <div className="form-group">
        <label>Produit / Process a analyser *</label>
        <select
          value={agent1Id}
          onChange={(e) => {
            upd({ agent1Id: e.target.value, defauts: [], modesBase: [], error: "" });
            if (e.target.value) chargerModes(e.target.value);
          }}
        >
          <option value="">-- Selectionner --</option>
          {modeles.map((m) => (
            <option key={m.id} value={m.id}>
              {/* Affiche "Produit 1 — nom" avec le numero sequentiel du backend */}
              {labelProduit(m)}
            </option>
          ))}
        </select>
        {modeles.length === 0 && (
          <div className="alert alert-warning" style={{ marginTop: 6 }}>
            Lancez d'abord l'Agent 1.
          </div>
        )}
        {selM && (
          <div style={{
            marginTop: 6, padding: "6px 10px", background: "var(--bg)",
            borderRadius: 5, fontSize: 12, color: "#1a2e3b",
          }}>
            <strong>Operations:</strong> {selM.operations_noms?.join(", ") || "—"}
            <br />
            <strong>CTQ:</strong> {selM.ctq_noms?.join(", ") || "—"}
          </div>
        )}
      </div>

      {/* Infos modes existants */}
      {modesBase.length > 0 && selM && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 8 }}>
            {[
              ["Modes existants",  modesBase.length,                                                       "blue"],
              ["Critiques (Rouge)", modesBase.filter((d) => d.niveau_criticite === "Rouge").length,        "red"],
              ["Importants (Orange)", modesBase.filter((d) => d.niveau_criticite === "Orange").length,     "orange"],
              ["A valider",         modesBase.filter((d) => d.statut_validation !== "valide").length,      "orange"],
            ].map(([l, v, c]) => (
              <div key={l} className="card" style={{ padding: "8px 12px" }}>
                <div className="card-label">{l}</div>
                <div className={`card-value ${c}`} style={{ fontSize: 18 }}>{v}</div>
              </div>
            ))}
          </div>
        </div>
      )}

     

      {/* Barre de progression */}
      {loading && (
        <div style={{ marginTop: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
            <span style={{ color: "var(--text-light)" }}>{progress?.message}</span>
            <span style={{ fontWeight: 500 }}>{pct}%</span>
          </div>
          <div className="progress-bar">
            <div className="progress-fill" style={{ width: `${pct}%` }} />
          </div>
        </div>
      )}

      {/* Boutons d'action */}
      <div style={{ marginTop: 16, display: "flex", gap: 10, flexWrap: "wrap" }}>
        {/* Lancer analyse initiale */}
        <button
          className="btn btn-primary"
          onClick={lancer}
          disabled={loading || !agent1Id}
        >
          {loading && !relancing
            ? <><span className="spinner" /> Generation AMDEC...</>
            : "Lancer l'Agent 2"
          }
        </button>

       
        {/* Relancer apres enrichissement Agent 1 */}
        {modesBase.length > 0 && !loading && (
          <button
            className="btn btn-outline"
            onClick={relancer}
            disabled={loading || !agent1Id}
          >
            {relancing
  ? <><span className="spinner" /> Relance...</>
  : <>↺ Réévaluer (après enrichissement Agent 1)</>
}
          </button>
        )}
      </div>
    </div>
  );

  // ── ONGLET RESULTATS
  const renderResultats = () => (
    <div>
      {/* Synthese */}
      {(synthese || display.length > 0) && (
        <div className="panel" style={{ marginBottom: 16 }}>
          <div className="panel-title">
            Synthese AMDEC
            {selM && (
              <span style={{ fontSize: 12, fontWeight: 400, marginLeft: 8, color: "var(--text-light)" }}>
                — {labelProduit(selM)}
              </span>
            )}
          </div>
          <div className="cards-row">
            {[
              ["Total",         synthese?.total_defauts || display.length,                                      "blue"],
              ["Rouge > 50",    synthese?.rouge  || display.filter((d) => (d.criticite || 0) > 50).length,      "red"],
              ["Orange 31-50",  synthese?.orange || display.filter((d) => { const c = d.criticite||0; return c > 30 && c <= 50; }).length, "orange"],
              ["Jaune 16-30",   synthese?.jaune  || display.filter((d) => { const c = d.criticite||0; return c > 15 && c <= 30; }).length, "blue"],
              ["Vert <= 15",    synthese?.vert   || display.filter((d) => (d.criticite || 0) <= 15).length,     "green"],
              ["C max",         synthese?.criticite_max || Math.max(0, ...display.map((d) => d.criticite || 0)), "red"],
            ].map(([l, v, c]) => (
              <div key={l} className="card">
                <div className="card-label">{l}</div>
                <div className={`card-value ${c}`}>{v}</div>
              </div>
            ))}
          </div>
          {auditTrail && (
            <div style={{ marginTop: 8, fontSize: 11, color: "var(--text-light)" }}>
              Sources: {(auditTrail.sources || []).join(", ")} | Doublons supprimes: {auditTrail.doublons_supprimes || 0}
            </div>
          )}
        </div>
      )}

      {/* Filtre par produit + Actualiser */}
      {modeles.length > 0 && (
        <div style={{ marginBottom: 12, display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
          <span style={{ fontSize: 12, fontWeight: 500, color: "var(--text-light)" }}>Produit :</span>
          {modeles.map((m) => (
            <button
              key={m.id}
              className={`btn btn-sm ${String(agent1Id) === String(m.id) ? "btn-primary" : "btn-outline"}`}
              onClick={() => { upd({ agent1Id: String(m.id), defauts: [] }); chargerModes(m.id); }}
            >
              {/* Affiche "Produit N" dans les boutons de filtre */}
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
          <span className="table-title">
            Table AMDEC — Modes de Defaillance ({display.length})
          </span>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th style={{ width: 36 }}>N</th>
                <th>Operation</th>
                <th>CTQ</th>
                <th style={{ minWidth: 180 }}>Mode de defaillance</th>
                <th>Type</th>
                <th title="Critique=arret production | Majeure=reclamation client | Mineure=inconfort">Categorie</th>
                <th style={{ minWidth: 140 }}>Cause principale</th>
                <th style={{ minWidth: 130 }}>Effet produit</th>
                <th title="OK=controle existant | partielle=insuffisant | absente=aucun">Couverture</th>
                <th title="Frequence (1=tres rare, 10=tres frequente)" style={{ textAlign: "center" }}>F</th>
                <th title="Gravite (1=negligeable, 10=catastrophique)" style={{ textAlign: "center" }}>G</th>
                <th title="Criticite initiale = F x G" style={{ textAlign: "center", minWidth: 70 }}>C=FxG</th>
                <th>Niveau</th>
                <th title="Validation humaine avant Agent 3">Validation</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {display.length === 0 ? (
                <tr>
                  <td colSpan={15} className="no-data">
                    {agent1Id
                      ? "Lancez l'Agent 2 pour ce produit."
                      : "Selectionnez un produit."}
                  </td>
                </tr>
              ) : display.map((d, i) => {
                const critVal = d.criticite || ((d.frequence || 0) * (d.gravite || 0));
                const niv     = d.niveau_criticite || (
                  critVal > 50 ? "Rouge" : critVal > 30 ? "Orange" : critVal > 15 ? "Jaune" : "Vert"
                );
                let ep = "";
                try {
                  const ef = d.effets
                    ? (typeof d.effets === "string" ? JSON.parse(d.effets) : d.effets)
                    : {};
                  ep = ef.produit || d.effet_produit || "";
                } catch { ep = d.effet_produit || ""; }

                const cause = d.cause_machine || d.cause_methode || d.cause_main_oeuvre || "";
                const isExp = expanded === (d.id || i);
                const isEd  = editing  === (d.id || i);

                return (
                  <React.Fragment key={d.id || i}>
                    <tr
                      onClick={() => !isEd && setExpanded(isExp ? null : (d.id || i))}
                      style={{
                        cursor: "pointer",
                        background: isExp ? "#f8faff" : (i % 2 === 0 ? "white" : "#fafbfc"),
                      }}
                    >
                      {/* Numerotation sequentielle i+1 — jamais operation_numero */}
                      <td style={{ color: "#7f8c8d", fontSize: 11, textAlign: "center" }}>
                        {i + 1}
                      </td>
                      <td><small style={{ color: "#1a2e3b" }}>{d.operation || "—"}</small></td>
                      <td><small style={{ color: "#1a5276" }}>{d.ctq || d.ctq_liee || "—"}</small></td>
                      <td style={{ maxWidth: 180 }}>
                        <small style={{ color: "#1a2e3b" }}>
                          <strong>{d.mode_defaillance || d.defaut}</strong>
                        </small>
                      </td>
                      <td>
                        <span className="badge badge-blue" style={{ fontSize: 9 }}>
                          {d.type_defaillance || d.type_defaut || "—"}
                        </span>
                      </td>
                      <td>
                        <span
                          className={`badge ${
                            (d.categorie_defaillance === "Critique" || d.categorie === "Critique") ? "badge-red"
                            : (d.categorie_defaillance === "Majeure" || d.categorie === "Majeure") ? "badge-orange"
                            : "badge-gray"
                          }`}
                          style={{ fontSize: 9 }}
                        >
                          {d.categorie_defaillance || d.categorie || "—"}
                        </span>
                      </td>
                      <td style={{ maxWidth: 160 }}>
                        <small style={{ color: "#1a2e3b" }}>{cause.substring(0, 60) || "—"}</small>
                      </td>
                      <td style={{ maxWidth: 150 }}>
                        <small style={{ color: "#1a2e3b" }}>{ep.substring(0, 60) || "—"}</small>
                      </td>
                      <td>
                        <span
                          className={`badge ${
                            d.couverture_controle === "OK"       ? "badge-green"
                            : d.couverture_controle === "partielle" ? "badge-orange"
                            : "badge-red"
                          }`}
                          style={{ fontSize: 9 }}
                          title={
                            d.couverture_controle === "OK"       ? "Controle detectif couvre ce defaut"
                            : d.couverture_controle === "partielle" ? "Couverture insuffisante"
                            : "Aucun controle de detection"
                          }
                        >
                          {d.couverture_controle || "absente"}
                        </span>
                      </td>
                      <td style={{ textAlign: "center", fontWeight: 700, color: "#1a2e3b" }}>
                        {d.frequence || "—"}
                      </td>
                      <td style={{ textAlign: "center", fontWeight: 700, color: "#1a2e3b" }}>
                        {d.gravite || "—"}
                      </td>
                      <td style={{
                        textAlign: "center", fontWeight: 700,
                        color: NC[niv] || "#555", background: NB[niv] || "#f5f5f5",
                      }}>
                        {critVal || "—"}
                      </td>
                      <td>
                        <span style={{
                          padding: "2px 7px", borderRadius: 4, fontSize: 11, fontWeight: 700,
                          background: NB[niv], color: NC[niv] || "#555",
                        }}>
                          {niv || "—"}
                        </span>
                      </td>
                      <td>
                        {d.statut_validation === "valide"
                          ? <span className="badge badge-green" style={{ fontSize: 9 }}>Valide</span>
                          : <span
                              className="badge badge-orange"
                              style={{ fontSize: 9 }}
                              title="Cliquer Valider pour confirmer l analyse avant Agent 3"
                            >
                              A valider
                            </span>
                        }
                      </td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div style={{ display: "flex", gap: 3 }}>
                          {d.id && d.statut_validation !== "valide" && (
                            <button
                              className="btn btn-sm"
                              style={{ background: "#d5f5e3", color: "#1e8449", padding: "2px 6px", fontSize: 10 }}
                              onClick={() => valider(d.id)}
                            >
                              Valider
                            </button>
                          )}
                          {d.id && (
                            <button
                              className="btn btn-outline btn-sm"
                              style={{ padding: "2px 6px", fontSize: 10 }}
                              onClick={() => {
                                setEditing(d.id || i);
                                setEditData({ frequence: d.frequence, gravite: d.gravite });
                              }}
                            >
                              Modifier
                            </button>
                          )}
                          {d.id && (
                            <button
                              className="btn btn-sm"
                              style={{ background: "#fde8e8", color: "#c0392b", padding: "2px 6px", fontSize: 10 }}
                              onClick={() => supprimer(d.id)}
                            >
                              Suppr.
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>

                    {/* Edition F/G */}
                    {isEd && d.id && (
                      <tr>
                        <td colSpan={15} style={{ background: "#fffde7", padding: 12 }}>
                          <div style={{ display: "flex", gap: 16, alignItems: "flex-end" }}>
                            {[["frequence", "F (1-10)"], ["gravite", "G (1-10)"]].map(([k, label]) => (
                              <div key={k} className="form-group" style={{ minWidth: 90 }}>
                                <label>{label}</label>
                                <input
                                  type="number" min={1} max={10}
                                  value={editData[k] || ""}
                                  style={{ width: 65 }}
                                  onChange={(e) => setEditData((p) => ({ ...p, [k]: parseInt(e.target.value) }))}
                                />
                              </div>
                            ))}
                            <div style={{ fontSize: 13, fontWeight: 600, color: "#1a2e3b" }}>
                              C = {(editData.frequence || 0) * (editData.gravite || 0)}
                            </div>
                            <button className="btn btn-primary btn-sm" onClick={() => sauvegarderEdit(d.id)}>
                              Sauvegarder
                            </button>
                            <button className="btn btn-outline btn-sm" onClick={() => setEditing(null)}>
                              Annuler
                            </button>
                          </div>
                        </td>
                      </tr>
                    )}

                    {/* Detail etendu */}
                    {isExp && !isEd && (
                      <tr>
                        <td colSpan={15} style={{ background: "#f8faff", padding: 16 }}>
                          <div style={{
                            display: "grid", gridTemplateColumns: "1fr 1fr 1fr",
                            gap: 16, fontSize: 12,
                          }}>
                            {/* Causes 6M */}
                            <div>
                              <div style={{ fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>
                                Causes 6M
                              </div>
                              {[
                                ["Main-d'oeuvre", d.cause_main_oeuvre || d.causes_6m?.main_oeuvre],
                                ["Machine",       d.cause_machine     || d.causes_6m?.machine],
                                ["Methode",       d.cause_methode     || d.causes_6m?.methode],
                                ["Matiere",       d.cause_matiere     || d.causes_6m?.matiere],
                                ["Milieu",        d.cause_milieu      || d.causes_6m?.milieu],
                                ["Mesure",        d.cause_mesure      || d.causes_6m?.mesure],
                              ].filter(([, v]) => v).map(([l, v]) => (
                                <div key={l} style={{
                                  marginBottom: 5, padding: "4px 8px", background: "white",
                                  borderRadius: 4, border: "0.5px solid var(--border)", color: "#1a2e3b",
                                }}>
                                  <strong>{l} :</strong> {v}
                                </div>
                              ))}
                            </div>

                            {/* Effets 4 niveaux */}
                            <div>
                              <div style={{ fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>
                                Effets
                              </div>
                              {(() => {
                                let ef = {};
                                try {
                                  ef = d.effets
                                    ? (typeof d.effets === "string" ? JSON.parse(d.effets) : d.effets)
                                    : {};
                                } catch {}
                                return [
                                  ["Produit",    ef.produit    || d.effet_produit],
                                  ["Client",     ef.client     || d.effet_client],
                                  ["Entreprise", ef.entreprise || d.effet_entreprise],
                                  ["Conformite", ef.conformite || d.effet_conformite],
                                ].filter(([, v]) => v).map(([l, v]) => (
                                  <div key={l} style={{
                                    marginBottom: 5, padding: "4px 8px", background: "white",
                                    borderRadius: 4, border: "0.5px solid var(--border)", color: "#1a2e3b",
                                  }}>
                                    <strong>{l} :</strong> {v}
                                  </div>
                                ));
                              })()}
                            </div>

                            {/* Controles + Actions */}
                            <div>
                              <div style={{ fontWeight: 600, marginBottom: 8, color: "#1a2e3b" }}>
                                Controles et Actions
                              </div>
                              {d.controles_detection && (
                                <div style={{ marginBottom: 6, color: "#1a2e3b" }}>
                                  <strong>Detection :</strong> {d.controles_detection}
                                </div>
                              )}
                              {(() => {
                                try {
                                  const ac = JSON.parse(d.actions_correctives || "[]");
                                  return ac.length > 0 && (
                                    <div style={{ marginBottom: 6 }}>
                                      <strong style={{ color: "#1a2e3b" }}>Correctives :</strong>
                                      {ac.map((a, j) => (
                                        <div key={j} style={{ color: "#1a2e3b", paddingLeft: 8 }}>
                                          - {a}
                                        </div>
                                      ))}
                                    </div>
                                  );
                                } catch { return null; }
                              })()}
                              {(() => {
                                try {
                                  const ap = JSON.parse(d.actions_preventives || "[]");
                                  return ap.length > 0 && (
                                    <div style={{ marginBottom: 6 }}>
                                      <strong style={{ color: "#1a2e3b" }}>Preventives :</strong>
                                      {ap.map((a, j) => (
                                        <div key={j} style={{ color: "#1a2e3b", paddingLeft: 8 }}>
                                          - {a}
                                        </div>
                                      ))}
                                    </div>
                                  );
                                } catch { return null; }
                              })()}
                              {d.responsable_action && (
                                <div style={{ marginTop: 6, padding: "3px 8px", background: "#eaf2fb", borderRadius: 3, fontSize: 11, color: "#1a5276" }}>
                                  <strong>Responsable :</strong> {d.responsable_action}
                                  {d.delai_action && <> | <strong>Delai :</strong> {d.delai_action}</>}
                                </div>
                              )}
                              {d.statut_validation !== "valide" && (
                                <div style={{
                                  marginTop: 8, padding: "5px 8px", background: "#fff3cd",
                                  borderRadius: 4, fontSize: 11, color: "#7d6608",
                                }}>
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

  // ── RENDER PRINCIPAL
  return (
    <div>
      <div className="page-title">Agent 2 — Defauts / Causes / Effets</div>

      {loading && (
        <div className="alert alert-info" style={{ marginBottom: 12 }}>
          <strong>Analyse AMDEC en cours...</strong> Vous pouvez naviguer librement.
        </div>
      )}

      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        <button
          className={`btn btn-sm ${tab === "saisie" ? "btn-primary" : "btn-outline"}`}
          onClick={() => upd({ tab: "saisie" })}
        >
          Parametrage
        </button>
        <button
          className={`btn btn-sm ${tab === "resultats" ? "btn-primary" : "btn-outline"}`}
          onClick={() => upd({ tab: "resultats" })}
        >
          Analyse AMDEC {modesBase.length > 0 && `(${modesBase.length} modes)`}
        </button>
      </div>

      {tab === "saisie"    && renderSaisie()}
      {tab === "resultats" && renderResultats()}
    </div>
  );
}
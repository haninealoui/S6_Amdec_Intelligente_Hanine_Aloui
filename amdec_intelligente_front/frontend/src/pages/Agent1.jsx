import React, { useRef, useEffect, useState, useCallback } from "react";
import { useProduit } from "./ProduitContext";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

const EMPTY = {
  nom_produit:"",famille:"",variantes:"",fonctions:"",
  exigences_client:"",exigences_normatives:"",operations:"",
  equipements:"",parametres:"",controles:"",
  nc_observees:"",causes_connues:"",effets:"",source_nc:""
};

// Palette de couleurs suggérées (l'utilisateur choisit librement)
const PALETTE_COULEURS = ["#c0392b","#d35400","#e67e22","#b7950b","#1e8449","#2471a3","#8e44ad","#16a085","#2c3e50","#7f8c8d"];

// ─── Helpers ──────────────────────────────────────────────────────────

function toStr(val) {
  if (val === null || val === undefined) return "";
  if (typeof val === "boolean") return val ? "Oui" : "Non";
  if (typeof val === "number") return String(val);
  if (typeof val === "string") return val.trim();
  if (Array.isArray(val)) return val.map(toStr).filter(Boolean).join(", ");
  if (typeof val === "object") {
    if (val.date && val.resultat) {
      return [toStr(val.date), toStr(val.resultat), toStr(val.observations||"")].filter(s=>s&&!isEmpty(s)).join(" — ");
    }
    if (val.date && (val.description||val.description_complete)) {
      return [toStr(val.date), toStr(val.description||val.description_complete||"")].filter(Boolean).join(" - ");
    }
    const parts = Object.values(val).map(toStr).filter(Boolean);
    return parts.join(" - ");
  }
  return String(val);
}

function isEmpty(v) {
  if (v === null || v === undefined) return true;
  const s = toStr(v).toLowerCase().trim();
  return s===""||s==="—"||s==="-"||s==="non spécifié"||s==="information non disponible"||s==="n/a"||s==="null"||s==="à compléter";
}

function cleanList(arr) {
  if (!Array.isArray(arr)) return [];
  return arr.map(toStr).filter(s => !isEmpty(s));
}

function renderAudit(a) {
  if (!a) return null;
  if (typeof a === "string") return isEmpty(a) ? null : a;
  if (typeof a === "object") {
    const parts = [a.date, a.resultat, a.observations].map(toStr).filter(s=>s&&!isEmpty(s));
    return parts.length ? parts.join(" — ") : null;
  }
  return toStr(a);
}

// ─── Composant principal ──────────────────────────────────────────────

export default function Agent1({ state, setState }) {
  const { setProduitActif } = useProduit();

  const {
    loading=false, progress={step:0,total:6,message:""}, error="",
    tab="saisie", liste=[], selected=null, enrichirId=null, fichiers=[],
  } = state;

  const [form, setFormLocal] = useState(EMPTY);
  const [avecFichier, setAvec] = useState(false);
  const [modeImport, setModeImport] = useState(false); // mode import AMDEC existante
  const [filesImport, setFilesImport] = useState([]);   // fichiers pour import AMDEC

  // Paramétrage AMDEC
  const [config, setConfig]           = useState(null);   // null = pas encore configuré
  const [configEdit, setConfigEdit]   = useState(null);   // null = vide à configurer
  const [matrice, setMatrice]         = useState(null);   // matrice criticité calculée
  const [savingConfig, setSavingConfig] = useState(false);

  const fileRef       = useRef();
  const fileImportRef = useRef();
  const set = k => e => setFormLocal(f => ({ ...f, [k]: e.target.value }));
  const upd = useCallback(p => setState(prev => ({ ...prev, ...p })), [setState]);

  useEffect(() => { if (liste.length === 0) chargerListe(); }, []);

  // Charger la config AMDEC au montage
  useEffect(() => {
    // Au montage: config vide — sera chargée quand un produit est sélectionné
    setConfig(null);
    setConfigEdit({ nom: "", parametres: [], formule: "", niveaux_criticite: [] });
  }, []); // eslint-disable-line

  // ── Config AMDEC ─────────────────────────────────────────────────────

  // Charger la config depuis le produit sélectionné (ou vide si aucun produit)
  const chargerConfig = async (produitId = null) => {
    try {
      if (!produitId) {
        // Pas de produit sélectionné → formulaire vide (config propre au futur produit)
        setConfig(null);
        setConfigEdit({ nom: "", parametres: [], formule: "", niveaux_criticite: [] });
        setMatrice(null);
        return;
      }
      // Charger la config SPÉCIFIQUE à ce produit
      const url = `${API}/api/agent1/parametrage?produit_id=${produitId}`;
      const data = await fetch(url).then(r => r.json());
      const empty = !data || !data.parametres || data.parametres.length === 0;
      if (empty) {
        // Ce produit n'a pas encore de config — formulaire vide à remplir
        setConfig(null);
        setConfigEdit({ nom: "", parametres: [], formule: "", niveaux_criticite: [] });
        setMatrice(null);
      } else {
        setConfig(data);
        setConfigEdit(JSON.parse(JSON.stringify(data)));
        chargerMatrice(produitId);
      }
    } catch {}
  };

  const chargerMatrice = async (produitId = null) => {
    try {
      const url = produitId
        ? `${API}/api/agent1/parametrage/matrice?produit_id=${produitId}`
        : `${API}/api/agent1/parametrage/matrice`;
      const data = await fetch(url).then(r => r.json());
      if (!data.error) setMatrice(data);
    } catch {}
  };

  // Recharger la matrice quand la config change
  useEffect(() => {
    if (config && config.formule && config.parametres?.length > 0) {
      const pid = enrichirId || null;
      chargerMatrice(pid ? parseInt(pid) : null);
    }
  }, [config]);

  const sauvegarderConfig = async () => {
    // Validation : tous les champs obligatoires doivent être remplis
    const params = configEdit?.parametres || [];
    if (!configEdit?.nom?.trim()) {
      upd({ error: "Donnez un nom à cette configuration." }); return;
    }
    if (params.length === 0) {
      upd({ error: "Ajoutez au moins un paramètre (ex: F, G, D...)." }); return;
    }
    for (const p of params) {
      if (!p.nom_court?.trim() || !p.nom_long?.trim()) {
        upd({ error: "Remplissez le sigle et le nom de chaque paramètre." }); return;
      }
      if (p.min === null || p.min === undefined || p.max === null || p.max === undefined) {
        upd({ error: `Définissez les valeurs min et max pour le paramètre "${p.nom_court}".` }); return;
      }
      if (Number(p.min) >= Number(p.max)) {
        upd({ error: `Le min doit être inférieur au max pour "${p.nom_court}".` }); return;
      }
    }
    if (!configEdit?.formule?.trim()) {
      upd({ error: "Définissez la formule de calcul (ex: F*G*D)." }); return;
    }
    // Vérifier que la formule utilise des noms de paramètres définis
    const sigles = params.map(p => p.nom_court);
    const formuleSigles = (configEdit.formule.match(/[A-Za-z]+/g) || []);
    const inconnus = formuleSigles.filter(s => !sigles.includes(s));
    if (inconnus.length > 0) {
      upd({ error: `La formule contient des noms non définis : ${inconnus.join(", ")}. Utilisez les sigles des paramètres ajoutés.` }); return;
    }
    const niveaux = configEdit?.niveaux_criticite || [];
    if (niveaux.length === 0) {
      upd({ error: "Ajoutez au moins un niveau de criticité." }); return;
    }
    for (const n of niveaux) {
      if (!n.label?.trim()) {
        upd({ error: "Donnez un nom à chaque niveau de criticité." }); return;
      }
      if (n.seuil_min === null || n.seuil_min === undefined || n.seuil_max === null || n.seuil_max === undefined) {
        upd({ error: `Définissez les seuils min et max pour le niveau "${n.label}".` }); return;
      }
    }

    if (!enrichirId) {
      upd({ error: "Sélectionnez d'abord un produit à configurer." });
      return;
    }
    setSavingConfig(true);
    try {
      upd({ error: "" });
      // Normaliser: id = nom_court pour les formules
      const paramsNormalizes = (configEdit.parametres || []).map(p => ({
        ...p,
        id: p.nom_court || p.id,
      }));
      const payloadConfig = {
        ...configEdit,
        parametres: paramsNormalizes,
        produit_id: parseInt(enrichirId),
      };
      await fetch(`${API}/api/agent1/parametrage`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payloadConfig),
      });
      setConfig(configEdit);
      await chargerMatrice(parseInt(enrichirId));
      // Recharger la liste pour mettre à jour has_amdec_config
      await chargerListe();
    } catch (e) {
      upd({ error: `Erreur sauvegarde: ${e.message}` });
    } finally {
      setSavingConfig(false);
    }
  };

  const ajouterParametre = () => {
    // Aucune valeur par défaut — l'utilisateur remplit tout
    const newP = {
      id: "",  // sera rempli par l'utilisateur via nom_court
      nom_court: "",
      nom_long: "",
      min: null,
      max: null,
      description: "",
    };
    setConfigEdit(prev => ({...prev, parametres: [...(prev.parametres||[]), newP]}));
  };

  const supprimerParametre = (idx) => {
    setConfigEdit(prev => ({
      ...prev,
      parametres: prev.parametres.filter((_,i) => i !== idx)
    }));
  };

  const modifierParametre = (idx, key, val) => {
    setConfigEdit(prev => ({
      ...prev,
      parametres: prev.parametres.map((p,i) => {
        if (i !== idx) return p;
        const updated = {...p, [key]: val};
        // Synchroniser id avec nom_court (la formule utilise nom_court)
        if (key === "nom_court") updated.id = val;
        return updated;
      })
    }));
  };

  const ajouterNiveau = () => {
    // L'utilisateur définit librement le nom, la couleur et les seuils
    setConfigEdit(prev => ({
      ...prev,
      niveaux_criticite: [...(prev.niveaux_criticite||[]), {
        label: "",
        couleur: "#666666",
        bg: "#f5f5f5",
        seuil_min: null,
        seuil_max: null,
      }]
    }));
  };

  const supprimerNiveau = (idx) => {
    setConfigEdit(prev => ({
      ...prev,
      niveaux_criticite: prev.niveaux_criticite.filter((_,i) => i !== idx)
    }));
  };

  const modifierNiveau = (idx, key, val) => {
    setConfigEdit(prev => ({
      ...prev,
      niveaux_criticite: prev.niveaux_criticite.map((n,i) => i===idx ? {...n, [key]: val} : n)
    }));
  };

  // ── Liste et navigation ───────────────────────────────────────────────

  const chargerListe = async () => {
    try {
      const data = await fetch(`${API}/api/agent1/`).then(r=>r.json());
      upd({ liste: Array.isArray(data) ? data : [] });
    } catch {}
  };

  const chargerDetail = async id => {
    try {
      const d = await fetch(`${API}/api/agent1/${id}`).then(r=>r.json());
      upd({ selected: d, tab: "resultats" });
      // Synchroniser automatiquement vers tous les agents
      setProduitActif(id);
    } catch {}
  };

  const supprimer = async (id, e) => {
    e.stopPropagation();
    if (!window.confirm("Supprimer cette modélisation et toutes ses données ?")) return;
    await fetch(`${API}/api/agent1/${id}`, { method: "DELETE" });
    chargerListe();
    if (selected?.id === id) upd({ selected: null });
  };

  // ── Lancer analyse ───────────────────────────────────────────────────

  const lancer = async () => {
    if (!form.nom_produit.trim() && fichiers.length === 0) {
      upd({ error: "Renseignez le nom du produit ou uploadez au moins un fichier." }); return;
    }
    // Vérifier que la config AMDEC est définie avant de lancer
    if (!config || !config.parametres || config.parametres.length === 0) {
      upd({ error: "Définissez d'abord les paramètres AMDEC dans l'onglet 'Paramétrage AMDEC' avant de lancer l'analyse." });
      upd({ tab: "parametrage" });
      return;
    }
    if (!config.formule) {
      upd({ error: "Définissez la formule de calcul dans l'onglet 'Paramétrage AMDEC'." });
      upd({ tab: "parametrage" });
      return;
    }
    upd({ error: "", loading: true, progress: { step: 0, total: 6, message: "Démarrage..." } });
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

    await _lireStream(endpoint, fd);
  };

  const lancerImport = async () => {
    if (filesImport.length === 0) {
      upd({ error: "Sélectionnez au moins un fichier AMDEC à importer." }); return;
    }
    upd({ error: "", loading: true, progress: { step: 0, total: 5, message: "Import en cours..." } });
    const fd = new FormData();
    filesImport.forEach(f => fd.append("files", f));
    if (form.nom_produit) fd.append("nom_produit", form.nom_produit);
    await _lireStream("/api/agent1/import-amdec/stream", fd);
    setFilesImport([]);
  };

  const _lireStream = async (endpoint, fd) => {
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
              chargerListe();
              if (ev.modele?._id) {
                chargerDetail(ev.modele._id);
                // Auto-synchroniser le produit vers tous les autres agents
                setProduitActif(ev.modele._id);
              }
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

  const pct = (progress?.total||0) > 0 ? Math.round(((progress?.step||0)/progress.total)*100) : 0;
  const m = selected?.modele;

  // ═══════════════════════════════════════════════════════════════════════
  // ONGLET PARAMÉTRAGE AMDEC
  // ═══════════════════════════════════════════════════════════════════════

  const renderParametrage = () => {
    if (!configEdit) return (
      <div style={{textAlign:"center",padding:40,color:"var(--text-light)"}}>
        Chargement de la configuration...
      </div>
    );

    return (
      <div>
        {/* En-tête */}
        <div className="panel" style={{ marginBottom: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <div style={{ flex: 1 }}>
              <div style={{ fontWeight: 600, fontSize: 14, color: "var(--primary)" }}>
                Configuration AMDEC
              </div>
              <div style={{ fontSize: 11, color: "var(--text-light)", marginTop: 2 }}>
                Chaque produit a sa propre configuration. Sélectionnez un produit pour modifier sa config.
              </div>
            </div>
            <button className="btn btn-primary btn-sm" onClick={sauvegarderConfig} disabled={savingConfig || !enrichirId}>
              {savingConfig ? "Sauvegarde..." : "Sauvegarder la config"}
            </button>
          </div>

          {/* Sélecteur produit pour la config */}
          <div className="form-group" style={{ marginBottom: 16, padding: "10px 14px", background: "#eaf2fb", borderRadius: 6, borderLeft: "3px solid var(--primary)" }}>
            <label style={{ fontWeight: 600 }}>Produit à configurer *</label>
            <select value={enrichirId||""} onChange={e => {
              const pid = e.target.value || null;
              upd({ enrichirId: pid });
              if (pid) chargerConfig(parseInt(pid));
              else { setConfig(null); setConfigEdit({ nom:"", parametres:[], formule:"", niveaux_criticite:[] }); setMatrice(null); }
            }}>
              <option value="">— Sélectionner un produit pour voir/modifier sa config —</option>
              {liste.map((pp, idx) => (
                <option key={pp.id} value={pp.id}>
                  Produit {pp.numero_affichage || (idx+1)} — {pp.nom_produit}
                  {pp.amdec_importee ? " [AMDEC importée]" : ""}
                  {pp.has_amdec_config ? " ✓ Config" : " (sans config)"}
                </option>
              ))}
            </select>
            {enrichirId && config && (
              <div style={{ marginTop: 6, fontSize: 11, color: "#1e8449", fontWeight: 600 }}>
                ✓ Config chargée pour ce produit — modifiez et sauvegardez
              </div>
            )}
            {enrichirId && !config && (
              <div style={{ marginTop: 6, fontSize: 11, color: "#d35400" }}>
                ⚠ Aucune config pour ce produit — créez-en une ci-dessous
              </div>
            )}
            {!enrichirId && (
              <div style={{ marginTop: 6, fontSize: 11, color: "var(--text-light)" }}>
                Sélectionnez un produit pour voir ou créer sa configuration AMDEC
              </div>
            )}
          </div>

          {/* Nom + Formule */}
          <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 12, marginBottom: 16 }}>
            <div className="form-group">
              <label>Nom de la configuration</label>
              <input value={configEdit.nom||""} onChange={e=>setConfigEdit(p=>({...p,nom:e.target.value}))} />
            </div>
            <div className="form-group">
              <label>Formule de calcul (NPR / C)</label>
              <input
                value={configEdit.formule||""}
                onChange={e=>setConfigEdit(p=>({...p,formule:e.target.value}))}
                placeholder="ex: F*G*D ou F*G*M*d"
                style={{ fontFamily: "monospace", fontWeight: 600 }}
              />
              <div style={{ fontSize: 10, color: "var(--text-light)", marginTop: 2 }}>
                Utilisez les noms courts des paramètres définis ci-dessous
              </div>
            </div>
          </div>

          {/* Paramètres */}
          <div style={{ marginBottom: 16 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <div style={{ fontWeight: 600, fontSize: 13, color: "var(--primary)" }}>
                Paramètres AMDEC ({configEdit.parametres?.length || 0})
              </div>
              <button className="btn btn-outline btn-sm" onClick={ajouterParametre}>+ Paramètre</button>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: 6 }}>
              {(configEdit.parametres || []).map((p, idx) => (
                <div key={idx} style={{
                  display: "grid", gridTemplateColumns: "100px 180px 1fr 60px 60px 32px",
                  gap: 8, alignItems: "center",
                  padding: "8px 12px", background: "var(--bg)", borderRadius: 5,
                  border: "1px solid var(--border)",
                }}>
                  <input
                    value={p.nom_court||""}
                    onChange={e=>modifierParametre(idx,"nom_court",e.target.value)}
                    placeholder="Sigle (F)"
                    style={{ fontWeight: 700, textAlign: "center", fontSize: 15 }}
                  />
                  <input
                    value={p.nom_long||""}
                    onChange={e=>modifierParametre(idx,"nom_long",e.target.value)}
                    placeholder="Nom complet (Fréquence)"
                  />
                  <input
                    value={p.description||""}
                    onChange={e=>modifierParametre(idx,"description",e.target.value)}
                    placeholder="Description"
                  />
                  <div className="form-group" style={{margin:0}}>
                    <label style={{fontSize:9}}>Min</label>
                    <input
                      type="number" min={1} value={p.min||1}
                      onChange={e=>modifierParametre(idx,"min",parseInt(e.target.value)||1)}
                    />
                  </div>
                  <div className="form-group" style={{margin:0}}>
                    <label style={{fontSize:9}}>Max</label>
                    <input
                      type="number" min={1} value={p.max||10}
                      onChange={e=>modifierParametre(idx,"max",parseInt(e.target.value)||10)}
                    />
                  </div>
                  <button
                    className="btn btn-sm"
                    style={{ background: "#fde8e8", color: "var(--danger)", padding: "4px 8px" }}
                    onClick={() => supprimerParametre(idx)}
                  >x</button>
                </div>
              ))}
            </div>
          </div>

          {/* Niveaux de criticité */}
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <div style={{ fontWeight: 600, fontSize: 13, color: "var(--primary)" }}>
                Niveaux de criticité ({configEdit.niveaux_criticite?.length || 0})
              </div>
              <button className="btn btn-outline btn-sm" onClick={ajouterNiveau}>+ Niveau</button>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: 6 }}>
              {(configEdit.niveaux_criticite || []).map((n, idx) => (
                <div key={idx} style={{
                  display: "grid", gridTemplateColumns: "160px 48px 90px 90px 32px",
                  gap: 8, alignItems: "center",
                  padding: "8px 12px", background: n.bg || "#f5f5f5", borderRadius: 5,
                  border: `1px solid ${n.couleur || "#ccc"}`,
                }}>
                  <input
                    value={n.label||""}
                    onChange={e=>modifierNiveau(idx,"label",e.target.value)}
                    style={{ fontWeight: 600, color: n.couleur }}
                    placeholder="Nom du niveau"
                  />
                  <input
                    type="color" value={n.couleur||"#666"}
                    onChange={e=>modifierNiveau(idx,"couleur",e.target.value)}
                    style={{ width: 44, height: 32, padding: 2, border: "1px solid var(--border)", borderRadius: 4, cursor: "pointer" }}
                  />
                  <div className="form-group" style={{margin:0}}>
                    <label style={{fontSize:9}}>Seuil min</label>
                    <input type="number" min={0} value={n.seuil_min||0}
                      onChange={e=>modifierNiveau(idx,"seuil_min",parseInt(e.target.value)||0)} />
                  </div>
                  <div className="form-group" style={{margin:0}}>
                    <label style={{fontSize:9}}>Seuil max</label>
                    <input type="number" min={0} value={n.seuil_max||1000}
                      onChange={e=>modifierNiveau(idx,"seuil_max",parseInt(e.target.value)||1000)} />
                  </div>
                  <button
                    className="btn btn-sm"
                    style={{ background: "#fde8e8", color: "var(--danger)", padding: "4px 8px" }}
                    onClick={() => supprimerNiveau(idx)}
                  >x</button>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Matrice de criticité — déplacée dans l'Agent 3 */}
        {matrice && matrice.matrice && (
          <div className="panel">
            <div style={{ fontWeight: 600, fontSize: 13, color: "var(--primary)", marginBottom: 12 }}>
              Aperçu matrice (config actuelle) — Vue complète dans l&apos;Agent 3
            </div>
            <div style={{ fontSize: 11, color: "var(--text-light)", marginBottom: 10, lineHeight: 1.6 }}>
              <div>
                Axe Y : <strong>{matrice.param_y?.nom_long} ({matrice.param_y?.nom_court})</strong> |
                Axe X : <strong>{matrice.param_x?.nom_long} ({matrice.param_x?.nom_court})</strong>
              </div>
              <div>
                Formule complète : <strong style={{ color: "var(--primary)", fontFamily: "monospace" }}>{matrice.formule}</strong>
                {matrice.nb_params > 2 && (
                  <span style={{ marginLeft: 8, color: "var(--text-light)" }}>
                    — Paramètres fixes : {(matrice.info_extras||[]).join(", ")}
                  </span>
                )}
              </div>
            </div>

            {/* Légende */}
            <div style={{ display: "flex", gap: 8, marginBottom: 10, flexWrap: "wrap" }}>
              {(matrice.niveaux || []).map((n, i) => (
                <span key={i} style={{
                  padding: "2px 10px", borderRadius: 3, fontSize: 11, fontWeight: 600,
                  background: n.bg, color: n.couleur, border: `1px solid ${n.couleur}`,
                }}>
                  {n.label} ({n.seuil_min}–{n.seuil_max})
                </span>
              ))}
            </div>

            {/* Table matrice */}
            <div style={{ overflowX: "auto" }}>
              <table style={{ borderCollapse: "collapse", fontSize: 11 }}>
                <thead>
                  <tr>
                    <th style={{ backgroundColor:"#1a2e4a",color:"white",padding:"4px 8px",minWidth:40 }}>
                      {matrice.param_y?.nom_court} \ {matrice.param_x?.nom_court}
                    </th>
                    {matrice.matrice[0]?.map((cell, j) => (
                      <th key={j} style={{ backgroundColor:"#1a2e4a",color:"white",padding:"4px 10px",textAlign:"center",minWidth:50 }}>
                        {cell.v_x ?? cell.v2 ?? (j+1)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {matrice.matrice.map((ligne, i) => (
                    <tr key={i}>
                      <td style={{ backgroundColor:"#1a2e4a",color:"white",padding:"4px 10px",textAlign:"center",fontWeight:600 }}>
                        {ligne[0]?.v_y ?? ligne[0]?.v1}
                      </td>
                      {ligne.map((cell, j) => (
                        <td key={j}
                          title={`${matrice.param_y?.nom_court}=${cell.v_y} × ${matrice.param_x?.nom_court}=${cell.v_x} → ${matrice.formule} = ${cell.npr} (${cell.niveau?.label||"—"})`}
                          style={{
                            padding: "5px 8px", textAlign: "center",
                            backgroundColor: cell.niveau?.bg || "#f5f5f5",
                            color: cell.niveau?.couleur || "#333",
                            fontWeight: 600, fontSize: 11,
                            border: "1px solid white",
                            cursor: "help",
                            transition: "opacity 0.1s",
                          }}
                          onMouseEnter={e => e.currentTarget.style.opacity = "0.8"}
                          onMouseLeave={e => e.currentTarget.style.opacity = "1"}
                        >
                          {cell.npr}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    );
  };


  // ═══════════════════════════════════════════════════════════════════════
  // ONGLET SAISIE (Nouvelle analyse + Import AMDEC)
  // ═══════════════════════════════════════════════════════════════════════

  const renderSaisie = () => (
    <div>
      {error && <div className="alert alert-error" style={{ marginBottom: 12 }}>{error}</div>}

      {/* Choix du mode */}
      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        <button
          className={`btn btn-sm ${!modeImport ? "btn-primary" : "btn-outline"}`}
          onClick={() => setModeImport(false)}
        >
          Nouvelle analyse produit/process
        </button>
        <button
          className={`btn btn-sm ${modeImport ? "btn-primary" : "btn-outline"}`}
          onClick={() => setModeImport(true)}
        >
          Importer une AMDEC existante
        </button>
      </div>

      {!modeImport ? (
        // ── MODE NOUVELLE ANALYSE ────────────────────────────────────
        <div className="panel">
          {liste.length > 0 && (
            <div className="form-group" style={{ marginBottom: 14 }}>
              <label>Enrichir une modélisation existante</label>
              <select value={enrichirId||""} onChange={e=>{
              const pid = e.target.value || null;
              upd({enrichirId: pid});
              if (pid) chargerConfig(parseInt(pid)); // charge la config de ce produit
              else     chargerConfig(null);           // réinitialise
            }}>
                <option value="">Nouvelle modélisation</option>
                {liste.map(pp => (
                  <option key={pp.id} value={pp.id}>
                    Produit {pp.numero_affichage||pp.id} — {pp.nom_produit}
                    {pp.amdec_importee ? " [AMDEC importée]" : ""}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div style={{ display: "flex", gap: 8, marginBottom: 14, alignItems: "center" }}>
            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, cursor: "pointer" }}>
              <input type="checkbox" checked={avecFichier} onChange={e=>setAvec(e.target.checked)} style={{ width: "auto" }} />
              Inclure des fichiers (gamme, plan de contrôle, rapport d'audit, spécification)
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
                  ? <span style={{ color: "var(--text-light)" }}>Cliquez pour sélectionner (xlsx, csv, pdf, docx, txt)</span>
                  : <span><strong>{fichiers.length} fichier(s) sélectionné(s)</strong></span>}
              </div>
              {fichiers.map((f, i) => (
                <div key={i} style={{ display: "flex", justifyContent: "space-between", fontSize: 12, padding: "3px 8px", background: "var(--bg)", borderRadius: 4, marginBottom: 3 }}>
                  <span>{f.name} — {(f.size/1024).toFixed(0)} KB</span>
                  <button style={{ border: "none", background: "none", color: "var(--danger)", cursor: "pointer" }}
                    onClick={() => upd({ fichiers: fichiers.filter((_,j)=>j!==i) })}>x</button>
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
            <div className="form-group" style={{gridColumn:"1/-1"}}><label>Opérations du process</label><textarea rows={2} value={form.operations} onChange={set("operations")} /></div>
            <div className="form-group"><label>Équipements / machines</label><textarea rows={2} value={form.equipements} onChange={set("equipements")} /></div>
            <div className="form-group"><label>Paramètres clés</label><textarea rows={2} value={form.parametres} onChange={set("parametres")} /></div>
            <div className="form-group" style={{gridColumn:"1/-1"}}><label>Contrôles existants</label><textarea rows={2} value={form.controles} onChange={set("controles")} /></div>
            <div className="form-group" style={{gridColumn:"1/-1"}}><label>NC / défauts observés</label><textarea rows={2} value={form.nc_observees} onChange={set("nc_observees")} /></div>
            <div className="form-group"><label>Causes connues</label><textarea rows={2} value={form.causes_connues} onChange={set("causes_connues")} /></div>
            <div className="form-group"><label>Effets constatés</label><textarea rows={2} value={form.effets} onChange={set("effets")} /></div>
            <div className="form-group"><label>Source des données</label><input value={form.source_nc} onChange={set("source_nc")} /></div>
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

          {/* Config AMDEC active ou avertissement si absente */}
          {config && config.parametres?.length > 0 ? (
            <div style={{ marginTop: 12, padding: "8px 12px", background: "#eaf2fb", borderRadius: 5, fontSize: 12, borderLeft: "3px solid var(--primary-light)" }}>
              <strong>Config AMDEC :</strong> {config.nom} |
              Paramètres : <strong style={{ fontFamily: "monospace" }}>{(config.parametres||[]).map(p=>p.nom_court).join(" × ")}</strong> |
              Formule : <strong style={{ fontFamily: "monospace", color: "var(--primary)" }}>{config.formule}</strong>
            </div>
          ) : (
            <div style={{ marginTop: 12, padding: "8px 12px", background: "#fef9e7", borderRadius: 5, fontSize: 12, borderLeft: "3px solid #f1c40f" }}>
              <strong>Paramétrage AMDEC requis</strong> — Définissez les paramètres (F, G, D...), la formule et les niveaux
              avant de lancer l'analyse.
              <button className="btn btn-sm" style={{ marginLeft: 10, background: "#f1c40f", color: "#333", padding: "2px 10px", fontSize: 11 }}
                onClick={() => upd({ tab: "parametrage" })}>
                Configurer maintenant
              </button>
            </div>
          )}

          <div style={{ marginTop: 12, display: "flex", gap: 8 }}>
            <button className="btn btn-primary" onClick={lancer} disabled={loading}>
              {loading ? <><span className="spinner" />Analyse en cours...</> : enrichirId ? "Enrichir" : "Lancer l'Agent 1"}
            </button>
            <button className="btn btn-outline" onClick={() => { setFormLocal(EMPTY); setAvec(false); upd({ fichiers:[], enrichirId:null, error:"" }); }}>
              Réinitialiser
            </button>
          </div>
        </div>
      ) : (
        // ── MODE IMPORT AMDEC EXISTANTE ──────────────────────────────
        <div className="panel">
          <div style={{ marginBottom: 14 }}>
            <div style={{ fontWeight: 600, fontSize: 13, color: "var(--primary)", marginBottom: 4 }}>
              Importer une AMDEC existante
            </div>
            <div style={{ fontSize: 12, color: "var(--text-light)", lineHeight: 1.5 }}>
              Importez un fichier AMDEC existant (Excel, PDF, Word). Le système extrait automatiquement
              le produit, les opérations, les modes de défaillance, les cotations et les actions.
              L'AMDEC importée est ensuite rendue intelligente et traitée par les Agents 2, 3, 4.
            </div>
          </div>

          <div className="form-group" style={{ marginBottom: 14 }}>
            <label>Nom du produit (optionnel — sera détecté automatiquement)</label>
            <input value={form.nom_produit} onChange={set("nom_produit")} placeholder="Laissez vide pour détection automatique" />
          </div>

          <div onClick={() => fileImportRef.current?.click()} className="upload-zone" style={{ marginBottom: 10 }}>
            <input ref={fileImportRef} type="file"
              accept=".xlsx,.xls,.csv,.pdf,.docx,.doc"
              multiple style={{ display: "none" }}
              onChange={e => setFilesImport([...filesImport, ...Array.from(e.target.files)])} />
            {filesImport.length === 0
              ? (
                <div>
                  <div style={{ fontWeight: 600, marginBottom: 4 }}>Cliquez pour sélectionner le fichier AMDEC</div>
                  <div style={{ fontSize: 11, color: "var(--text-light)" }}>Formats : Excel (.xlsx, .xls), PDF, Word (.docx)</div>
                </div>
              )
              : <span><strong>{filesImport.length} fichier(s) AMDEC sélectionné(s)</strong></span>
            }
          </div>

          {filesImport.map((f, i) => (
            <div key={i} style={{ display: "flex", justifyContent: "space-between", fontSize: 12, padding: "3px 8px", background: "var(--bg)", borderRadius: 4, marginBottom: 3 }}>
              <span>{f.name} — {(f.size/1024).toFixed(0)} KB</span>
              <button style={{ border: "none", background: "none", color: "var(--danger)", cursor: "pointer" }}
                onClick={() => setFilesImport(filesImport.filter((_,j)=>j!==i))}>x</button>
            </div>
          ))}

          {/* Config utilisée pour l'import */}
          {config && (
            <div style={{ margin: "10px 0", padding: "6px 10px", background: "var(--bg)", borderRadius: 4, fontSize: 11, color: "var(--text-light)", borderLeft: "3px solid var(--primary)" }}>
              Les cotations seront mappées sur : <strong>{(config.parametres||[]).map(p=>`${p.nom_court} (${p.nom_long})`).join(", ")}</strong>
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

          <div style={{ marginTop: 12, display: "flex", gap: 8 }}>
            <button className="btn btn-primary" onClick={lancerImport} disabled={loading || filesImport.length === 0}>
              {loading ? <><span className="spinner" />Import en cours...</> : "Importer l'AMDEC"}
            </button>
            <button className="btn btn-outline" onClick={() => { setFilesImport([]); setFormLocal(EMPTY); upd({ error: "" }); }}>
              Réinitialiser
            </button>
          </div>
        </div>
      )}
    </div>
  );


  // ═══════════════════════════════════════════════════════════════════════
  // ONGLET RÉSULTATS
  // ═══════════════════════════════════════════════════════════════════════

  const renderListe = () => (
    <div className="table-wrap" style={{ marginBottom: 16 }}>
      <div className="table-header">
        <span className="table-title">Modélisations enregistrées ({liste.length})</span>
        <button className="btn btn-outline btn-sm" onClick={chargerListe}>Actualiser</button>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              {["N","Produit","Famille","Opérations","CTQ","Type","Source","Date",""].map(h => (
                <th key={h} style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {liste.map(pp => (
              <tr key={pp.id} onClick={()=>chargerDetail(pp.id)}
                  style={{ cursor:"pointer", background: selected?.id===pp.id ? "#eaf2fb" : undefined }}>
                <td><small style={{ fontWeight:600,color:"#1a2e3b" }}>Produit {pp.numero_affichage||pp.id}</small></td>
                <td><strong style={{ color:"#1a2e3b" }}>{pp.nom_produit}</strong></td>
                <td><small style={{ color:"#1a2e3b" }}>
                  {pp.famille && pp.famille !== "À identifier" ? pp.famille : (pp.amdec_importee ? "Process industriel" : "—")}
                </small></td>
                <td>
                  <span style={{ fontWeight:600,color:"#1a2e3b" }}>{pp.nb_operations}</span>
                  {pp.amdec_importee && pp.nb_modes_amdec > 0 && (
                    <div style={{ fontSize:10,color:"var(--primary)", fontWeight:600 }}>
                      {pp.nb_modes_amdec} modes AMDEC
                    </div>
                  )}
                  {!pp.amdec_importee && cleanList(pp.operations_noms).length > 0 && (
                    <div style={{ fontSize:10,color:"var(--text-light)" }}>
                      {cleanList(pp.operations_noms).slice(0,3).join(", ")}{pp.operations_noms.length>3?"...":""}
                    </div>
                  )}
                </td>
                <td>
                  <span style={{ fontWeight:600,color:"#1a2e3b" }}>{pp.nb_ctq}</span>
                  {cleanList(pp.ctq_noms).length > 0 && (
                    <div style={{ fontSize:10,color:"var(--text-light)" }}>
                      {cleanList(pp.ctq_noms).slice(0,2).join(", ")}{pp.ctq_noms.length>2?"...":""}
                    </div>
                  )}
                </td>
                <td>
                  <span className={`badge ${pp.amdec_importee ? "badge-orange" : "badge-blue"}`} style={{ fontSize:9 }}>
                    {pp.amdec_importee ? "AMDEC importée" : "Analyse"}
                  </span>
                </td>
                <td><small style={{ color:"#1a2e3b" }}>{pp.source}</small></td>
                <td><small style={{ color:"#1a2e3b" }}>{pp.created_at ? new Date(pp.created_at).toLocaleDateString("fr-FR") : "—"}</small></td>
                <td onClick={e=>e.stopPropagation()}>
                  <div style={{ display:"flex",gap:4,flexWrap:"wrap" }}>
                    <button className="btn btn-outline btn-sm" style={{ fontSize:10,padding:"2px 8px" }}
                      onClick={()=>{ upd({enrichirId:String(pp.id)}); setAvec(true); upd({tab:"saisie"}); }}>
                      ✏ Enrichir
                    </button>
                    <button className="btn btn-sm" style={{ background:"#eaf2fb",color:"var(--primary)",padding:"2px 8px",fontSize:10,fontWeight:600 }}
                      onClick={e=>{ e.stopPropagation(); upd({enrichirId:String(pp.id),tab:"parametrage"}); chargerConfig(pp.id); }}>
                      ⚙ Config
                    </button>
                    <button className="btn btn-sm" style={{ background:"#fde8e8",color:"var(--danger)",padding:"2px 8px",fontSize:10 }}
                      onClick={e=>supprimer(pp.id,e)}>
                      ✕ Supprimer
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

  const renderModele = () => {
    if (!m) return null;
    const exig = m.exigences || {};
    const normatives = cleanList(exig.normatives);
    const clientExig = cleanList(exig.client);
    const reglements = cleanList(exig.reglementaires);
    const securite   = cleanList(exig.securite);
    const cfg        = m.amdec_config || config;
    const lacunes    = m.lacunes_detectees || [];
    const isImported = m.amdec_importee;

    return (
      <div>
        {/* Badge AMDEC importée */}
        {isImported && (
          <div className="alert alert-info" style={{ marginBottom: 12, lineHeight: 1.6 }}>
            <strong>AMDEC importée</strong> —
            {" "}{m.stats_import?.nb_lignes_total || m.lignes_amdec_brutes?.length || 0} modes de défaillance,
            {" "}{m.stats_import?.nb_operations || 0} opérations.
            {m.stats_import?.nb_critiques > 0 && (
              <span style={{ color: "#c0392b", fontWeight: 700 }}>
                {" "}{m.stats_import.nb_critiques} modes critiques (C &gt; 50).
              </span>
            )}
            {m.stats_import && (
              <span>
                {" "}C max={m.stats_import.C_max} | C moy={m.stats_import.C_moy}
                {m.stats_import.C_r_max > 0 && ` | C' max=${m.stats_import.C_r_max}`}
                {m.stats_import.C_r_moy > 0 && ` | C' moy=${m.stats_import.C_r_moy}`}
                {" "}| Réduction moy.={m.stats_import.reduction_moy || "—"}%
              </span>
            )}
            {" "}Cotations disponibles pour Agents 2, 3, 4.
          </div>
        )}

        {/* Produit */}
        <div className="panel" style={{ marginBottom: 16 }}>
          <div className="panel-title">
            {isImported && m.metadata_import?.nom_produit
              ? m.metadata_import.nom_produit
              : (toStr(m.produit?.nom) || selected?.nom_produit)}
          </div>
          {!isEmpty(m.produit?.description) && (
            <div style={{ fontSize:13,color:"var(--text-light)",marginBottom:10 }}>{toStr(m.produit.description)}</div>
          )}
          <div style={{ display:"grid",gridTemplateColumns:"repeat(4,1fr)",gap:12 }}>
            <div className="card">
              <div className="card-label">Famille</div>
              <div style={{ fontWeight:600,marginTop:4,fontSize:13,color:"#1a2e3b" }}>
                {(() => {
                  const f = m.produit?.famille;
                  if (!isEmpty(f) && f !== "À identifier") return toStr(f);
                  if (m.amdec_importee) {
                    const nom = selected?.nom_produit || "";
                    if (/PCB|CARTE|ÉLECTRONIQUE|ELECTRONIC/i.test(nom)) return "Électronique / Cartes PCB";
                    if (/VOILE|NAUTIQUE|SAIL/i.test(nom)) return "Nautique / Voilerie";
                    if (/AÉRO|AERO|AVION|COMPOSITE/i.test(nom)) return "Aéronautique / Composite";
                    if (/MÉCANIQUE|MECANIQUE|ASSEMBLAGE/i.test(nom)) return "Mécanique / Assemblage";
                    return "Process industriel";
                  }
                  return "—";
                })()}
              </div>
            </div>
            <div className="card">
              <div className="card-label">{m.amdec_importee ? "Modes AMDEC" : "CTQ"}</div>
              <div className="card-value blue">
                {m.amdec_importee ? (m.lignes_amdec_brutes?.length || m.stats_import?.nb_lignes_total || 0) : (m.ctq?.length || 0)}
              </div>
            </div>
            <div className="card">
              <div className="card-label">Opérations</div>
              <div className="card-value blue">{m.process?.operations?.length || 0}</div>
            </div>
            <div className="card">
              <div className="card-label">{m.amdec_importee ? "Critiques" : "Lacunes"}</div>
              <div className="card-value orange">
                {m.amdec_importee ? (m.stats_import?.nb_critiques || 0) : lacunes.length}
              </div>
            </div>
          </div>
          {cleanList(m.produit?.fonctions).length>0 && (
            <div style={{ marginTop:10,fontSize:13,color:"#1a2e3b" }}>
              <strong>Fonctions:</strong> {cleanList(m.produit.fonctions).join(" — ")}
            </div>
          )}
          {clientExig.length>0 && (
            <div style={{ marginTop:6,fontSize:13,color:"#1a2e3b" }}>
              <strong>Exigences client:</strong> {clientExig.join(", ")}
            </div>
          )}
          {normatives.length>0 && (
            <div style={{ marginTop:6,fontSize:13,color:"#1a2e3b" }}>
              <strong>Normes:</strong>{" "}
              {normatives.map((n,i) => <span key={i} className="badge badge-blue" style={{ marginRight:4,fontSize:11 }}>{n}</span>)}
            </div>
          )}
          {reglements.length>0 && (
            <div style={{ marginTop:6,fontSize:13,color:"#1a2e3b" }}>
              <strong>Réglementations:</strong> {reglements.join(", ")}
            </div>
          )}
          {securite.length>0 && (
            <div style={{ marginTop:6,fontSize:13,color:"#c0392b" }}>
              <strong>Sécurité:</strong> {securite.join(", ")}
            </div>
          )}
          {/* Config AMDEC utilisée */}
          {cfg && (
            <div style={{ marginTop:8,padding:"4px 8px",background:"var(--bg)",borderRadius:4,fontSize:11,color:"var(--text-light)" }}>
              Config AMDEC : <strong>{cfg.nom}</strong> |
              Paramètres : <strong>{(cfg.parametres||[]).map(p=>p.nom_court).join(" × ")}</strong> |
              Formule : <strong>{cfg.formule}</strong>
            </div>
          )}
        </div>

        {/* Metadonnees import AMDEC */}
        {isImported && m.metadata_import && (
          <div className="panel" style={{ marginBottom: 16, fontSize: 12 }}>
            <div style={{ fontWeight: 600, fontSize: 13, color: "var(--primary)", marginBottom: 8 }}>
              Fiche AMDEC — Identification
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 8 }}>
              {[
                ["Référence", m.metadata_import.reference],
                ["Indice / Révision", m.metadata_import.indice],
                ["Statut", m.metadata_import.statut_doc],
                ["Rédacteur", m.metadata_import.redacteur],
                ["Approbateur", m.metadata_import.approbateur],
                ["Date", m.metadata_import.date_doc],
                ["Prochaine révision", m.metadata_import.prochaine_revision],
                ["Société", m.metadata_import.societe],
                ["Client", m.metadata_import.client],
                ["Formule détectée", m.metadata_import.formule_detectee],
                ["Méthode de calcul", m.metadata_import.methode_calcul],
                ["Feuilles analysées", (m.metadata_import.feuilles || []).join(", ")],
              ].filter(([, v]) => v && v.trim()).map(([label, val]) => (
                <div key={label} style={{ padding: "4px 8px", background: "var(--bg)", borderRadius: 4 }}>
                  <div style={{ color: "var(--text-light)", fontSize: 10, marginBottom: 2 }}>{label}</div>
                  <div style={{ fontWeight: 600, color: "#1a2e3b" }}>{val}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Tableau AMDEC complet pour les AMDEC importées */}
        {isImported && Array.isArray(m.lignes_amdec_brutes) && m.lignes_amdec_brutes.length > 0 && (
          <div className="table-wrap" style={{ marginBottom: 16 }}>
            <div className="table-header">
              <span className="table-title">
                Tableau AMDEC complet — {m.lignes_amdec_brutes.length} modes de défaillance
              </span>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    {["N°","Opération","Mode de défaillance","Effets","Causes",
                      "F","G","C","Niv.","Actions correctives / préventives",
                      "Responsable","Délai","F'","G'","C'","Niv.'","Réduction","Statut"].map(h => (
                      <th key={h} style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10,
                                          whiteSpace: "nowrap", padding: "5px 8px" }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {m.lignes_amdec_brutes.map((ligne, idx) => {
                    const niv = ligne.niveau_criticite || "";
                    const nivR = ligne.niveau_criticite_r || "";
                    const nivColors = {
                      "Faible":   { bg: "#e8f8f0", color: "#1e8449" },
                      "Modere":   { bg: "#fef9e7", color: "#b7950b" },
                      "Eleve":    { bg: "#fdebd0", color: "#d35400" },
                      "Critique": { bg: "#fde8e8", color: "#c0392b" },
                    };
                    const cStyle    = nivColors[niv]  || {};
                    const cStyleR   = nivColors[nivR] || {};
                    return (
                      <tr key={idx} style={{ borderBottom: "1px solid var(--border)" }}>
                        <td style={{ textAlign: "center", fontWeight: 600, color: "#1a2e3b" }}>{ligne.num}</td>
                        <td style={{ minWidth: 140, fontWeight: 600, color: "#1a2e3b", fontSize: 11 }}>
                          {ligne.operation}
                        </td>
                        <td style={{ minWidth: 180, fontSize: 11, color: "#1a2e3b" }}>
                          {ligne.mode_defaillance}
                        </td>
                        <td style={{ minWidth: 160, fontSize: 10, color: "#555" }}>{ligne.effets}</td>
                        <td style={{ minWidth: 160, fontSize: 10, color: "#555" }}>{ligne.causes}</td>
                        {/* Cotations initiales */}
                        <td style={{ textAlign: "center", fontWeight: 700, color: "#2471a3" }}>{ligne.F ?? "—"}</td>
                        <td style={{ textAlign: "center", fontWeight: 700, color: "#2471a3" }}>{ligne.G ?? "—"}</td>
                        <td style={{ textAlign: "center", fontWeight: 700,
                                     background: cStyle.bg, color: cStyle.color }}>{ligne.C ?? "—"}</td>
                        <td style={{ textAlign: "center", fontSize: 10,
                                     background: cStyle.bg, color: cStyle.color, fontWeight: 600 }}>
                          {niv || "—"}
                        </td>
                        {/* Actions */}
                        <td style={{ minWidth: 220, fontSize: 10, color: "#1e8449", lineHeight: 1.5 }}>
                          {ligne.actions}
                        </td>
                        <td style={{ fontSize: 10, color: "#555", whiteSpace: "nowrap" }}>{ligne.responsable}</td>
                        <td style={{ fontSize: 10, color: "#555", whiteSpace: "nowrap" }}>{ligne.delai}</td>
                        {/* Cotations residuelles */}
                        <td style={{ textAlign: "center", fontWeight: 700, color: "#8e44ad" }}>{ligne.F_r ?? "—"}</td>
                        <td style={{ textAlign: "center", fontWeight: 700, color: "#8e44ad" }}>{ligne.G_r ?? "—"}</td>
                        <td style={{ textAlign: "center", fontWeight: 700,
                                     background: cStyleR.bg, color: cStyleR.color }}>{ligne.C_r ?? "—"}</td>
                        <td style={{ textAlign: "center", fontSize: 10,
                                     background: cStyleR.bg, color: cStyleR.color, fontWeight: 600 }}>
                          {nivR || "—"}
                        </td>
                        {/* Reduction */}
                        <td style={{ textAlign: "center", fontWeight: 700,
                                     color: ligne.reduction_pct > 60 ? "#1e8449" : "#d35400" }}>
                          {ligne.reduction_pct != null ? `${ligne.reduction_pct}%` : "—"}
                        </td>
                        {/* Statut */}
                        <td>
                          <span style={{
                            padding: "2px 6px", borderRadius: 3, fontSize: 10, fontWeight: 600, whiteSpace: "nowrap",
                            background: ligne.statut === "Prioritaire" ? "#fde8e8"
                                       : ligne.statut === "En cours"   ? "#eaf2fb"
                                       : "#f0f0f0",
                            color: ligne.statut === "Prioritaire" ? "#c0392b"
                                 : ligne.statut === "En cours"    ? "#2471a3"
                                 : "#666",
                          }}>
                            {ligne.statut || "—"}
                          </span>
                        </td>
                        <td style={{ whiteSpace:"nowrap" }} onClick={e=>e.stopPropagation()}>
                          <div style={{ display:"flex",gap:4 }}>
                            <button className="btn btn-outline btn-sm" style={{ padding:"2px 8px",fontSize:10 }}
                              onClick={() => {
                                // Enrichir cette opération spécifique
                                upd({ enrichirId: String(selected?.id||""), tab:"saisie" });
                                if (selected?.id) chargerConfig(parseInt(selected.id));
                              }}>
                              ✏ Modifier
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Plan de surveillance */}
        {isImported && Array.isArray(m.plan_surveillance) && m.plan_surveillance.length > 0 && (
          <div className="table-wrap" style={{ marginBottom: 16 }}>
            <div className="table-header">
              <span className="table-title">Plan de Surveillance — {m.plan_surveillance.length} points de contrôle</span>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    {["N°","Opération","Caractéristique","Spécification","Méthode","Moyen","Fréquence","Responsable","Enregistrement"].map(h => (
                      <th key={h} style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {m.plan_surveillance.map((s, idx) => (
                    <tr key={idx}>
                      <td style={{ textAlign: "center" }}>{s.num}</td>
                      <td style={{ fontWeight: 600, fontSize: 11, color: "#1a2e3b" }}>{s.operation}</td>
                      <td style={{ fontSize: 11, color: "#1a2e3b" }}>{s.caracteristique}</td>
                      <td style={{ fontSize: 10, color: "#555" }}>{s.specification}</td>
                      <td style={{ fontSize: 10, color: "#555" }}>{s.methode_controle}</td>
                      <td style={{ fontSize: 10, color: "#555" }}>{s.moyen_mesure}</td>
                      <td style={{ fontSize: 10 }}>{s.frequence}</td>
                      <td style={{ fontSize: 10 }}>{s.responsable}</td>
                      <td style={{ fontSize: 10 }}>{s.enregistrement}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Tableau de bord synthese */}
        {isImported && Array.isArray(m.tableau_bord) && m.tableau_bord.length > 0 && (
          <div className="table-wrap" style={{ marginBottom: 16 }}>
            <div className="table-header">
              <span className="table-title">Tableau de Bord — Synthèse par opération</span>
            </div>
            <table>
              <thead>
                <tr>
                  {["N°","Opération","Nb Modes","C max","C moy","NC Critiques","C' max","C' moy","Réduction %"].map(h => (
                    <th key={h} style={{ backgroundColor: "#1a2e4a", color: "white", fontSize: 10 }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {m.tableau_bord.map((b, idx) => (
                  <tr key={idx}>
                    <td style={{ textAlign: "center" }}>{b.num}</td>
                    <td style={{ fontWeight: 600, fontSize: 11, color: "#1a2e3b" }}>{b.operation}</td>
                    <td style={{ textAlign: "center" }}>{b.nb_modes}</td>
                    <td style={{ textAlign: "center", fontWeight: 700, color: "#d35400" }}>{b.C_max}</td>
                    <td style={{ textAlign: "center" }}>{b.C_moy}</td>
                    <td style={{ textAlign: "center", color: "#c0392b", fontWeight: 700 }}>{b.nb_critiques}</td>
                    <td style={{ textAlign: "center", fontWeight: 700, color: "#8e44ad" }}>{b.C_r_max}</td>
                    <td style={{ textAlign: "center" }}>{b.C_r_moy}</td>
                    <td style={{ textAlign: "center", fontWeight: 700, color: "#1e8449" }}>{b.reduction_pct}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* CTQ */}
        {Array.isArray(m.ctq) && m.ctq.length>0 && (
          <div className="table-wrap" style={{ marginBottom:16 }}>
            <div className="table-header"><span className="table-title">CTQ — Caractéristiques Critiques</span></div>
            <table>
              <thead>
                <tr>
                  {["Réf.","Désignation","Spécification","Unité","Critique","Source"].map(h => (
                    <th key={h} style={{ backgroundColor:"#1a2e4a",color:"white",fontSize:10 }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {m.ctq.map((c,i) => {
                  const critique = c.critique===true||c.critique==="true"||c.critique==="Oui";
                  const isDeduit = String(c.specification||"").includes("[déduit]");
                  return (
                    <tr key={i}>
                      <td><span className="badge badge-blue">{toStr(c.id)||`CTQ-${i+1}`}</span></td>
                      <td><strong style={{ color:"#1a2e3b" }}>{toStr(c.designation)}</strong></td>
                      <td style={{ color: isDeduit ? "var(--text-light)" : "#1a2e3b", fontStyle: isDeduit ? "italic" : "normal" }}>
                        {isEmpty(c.specification) ? "—" : toStr(c.specification)}
                      </td>
                      <td style={{ color: isEmpty(c.unite) ? "var(--text-light)" : "#1a2e3b" }}>
                        {isEmpty(c.unite) ? "—" : toStr(c.unite)}
                      </td>
                      <td>{critique ? <span className="badge badge-red">Oui</span> : <span className="badge badge-gray">Non</span>}</td>
                      <td><small style={{ color:"var(--text-light)" }}>{toStr(c.source)||"—"}</small></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Opérations */}
        {Array.isArray(m.process?.operations) && m.process.operations.length>0 && (
          <div className="table-wrap" style={{ marginBottom:16 }}>
            <div className="table-header"><span className="table-title">Opérations du Process</span></div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    {["Réf.","Opération","CTQ","Équipements","Paramètres","Contrôles","Fréq.","Causes / Effets / Actions","Actions"].map(h => (
                      <th key={h} style={{ backgroundColor:"#1a2e4a",color:"white",fontSize:10 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {m.process.operations.map((op,i) => {
                    const equips = cleanList(op.equipements);
                    const params = cleanList(op.parametres_cles);
                    const cPrev  = cleanList(op.controles_preventifs);
                    const cDet   = cleanList(op.controles_detectifs);
                    const causes = cleanList(op.causes_connues);
                    const effets = cleanList(op.effets_observes);
                    const ac     = cleanList(op.actions_correctives);
                    const ap     = cleanList(op.actions_preventives);
                    const freq   = isEmpty(op.frequence_panne) ? null : toStr(op.frequence_panne);
                    const retour = isEmpty(op.temps_retour_panne) ? null : toStr(op.temps_retour_panne);
                    const hasModes = Array.isArray(op.amdec_import) && op.amdec_import.length > 0;
                    return (
                      <tr key={i}>
                        <td>
                          <span className="badge badge-blue">{toStr(op.id)||`OP-${i+1}`}</span>
                          {hasModes && (
                            <div style={{ fontSize:9,color:"var(--primary)",marginTop:2 }}>
                              {op.amdec_import.length} modes
                            </div>
                          )}
                        </td>
                        <td>
                          <strong style={{ color:"#1a2e3b" }}>{toStr(op.nom)}</strong>
                          {!isEmpty(op.description) && (
                            <div style={{ fontSize:11,color:"var(--text-light)",marginTop:3,lineHeight:1.5 }}>
                              {toStr(op.description)}
                            </div>
                          )}
                        </td>
                        <td>
                          {Array.isArray(op.ctq_impactees)&&op.ctq_impactees.length>0
                            ? op.ctq_impactees.map((c,j)=>(
                                <span key={j} className="badge badge-orange" style={{ marginRight:3,marginBottom:2,display:"inline-block" }}>{toStr(c)}</span>
                              ))
                            : <span style={{ color:"var(--text-light)",fontStyle:"italic",fontSize:11 }}>—</span>}
                        </td>
                        <td><small style={{ color:"#1a2e3b" }}>{equips.length>0 ? equips.map((e,j)=><div key={j}>{e}</div>) : <span style={{ color:"var(--text-light)",fontStyle:"italic" }}>—</span>}</small></td>
                        <td><small style={{ color:"#1a2e3b" }}>{params.length>0 ? params.map((p,j)=><div key={j}>- {p}</div>) : <span style={{ color:"var(--text-light)",fontStyle:"italic" }}>—</span>}</small></td>
                        <td>
                          <small>
                            {cPrev.map((c,j)=><div key={`p${j}`} style={{ color:"#1e8449" }}>- {c}</div>)}
                            {cDet.map((c,j)=><div key={`d${j}`} style={{ color:"#2471a3" }}>- {c}</div>)}
                            {cPrev.length===0&&cDet.length===0&&<span style={{ color:"var(--text-light)",fontStyle:"italic" }}>—</span>}
                          </small>
                        </td>
                        <td>
                          <small>
                            {freq&&<div style={{ color:"#1a2e3b" }}>{freq}</div>}
                            {retour&&<div style={{ color:"var(--text-light)",marginTop:2 }}>Retour: {retour}</div>}
                            {!freq&&!retour&&<span style={{ color:"var(--text-light)",fontStyle:"italic" }}>—</span>}
                          </small>
                        </td>
                        <td>
                          <small>
                            {causes.length>0&&<div style={{ color:"#1a2e3b" }}><strong>Causes:</strong> {causes.join(", ")}</div>}
                            {effets.length>0&&<div style={{ color:"#1a2e3b",marginTop:2 }}><strong>Effets:</strong> {effets.join(", ")}</div>}
                            {ac.length>0&&<div style={{ color:"#1e8449",marginTop:2 }}><strong>AC:</strong> {ac.join(", ")}</div>}
                            {ap.length>0&&<div style={{ color:"#2471a3",marginTop:2 }}><strong>AP:</strong> {ap.join(", ")}</div>}
                            {causes.length===0&&effets.length===0&&ac.length===0&&(
                              <span style={{ color:"var(--text-light)",fontStyle:"italic" }}>—</span>
                            )}
                          </small>
                        </td>
                        <td style={{ whiteSpace:"nowrap" }} onClick={e=>e.stopPropagation()}>
                          <div style={{ display:"flex",gap:4 }}>
                            <button className="btn btn-outline btn-sm" style={{ padding:"2px 8px",fontSize:10 }}
                              onClick={() => {
                                // Enrichir cette opération spécifique
                                upd({ enrichirId: String(selected?.id||""), tab:"saisie" });
                                if (selected?.id) chargerConfig(parseInt(selected.id));
                              }}>
                              ✏ Modifier
                            </button>
                          </div>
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
          <div className="panel" style={{ marginBottom:16 }}>
            <div className="panel-title">Historique — Audits / Incidents / NC / Tendances</div>
            <div style={{ display:"grid",gridTemplateColumns:"1fr 1fr",gap:12,fontSize:12 }}>
              {[
                ["Audits", (m.historique.audits||[]).map(renderAudit).filter(t=>t&&!isEmpty(t))],
                ["Incidents", cleanList(m.historique.incidents)],
                ["NC récurrentes", cleanList(m.historique.nc_historiques)],
                ["Tendances", cleanList(m.historique.tendances)],
              ].map(([label, items]) => (
                <div key={label}>
                  <strong style={{ color:"#1a2e3b" }}>{label}:</strong>
                  {items.length>0
                    ? items.map((t,i)=><div key={i} style={{ color:"#1a2e3b",marginTop:3 }}>- {t}</div>)
                    : <div style={{ color:"var(--text-light)",fontStyle:"italic",marginTop:3 }}>Aucun enregistrement</div>}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Lacunes détectées */}
        {lacunes.length>0 && (
          <div className="panel" style={{ marginBottom:16 }}>
            <div className="panel-title">Lacunes détectées — Actions requises</div>
            {lacunes.map((l,i)=>(
              <div key={i} className="alert alert-warning" style={{ marginBottom:6 }}>
                <strong>{l.type?.replace(/_/g," ")||"Lacune"}:</strong> {l.detail}
              </div>
            ))}
          </div>
        )}

        {/* Matrice OP ↔ CTQ */}
        {m.matrice_op_ctq && Object.keys(m.matrice_op_ctq).length>0 && (
          <div className="table-wrap" style={{ marginBottom:16 }}>
            <div className="table-header"><span className="table-title">Matrice Opération — CTQ</span></div>
            <table>
              <thead>
                <tr>
                  <th style={{ backgroundColor:"#1a2e4a",color:"white",fontSize:10 }}>Opération</th>
                  <th style={{ backgroundColor:"#1a2e4a",color:"white",fontSize:10 }}>CTQ impactées</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(m.matrice_op_ctq).map(([opId,ctqs])=>(
                  <tr key={opId}>
                    <td><span className="badge badge-blue">{opId}</span></td>
                    <td>
                      {(Array.isArray(ctqs)?ctqs:[ctqs]).filter(c=>!isEmpty(c)).map((c,i)=>(
                        <span key={i} className="badge badge-orange" style={{ marginRight:3 }}>{toStr(c)}</span>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Zones à risque */}
        {cleanList(m.zones_risque).length>0 && (
          <div className="panel" style={{ marginBottom:16 }}>
            <div className="panel-title">Zones à risque identifiées</div>
            {cleanList(m.zones_risque).map((z,i)=>(
              <div key={i} className="alert alert-warning" style={{ marginBottom:6 }}>{z}</div>
            ))}
          </div>
        )}

        {/* Synthèse + Audit trail */}
        {!isEmpty(m.synthese) && (
          <div className="panel">
            <div className="panel-title">Synthèse</div>
            <p style={{ fontSize:13,lineHeight:1.7,color:"#1a2e3b" }}>{toStr(m.synthese)}</p>
            {m.audit_trail && (
              <div style={{ marginTop:8,fontSize:11,color:"var(--text-light)" }}>
                Sources : {(m.audit_trail.sources_utilisees||[]).join(", ")} |
                CTQ : {m.audit_trail.nb_ctq_extraites||0} |
                Opérations : {m.audit_trail.nb_operations_extraites||0}
              </div>
            )}
            <div style={{ marginTop:6,fontSize:12,color:"var(--text-light)" }}>
              Produit {selected?.numero_affichage||selected?.id} — Disponible dans l'Agent 2
            </div>
          </div>
        )}
      </div>
    );
  };


  // ═══════════════════════════════════════════════════════════════════════
  // RENDER PRINCIPAL — 3 onglets
  // ═══════════════════════════════════════════════════════════════════════

  return (
    <div>
      <div className="page-title">Agent 1 — Modélisation Produit / Process</div>

      {loading && (
        <div className="alert alert-info" style={{ marginBottom: 12 }}>
          <strong>Analyse en cours...</strong> Vous pouvez naviguer — l'analyse continue en arrière-plan.
        </div>
      )}

      {/* Onglets */}
      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        <button className={`btn btn-sm ${tab === "parametrage" ? "btn-primary" : "btn-outline"}`}
          onClick={() => {
            upd({ tab: "parametrage" });
            if (enrichirId) chargerConfig(parseInt(enrichirId));
          }}>
          Paramétrage AMDEC
        </button>
        <button className={`btn btn-sm ${tab === "saisie" ? "btn-primary" : "btn-outline"}`}
          onClick={() => upd({ tab: "saisie" })}>
          Analyse / Import
        </button>
        <button className={`btn btn-sm ${tab === "resultats" ? "btn-primary" : "btn-outline"}`}
          onClick={() => upd({ tab: "resultats" })}>
          Résultats {liste.length > 0 && `(${liste.length})`}
        </button>
      </div>

      {tab === "parametrage" && renderParametrage()}
      {tab === "saisie"      && renderSaisie()}
      {tab === "resultats"   && (
        <div>
          {liste.length > 0 && renderListe()}
          {renderModele()}
          {!m && liste.length === 0 && (
            <div style={{ textAlign:"center",padding:40,color:"var(--text-light)",fontSize:13 }}>
              Aucune modélisation. Allez dans "Analyse / Import" pour commencer.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
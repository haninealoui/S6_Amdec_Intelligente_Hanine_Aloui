import React, { useEffect, useCallback, useState } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

// ── Couleurs dynamiques depuis config niveaux
function getNiveauColors(niveaux) {
  if (!niveaux || niveaux.length === 0) {
    return {
      Rouge:  { text: "#c0392b", bg: "#fde8e8" },
      Orange: { text: "#d35400", bg: "#fdebd0" },
      Jaune:  { text: "#b7950b", bg: "#fef9e7" },
      Vert:   { text: "#1e8449", bg: "#e8f8f0" },
    };
  }
  const palette = ["#c0392b","#d35400","#b7950b","#1e8449","#2471a3","#6c3483"];
  const bgPalette = ["#fde8e8","#fdebd0","#fef9e7","#e8f8f0","#eaf2fb","#f5eef8"];
  const sorted = [...niveaux].sort((a,b) => (b.seuil_min||0) - (a.seuil_min||0));
  const result = {};
  sorted.forEach((n, i) => {
    result[n.label] = { text: n.couleur || palette[i % palette.length], bg: n.bg || bgPalette[i % bgPalette.length] };
  });
  return result;
}

function niveauColor(label, colorsMap) {
  return colorsMap[label] || { text: "#555", bg: "#f5f5f5" };
}

// ── Statut HELP dynamique depuis config
function buildStatutHelp(niveaux, formule) {
  if (!niveaux || niveaux.length < 2) {
    return {
      A_traiter_immediatement: "Risque > 50 — Action urgente cette semaine",
      A_traiter_planifie:      "Risque 30-50 — Planifier dans le mois",
      A_surveiller:            "Risque 15-30 — Surveillance mensuelle",
      Acceptable:              "Risque < 15 — Accepté sous surveillance",
    };
  }
  const sorted = [...niveaux].sort((a,b) => (b.seuil_min||0) - (a.seuil_min||0));
  const s0 = sorted[0]?.seuil_min || 50;
  const s1 = sorted[1]?.seuil_min || 30;
  const s2 = sorted[2]?.seuil_min || 15;
  return {
    A_traiter_immediatement: `Score > ${s0} — Action urgente cette semaine`,
    A_traiter_planifie:      `Score ${s1}-${s0} — Planifier dans le mois`,
    A_surveiller:            `Score ${s2}-${s1} — Surveillance régulière`,
    Acceptable:              `Score < ${s2} — Accepté sous surveillance`,
    "À traiter immédiatement": `Score > ${s0} — Action urgente cette semaine`,
    "À traiter planifié":      `Score ${s1}-${s0} — Planifier dans le mois`,
    "À surveiller":            `Score ${s2}-${s1} — Surveillance régulière`,
    "Acceptable (justifié)":   `Score < ${s2} — Accepté sous surveillance`,
  };
}

function getStatutLabel(s) {
  return {
    A_traiter_immediatement: "À traiter immédiatement",
    A_traiter_planifie:      "À traiter planifié",
    A_surveiller:            "À surveiller",
    Acceptable:              "Acceptable",
    "À traiter immédiatement": "À traiter immédiatement",
    "À traiter planifié":      "À traiter planifié",
    "À surveiller":            "À surveiller",
    "Acceptable (justifié)":   "Acceptable",
  }[s] || s || "—";
}

function isStatut(e, type) {
  const s = e?.statut_priorite || "";
  switch(type) {
    case "immediat":   return s === "A_traiter_immediatement" || s === "À traiter immédiatement";
    case "planifie":   return s === "A_traiter_planifie"      || s === "À traiter planifié";
    case "surveiller": return s === "A_surveiller"            || s === "À surveiller";
    case "acceptable": return s === "Acceptable"              || s?.startsWith("Acceptable");
    default: return false;
  }
}

function calcScore(cotations, formule, params) {
  if (!cotations || !formule) return 0;
  try {
    let expr = formule;
    const sortedParams = [...(params||[])].sort((a,b)=>(b.nom_court||"").length-(a.nom_court||"").length);
    sortedParams.forEach(p => {
      const v = parseFloat(cotations[p.nom_court] ?? 0);
      expr = expr.replace(new RegExp(`\\b${p.nom_court}\\b`,"g"), v);
    });
    if (!params || params.length === 0) {
      const F = parseFloat(cotations.F || cotations.frequence || 0);
      const G = parseFloat(cotations.G || cotations.gravite || 0);
      expr = String(F * G);
    }
    const result = Function('"use strict"; return (' + expr + ')')();
    return Math.round(result);
  } catch { return 0; }
}

// FormulaDisplay dynamique
function FormulaDisplay({ cotBrut, cotRes, formule, params, colorsMap, niveaux }) {
  if (!cotBrut || !formule) return null;
  const scoreBrut = calcScore(cotBrut, formule, params);
  const scoreRes  = calcScore(cotRes || {}, formule, params);
  const nBrut = Object.entries(niveaux||[]).sort((a,b)=>(b[1]?.seuil_min||0)-(a[1]?.seuil_min||0)).find(([,n])=>scoreBrut>=(n?.seuil_min||0))?.[0] || "Vert";
  const nRes  = Object.entries(niveaux||[]).sort((a,b)=>(b[1]?.seuil_min||0)-(a[1]?.seuil_min||0)).find(([,n])=>scoreRes>=(n?.seuil_min||0))?.[0] || "Vert";
  const cBrut = niveauColor(nBrut, colorsMap);
  const cRes  = niveauColor(nRes, colorsMap);
  const paramKeys = params?.map(p=>p.nom_court) || Object.keys(cotBrut).filter(k=>!k.endsWith("_r"));

  return (
    <div style={{padding:"8px 12px",background:"var(--bg)",borderRadius:6,fontSize:12,marginTop:8}}>
      <div style={{fontWeight:600,marginBottom:6,color:"#1a2e3b"}}>Formule : C = {formule}</div>
      <div style={{display:"flex",gap:16,alignItems:"center",flexWrap:"wrap"}}>
        <span style={{color:"#1a2e3b"}}>
          Brut : {paramKeys.map((k,i)=><span key={k}><strong>{cotBrut[k]||0}</strong>{i<paramKeys.length-1?"×":""}</span>)}
          {" = "}<strong style={{color:cBrut.text,fontSize:14}}>{scoreBrut}</strong>
          <span style={{padding:"1px 6px",borderRadius:3,background:cBrut.bg,color:cBrut.text,fontSize:10,marginLeft:5,fontWeight:700}}>{nBrut}</span>
        </span>
        <span style={{color:"#aaa",fontSize:18}}>→</span>
        <span style={{color:"#1a2e3b"}}>
          Résiduel : {paramKeys.map((k,i)=><span key={k}><strong>{(cotRes||{})[k]||0}</strong>{i<paramKeys.length-1?"×":""}</span>)}
          {" = "}<strong style={{color:cRes.text,fontSize:14}}>{scoreRes}</strong>
          <span style={{padding:"1px 6px",borderRadius:3,background:cRes.bg,color:cRes.text,fontSize:10,marginLeft:5,fontWeight:700}}>{nRes}</span>
        </span>
        {scoreBrut > 0 && scoreRes < scoreBrut && (
          <span style={{color:"#1e8449",fontWeight:700}}>↘ -{Math.round((1-scoreRes/scoreBrut)*100)}%</span>
        )}
      </div>
    </div>
  );
}

// Modal matrice cliquable
function MatriceModal({ modes, score, pVals, onClose, colorsMap, niveauLabel }) {
  const col = niveauColor(niveauLabel, colorsMap);
  return (
    <div style={{position:"fixed",inset:0,background:"rgba(0,0,0,0.45)",zIndex:1000,display:"flex",alignItems:"center",justifyContent:"center"}} onClick={onClose}>
      <div style={{background:"white",borderRadius:10,padding:24,maxWidth:680,width:"90%",maxHeight:"80vh",overflowY:"auto",boxShadow:"0 8px 32px rgba(0,0,0,0.2)",border:`2px solid ${col.text}`}} onClick={e=>e.stopPropagation()}>
        <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:16}}>
          <div>
            <div style={{fontSize:14,fontWeight:700,color:"#1a2e3b"}}>
              Score résiduel = <span style={{color:col.text,fontSize:18}}>{score}</span>
              <span style={{marginLeft:8,padding:"2px 8px",borderRadius:4,background:col.bg,color:col.text,fontSize:11,fontWeight:700}}>{niveauLabel}</span>
            </div>
            <div style={{fontSize:12,color:"var(--text-light)",marginTop:3}}>{modes.length} mode(s) à ce niveau</div>
          </div>
          <button onClick={onClose} style={{background:"none",border:"none",fontSize:18,cursor:"pointer",color:"#7f8c8d"}}>✕</button>
        </div>
        {modes.map((m,i) => {
          const col2 = niveauColor(m.niveau_residuel||m.niveau_risque_residuel, colorsMap);
          return (
            <div key={i} style={{marginBottom:12,padding:"10px 14px",background:col2.bg,borderRadius:6,border:`1px solid ${col2.text}`}}>
              <div style={{fontWeight:600,color:"#1a2e3b",marginBottom:4,fontSize:13}}>{m.mode_defaillance}</div>
              <div style={{fontSize:11,color:"#1a5276",marginBottom:6}}>{m.operation}</div>
              <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:8,fontSize:11}}>
                {/* Cotations brutes */}
                {Object.entries(m.cotations_brut||{}).map(([k,v])=>(
                  <div key={k} style={{padding:"3px 7px",background:"white",borderRadius:4,border:"0.5px solid var(--border)"}}>
                    <strong>{k} brut : {v}</strong>
                    <div style={{color:"#555",fontStyle:"italic"}}>{(m.justifications_brut||{})[k]||""}</div>
                  </div>
                ))}
                {/* Cotations résiduelles */}
                {Object.entries(m.cotations_res||{}).map(([k,v])=>(
                  <div key={k+"_r"} style={{padding:"3px 7px",background:"#f8fff8",borderRadius:4,border:"0.5px solid #27ae60"}}>
                    <strong style={{color:"#1e8449"}}>{k}' résiduel : {v}</strong>
                    <div style={{color:"#555",fontStyle:"italic"}}>{(m.justifications_residuel||{})[k+"_r"]||""}</div>
                  </div>
                ))}
              </div>
              {m.justification_priorite && (
                <div style={{marginTop:6,padding:"4px 8px",background:"white",borderRadius:4,fontSize:11,color:"#7d6608",border:"0.5px solid #f0b429"}}>
                  <strong>Justification priorité :</strong> {m.justification_priorite}
                </div>
              )}
              {m.efficacite_controles && (
                <div style={{marginTop:4,padding:"4px 8px",background:"#eafaf1",borderRadius:4,fontSize:11,color:"#1e8449"}}>
                  <strong>Efficacité contrôles :</strong> {m.efficacite_controles}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
export default function Agent3({ state, setState }) {
  const {
    loading, progress, error, tab,
    evaluations = [], evalBase = [],
    synthese, auditTrail,
    agent1Id = "", methodeUsed = "",
  } = state;

  const [modeles,       setModeles]       = useState([]);
  const [expanded,      setExpanded]      = useState(null);
  const [editing,       setEditing]       = useState(null);
  const [editData,      setEditData]      = useState({});
  const [matriceModal,  setMatriceModal]  = useState(null);
  const [vuesDecision,  setVuesDecision]  = useState(null);
  const [activeVue,     setActiveVue]     = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(null);
  const [produitConfig, setProduitConfig] = useState(null);

  const upd = useCallback((p) => setState((prev) => ({ ...prev, ...p })), [setState]);

  const params   = produitConfig?.parametres || [];
  const formule  = produitConfig?.formule || "F*G";
  const niveaux  = produitConfig?.niveaux_criticite || [];
  const colorsMap = getNiveauColors(niveaux);
  const statutHelp = buildStatutHelp(niveaux, formule);

  useEffect(() => {
    fetch(`${API}/api/agent1/`)
      .then(r => r.json()).then(d => setModeles(Array.isArray(d) ? d : [])).catch(()=>{});
  }, []);

  useEffect(() => {
    if (agent1Id) {
      loadByProduct(agent1Id);
      loadConfig(agent1Id);
      loadVues(agent1Id);
    }
  }, [agent1Id]); // eslint-disable-line

  const loadConfig = async (ppId) => {
    try {
      // Try agent3 config endpoint first, then agent1 as fallback
      let cfg = null;
      try {
        const data = await fetch(`${API}/api/agent3/config/${ppId}`).then(r=>r.json());
        if (data?.config?.parametres?.length > 0) cfg = data.config;
      } catch {}
      if (!cfg) {
        // Fallback: load from agent2 config endpoint
        try {
          const data2 = await fetch(`${API}/api/agent2/config/${ppId}`).then(r=>r.json());
          if (data2?.config?.parametres?.length > 0) cfg = data2.config;
        } catch {}
      }
      if (!cfg) {
        // Fallback: load from agent1 detail
        try {
          const data1 = await fetch(`${API}/api/agent1/${ppId}`).then(r=>r.json());
          if (data1?.amdec_config?.parametres?.length > 0) cfg = data1.amdec_config;
        } catch {}
      }
      if (cfg) setProduitConfig(cfg);
    } catch {}
  };

  const loadByProduct = async (ppId) => {
    try {
      const data = await fetch(`${API}/api/agent3/par-produit/${ppId}`).then(r=>r.json());
      upd({ evalBase: Array.isArray(data) ? data : [] });
      // Load config from first eval if config not yet loaded
      if (Array.isArray(data) && data.length > 0) {
        const firstConfig = data[0]?.config;
        // Always load config from evalBase to ensure it's correct for this product
        if (firstConfig?.parametres?.length > 0) {
          setProduitConfig(firstConfig);
        }
      }
    } catch {}
  };

  const loadVues = async (ppId) => {
    try {
      const data = await fetch(`${API}/api/agent3/vues-decisionnelles/${ppId}`).then(r=>r.json());
      setVuesDecision(data);
    } catch {}
  };

  const lancer = async (forceReeval = false) => {
    if (!agent1Id) { upd({ error: "Sélectionnez un produit/process." }); return; }
    upd({ error:"", loading:true, evaluations:[], synthese:null, auditTrail:null,
          progress:{step:0,total:6,message:"Démarrage..."} });
    const fd = new FormData();
    fd.append("force_reeval", forceReeval ? "true" : "false");
    try {
      const res = await fetch(`${API}/api/agent3/stream/${agent1Id}`, { method:"POST", body:fd });
      if (!res.ok) { const e = await res.json().catch(()=>({})); throw new Error(e.detail||`Erreur ${res.status}`); }
      const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = "";
      while (true) {
        const {done,value} = await reader.read();
        if (done) break;
        buf += dec.decode(value,{stream:true});
        const lines = buf.split("\n"); buf = lines.pop();
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const ev = JSON.parse(line.slice(6));
            if (ev.type === "progress") upd({progress:{step:ev.step,total:ev.total,message:ev.message}});
            if (ev.type === "info" && ev.config) setProduitConfig(ev.config);
            if (ev.type === "done") {
              if (ev.config) setProduitConfig(ev.config);
              upd({ evaluations:ev.evaluations||[], synthese:ev.synthese||null,
                    auditTrail:ev.audit_trail||null, methodeUsed:ev.methode||formule,
                    loading:false, tab:"resultats" });
              loadByProduct(agent1Id);
              loadVues(agent1Id);
            }
            if (ev.type === "error") upd({error:ev.message,loading:false});
          } catch {}
        }
      }
    } catch(e) { upd({error:e.message,loading:false}); }
  };

  const reevaluer = () => lancer(true);

  const valider = async (id) => {
    await fetch(`${API}/api/agent3/${id}/valider`, {method:"PUT"});
    upd({evalBase: evalBase.map(e => e.id===id ? {...e,statut_validation:"valide"} : e)});
  };

  const supprimer = async (id) => {
    const res = await fetch(`${API}/api/agent3/${id}`, {method:"DELETE"});
    if (res.ok) { upd({evalBase:evalBase.filter(e=>e.id!==id)}); if(expanded===id)setExpanded(null); }
    setConfirmDelete(null);
  };

  const sauvegarderEdit = async (id) => {
    const payload = {...editData};
    try {
      const res = await fetch(`${API}/api/agent3/${id}`, {
        method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)
      });
      if (!res.ok) { const err=await res.json().catch(()=>({})); upd({error:err.detail||`Erreur ${res.status}`}); return; }
      const updated = await res.json();
      upd({
        evalBase: evalBase.map(e => e.id===id ? {
          ...e,...payload,
          score_brut: updated.score_brut, score_residuel: updated.score_residuel,
          risque_brut: updated.score_brut, risque_residuel: updated.score_residuel,
          niveau_brut: updated.niveau_brut, niveau_residuel: updated.niveau_residuel,
          niveau_risque_brut: updated.niveau_brut, niveau_risque_residuel: updated.niveau_residuel,
          statut_priorite: updated.statut_priorite,
          statut_priorite_label: updated.statut_priorite_label,
          tendance: updated.tendance,
        } : e)
      });
      setEditing(null); setEditData({});
    } catch(err) { upd({error:err.message}); }
  };

  const display   = evaluations.length > 0 ? evaluations : evalBase;

  // Compute colors at component level for modal access
  const effectiveCfg = produitConfig || (evalBase[0]?.config) || null;
  const compNiveaux  = effectiveCfg?.niveaux_criticite || niveaux || [];
  const compColors   = getNiveauColors(compNiveaux);
  const pct       = progress?.total > 0 ? Math.round((progress.step/progress.total)*100) : 0;
  const selM      = modeles.find(m => String(m.id) === String(agent1Id));
  const nbImm     = display.filter(e=>isStatut(e,"immediat")).length;
  const nbPlan    = display.filter(e=>isStatut(e,"planifie")).length;
  const nbSurv    = display.filter(e=>isStatut(e,"surveiller")).length;
  const nbAcc     = display.filter(e=>isStatut(e,"acceptable")).length;
  const sMax      = display.length ? Math.max(...display.map(e=>e.score_residuel||e.risque_residuel||0)) : 0;
  const sBrutMax  = display.length ? Math.max(...display.map(e=>e.score_brut||e.risque_brut||0)) : 0;

  // ─── SAISIE
  const renderSaisie = () => (
    <div className="panel">
      {error && <div className="alert alert-error" style={{marginBottom:12}}>{error}</div>}
      <div className="form-group">
        <label>Produit / Process *</label>
        <select value={agent1Id} onChange={e => {
          const v = e.target.value;
          upd({agent1Id:v, evaluations:[], evalBase:[], synthese:null});
          if (v) { loadByProduct(v); loadConfig(v); loadVues(v); }
        }}>
          <option value="">— Sélectionner —</option>
          {modeles.map((m, idx) => (
            <option key={m.id} value={m.id}>
              Produit {m.numero_affichage || (idx+1)} — {m.nom_produit} ({m.nb_operations} op.{m.nb_modes_amdec>0?`, ${m.nb_modes_amdec} modes`:''})
            </option>
          ))}
        </select>
        {selM && (
          <div style={{marginTop:6,padding:"6px 10px",background:"var(--bg)",borderRadius:5,fontSize:12,color:"#1a2e3b"}}>
            <strong>Opérations :</strong> {selM.operations_noms?.join(", ") || "—"}
          </div>
        )}
      </div>

      {/* Config AMDEC lue depuis Agent 1 — PAS de menu méthode */}
      {produitConfig && (
        <div style={{marginBottom:12,padding:"8px 12px",background:"#eaf2fb",borderRadius:5,fontSize:12,borderLeft:"3px solid var(--primary)"}}>
          <strong>Config AMDEC :</strong>{" "}
          <span style={{fontFamily:"monospace",color:"var(--primary)",fontWeight:700}}>C = {formule}</span>
          {" | "}Paramètres :{" "}
          {params.map(p=>(
            <span key={p.nom_court} style={{marginRight:8}}>
              <strong>{p.nom_court}</strong> ({p.nom_long}) : {p.min}–{p.max}
            </span>
          ))}
          {niveaux.length > 0 && (
            <div style={{marginTop:4,display:"flex",gap:6,flexWrap:"wrap"}}>
              {[...niveaux].sort((a,b)=>(a.seuil_min||0)-(b.seuil_min||0)).map((n,i)=>{
                const c = niveauColor(n.label, colorsMap);
                return (
                  <span key={i} style={{padding:"1px 8px",borderRadius:3,fontSize:10,fontWeight:600,background:c.bg,color:c.text,border:`1px solid ${c.text}`}}>
                    {n.label} ({n.seuil_min}–{n.seuil_max||"∞"})
                  </span>
                );
              })}
            </div>
          )}
        </div>
      )}
      {agent1Id && !produitConfig && (
        <div className="alert alert-warning" style={{marginBottom:12,fontSize:12}}>
          ⚠️ Aucune config AMDEC pour ce produit. Configurez d'abord dans Agent 1 (onglet Paramétrage AMDEC).
        </div>
      )}

      {loading && (
        <div style={{marginTop:12}}>
          <div style={{display:"flex",justifyContent:"space-between",fontSize:12,marginBottom:4}}>
            <span style={{color:"var(--text-light)"}}>{progress?.message}</span>
            <span style={{fontWeight:500}}>{pct}%</span>
          </div>
          <div className="progress-bar"><div className="progress-fill" style={{width:`${pct}%`}}/></div>
        </div>
      )}

      <div style={{marginTop:16,display:"flex",gap:8,flexWrap:"wrap"}}>
        <button className="btn btn-primary" onClick={()=>lancer(false)} disabled={loading||!agent1Id||!produitConfig}>
          {loading ? <><span className="spinner"/>Évaluation...</> : "Lancer l'Agent 3"}
        </button>
        {evalBase.length > 0 && (
          <button className="btn btn-outline" onClick={reevaluer} disabled={loading||!agent1Id}>
            ↺ Réévaluer (après enrichissement Agent 2)
          </button>
        )}
      </div>
    </div>
  );

  // ─── RÉSULTATS
  const renderResultats = () => (
    <div>
      {(synthese || display.length > 0) && (
        <div className="panel" style={{marginBottom:16}}>
          <div className="panel-title">
            Synthèse — Évaluation des Risques
            {formule && <span style={{fontSize:11,fontWeight:400,marginLeft:8,color:"var(--text-light)"}}>C = {formule}</span>}
          </div>
          {/* Scores brut/résiduel */}
          <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr",gap:12,marginBottom:12}}>
            {[
              ["Risque brut max (sans contrôles)",   sBrutMax, sBrutMax],
              ["Risque résiduel max (après contrôles existants)", sMax,    sMax],
              ["Réduction", sBrutMax > 0 ? `${Math.round((1-sMax/sBrutMax)*100)}%` : "—", -1],
            ].map(([l, v, scoreV]) => {
              const niv = scoreV > 0 ? Object.entries({...niveaux.reduce((acc,n)=>{acc[n.label]=n;return acc;},{})}).sort((a,b)=>(b[1]?.seuil_min||0)-(a[1]?.seuil_min||0)).find(([,n])=>scoreV>=(n?.seuil_min||0))?.[0] || "Vert" : "Vert";
              const col = scoreV < 0 ? {text:"#1e8449",bg:"#e8f8f0"} : niveauColor(niv, colorsMap);
              return (
                <div key={l} style={{padding:"10px 14px",background:col.bg,borderRadius:8,border:`1.5px solid ${col.text}`}}>
                  <div style={{fontSize:11,color:col.text,fontWeight:600,marginBottom:4}}>{l}</div>
                  <div style={{fontSize:22,fontWeight:700,color:col.text}}>{v}</div>
                </div>
              );
            })}
          </div>
          <div className="cards-row">
            {[
              ["À traiter immédiatement",nbImm,"red"],
              ["À traiter planifié",nbPlan,"orange"],
              ["À surveiller",nbSurv,"blue"],
              ["Acceptable",nbAcc,"green"]
            ].map(([l,v,c])=>(
              <div key={l} className="card"><div className="card-label">{l}</div><div className={`card-value ${c}`}>{v}</div></div>
            ))}
          </div>

          {/* Vues décisionnelles */}
          {vuesDecision && (
            <div style={{marginTop:12,borderTop:"1px solid var(--border)",paddingTop:12}}>
              <div style={{fontSize:12,fontWeight:600,color:"#1a2e3b",marginBottom:8}}>
                Vues décisionnelles :
                {[["top","Top 5 risques"],["forts_g","Fort G (≥8)"],["controles","Fortement contrôlés"]].map(([k,l])=>(
                  <button key={k} className={`btn btn-sm ${activeVue===k?"btn-primary":"btn-outline"}`}
                    style={{marginLeft:8,fontSize:11}} onClick={()=>setActiveVue(activeVue===k?null:k)}>{l}</button>
                ))}
              </div>
              {activeVue === "top" && (vuesDecision.top_risques||[]).map((e,i)=>{
                const col = niveauColor(e.niveau_residuel||e.niveau_risque_residuel, colorsMap);
                return (
                  <div key={i} style={{padding:"5px 10px",background:col.bg,borderRadius:5,marginBottom:4,fontSize:12,display:"flex",justifyContent:"space-between"}}>
                    <span style={{color:"#1a2e3b",fontWeight:500}}>{i+1}. {e.mode_defaillance?.substring(0,70)}</span>
                    <span style={{color:col.text,fontWeight:700}}>Résiduel = {e.score_residuel||e.risque_residuel}</span>
                  </div>
                );
              })}
              {activeVue === "forts_g" && (vuesDecision.forts_g||[]).map((e,i)=>(
                <div key={i} style={{padding:"5px 10px",background:"#fde8e8",borderRadius:5,marginBottom:4,fontSize:12,display:"flex",justifyContent:"space-between"}}>
                  <span style={{color:"#1a2e3b",fontWeight:500}}>{i+1}. {e.mode_defaillance?.substring(0,70)}</span>
                  <span style={{color:"#c0392b",fontWeight:700}}>G = {e.gravite}</span>
                </div>
              ))}
              {activeVue === "controles" && (vuesDecision.fortement_controles||[]).map((e,i)=>{
                const b=e.score_brut||e.risque_brut||0, r=e.score_residuel||e.risque_residuel||0;
                const pct_=b>0?Math.round((1-r/b)*100):0;
                return (
                  <div key={i} style={{padding:"5px 10px",background:"#eafaf1",borderRadius:5,marginBottom:4,fontSize:12,display:"flex",justifyContent:"space-between"}}>
                    <span style={{color:"#1a2e3b",fontWeight:500}}>{i+1}. {e.mode_defaillance?.substring(0,60)}</span>
                    <span style={{color:"#1e8449",fontWeight:700}}>{b}→{r} (-{pct_}%)</span>
                  </div>
                );
              })}
            </div>
          )}

          {synthese?.recommandations?.length > 0 && (
            <div style={{marginTop:10}}>
              <div style={{fontSize:12,fontWeight:600,color:"#1a5276",marginBottom:4}}>Recommandations :</div>
              {synthese.recommandations.map((r,i)=>(
                <div key={i} style={{padding:"4px 10px",background:"#eaf2fb",borderRadius:4,marginBottom:3,fontSize:12,color:"#1a5276",borderLeft:"3px solid #2471a3"}}>{r}</div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Navigation produit */}
      <div style={{marginBottom:10,display:"flex",gap:6,flexWrap:"wrap",alignItems:"center"}}>
        <span style={{fontSize:12,fontWeight:500,color:"var(--text-light)"}}>Produit :</span>
        {modeles.map(m=>(
          <button key={m.id} className={`btn btn-sm ${String(agent1Id)===String(m.id)?"btn-primary":"btn-outline"}`}
            onClick={()=>{ upd({agent1Id:String(m.id),evaluations:[]}); loadByProduct(m.id); loadConfig(m.id); loadVues(m.id); }}>
            {m.nom_produit}
          </button>
        ))}
        <button className="btn btn-outline btn-sm" style={{marginLeft:"auto"}} onClick={()=>{ loadByProduct(agent1Id); loadVues(agent1Id); }}>↻ Actualiser</button>
      </div>

      {/* Table */}
      <div className="table-wrap">
        <div className="table-header">
          <span className="table-title">AMDEC Évaluée ({display.length}) — C = {formule}</span>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th style={{width:36}}>N°</th>
                <th>Opération</th>
                <th style={{minWidth:180}}>Mode de défaillance</th>
                {/* Colonnes paramètres DYNAMIQUES selon config */}
                {params.length > 0 ? params.map(p=>(
                  <th key={p.nom_court+"_b"} style={{textAlign:"center",background:"#fff0f0"}} title={`${p.nom_long} brut (${p.min}-${p.max})`}>{p.nom_court}</th>
                )) : (
                  <>
                    <th style={{textAlign:"center",background:"#fff0f0"}} title="Occurrence brute">F</th>
                    <th style={{textAlign:"center",background:"#fff0f0"}} title="Gravité">G</th>
                  </>
                )}
                <th style={{textAlign:"center",background:"#fde8e8",color:"#c0392b"}} title="Score Brut (avant contrôles)">C brut</th>
                {/* Résiduel */}
                {params.length > 0 ? params.map(p=>(
                  <th key={p.nom_court+"_r"} style={{textAlign:"center",background:"#f0fff0"}} title={`${p.nom_long} résiduel après contrôles`}>{p.nom_court}'</th>
                )) : (
                  <>
                    <th style={{textAlign:"center",background:"#f0fff0"}}>F'</th>
                    <th style={{textAlign:"center",background:"#f0fff0"}}>G'</th>
                  </>
                )}
                <th style={{textAlign:"center",background:"#e8f8f0",color:"#1e8449",minWidth:80}} title="Risque résiduel après contrôles existants">Risque résid. après ctrl.</th>
                <th>Niveau</th>
                <th>Statut Priorité</th>
                <th>Tendance</th>
                <th>Validation</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {display.length === 0 ? (
                <tr><td colSpan={10+params.length*2} className="no-data">
                  {agent1Id ? "Lancez l'Agent 3 pour évaluer les risques" : "Sélectionnez un produit"}
                </td></tr>
              ) : display.map((e,i) => {
                const isExp = expanded === (e.id||i);
                const isEd  = editing  === (e.id||i);
                const nRes  = e.niveau_residuel || e.niveau_risque_residuel || "Vert";
                const nBrut = e.niveau_brut     || e.niveau_risque_brut     || "Vert";
                const colRes  = niveauColor(nRes, colorsMap);
                const colBrut = niveauColor(nBrut, colorsMap);
                const statCol = {A_traiter_immediatement:"#c0392b",A_traiter_planifie:"#d35400",A_surveiller:"#b7950b",Acceptable:"#1e8449","À traiter immédiatement":"#c0392b","À traiter planifié":"#d35400","À surveiller":"#b7950b"}[e.statut_priorite] || "#666";
                const cotB = e.cotations_brut || {};
                const cotR = e.cotations_res  || {};
                const scoreB = e.score_brut || e.risque_brut || 0;
                const scoreR = e.score_residuel || e.risque_residuel || 0;

                return (
                  <React.Fragment key={e.id||i}>
                    <tr onClick={()=>!isEd&&setExpanded(isExp?null:(e.id||i))}
                      style={{cursor:"pointer",background:isExp?"#f8faff":(i%2===0?"white":"#fafbfc")}}>
                      <td style={{textAlign:"center",color:"#7f8c8d",fontSize:11}}>{e.numero_ordre||i+1}</td>
                      <td><small style={{color:"#1a2e3b"}}>{e.operation}</small></td>
                      <td style={{maxWidth:200}}><small style={{color:"#1a2e3b",fontWeight:600}}>{e.mode_defaillance}</small></td>
                      {/* Cotations brutes dynamiques */}
                      {params.length > 0 ? params.map(p=>(
                        <td key={p.nom_court+"_b"} style={{textAlign:"center",fontWeight:600,color:"#c0392b",background:"#fff8f8"}}>
                          {cotB[p.nom_court] ?? "—"}
                        </td>
                      )) : (
                        <>
                          <td style={{textAlign:"center",fontWeight:600,color:"#c0392b",background:"#fff8f8"}}>{e.occurrence_brut??"—"}</td>
                          <td style={{textAlign:"center",fontWeight:700,color:"#1a2e3b",background:"#fff8f8"}}>{e.gravite??"—"}</td>
                        </>
                      )}
                      <td style={{textAlign:"center",fontWeight:700,color:colBrut.text,background:colBrut.bg}}>{scoreB||"—"}</td>
                      {/* Cotations résiduelles dynamiques */}
                      {params.length > 0 ? params.map(p=>(
                        <td key={p.nom_court+"_r"} style={{textAlign:"center",fontWeight:600,color:"#1e8449",background:"#f8fff8"}}>
                          {cotR[p.nom_court] ?? "—"}
                        </td>
                      )) : (
                        <>
                          <td style={{textAlign:"center",fontWeight:600,color:"#1e8449",background:"#f8fff8"}}>{e.occurrence_residuel??"—"}</td>
                          <td style={{textAlign:"center",fontWeight:600,color:"#1e8449",background:"#f8fff8"}}>{e.gravite??"—"}</td>
                        </>
                      )}
                      <td style={{textAlign:"center",fontWeight:700,color:colRes.text,background:colRes.bg}}>{scoreR||"—"}</td>
                      <td><span style={{padding:"2px 7px",borderRadius:4,fontSize:11,fontWeight:700,background:colRes.bg,color:colRes.text}}>{nRes}</span></td>
                      <td>
                        <span title={statutHelp[e.statut_priorite]||""} style={{padding:"2px 6px",borderRadius:4,fontSize:10,fontWeight:600,cursor:"help",whiteSpace:"nowrap",background:statCol+"22",color:statCol,border:`1px solid ${statCol}`}}>
                          {getStatutLabel(e.statut_priorite)}
                        </span>
                      </td>
                      <td style={{fontSize:11}}>
                        {(e.tendance==="Amelioration"||e.tendance==="Amélioration")
                          ? <span style={{color:"#1e8449",fontWeight:600}}>↘ Amélioré</span>
                          : e.tendance==="Aggravation"
                          ? <span style={{color:"#c0392b",fontWeight:600}}>↗ Aggravé</span>
                          : <span style={{color:"#666"}}>→ Stable</span>}
                      </td>
                      <td>{(e.statut_validation==="valide"||e.statut_validation==="validé")
                        ? <span className="badge badge-green">✓ Validé</span>
                        : <span className="badge badge-orange">À valider</span>}
                      </td>
                      <td onClick={ev=>ev.stopPropagation()}>
                        <div style={{display:"flex",gap:3}}>
                          {e.id && e.statut_validation !== "valide" && e.statut_validation !== "validé" && (
                            <button className="btn btn-sm" style={{background:"#d5f5e3",color:"#1e8449",padding:"2px 6px",fontSize:10}} onClick={()=>valider(e.id)}>✓</button>
                          )}
                          {e.id && (
                            <button className="btn btn-outline btn-sm" style={{padding:"2px 6px",fontSize:10}}
                              onClick={()=>{
                                setEditing(e.id||i);
                                // Init avec cotations actuelles
                                const initEdit = {};
                                params.forEach(p=>{
                                  initEdit[p.nom_court] = cotB[p.nom_court] ?? p.min;
                                  initEdit[p.nom_court+"_r"] = cotR[p.nom_court] ?? p.min;
                                });
                                if (params.length===0) {
                                  initEdit.F = e.occurrence_brut ?? 5;
                                  initEdit.G = e.gravite ?? 5;
                                  initEdit.F_r = e.occurrence_residuel ?? 3;
                                  initEdit.G_r = e.gravite ?? 5;
                                }
                                setEditData(initEdit);
                              }}>Mod.</button>
                          )}
                          {e.id && (
                            <button className="btn btn-sm" style={{background:"#fde8e8",color:"#c0392b",padding:"2px 6px",fontSize:10}}
                              onClick={()=>setConfirmDelete(e.id)}>✕</button>
                          )}
                        </div>
                      </td>
                    </tr>

                    {/* Édition dynamique */}
                    {isEd && e.id && (
                      <tr><td colSpan={10+params.length*2} style={{background:"#fffde7",padding:14}}>
                        <div style={{fontWeight:600,marginBottom:8,fontSize:12,color:"#1a2e3b"}}>
                          Modifier cotations — C = {formule}
                        </div>
                        <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fill,minmax(110px,1fr))",gap:10,marginBottom:10}}>
                          {params.length > 0 ? (
                            <>
                              <div style={{gridColumn:"1/-1",fontSize:11,fontWeight:600,color:"#c0392b"}}>Cotations BRUTES (avant contrôles) :</div>
                              {params.map(p=>(
                                <div key={p.nom_court} className="form-group">
                                  <label>{p.nom_court} — {p.nom_long} ({p.min}-{p.max})</label>
                                  <input type="number" min={p.min} max={p.max} value={editData[p.nom_court]??""} style={{width:70}}
                                    onChange={ev=>setEditData(prev=>({...prev,[p.nom_court]:parseInt(ev.target.value)||p.min}))}/>
                                </div>
                              ))}
                              <div style={{gridColumn:"1/-1",fontSize:11,fontWeight:600,color:"#1e8449",marginTop:8}}>Cotations RÉSIDUELLES (après contrôles existants) :</div>
                              {params.map(p=>(
                                <div key={p.nom_court+"_r"} className="form-group">
                                  <label>{p.nom_court}' résiduel ({p.min}-{p.max})</label>
                                  <input type="number" min={p.min} max={p.max} value={editData[p.nom_court+"_r"]??""} style={{width:70}}
                                    onChange={ev=>setEditData(prev=>({...prev,[p.nom_court+"_r"]:parseInt(ev.target.value)||p.min}))}/>
                                </div>
                              ))}
                            </>
                          ) : (
                            [["F","Occurrence",1,10],["G","Gravité",1,10],["F_r","F' résiduel",1,10],["G_r","G' résiduel",1,10]].map(([k,l,mn,mx])=>(
                              <div key={k} className="form-group">
                                <label>{k} — {l} ({mn}-{mx})</label>
                                <input type="number" min={mn} max={mx} value={editData[k]??""} style={{width:70}}
                                  onChange={ev=>setEditData(prev=>({...prev,[k]:parseInt(ev.target.value)||mn}))}/>
                              </div>
                            ))
                          )}
                        </div>
                        {/* Preview calcul */}
                        <div style={{marginBottom:10,padding:"8px 12px",background:"var(--bg)",borderRadius:5,fontSize:12}}>
                          <strong>Brut :</strong>{" "}{calcScore(editData, formule, params)}{" "}
                          <strong style={{marginLeft:16}}>Résiduel :</strong>{" "}{calcScore(Object.fromEntries(params.map(p=>[p.nom_court,editData[p.nom_court+"_r"]])), formule, params)}
                        </div>
                        <div style={{display:"flex",gap:8}}>
                          <button className="btn btn-primary btn-sm" onClick={()=>sauvegarderEdit(e.id)}>Recalculer & Sauvegarder</button>
                          <button className="btn btn-outline btn-sm" onClick={()=>{setEditing(null);setEditData({});}}>Annuler</button>
                        </div>
                      </td></tr>
                    )}

                    {/* Détail étendu */}
                    {isExp && !isEd && (
                      <tr><td colSpan={10+params.length*2} style={{background:"#f8faff",padding:16}}>
                        <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr",gap:16,fontSize:12}}>
                          {/* Justifications */}
                          <div>
                            <div style={{fontWeight:600,marginBottom:8,color:"#1a2e3b"}}>Justifications</div>
                            {/* Justifications brutes avec noms de params depuis config */}
                            {Object.entries(e.justifications_brut||{}).filter(([,v])=>v).map(([k,v])=>{
                              const p = params.find(pp=>pp.nom_court===k);
                              const label = p ? `${p.nom_court} — ${p.nom_long} (brut)` : `${k} brut`;
                              return (
                                <div key={k} style={{marginBottom:5,padding:"4px 8px",background:"white",borderRadius:4,border:"0.5px solid var(--border)",color:"#1a2e3b"}}>
                                  <strong>{label} :</strong> {v}
                                </div>
                              );
                            })}
                            {/* Justifications résiduelles */}
                            {Object.entries(e.justifications_residuel||{}).filter(([,v])=>v).map(([k,v])=>{
                              const baseKey = k.replace(/_r$/,"");
                              const p = params.find(pp=>pp.nom_court===baseKey);
                              const label = p ? `${p.nom_court}' — ${p.nom_long} (après contrôles)` : `${k}`;
                              return (
                                <div key={k} style={{marginBottom:5,padding:"4px 8px",background:"#f8fff8",borderRadius:4,border:"0.5px solid #27ae60",color:"#1a2e3b"}}>
                                  <strong style={{color:"#1e8449"}}>{label} :</strong> {v}
                                </div>
                              );
                            })}
                            {/* Fallback si pas de justifications structurées */}
                            {Object.keys(e.justifications_brut||{}).length===0 && e.justification_g && (
                              <div style={{marginBottom:5,padding:"4px 8px",background:"white",borderRadius:4,border:"0.5px solid var(--border)",color:"#1a2e3b"}}>
                                <strong>{params.find(p=>["G","g","Gravité"].includes(p.nom_court))?.nom_court||"G"} :</strong> {e.justification_g}
                              </div>
                            )}
                            {Object.keys(e.justifications_brut||{}).length===0 && e.justification_o_brut && (
                              <div style={{marginBottom:5,padding:"4px 8px",background:"white",borderRadius:4,border:"0.5px solid var(--border)",color:"#1a2e3b"}}>
                                <strong>{params[0]?.nom_court||"F"} brut :</strong> {e.justification_o_brut}
                              </div>
                            )}
                            {Object.keys(e.justifications_residuel||{}).length===0 && e.justification_o_res && (
                              <div style={{marginBottom:5,padding:"4px 8px",background:"#f8fff8",borderRadius:4,border:"0.5px solid #27ae60",color:"#1a2e3b"}}>
                                <strong style={{color:"#1e8449"}}>{params[0]?.nom_court||"F"}' résiduel :</strong> {e.justification_o_res}
                              </div>
                            )}
                          </div>
                          {/* Scores */}
                          <div>
                            <div style={{fontWeight:600,marginBottom:8,color:"#1a2e3b"}}>Score Brut → Résiduel</div>
                            <div style={{display:"flex",gap:12,alignItems:"center",marginBottom:8}}>
                              <div style={{textAlign:"center"}}>
                                <div style={{padding:"6px 12px",borderRadius:6,background:colBrut.bg,color:colBrut.text,fontWeight:700,fontSize:18,border:`1.5px solid ${colBrut.text}`}}>{scoreB}</div>
                                <div style={{fontSize:9,color:colBrut.text,marginTop:2}}>BRUT</div>
                              </div>
                              <span style={{color:"#aaa",fontSize:20}}>→</span>
                              <div style={{textAlign:"center"}}>
                                <div style={{padding:"6px 12px",borderRadius:6,background:colRes.bg,color:colRes.text,fontWeight:700,fontSize:18,border:`1.5px solid ${colRes.text}`}}>{scoreR}</div>
                                <div style={{fontSize:9,color:colRes.text,marginTop:2}}>RÉSIDUEL</div>
                              </div>
                              {scoreB > 0 && scoreR < scoreB && (
                                <span style={{color:"#1e8449",fontWeight:700,fontSize:13}}>↘ -{Math.round((1-scoreR/scoreB)*100)}%</span>
                              )}
                            </div>
                            <FormulaDisplay cotBrut={cotB} cotRes={cotR} formule={formule} params={params} colorsMap={colorsMap} niveaux={{...niveaux.reduce((acc,n)=>{acc[n.label]=n;return acc;},{})}} />
                            {e.justification_priorite && (
                              <div style={{marginTop:8,padding:"5px 8px",background:"white",borderRadius:4,border:"0.5px solid var(--border)",color:"#1a2e3b",fontSize:11}}>{e.justification_priorite}</div>
                            )}
                          </div>
                          {/* Efficacité + Traçabilité */}
                          <div>
                            <div style={{fontWeight:600,marginBottom:8,color:"#1a2e3b"}}>Contrôles & Traçabilité</div>
                            {e.efficacite_controles && (
                              <div style={{marginBottom:6,padding:"5px 8px",background:"#eafaf1",borderRadius:4,fontSize:11,color:"#1e8449"}}>
                                <strong>Efficacité :</strong> {e.efficacite_controles}
                              </div>
                            )}
                            <div style={{marginBottom:4,fontSize:11,color:"var(--text-light)"}}>Méthode : C = {formule}</div>
                            {e.ctq_liee && <div style={{marginBottom:4,fontSize:11,color:"#1a5276"}}>CTQ : {e.ctq_liee}</div>}
                            <div style={{fontSize:11,color:"var(--text-light)"}}>Source : {e.source_donnees||"Agent 2 + Agent 1"}</div>
                            {/* Statut hint */}
                            <div style={{marginTop:8,padding:"5px 8px",background:"#f0f4f8",borderRadius:4,fontSize:11,color:"#555"}}>
                              <strong>Statut actuel :</strong>{" "}{getStatutLabel(e.statut_priorite)}
                              <br/><span style={{color:"var(--text-light)"}}>{statutHelp[e.statut_priorite]||""}</span>
                            </div>
                            {e.statut_validation !== "valide" && e.statut_validation !== "validé" && (
                              <div style={{marginTop:6,padding:"5px 8px",background:"#fff3cd",borderRadius:4,fontSize:11,color:"#7d6608"}}>Validez avant l'Agent 4.</div>
                            )}
                          </div>
                        </div>
                      </td></tr>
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

  // ─── MATRICE DE CRITICITÉ DYNAMIQUE (N paramètres, cliquable, couleurs config)
  const renderMatrice = () => {
    // Resolve config from produitConfig, evalBase, or fallback
    let effectiveConfig = produitConfig;
    if (!effectiveConfig?.parametres?.length && evalBase.length > 0) {
      const ec = evalBase[0]?.config;
      if (ec?.parametres?.length > 0) effectiveConfig = ec;
    }
    if (!effectiveConfig?.parametres?.length) {
      if (agent1Id && !loading) loadConfig(agent1Id);
      return (
        <div className="panel">
          <div style={{padding:24,color:"var(--text-light)",textAlign:"center"}}>
            {agent1Id
              ? evalBase.length > 0
                ? "⏳ Chargement config... Actualisez ou relancez l'Agent 3."
                : "Lancez l'Agent 3 pour remplir la matrice."
              : "Sélectionnez un produit."}
          </div>
        </div>
      );
    }

    // Normalize params (ensure min/max exist)
    const normP = (ps) => (ps||[]).map(p => ({
      nom_court: typeof p === "string" ? p : (p.nom_court || "?"),
      nom_long:  typeof p === "string" ? p : (p.nom_long || p.nom_court || "?"),
      min: parseInt(p.min) || 1,
      max: parseInt(p.max) || 10,
    }));
    const paramsM   = normP(effectiveConfig.parametres);
    const formuleM  = effectiveConfig.formule || formule || "F*G";
    const niveauxM  = effectiveConfig.niveaux_criticite || niveaux || [];
    const colorsM   = getNiveauColors(niveauxM);

    if (paramsM.length < 2) {
      return <div className="panel"><div style={{color:"var(--text-light)"}}>La config nécessite au moins 2 paramètres pour la matrice.</div></div>;
    }

    // Axes: p1=X (colonnes), p2=Y (lignes) — params 3+ fixés à valeur médiane
    const p1 = paramsM[0];
    const p2 = paramsM[1];
    const extraParams = paramsM.slice(2);

    // Generate representative values covering full range (max 10 steps)
    const makeVals = (min, max) => {
      const total = max - min + 1;
      if (total <= 10) return Array.from({length: total}, (_, i) => min + i);
      const step = (max - min) / 9;
      return Array.from({length: 10}, (_, i) => Math.round(min + i * step));
    };
    const xVals = makeVals(p1.min, p1.max);
    const yVals = [...makeVals(p2.min, p2.max)].reverse(); // Y décroissant

    // Get niveau label from score using config niveaux
    const getNiv = (score) => {
      const sorted = [...niveauxM].sort((a,b) => (b.seuil_min||0) - (a.seuil_min||0));
      const found = sorted.find(n => score >= (n.seuil_min||0));
      return found?.label || (sorted.length ? sorted[sorted.length-1].label : "Faible");
    };

    // Tolerance matching: is a cotation value "at" a given axis value?
    const stepX = xVals.length > 1 ? (xVals[1] - xVals[0]) : 1;
    const stepY = yVals.length > 1 ? Math.abs(yVals[0] - yVals[1]) : 1;
    const near  = (v, target, step) => Math.abs(Math.round(parseFloat(v||0)) - target) <= Math.max(1, Math.floor(step/2));

    // Find modes at a given cell
    const modesAtCell = (xVal, yVal) => {
      const res = display.filter(e => {
        const cr = e.cotations_res || {};
        const vx = cr[p1.nom_court] ?? cr[p1.nom_court.toLowerCase()];
        const vy = cr[p2.nom_court] ?? cr[p2.nom_court.toLowerCase()];
        return vx != null && near(vx, xVal, stepX) && near(vy, yVal, stepY);
      });
      const brut = display.filter(e => {
        const cb = e.cotations_brut || {};
        const vx = cb[p1.nom_court] ?? cb[p1.nom_court.toLowerCase()];
        const vy = cb[p2.nom_court] ?? cb[p2.nom_court.toLowerCase()];
        return vx != null && near(vx, xVal, stepX) && near(vy, yVal, stepY)
               && !res.find(r => r.id === e.id);
      });
      return {res, brut};
    };

    // Compute score for a cell (extra params at mid value)
    const cellScore = (xVal, yVal) => {
      const cot = {[p1.nom_court]: xVal, [p2.nom_court]: yVal};
      extraParams.forEach(p => { cot[p.nom_court] = Math.round((p.min + p.max) / 2); });
      return calcScore(cot, formuleM, paramsM);
    };

    return (
      <div className="panel">
        {/* Header */}
        <div className="panel-title" style={{marginBottom:6}}>
          Matrice de Criticité — C = {formuleM}
          {extraParams.length > 0 && (
            <span style={{fontSize:11,fontWeight:400,marginLeft:8,color:"var(--text-light)"}}>
              | {extraParams.map(p=>`${p.nom_court} (${p.nom_long}) = ${Math.round((p.min+p.max)/2)} fixé`).join(", ")}
            </span>
          )}
        </div>
        <div style={{fontSize:12,color:"var(--text-light)",marginBottom:8}}>
          Axe X : <strong>{p1.nom_court}</strong> ({p1.nom_long}, {p1.min}–{p1.max}) &nbsp;|&nbsp;
          Axe Y : <strong>{p2.nom_court}</strong> ({p2.nom_long}, {p2.min}–{p2.max}) &nbsp;|&nbsp;
          <span style={{color:"var(--primary)"}}>Cliquez sur une cellule pour voir les modes</span>
          {paramsM.length > 2 && (
            <span style={{marginLeft:8,color:"#d35400"}}>
              | {paramsM.length - 2} paramètre(s) supplémentaire(s) : {extraParams.map(p=>`${p.nom_court}=${Math.round((p.min+p.max)/2)}`).join(", ")} (valeur fixée)
            </span>
          )}
        </div>

        {/* Matrice table */}
        <div style={{overflowX:"auto"}}>
          <table style={{fontSize:11,borderCollapse:"collapse",minWidth:400}}>
            <thead>
              <tr>
                <th style={{padding:"6px 10px",border:"1px solid var(--border)",background:"#1a2e4a",color:"white",fontWeight:700}}>
                  {p2.nom_court} \ {p1.nom_court}
                </th>
                {xVals.map(x=>(
                  <th key={x} style={{padding:"5px 8px",border:"1px solid var(--border)",background:"#1a2e4a",color:"white",textAlign:"center",fontWeight:700,minWidth:48}}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {yVals.map(y => (
                <tr key={y}>
                  <td style={{padding:"5px 10px",border:"1px solid var(--border)",fontWeight:700,background:"#f0f4f8",color:"#1a2e3b",textAlign:"center"}}>{y}</td>
                  {xVals.map(x => {
                    const score   = cellScore(x, y);
                    const niv     = getNiv(score);
                    const col     = niveauColor(niv, colorsM);
                    const {res: modesR, brut: modesB} = modesAtCell(x, y);
                    const hasRes  = modesR.length > 0;
                    const hasBrut = modesB.length > 0;
                    const hasAny  = hasRes || hasBrut;
                    return (
                      <td key={x}
                        onClick={() => hasAny && setMatriceModal({
                          score, xVal: x, yVal: y,
                          pVals: {[p1.nom_court]: x, [p2.nom_court]: y},
                          modes: [...modesR, ...modesB],
                          niveauLabel: niv,
                        })}
                        style={{
                          padding:"5px 4px",
                          border:"1px solid var(--border)",
                          background: hasAny ? col.bg : `${col.bg}55`,
                          textAlign:"center",
                          cursor: hasAny ? "pointer" : "default",
                          transition:"filter 0.12s",
                        }}
                        onMouseEnter={ev => { if(hasAny) ev.currentTarget.style.filter="brightness(0.88)"; }}
                        onMouseLeave={ev => { ev.currentTarget.style.filter=""; }}
                        title={hasAny ? [...modesR,...modesB].map(m=>m.mode_defaillance?.substring(0,50)).join(' | ') : ''}
                      >
                        <div style={{color:col.text,fontWeight:hasAny?700:400,fontSize:11}}>{score}</div>
                        {hasRes  && <div style={{fontSize:9,color:col.text,fontWeight:700,marginTop:1}}>● {modesR.length}</div>}
                        {hasBrut && <div style={{fontSize:9,color:col.text,marginTop:1}}>○ {modesB.length}</div>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Légende dynamique depuis config */}
        <div style={{marginTop:10,display:"flex",gap:12,flexWrap:"wrap",alignItems:"center",fontSize:11}}>
          {[...niveauxM].sort((a,b)=>(a.seuil_min||0)-(b.seuil_min||0)).map((n,i) => {
            const col = niveauColor(n.label, colorsM);
            return (
              <span key={i} style={{display:"flex",alignItems:"center",gap:4}}>
                <span style={{width:13,height:13,background:col.bg,border:`1.5px solid ${col.text}`,display:"inline-block",borderRadius:2}}/>
                <span style={{color:col.text,fontWeight:600}}>{n.label} ({n.seuil_min}–{n.seuil_max||"∞"})</span>
              </span>
            );
          })}
          <span style={{color:"var(--text-light)",marginLeft:8}}>● = modes résiduels &nbsp;○ = modes bruts</span>
        </div>

        {display.length === 0 && (
          <div style={{marginTop:12,color:"var(--text-light)",fontSize:13,textAlign:"center"}}>
            Lancez l'Agent 3 pour placer les modes dans la matrice.
          </div>
        )}
      </div>
    );
  };


  return (
    <div>
      <div className="page-title">Agent 3 — Évaluation des Risques AMDEC</div>
      {loading && <div className="alert alert-info" style={{marginBottom:12}}><strong>Évaluation en cours...</strong></div>}

      <div style={{display:"flex",gap:8,marginBottom:16}}>
        {[["saisie","Paramétrage"],["resultats",`Évaluations (${evalBase.length})`],["matrice","Matrice criticité"]].map(([k,l])=>(
          <button key={k} className={`btn btn-sm ${tab===k?"btn-primary":"btn-outline"}`} onClick={()=>upd({tab:k})}>{l}</button>
        ))}
      </div>

      {tab==="saisie"    && renderSaisie()}
      {tab==="resultats" && renderResultats()}
      {tab==="matrice"   && renderMatrice()}

      {/* Modal matrice */}
      {matriceModal && (
        <MatriceModal {...matriceModal} colorsMap={compColors} onClose={()=>setMatriceModal(null)}/>
      )}

      {/* Confirm delete */}
      {confirmDelete && (
        <div style={{position:"fixed",inset:0,background:"rgba(0,0,0,0.4)",zIndex:999,display:"flex",alignItems:"center",justifyContent:"center"}}>
          <div style={{background:"white",borderRadius:10,padding:28,maxWidth:380,width:"90%",boxShadow:"0 8px 32px rgba(0,0,0,0.2)"}}>
            <div style={{fontSize:15,fontWeight:700,color:"#1a2e3b",marginBottom:10}}>Confirmer la suppression</div>
            <div style={{fontSize:13,color:"#555",marginBottom:20}}>Supprimer cette évaluation ?</div>
            <div style={{display:"flex",gap:10}}>
              <button className="btn btn-primary" style={{background:"#c0392b",borderColor:"#c0392b"}} onClick={()=>supprimer(confirmDelete)}>Supprimer</button>
              <button className="btn btn-outline" onClick={()=>setConfirmDelete(null)}>Annuler</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
import React, { useState, useEffect, useCallback, useRef } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

// ── Couleurs niveau depuis config produit
function buildColorsMap(niveaux) {
  const fallback = {
    Rouge:  { text:"#c0392b", bg:"#fde8e8" },
    Orange: { text:"#d35400", bg:"#fdebd0" },
    Jaune:  { text:"#b7950b", bg:"#fef9e7" },
    Vert:   { text:"#1e8449", bg:"#e8f8f0" },
    Critique: { text:"#c0392b", bg:"#fde8e8" },
    Majeur:   { text:"#d35400", bg:"#fdebd0" },
    Modere:   { text:"#b7950b", bg:"#fef9e7" },
    Mineur:   { text:"#1e8449", bg:"#e8f8f0" },
  };
  if (!niveaux || !niveaux.length) return fallback;
  const palette = ["#c0392b","#d35400","#b7950b","#1e8449","#2471a3","#6c3483"];
  const bgPal   = ["#fde8e8","#fdebd0","#fef9e7","#e8f8f0","#eaf2fb","#f5eef8"];
  const sorted  = [...niveaux].sort((a,b)=>(b.seuil_min||0)-(a.seuil_min||0));
  const m = {...fallback};
  sorted.forEach((n,i)=>{
    m[n.label] = {
      text: n.couleur || palette[i%palette.length],
      bg:   n.bg      || bgPal[i%bgPal.length],
    };
  });
  return m;
}

function nC(label, colorsMap) { return (colorsMap[label] || {text:"#555",bg:"#f5f5f5"}).text; }
function nB(label, colorsMap) { return (colorsMap[label] || {text:"#555",bg:"#f5f5f5"}).bg; }

const STATUT_COLOR = {
  "A_traiter_immediatement":"#c0392b","A_traiter_planifie":"#d35400",
  "À traiter immédiatement":"#c0392b","À traiter planifié":"#d35400",
  "A_surveiller":"#b7950b","À surveiller":"#b7950b","Acceptable":"#1e8449",
};

function statutLabel(s){
  return{"A_traiter_immediatement":"À traiter immédiatement",
         "A_traiter_planifie":"À traiter planifié",
         "A_surveiller":"À surveiller","Acceptable":"Acceptable"}[s]||s||"—";
}

const VUES = [
  {key:"amdec",      label:"AMDEC seul"},
  {key:"evaluation", label:"+ Evaluation A3"},
  {key:"actions",    label:"+ Plan A4"},
  {key:"tout",       label:"Vue complète"},
];

// ── Modal Fiche AMDEC (style Qalitas)
function FicheModal({ lignes, produit, config, colorsMap, onClose, onExportXLSX, onExportPDF, onEmail, sendingEmail }) {
  const formule = config?.formule || "F*G";
  const params  = config?.parametres || [];
  const niveaux = config?.niveaux_criticite || [];
  const nomP0   = params[0]?.nom_court || "F";
  const nomP1   = params[1]?.nom_court || "G";

  const critiques = lignes.filter(l => l.eval?.statut_priorite?.includes("immediatement") || l.eval?.risque_residuel > 40);
  const [emailAddr, setEmailAddr] = useState("");
  const [showEmail, setShowEmail] = useState(false);

  return (
    <div style={{position:"fixed",top:0,left:0,right:0,bottom:0,zIndex:1000,
      background:"rgba(0,0,0,0.55)",display:"flex",alignItems:"center",justifyContent:"center"}}>
      <div style={{background:"white",borderRadius:6,width:"96vw",maxWidth:1400,
        maxHeight:"92vh",display:"flex",flexDirection:"column",boxShadow:"0 8px 40px rgba(0,0,0,0.25)"}}>

        {/* Header fiche */}
        <div style={{background:"#1a2e4a",color:"white",padding:"12px 20px",borderRadius:"6px 6px 0 0",
          display:"flex",justifyContent:"space-between",alignItems:"center"}}>
          <div>
            <div style={{fontWeight:700,fontSize:15}}>Fiche AMDEC Processus — {produit?.nom_produit}</div>
            <div style={{fontSize:11,opacity:0.75,marginTop:2}}>
              {produit?.famille && <span style={{marginRight:16}}>Famille : {produit.famille}</span>}
              <span style={{marginRight:16}}>Formule : C = {formule}</span>
              <span>{lignes.length} modes analysés</span>
            </div>
          </div>
          <div style={{display:"flex",gap:8,alignItems:"center"}}>
            <button className="btn btn-sm" style={{background:"#27ae60",color:"white",border:"none"}}
              onClick={onExportXLSX}>Exporter XLSX</button>
            <button className="btn btn-sm" style={{background:"#e74c3c",color:"white",border:"none"}}
              onClick={onExportPDF}>Exporter PDF</button>
            <button className="btn btn-sm" style={{background:"#2471a3",color:"white",border:"none"}}
              onClick={()=>setShowEmail(v=>!v)}>Envoyer email</button>
            <button className="btn btn-sm" style={{background:"rgba(255,255,255,0.15)",color:"white",border:"none"}}
              onClick={onClose}>Fermer</button>
          </div>
        </div>

        {/* Email panel */}
        {showEmail && (
          <div style={{padding:"10px 20px",background:"#eaf2fb",borderBottom:"1px solid var(--border)",
            display:"flex",gap:8,alignItems:"center"}}>
            <input value={emailAddr} onChange={e=>setEmailAddr(e.target.value)}
              placeholder="destinataire@exemple.com" style={{flex:1,maxWidth:320}}/>
            <button className="btn btn-primary btn-sm"
              onClick={()=>{onEmail(emailAddr);setShowEmail(false);setEmailAddr("");}}
              disabled={!emailAddr||sendingEmail}>
              {sendingEmail?"Envoi...":"Envoyer rapport"}
            </button>
            <button className="btn btn-outline btn-sm" onClick={()=>setShowEmail(false)}>Annuler</button>
          </div>
        )}

        {/* Alertes */}
        {critiques.length > 0 && (
          <div style={{padding:"6px 20px",background:"#fde8e8",borderBottom:"1px solid #f5b7b1",
            fontSize:11,color:"#c0392b",fontWeight:600}}>
            Alertes : {critiques.length} mode(s) à traiter immédiatement —{" "}
            {critiques.slice(0,3).map(l=>l.mode_defaillance?.slice(0,30)).join(" | ")}
            {critiques.length > 3 && ` +${critiques.length-3} autres`}
          </div>
        )}

        {/* En-tête infos config */}
        <div style={{padding:"8px 20px",background:"#f8fafc",borderBottom:"1px solid var(--border)",
          display:"flex",gap:24,fontSize:12}}>
          <span><strong>Produit :</strong> {produit?.nom_produit}</span>
          <span><strong>Formule :</strong> C = {formule}</span>
          <span><strong>Paramètres :</strong> {params.map(p=>`${p.nom_court}(${p.min}-${p.max})`).join(", ")}</span>
          {niveaux.length>0 && (
            <span style={{display:"flex",gap:5,alignItems:"center"}}>
              <strong>Niveaux :</strong>
              {[...niveaux].sort((a,b)=>(a.seuil_min||0)-(b.seuil_min||0)).map((n,i)=>(
                <span key={i} style={{padding:"1px 6px",borderRadius:3,fontSize:10,fontWeight:600,
                  background:nB(n.label,colorsMap),color:nC(n.label,colorsMap),
                  border:`1px solid ${nC(n.label,colorsMap)}`}}>
                  {n.label} ({n.seuil_min}-{n.seuil_max||"∞"})
                </span>
              ))}
            </span>
          )}
        </div>

        {/* Tableau fiche */}
        <div style={{flex:1,overflow:"auto",padding:"0 0 8px 0"}}>
          <table style={{width:"100%",borderCollapse:"collapse",fontSize:11}}>
            <thead>
              <tr style={{position:"sticky",top:0,zIndex:10}}>
                {/* Groupe AMDEC */}
                {["N","Opération","Mode défaillance","Type","Catég.","CTQ",
                  "Effets produit","Effets client","Causes (6M)"].map(h=>(
                  <th key={h} style={{background:"#1a2e4a",color:"white",padding:"6px 8px",
                    fontSize:10,whiteSpace:"nowrap",borderRight:"1px solid #2c4066"}}>{h}</th>
                ))}
                <th style={{background:"#1a2e4a",color:"white",padding:"6px 8px",fontSize:10,textAlign:"center"}}>{nomP0}</th>
                <th style={{background:"#1a2e4a",color:"white",padding:"6px 8px",fontSize:10,textAlign:"center"}}>{nomP1}</th>
                <th style={{background:"#243554",color:"white",padding:"6px 8px",fontSize:10,textAlign:"center",fontWeight:700}}>C={formule}</th>
                <th style={{background:"#1a2e4a",color:"white",padding:"6px 8px",fontSize:10}}>Niveau</th>
                {/* Groupe Evaluation A3 */}
                <th style={{background:"#5d2a00",color:"white",padding:"6px 8px",fontSize:10,
                  borderLeft:"3px solid #d35400",textAlign:"center"}}>Risque Brut</th>
                <th style={{background:"#5d2a00",color:"white",padding:"6px 8px",fontSize:10,textAlign:"center"}}>Risque Résid.</th>
                <th style={{background:"#5d2a00",color:"white",padding:"6px 8px",fontSize:10}}>Statut priorité</th>
                <th style={{background:"#5d2a00",color:"white",padding:"6px 8px",fontSize:10}}>Tendance</th>
                {/* Groupe Plan A4 */}
                <th style={{background:"#1a4a2a",color:"white",padding:"6px 8px",fontSize:10,
                  borderLeft:"3px solid #1e8449"}}>Action A4</th>
                <th style={{background:"#1a4a2a",color:"white",padding:"6px 8px",fontSize:10}}>Type action</th>
                <th style={{background:"#1a4a2a",color:"white",padding:"6px 8px",fontSize:10}}>Responsable</th>
                <th style={{background:"#1a4a2a",color:"white",padding:"6px 8px",fontSize:10}}>Échéance</th>
                <th style={{background:"#1a4a2a",color:"white",padding:"6px 8px",fontSize:10,textAlign:"center"}}>Avanc.</th>
                <th style={{background:"#1a4a2a",color:"white",padding:"6px 8px",fontSize:10,textAlign:"center"}}>Risque cible</th>
                {/* Résiduel modèle */}
                <th style={{background:"#1a2e4a",color:"white",padding:"6px 8px",fontSize:10,textAlign:"center"}}>{nomP0}'</th>
                <th style={{background:"#1a2e4a",color:"white",padding:"6px 8px",fontSize:10,textAlign:"center"}}>{nomP1}'</th>
                <th style={{background:"#1a2e4a",color:"white",padding:"6px 8px",fontSize:10,textAlign:"center"}}>C'</th>
                <th style={{background:"#1a2e4a",color:"white",padding:"6px 8px",fontSize:10}}>Validation</th>
              </tr>
            </thead>
            <tbody>
              {lignes.map((l,i)=>{
                let ep="",ec="";
                try{const ef=JSON.parse(l.effets||"{}");ep=ef.produit||"";ec=ef.client||"";}catch{}
                const causes=[l.cause_machine&&`Machine: ${l.cause_machine}`,
                              l.cause_methode&&`Méth: ${l.cause_methode}`,
                              l.cause_main_oeuvre&&`MO: ${l.cause_main_oeuvre}`,
                              l.cause_matiere&&`Mat: ${l.cause_matiere}`].filter(Boolean);
                const niv = l.niveau_criticite;
                const statPrio = l.eval?.statut_priorite;
                const isAlerte = statPrio?.includes("immediatement") || (l.eval?.risque_residuel||0)>40;
                return(
                  <tr key={l.id||i} style={{background:isAlerte?"#fff8f8":(i%2===0?"white":"#fafbfc")}}>
                    <td style={{padding:"4px 8px",color:"#7f8c8d",textAlign:"center",fontSize:10}}>{i+1}</td>
                    <td style={{padding:"4px 8px",maxWidth:110}}><small style={{fontWeight:600,color:"#1a2e3b"}}>{l.operation}</small></td>
                    <td style={{padding:"4px 8px",maxWidth:150}}><small style={{color:"#1a2e3b"}}>{l.mode_defaillance}</small></td>
                    <td style={{padding:"4px 8px"}}><span className="badge badge-blue" style={{fontSize:9}}>{l.type_defaillance||"—"}</span></td>
                    <td style={{padding:"4px 8px"}}>
                      <span className={`badge ${l.categorie_defaillance==="Critique"?"badge-red":l.categorie_defaillance==="Majeure"?"badge-orange":"badge-gray"}`}
                        style={{fontSize:9}}>{l.categorie_defaillance||"—"}</span>
                    </td>
                    <td style={{padding:"4px 8px"}}><small style={{color:"#1a5276"}}>{l.ctq||"—"}</small></td>
                    <td style={{padding:"4px 8px",maxWidth:110}}><small style={{color:"#1a2e3b"}}>{ep.slice(0,50)||"—"}</small></td>
                    <td style={{padding:"4px 8px",maxWidth:110}}><small style={{color:"#555"}}>{ec.slice(0,50)||"—"}</small></td>
                    <td style={{padding:"4px 8px",maxWidth:130}}>
                      <small style={{color:"#1a2e3b"}}>{causes.slice(0,2).map((c,j)=><div key={j}>- {c.slice(0,40)}</div>)}</small>
                    </td>
                    <td style={{padding:"4px 8px",textAlign:"center",fontWeight:700,color:"#1a2e3b"}}>{l.frequence||"—"}</td>
                    <td style={{padding:"4px 8px",textAlign:"center",fontWeight:700,color:"#1a2e3b"}}>{l.gravite||"—"}</td>
                    <td style={{padding:"4px 8px",textAlign:"center",fontWeight:700,
                      color:nC(niv,colorsMap),background:nB(niv,colorsMap)}}>{l.criticite||"—"}</td>
                    <td style={{padding:"4px 8px"}}>
                      <span style={{padding:"2px 5px",borderRadius:3,fontSize:9,fontWeight:600,
                        background:nB(niv,colorsMap),color:nC(niv,colorsMap)}}>{niv||"—"}</span>
                    </td>
                    {/* A3 */}
                    <td style={{padding:"4px 8px",textAlign:"center",fontWeight:700,
                      borderLeft:"2px solid #f0956a",
                      color:l.eval?nC(l.eval.niveau_risque_brut,colorsMap):"#aaa"}}>
                      {l.eval?.risque_brut??"-"}</td>
                    <td style={{padding:"4px 8px",textAlign:"center",fontWeight:700,
                      color:l.eval?nC(l.eval.niveau_risque_residuel,colorsMap):"#aaa"}}>
                      {l.eval?.risque_residuel??"-"}</td>
                    <td style={{padding:"4px 8px"}}>
                      {statPrio?(
                        <span style={{padding:"2px 5px",borderRadius:3,fontSize:9,fontWeight:600,
                          background:(STATUT_COLOR[statPrio]||"#666")+"22",
                          color:STATUT_COLOR[statPrio]||"#666"}}>
                          {statutLabel(statPrio)}
                        </span>
                      ):<span style={{color:"#aaa",fontSize:10}}>—</span>}
                    </td>
                    <td style={{padding:"4px 8px"}}>
                      <small style={{color:l.eval?.tendance==="Aggravation"?"#c0392b":"#555"}}>
                        {l.eval?.tendance||"—"}
                      </small>
                    </td>
                    {/* A4 */}
                    <td style={{padding:"4px 8px",maxWidth:140,borderLeft:"2px solid #52be80"}}>
                      <small style={{color:"#1a2e3b"}}>{l.action?.description_action?.slice(0,50)||"—"}</small>
                    </td>
                    <td style={{padding:"4px 8px"}}>
                      {l.action?.type_action&&(
                        <span className={`badge ${l.action.type_action==="Preventive"||l.action.type_action==="Préventive"?"badge-green":l.action.type_action==="Corrective"?"badge-orange":"badge-blue"}`}
                          style={{fontSize:9}}>{l.action.type_action}</span>
                      )}
                    </td>
                    <td style={{padding:"4px 8px"}}><small style={{color:"#1a2e3b"}}>{l.action?.responsable?.slice(0,25)||"—"}</small></td>
                    <td style={{padding:"4px 8px",whiteSpace:"nowrap"}}><small style={{color:"#1a2e3b"}}>{l.action?.echeance||"—"}</small></td>
                    <td style={{padding:"4px 8px",textAlign:"center"}}>
                      {l.action?(
                        <div style={{display:"flex",alignItems:"center",gap:3,minWidth:50}}>
                          <div style={{flex:1,height:4,background:"#e8ecf0",borderRadius:3}}>
                            <div style={{height:"100%",width:`${l.action.avancement||0}%`,
                              background:(l.action.avancement||0)>=100?"#27ae60":"#2471a3",borderRadius:3}}/>
                          </div>
                          <span style={{fontSize:9,fontWeight:600}}>{l.action.avancement||0}%</span>
                        </div>
                      ):"—"}
                    </td>
                    <td style={{padding:"4px 8px",textAlign:"center"}}>
                      {l.action?.risque_residuel_apres?(
                        <span style={{fontWeight:700,padding:"1px 5px",borderRadius:3,fontSize:10,
                          color:nC(l.action.niveau_apres_action,colorsMap),
                          background:nB(l.action.niveau_apres_action,colorsMap)}}>
                          {l.action.risque_residuel_apres}
                        </span>
                      ):"—"}
                    </td>
                    {/* Résiduel modèle */}
                    <td style={{padding:"4px 8px",textAlign:"center",color:"#555"}}>{l.frequence_residuelle||"—"}</td>
                    <td style={{padding:"4px 8px",textAlign:"center",color:"#555"}}>{l.gravite_residuelle||"—"}</td>
                    <td style={{padding:"4px 8px",textAlign:"center",fontWeight:700,color:"#1a2e3b"}}>{l.criticite_residuelle||"—"}</td>
                    <td style={{padding:"4px 8px"}}>
                      {l.statut_validation==="valide"
                        ?<span className="badge badge-green" style={{fontSize:9}}>Validé</span>
                        :<span className="badge badge-gray" style={{fontSize:9}}>À valider</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div style={{padding:"8px 20px",borderTop:"1px solid var(--border)",fontSize:11,
          color:"var(--text-light)",display:"flex",justifyContent:"space-between"}}>
          <span>Fiche AMDEC — {produit?.nom_produit} — {new Date().toLocaleDateString("fr-FR")}</span>
          <span>{lignes.length} modes | {lignes.filter(l=>l.eval).length} évalués | {lignes.filter(l=>l.action).length} avec action</span>
        </div>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
export default function AmdecTable({ globalPPId, onGlobalPPChange }) {
  const [modeles,      setModeles]      = useState([]);
  const [selectedPP,   setSelectedPP]   = useState(null);
  const [modes,        setModes]        = useState([]);
  const [evals,        setEvals]        = useState([]);
  const [actions,      setActions]      = useState([]);
  const [loading,      setLoading]      = useState(false);
  const [refreshing,   setRefreshing]   = useState(false);
  const [expanded,     setExpanded]     = useState(null);
  const [filterOp,     setFilterOp]     = useState("");
  const [filterNiv,    setFilterNiv]    = useState("");
  const [vue,          setVue]          = useState("tout");
  const [error,        setError]        = useState("");
  const [showFiche,    setShowFiche]    = useState(false);
  const [ficheRow,     setFicheRow]     = useState(null);
  const [produitCfg,   setProduitCfg]   = useState(null);
  const [sendingEmail, setSendingEmail] = useState(false);
  const [alertMsg,     setAlertMsg]     = useState("");
  const clickTimer = useRef(null);

  // Couleurs dynamiques
  const niveaux   = produitCfg?.niveaux_criticite || [];
  const colorsMap = React.useMemo(() => buildColorsMap(niveaux), [niveaux]);

  // Chargement liste produits
  useEffect(() => {
    fetch(`${API}/api/agent1/`)
      .then(r=>r.json())
      .then(d=>setModeles(Array.isArray(d)?d:[]))
      .catch(()=>{});
  }, []);

  // Réaction au produit global (choisi depuis Agent 1)
  useEffect(() => {
    if (!globalPPId || !modeles.length) return;
    const pp = modeles.find(m => String(m.id) === String(globalPPId));
    if (pp && pp.id !== selectedPP?.id) charger(pp, false);
  }, [globalPPId, modeles]); // eslint-disable-line

  const charger = useCallback(async (pp, silent=false) => {
    if (!silent) {
      setLoading(true); setModes([]); setEvals([]); setActions([]);
      setFilterOp(""); setFilterNiv(""); setExpanded(""); setError("");
      setShowFiche(false);
    } else {
      setRefreshing(true);
    }
    setSelectedPP(pp);
    if (onGlobalPPChange) onGlobalPPChange(pp.id);

    try {
      const [m,e,a,cfgR] = await Promise.all([
        fetch(`${API}/api/agent2/par-produit/${pp.id}`).then(r=>r.json()).catch(()=>[]),
        fetch(`${API}/api/agent3/par-produit/${pp.id}`).then(r=>r.json()).catch(()=>[]),
        fetch(`${API}/api/agent4/par-produit/${pp.id}`).then(r=>r.json()).catch(()=>[]),
        fetch(`${API}/api/agent3/config/${pp.id}`).then(r=>r.json()).catch(()=>null),
      ]);
      setModes(Array.isArray(m)?m:[]);
      setEvals(Array.isArray(e)?e:[]);
      setActions(Array.isArray(a)?a:[]);
      const cfg = cfgR?.config || null;
      setProduitCfg(cfg);
      if(e.length>0&&a.length>0)setVue("tout");
      else if(e.length>0)setVue("evaluation");
      else setVue("amdec");
    } catch(err) {
      setError(`Erreur chargement: ${err.message}`);
    }
    if (!silent) setLoading(false);
    else setRefreshing(false);
  }, [onGlobalPPChange]);

  const validerMode = async (modeId) => {
    try {
      await fetch(`${API}/api/agent2/${modeId}/valider`, {method:"PUT"});
      setModes(prev=>prev.map(m=>m.id===modeId?{...m,statut_validation:"valide"}:m));
    } catch(err) {
      setError(`Erreur validation: ${err.message}`);
    }
  };

  // Lignes assemblées (mode + eval + action liées)
  const lignes = modes.map(m => ({
    ...m,
    eval:   evals.find(e=>e.mode_defaillance_id===m.id||(e.operation===m.operation&&e.mode_defaillance===m.mode_defaillance)),
    action: actions.find(a=>a.mode_defaillance_id===m.id||(a.operation===m.operation&&a.mode_defaillance===m.mode_defaillance)),
  }));

  const operations = [...new Set(lignes.map(l=>l.operation))];
  const niveauxList= [...new Set(lignes.map(l=>l.niveau_criticite).filter(Boolean))];

  const filtered = lignes
    .filter(l=>!filterOp  || l.operation===filterOp)
    .filter(l=>!filterNiv || l.niveau_criticite===filterNiv);

  const showEval   = (vue==="evaluation"||vue==="actions"||vue==="tout") && evals.length>0;
  const showAction = (vue==="actions"||vue==="tout") && actions.length>0;

  // Clic simple / double-clic
  const handleRowClick = (l) => {
    if (clickTimer.current) {
      clearTimeout(clickTimer.current);
      clickTimer.current = null;
      // Double-clic → ouvrir fiche
      setFicheRow(l);
      setShowFiche(true);
    } else {
      clickTimer.current = setTimeout(() => {
        // Clic simple → expand
        setExpanded(expanded===l.id?null:l.id);
        clickTimer.current = null;
      }, 220);
    }
  };

  // Export XLSX via backend
  const exportXLSX = async () => {
    try {
      const res = await fetch(`${API}/api/amdec/export-xlsx/${selectedPP.id}`);
      if (!res.ok) throw new Error("Export XLSX échoué");
      const blob = await res.blob();
      const url  = URL.createObjectURL(blob);
      const a    = document.createElement("a");
      a.href     = url;
      a.download = `AMDEC_${selectedPP.nom_produit}_${new Date().toISOString().slice(0,10)}.xlsx`;
      a.click();
      URL.revokeObjectURL(url);
    } catch(err) {
      // Fallback : export côté client via CSV
      exportCSV();
      setAlertMsg("Export XLSX serveur indisponible — CSV généré à la place");
      setTimeout(()=>setAlertMsg(""),4000);
    }
  };

  // Export PDF (print CSS)
  const exportPDF = () => {
    window.print();
  };

  // Export CSV (fallback)
  const exportCSV = () => {
    const formule = produitCfg?.formule || "F*G";
    const nomP0 = produitCfg?.parametres?.[0]?.nom_court || "F";
    const nomP1 = produitCfg?.parametres?.[1]?.nom_court || "G";
    const headers = ["N","Opération","Mode défaillance","Type","Catégorie","CTQ",
      "Effet produit","Effet client","Causes 6M",
      nomP0,nomP1,`C=${formule}`,"Niveau C",`${nomP0}'`,`${nomP1}'`,"C'",
      "Risque Brut","Risque Résiduel A3","Statut Priorité","Tendance",
      "Action A4","Type Action","Responsable","Échéance","Avancement%","Risque Cible","Validation"
    ];
    const rows = filtered.map((l,i)=>{
      let ep="",ec="";
      try{const ef=JSON.parse(l.effets||"{}");ep=ef.produit||"";ec=ef.client||"";}catch{}
      const causes=[l.cause_machine,l.cause_methode,l.cause_main_oeuvre].filter(Boolean).join(" | ");
      return [i+1,l.operation,l.mode_defaillance,l.type_defaillance,l.categorie_defaillance,l.ctq,
        ep,ec,causes,l.frequence,l.gravite,l.criticite,l.niveau_criticite,
        l.frequence_residuelle,l.gravite_residuelle,l.criticite_residuelle,
        l.eval?.risque_brut,l.eval?.risque_residuel,l.eval?.statut_priorite,l.eval?.tendance,
        l.action?.description_action,l.action?.type_action,l.action?.responsable,
        l.action?.echeance,l.action?.avancement,l.action?.risque_residuel_apres,
        l.statut_validation==="valide"?"Validé":"À valider"
      ].map(v=>`"${String(v??"")}"`).join(",");
    });
    const csv = [headers.join(","),...rows].join("\n");
    const blob = new Blob(["\uFEFF"+csv],{type:"text/csv;charset=utf-8;"});
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href=url;a.download=`AMDEC_${selectedPP?.nom_produit||"export"}_${new Date().toISOString().slice(0,10)}.csv`;
    a.click();URL.revokeObjectURL(url);
  };

  // Envoi email
  const sendEmail = async (email) => {
    if (!email || !selectedPP) return;
    setSendingEmail(true);
    try {
      const res = await fetch(`${API}/api/amdec/send-email`, {
        method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({
          to: email,
          produit_id: selectedPP.id,
          nom_produit: selectedPP.nom_produit,
          nb_modes: lignes.length,
          nb_critiques: lignes.filter(l=>l.eval?.statut_priorite?.includes("immediatement")).length,
        })
      });
      if (res.ok) {
        setAlertMsg(`Rapport envoyé à ${email}`);
      } else {
        setAlertMsg("Erreur envoi email — vérifiez la config SMTP");
      }
    } catch {
      setAlertMsg("Envoi email indisponible");
    } finally {
      setSendingEmail(false);
      setTimeout(()=>setAlertMsg(""),4000);
    }
  };

  // Alertes critiques
  const critiques = lignes.filter(l=>l.eval?.statut_priorite?.includes("immediatement")||(l.eval?.risque_residuel||0)>40);

  return (
    <div>
      <div className="page-title">Tableau AMDEC Processus</div>

      {error&&<div className="alert alert-error" style={{marginBottom:12}}>{error}</div>}
      {alertMsg&&<div className="alert alert-info" style={{marginBottom:12}}>{alertMsg}</div>}

      {/* Alertes critiques */}
      {critiques.length>0&&selectedPP&&(
        <div style={{marginBottom:10,padding:"8px 14px",background:"#fde8e8",borderRadius:5,
          fontSize:12,color:"#c0392b",fontWeight:600,borderLeft:"4px solid #c0392b"}}>
          {critiques.length} mode(s) à traiter immédiatement — {critiques.slice(0,3).map(l=>l.operation+" : "+l.mode_defaillance?.slice(0,30)).join(" | ")}
          {critiques.length>3&&` +${critiques.length-3}`}
        </div>
      )}

      {/* Sélection produit — liste déroulante pro */}
      <div className="panel" style={{marginBottom:12}}>
        <div style={{display:"flex",gap:12,alignItems:"flex-end",flexWrap:"wrap"}}>
          <div className="form-group" style={{flex:1,minWidth:280,marginBottom:0}}>
            <label>Produit / Process</label>
            <select value={selectedPP?.id||""}
              onChange={e=>{
                const pp=modeles.find(m=>String(m.id)===e.target.value);
                if(pp)charger(pp,false);
              }}>
              <option value="">— Sélectionner un produit/process —</option>
              {modeles.map((m,i)=>(
                <option key={m.id} value={m.id}>
                  Produit {m.numero_affichage||(i+1)} — {m.nom_produit}
                  {m.famille?` (${m.famille})`:""}
                </option>
              ))}
            </select>
          </div>
          {selectedPP&&(
            <>
              <div style={{fontSize:12,color:"var(--text-light)",display:"flex",gap:16,flexWrap:"wrap"}}>
                <span><strong style={{color:"#2471a3"}}>{modes.length}</strong> modes A2</span>
                <span><strong style={{color:"#d35400"}}>{evals.length}</strong> éval. A3</span>
                <span><strong style={{color:"#1e8449"}}>{actions.length}</strong> actions A4</span>
                {produitCfg&&<span><strong>C = {produitCfg.formule}</strong></span>}
              </div>
              <button className="btn btn-outline btn-sm"
                onClick={()=>charger(selectedPP,true)} disabled={refreshing||loading}>
                {refreshing?"Actualisation...":"Actualiser"}
              </button>
              {lignes.length>0&&(
                <>
                  <button className="btn btn-sm" style={{background:"#27ae60",color:"white",border:"none"}}
                    onClick={exportXLSX}>Export XLSX</button>
                  <button className="btn btn-sm" style={{background:"#e74c3c",color:"white",border:"none"}}
                    onClick={exportPDF}>Export PDF</button>
                  <button className="btn btn-outline btn-sm"
                    onClick={exportCSV}>Export CSV</button>
                </>
              )}
            </>
          )}
        </div>
      </div>

      {selectedPP&&(
        <>
          {/* Filtres et vues */}
          <div style={{display:"flex",gap:8,marginBottom:12,flexWrap:"wrap",alignItems:"center"}}>
            {VUES.map(({key,label})=>{
              const disabled=((key==="evaluation"||key==="tout")&&evals.length===0)||(key==="actions"&&actions.length===0);
              return(
                <button key={key}
                  className={`btn btn-sm ${vue===key?"btn-primary":"btn-outline"}`}
                  onClick={()=>!disabled&&setVue(key)} disabled={disabled}>{label}</button>
              );
            })}
            <select value={filterOp} onChange={e=>setFilterOp(e.target.value)} style={{minWidth:180}}>
              <option value="">Toutes les opérations</option>
              {operations.map(op=><option key={op} value={op}>{op}</option>)}
            </select>
            <select value={filterNiv} onChange={e=>setFilterNiv(e.target.value)}>
              <option value="">Tous les niveaux</option>
              {niveauxList.map(n=><option key={n}>{n}</option>)}
            </select>
            <span style={{fontSize:12,color:"var(--text-light)"}}>{filtered.length} ligne(s)</span>
            <span style={{fontSize:11,color:"var(--text-light)",marginLeft:4}}>
              — Double-clic sur une ligne pour ouvrir la fiche AMDEC complète
            </span>
          </div>

          {loading?(
            <div style={{padding:30,textAlign:"center",color:"var(--text-light)"}}>
              <span className="spinner"/> Chargement...
            </div>
          ):(
            <div className="table-wrap">
              <div className="table-header">
                <span className="table-title">
                  AMDEC Processus — {selectedPP.nom_produit}
                  {showEval&&<span style={{fontSize:11,fontWeight:400,marginLeft:8,color:"#d35400"}}>+ Agent 3</span>}
                  {showAction&&<span style={{fontSize:11,fontWeight:400,marginLeft:4,color:"#1e8449"}}>+ Agent 4</span>}
                </span>
              </div>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      {["N","Opération","Mode défaillance","Type","Catég.","CTQ","Effets","Causes 6M"].map(h=>(
                        <th key={h} style={{background:"#1a2e4a",color:"white",fontSize:10,whiteSpace:"nowrap"}}>{h}</th>
                      ))}
                      <th style={{background:"#1a2e4a",color:"white",fontSize:10,textAlign:"center"}}>
                        {produitCfg?.parametres?.[0]?.nom_court||"F"}
                      </th>
                      <th style={{background:"#1a2e4a",color:"white",fontSize:10,textAlign:"center"}}>
                        {produitCfg?.parametres?.[1]?.nom_court||"G"}
                      </th>
                      <th style={{background:"#243554",color:"white",fontSize:10,textAlign:"center",fontWeight:700}}>
                        C={produitCfg?.formule||"F*G"}
                      </th>
                      <th style={{background:"#1a2e4a",color:"white",fontSize:10}}>Niveau</th>
                      {showEval&&(
                        <>
                          <th style={{background:"#1a2e4a",color:"white",fontSize:10,textAlign:"center",borderLeft:"2px solid #d35400"}}>Brut</th>
                          <th style={{background:"#1a2e4a",color:"white",fontSize:10,textAlign:"center"}}>Résid.</th>
                          <th style={{background:"#1a2e4a",color:"white",fontSize:10}}>Statut priorité</th>
                        </>
                      )}
                      {showAction&&(
                        <>
                          <th style={{background:"#1a2e4a",color:"white",fontSize:10,borderLeft:"2px solid #1e8449"}}>Action A4</th>
                          <th style={{background:"#1a2e4a",color:"white",fontSize:10}}>Type</th>
                          <th style={{background:"#1a2e4a",color:"white",fontSize:10}}>Resp.</th>
                          <th style={{background:"#1a2e4a",color:"white",fontSize:10,textAlign:"center"}}>Avanc.</th>
                        </>
                      )}
                      <th style={{background:"#1a2e4a",color:"white",fontSize:10,textAlign:"center"}}>F'</th>
                      <th style={{background:"#1a2e4a",color:"white",fontSize:10,textAlign:"center"}}>G'</th>
                      <th style={{background:"#1a2e4a",color:"white",fontSize:10,textAlign:"center"}}>C'</th>
                      <th style={{background:"#1a2e4a",color:"white",fontSize:10}}>Validation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.length===0?(
                      <tr><td colSpan={24} className="no-data">
                        {modes.length===0?"Lancez l'Agent 2 pour ce produit":"Aucun résultat avec ces filtres"}
                      </td></tr>
                    ):filtered.map((l,i)=>{
                      let ep="",ec="";
                      try{const ef=JSON.parse(l.effets||"{}");ep=ef.produit||"";ec=ef.client||"";}catch{}
                      const causes=[
                        l.cause_machine&&`Machine: ${l.cause_machine.slice(0,25)}`,
                        l.cause_methode&&`Méth: ${l.cause_methode.slice(0,25)}`,
                        l.cause_main_oeuvre&&`MO: ${l.cause_main_oeuvre.slice(0,25)}`,
                      ].filter(Boolean);
                      const isExp = expanded===l.id;
                      const niv = l.niveau_criticite;
                      let acs=[];try{acs=JSON.parse(l.actions_correctives||"[]");}catch{}

                      return(
                        <React.Fragment key={l.id||i}>
                          <tr
                            onClick={()=>handleRowClick(l)}
                            title="Clic simple : détail | Double-clic : fiche AMDEC complète"
                            style={{cursor:"pointer",background:isExp?"#f0f4ff":(i%2===0?"white":"#fafbfc")}}>
                            <td style={{color:"#7f8c8d",fontFamily:"monospace",fontSize:11,textAlign:"center"}}>{i+1}</td>
                            <td style={{maxWidth:120}}><small><strong style={{color:"#1a2e3b"}}>{l.operation}</strong></small></td>
                            <td style={{maxWidth:160}}><small style={{color:"#1a2e3b"}}>{l.mode_defaillance}</small></td>
                            <td><span className="badge badge-blue" style={{fontSize:9}}>{l.type_defaillance||"—"}</span></td>
                            <td>
                              <span className={`badge ${l.categorie_defaillance==="Critique"?"badge-red":l.categorie_defaillance==="Majeure"?"badge-orange":"badge-gray"}`}
                                style={{fontSize:9}}>{l.categorie_defaillance||"—"}</span>
                            </td>
                            <td><small style={{color:"#1a5276"}}>{l.ctq||"—"}</small></td>
                            <td style={{maxWidth:130}}>
                              <small>
                                {ep&&<div style={{color:"#1a2e3b"}}>{ep.slice(0,40)}</div>}
                                {ec&&<div style={{color:"#555"}}>{ec.slice(0,40)}</div>}
                              </small>
                            </td>
                            <td style={{maxWidth:140}}>
                              <small style={{color:"#1a2e3b"}}>
                                {causes.slice(0,2).map((c,j)=><div key={j}>- {c}</div>)}
                              </small>
                            </td>
                            <td style={{textAlign:"center",fontWeight:700,color:"#1a2e3b"}}>{l.frequence||"—"}</td>
                            <td style={{textAlign:"center",fontWeight:700,color:"#1a2e3b"}}>{l.gravite||"—"}</td>
                            <td style={{textAlign:"center",fontWeight:700,color:nC(niv,colorsMap),background:nB(niv,colorsMap)}}>
                              {l.criticite||"—"}
                            </td>
                            <td>
                              <span style={{padding:"2px 5px",borderRadius:3,fontSize:9,fontWeight:600,
                                background:nB(niv,colorsMap),color:nC(niv,colorsMap)}}>
                                {niv||"—"}
                              </span>
                            </td>
                            {showEval&&(
                              <>
                                <td style={{textAlign:"center",fontWeight:700,
                                  color:l.eval?nC(l.eval.niveau_risque_brut,colorsMap):"#aaa"}}>
                                  {l.eval?.risque_brut??"-"}
                                </td>
                                <td style={{textAlign:"center",fontWeight:700,
                                  color:l.eval?nC(l.eval.niveau_risque_residuel,colorsMap):"#aaa"}}>
                                  {l.eval?.risque_residuel??"-"}
                                </td>
                                <td>
                                  {l.eval?.statut_priorite?(
                                    <span style={{padding:"2px 5px",borderRadius:3,fontSize:9,fontWeight:600,
                                      background:(STATUT_COLOR[l.eval.statut_priorite]||"#666")+"22",
                                      color:STATUT_COLOR[l.eval.statut_priorite]||"#666"}}>
                                      {statutLabel(l.eval.statut_priorite)}
                                    </span>
                                  ):<span style={{color:"#aaa",fontSize:10}}>—</span>}
                                </td>
                              </>
                            )}
                            {showAction&&(
                              <>
                                <td style={{maxWidth:140}}>
                                  <small style={{color:"#1a2e3b"}}>{l.action?.description_action?.slice(0,45)||"—"}</small>
                                </td>
                                <td>
                                  {l.action?.type_action&&(
                                    <span className={`badge ${l.action.type_action==="Preventive"||l.action.type_action==="Préventive"?"badge-green":l.action.type_action==="Corrective"?"badge-orange":"badge-blue"}`}
                                      style={{fontSize:9}}>{l.action.type_action}</span>
                                  )}
                                </td>
                                <td><small style={{color:"#1a2e3b"}}>{l.action?.responsable||"—"}</small></td>
                                <td style={{textAlign:"center"}}>
                                  {l.action?(
                                    <div style={{display:"flex",alignItems:"center",gap:4,minWidth:55}}>
                                      <div style={{flex:1,height:5,background:"var(--border)",borderRadius:3}}>
                                        <div style={{height:"100%",width:`${l.action.avancement||0}%`,
                                          background:(l.action.avancement||0)>=100?"#27ae60":"#2471a3",borderRadius:3}}/>
                                      </div>
                                      <span style={{fontSize:9,fontWeight:600}}>{l.action.avancement||0}%</span>
                                    </div>
                                  ):"—"}
                                </td>
                              </>
                            )}
                            <td style={{textAlign:"center",color:"#1a2e3b"}}>{l.frequence_residuelle||"—"}</td>
                            <td style={{textAlign:"center",color:"#1a2e3b"}}>{l.gravite_residuelle||"—"}</td>
                            <td style={{textAlign:"center",fontWeight:700,color:"#1a2e3b"}}>{l.criticite_residuelle||"—"}</td>
                            <td onClick={e=>e.stopPropagation()}>
                              {l.statut_validation==="valide"?(
                                <span className="badge badge-green" style={{fontSize:9}}>Validé</span>
                              ):(
                                <button className="btn btn-sm"
                                  style={{background:"#fef9e7",color:"#b7950b",border:"1px solid #f1c40f",padding:"2px 6px",fontSize:9}}
                                  onClick={()=>validerMode(l.id)}>À valider</button>
                              )}
                            </td>
                          </tr>

                          {/* Détail étendu (clic simple) */}
                          {isExp&&(
                            <tr>
                              <td colSpan={24} style={{background:"#f0f4ff",padding:14}}>
                                <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr",gap:14,fontSize:12}}>
                                  <div>
                                    <div style={{fontWeight:600,marginBottom:6,color:"#1a2e3b"}}>Causes 6M complètes</div>
                                    {[["Main d'oeuvre",l.cause_main_oeuvre],["Machine",l.cause_machine],
                                      ["Méthode",l.cause_methode],["Matière",l.cause_matiere],
                                      ["Milieu",l.cause_milieu],["Mesure",l.cause_mesure]
                                    ].filter(([,v])=>v).map(([label,val])=>(
                                      <div key={label} style={{marginBottom:4,padding:"3px 6px",background:"white",
                                        borderRadius:3,border:"0.5px solid var(--border)",color:"#1a2e3b"}}>
                                        <strong>{label}:</strong> {val}
                                      </div>
                                    ))}
                                  </div>
                                  <div>
                                    <div style={{fontWeight:600,marginBottom:6,color:"#1a2e3b"}}>Effets + Evaluation A3</div>
                                    {[["Produit",ep],["Client",ec]].filter(([,v])=>v).map(([label,val])=>(
                                      <div key={label} style={{marginBottom:4,padding:"3px 6px",background:"white",
                                        borderRadius:3,border:"0.5px solid var(--border)",color:"#1a2e3b"}}>
                                        <strong>{label}:</strong> {val}
                                      </div>
                                    ))}
                                    {l.eval&&(
                                      <div style={{marginTop:6,padding:"5px 8px",background:"#fff3cd",borderRadius:4,fontSize:11,color:"#7d6608"}}>
                                        <strong>Justification A3:</strong> {l.eval.justification_priorite}
                                      </div>
                                    )}
                                    {l.eval&&(
                                      <div style={{marginTop:4,fontSize:11,color:"#1a2e3b"}}>
                                        <strong>Méthode:</strong> {l.eval.methode_calcul} |{" "}
                                        <strong>Brut:</strong> <span style={{color:nC(l.eval.niveau_risque_brut,colorsMap),fontWeight:700}}>{l.eval.risque_brut}</span>{" → "}
                                        <strong>Résid.:</strong> <span style={{color:nC(l.eval.niveau_risque_residuel,colorsMap),fontWeight:700}}>{l.eval.risque_residuel}</span>
                                      </div>
                                    )}
                                  </div>
                                  <div>
                                    <div style={{fontWeight:600,marginBottom:6,color:"#1a2e3b"}}>Contrôles + Plan A4</div>
                                    {l.controles_detection&&(
                                      <div style={{marginBottom:4,padding:"3px 6px",background:"white",borderRadius:3,
                                        border:"0.5px solid var(--border)",color:"#1a2e3b"}}>
                                        <strong>Détection:</strong> {l.controles_detection}
                                      </div>
                                    )}
                                    {acs.slice(0,3).map((a,j)=>(
                                      <div key={j} style={{marginBottom:3,padding:"3px 6px",background:"#d5f5e3",borderRadius:3,color:"#1e8449"}}>
                                        - {a}
                                      </div>
                                    ))}
                                    {l.action&&(
                                      <div style={{marginTop:6,padding:"6px 8px",background:"#d6eaf8",borderRadius:4,fontSize:11,color:"#1a5276"}}>
                                        <strong>Plan A4:</strong> {l.action.description_action}<br/>
                                        <strong>Resp.:</strong> {l.action.responsable} | <strong>Échéance:</strong> {l.action.echeance}<br/>
                                        <strong>Statut:</strong> {l.action.statut} ({l.action.avancement}%)
                                        {l.action.risque_residuel_apres&&(
                                          <><br/><strong>Risque après action:</strong>{" "}
                                          <span style={{color:nC(l.action.niveau_apres_action,colorsMap),fontWeight:700}}>
                                            {l.action.risque_residuel_apres} ({l.action.niveau_apres_action})
                                          </span></>
                                        )}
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
          )}
        </>
      )}

      {/* Fiche AMDEC Modal (double-clic) */}
      {showFiche&&(
        <FicheModal
          lignes={lignes}
          produit={selectedPP}
          config={produitCfg}
          colorsMap={colorsMap}
          onClose={()=>setShowFiche(false)}
          onExportXLSX={exportXLSX}
          onExportPDF={exportPDF}
          onEmail={sendEmail}
          sendingEmail={sendingEmail}
        />
      )}
    </div>
  );
}
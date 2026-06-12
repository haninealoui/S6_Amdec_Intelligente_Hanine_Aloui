import React, { useState, useEffect, useCallback, useMemo } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

// ── Couleurs depuis config produit (dynamiques) ou fallback standard
function buildColorsMap(niveaux) {
  const fallback = {
    Rouge:  { text:"#c0392b", bg:"#fde8e8" },
    Orange: { text:"#d35400", bg:"#fdebd0" },
    Jaune:  { text:"#b7950b", bg:"#fef9e7" },
    Vert:   { text:"#1e8449", bg:"#e8f8f0" },
  };
  if (!niveaux || !niveaux.length) return fallback;
  const palette   = ["#c0392b","#d35400","#b7950b","#1e8449","#2471a3","#6c3483"];
  const bgPalette = ["#fde8e8","#fdebd0","#fef9e7","#e8f8f0","#eaf2fb","#f5eef8"];
  const sorted    = [...niveaux].sort((a,b)=>(b.seuil_min||0)-(a.seuil_min||0));
  const m = {...fallback};
  sorted.forEach((n,i)=>{
    m[n.label] = {
      text: n.couleur || palette[i%palette.length],
      bg:   n.bg      || bgPalette[i%bgPalette.length],
    };
  });
  return m;
}

function getNivFromScore(score, niveaux, fallbackFormule) {
  const v = parseInt(score)||0;
  if (niveaux && niveaux.length) {
    const sorted = [...niveaux].sort((a,b)=>(b.seuil_min||0)-(a.seuil_min||0));
    return sorted.find(n=>v>=(n.seuil_min||0))?.label || sorted[sorted.length-1]?.label || "Vert";
  }
  // Fallback selon formule (F*G*D a des seuils différents)
  if (fallbackFormule==="F*G*D") {
    if(v>200) return "Rouge"; if(v>100) return "Orange"; if(v>50) return "Jaune"; return "Vert";
  }
  if(v>50) return "Rouge"; if(v>30) return "Orange"; if(v>15) return "Jaune"; return "Vert";
}

// Statuts Agent 3
const STATUT_LABELS = {
  "A_traiter_immediatement":"À traiter immédiatement",
  "A_traiter_planifie":"À traiter planifié",
  "A_surveiller":"À surveiller","Acceptable":"Acceptable",
  "À traiter immédiatement":"À traiter immédiatement",
  "À traiter planifié":"À traiter planifié",
  "À surveiller":"À surveiller",
};
function isStatut(e, type) {
  const s = e?.statut_priorite||"";
  if(type==="immediat") return s.includes("immediat")||s.includes("immédiat");
  if(type==="planifie")  return s.includes("planifie")||s.includes("planifié");
  if(type==="surveiller") return s.includes("surveiller");
  if(type==="acceptable") return s.startsWith("Acceptable");
  return false;
}

function MiniBar({ label, value, max, color, sublabel }) {
  const pct = max > 0 ? Math.round((value/max)*100) : 0;
  return (
    <div style={{marginBottom:7}}>
      <div style={{display:"flex",justifyContent:"space-between",fontSize:11,marginBottom:2}}>
        <span style={{color:"#1a2e3b"}}>{label}</span>
        <div style={{textAlign:"right"}}>
          <span style={{fontWeight:600,color}}>{value}</span>
          {sublabel&&<span style={{fontSize:9,color:"#aaa",marginLeft:4}}>{sublabel}</span>}
        </div>
      </div>
      <div style={{height:5,background:"#e8ecf0",borderRadius:4}}>
        <div style={{height:"100%",width:`${pct}%`,background:color,borderRadius:4,transition:"width 0.5s"}}/>
      </div>
    </div>
  );
}

function Donut({ data, size=100, center=null }) {
  const total = data.reduce((s,d)=>s+d.value,0);
  if (!total) return (
    <div style={{width:size,height:size,borderRadius:"50%",background:"#e8ecf0",
      display:"flex",alignItems:"center",justifyContent:"center",fontSize:11,color:"#aaa"}}>
      —
    </div>
  );
  let offset=0;
  const r=38,cx=50,cy=50,circ=2*Math.PI*r;
  return (
    <svg width={size} height={size} viewBox="0 0 100 100">
      {data.map((d,i)=>{
        const pct=d.value/total, dash=pct*circ, gap=circ-dash;
        const el=<circle key={i} cx={cx} cy={cy} r={r} fill="none" stroke={d.color}
          strokeWidth={18} strokeDasharray={`${dash} ${gap}`}
          strokeDashoffset={-offset*circ}
          style={{transform:"rotate(-90deg)",transformOrigin:"50% 50%"}}/>;
        offset+=pct; return el;
      })}
      <circle cx={cx} cy={cy} r={29} fill="white"/>
      <text x={cx} y={center?cy-4:cy+1} textAnchor="middle" dominantBaseline="middle"
        fontSize={center?11:14} fontWeight={700} fill="#1a2e3b">{total}</text>
      {center&&<text x={cx} y={cy+9} textAnchor="middle" fontSize={8} fill="#7f8c9a">{center}</text>}
    </svg>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
export default function Dashboard({ onNavigate, globalPPId, onGlobalPPChange }) {
  const [modeles,  setModeles]  = useState([]);
  const [modes,    setModes]    = useState([]);
  const [evals,    setEvals]    = useState([]);
  const [actions,  setActions]  = useState([]);
  const [loading,  setLoading]  = useState(true);
  const [selPPId,  setSelPPId]  = useState("");
  const [produitCfgs, setProduitCfgs] = useState({}); // {ppId: config}

  // Charger toutes les données
  const charger = useCallback(async () => {
    setLoading(true);
    try {
      const [m, md, ev, acts] = await Promise.all([
        fetch(`${API}/api/agent1/`).then(r=>r.json()).catch(()=>[]),
        fetch(`${API}/api/agent2/`).then(r=>r.json()).catch(()=>[]),
        fetch(`${API}/api/agent3/`).then(r=>r.json()).catch(()=>[]),
        fetch(`${API}/api/agent4/`).then(r=>r.json()).catch(()=>[]),
      ]);
      setModeles(Array.isArray(m)?m:[]);
      setModes(Array.isArray(md)?md:[]);
      setEvals(Array.isArray(ev)?ev:[]);
      setActions(Array.isArray(acts)?acts:[]);
    } catch {}
    setLoading(false);
  }, []);

  useEffect(()=>{ charger(); },[charger]);

  // Sync avec globalPPId (depuis autres agents)
  useEffect(()=>{
    if(globalPPId && String(globalPPId)!==selPPId) setSelPPId(String(globalPPId));
  },[globalPPId]); // eslint-disable-line

  // Charger config d'un produit
  const chargerConfig = useCallback(async (ppId)=>{
    if(!ppId||produitCfgs[ppId]) return;
    try{
      const r = await fetch(`${API}/api/agent3/config/${ppId}`);
      if(r.ok){const d=await r.json();if(d?.config) setProduitCfgs(p=>({...p,[ppId]:d.config}));}
    }catch{}
  },[produitCfgs]);

  useEffect(()=>{
    if(selPPId) chargerConfig(selPPId);
  },[selPPId,chargerConfig]);

  // Config produit sélectionné
  const selPP     = modeles.find(m=>String(m.id)===selPPId)||null;
  const config    = selPPId ? (produitCfgs[selPPId]||null) : null;
  const niveaux   = config?.niveaux_criticite||[];
  const params    = config?.parametres||[];
  const formule   = config?.formule||"F*G";
  const colorsMap = useMemo(()=>buildColorsMap(niveaux),[niveaux]);

  // Helpers couleur dynamiques
  const cText = (lbl) => (colorsMap[lbl]||{text:"#555"}).text;
  const cBg   = (lbl) => (colorsMap[lbl]||{bg:"#f5f5f5"}).bg;
  const cFromScore = (v) => getNivFromScore(v, niveaux, formule);

  // Filtrage données par produit
  const mF = selPPId ? modes.filter(m=>String(m.produit_process_id)===selPPId)   : modes;
  const eF = selPPId ? evals.filter(e=>String(e.produit_process_id)===selPPId)   : evals;
  const aF = selPPId ? actions.filter(a=>String(a.produit_process_id)===selPPId) : actions;

  // ── Métriques Agent 2 — niveaux depuis config produit
  const niveauCounts = useMemo(()=>{
    const counts = {};
    mF.forEach(m=>{ const n=m.niveau_criticite||""; counts[n]=(counts[n]||0)+1; });
    return counts;
  },[mF]);

  const critMax  = mF.length ? Math.max(...mF.map(m=>m.criticite||0)) : 0;
  const critMoy  = mF.length ? Math.round(mF.reduce((s,m)=>s+(m.criticite||0),0)/mF.length) : 0;

  // ── Métriques Agent 3
  const nbImm  = eF.filter(e=>isStatut(e,"immediat")).length;
  const nbPlan = eF.filter(e=>isStatut(e,"planifie")).length;
  const nbSurv = eF.filter(e=>isStatut(e,"surveiller")).length;
  const nbAcc  = eF.filter(e=>isStatut(e,"acceptable")).length;
  const rMax   = eF.length ? Math.max(...eF.map(e=>e.risque_residuel||0)) : 0;
  const rMoy   = eF.length ? Math.round(eF.reduce((s,e)=>s+(e.risque_residuel||0),0)/eF.length) : 0;

  // ── Métriques Agent 4
  const now       = new Date();
  const nbAttente = aF.filter(a=>a.statut==="En attente").length;
  const nbCours   = aF.filter(a=>a.statut==="En cours").length;
  const nbReal    = aF.filter(a=>["Réalisée","Vérifiée","Clôturée"].includes(a.statut)).length;
  const nbRetard  = aF.filter(a=>a.echeance&&new Date(a.echeance)<now&&!["Clôturée","Vérifiée"].includes(a.statut)).length;
  const avgAvancement = aF.length ? Math.round(aF.reduce((s,a)=>s+(a.avancement||0),0)/aF.length) : 0;

  // Réduction risque moyenne A4
  const rMoyApres = aF.length
    ? Math.round(aF.reduce((s,a)=>s+(a.risque_residuel_apres||0),0)/aF.filter(a=>a.risque_residuel_apres).length||0)
    : 0;

  const topRisques = [...eF].sort((a,b)=>(b.risque_residuel||0)-(a.risque_residuel||0)).slice(0,5);
  const topActions = [...aF].sort((a,b)=>(a.priorite||2)-(b.priorite||2)).slice(0,5);

  // Niveaux criticité triés depuis config (ou fallback)
  const niveauxAffiches = niveaux.length > 0
    ? [...niveaux].sort((a,b)=>(b.seuil_min||0)-(a.seuil_min||0))
    : [{label:"Rouge",seuil_min:51},{label:"Orange",seuil_min:31},{label:"Jaune",seuil_min:16},{label:"Vert",seuil_min:0}];

  // Noms paramètres depuis config
  const nomP0 = params[0]?.nom_court||"F";
  const nomP1 = params[1]?.nom_court||"G";

  if (loading) return (
    <div style={{padding:40,color:"var(--text-light)",textAlign:"center"}}>
      <span className="spinner"/> Chargement...
    </div>
  );

  if (modeles.length===0) return (
    <div>
      <div className="page-title">Vue d'ensemble — AMDEC Intelligente</div>
      <div className="panel" style={{textAlign:"center",padding:48}}>
        <div style={{fontSize:15,fontWeight:600,marginBottom:8,color:"#1a2e3b"}}>Bienvenue sur AMDEC Intelligente</div>
        <div style={{fontSize:13,color:"var(--text-light)",marginBottom:20}}>
          Commencez par modéliser un produit avec l'Agent 1
        </div>
        <button className="btn btn-primary" onClick={()=>onNavigate&&onNavigate("agent1")}>
          Lancer l'Agent 1
        </button>
      </div>
    </div>
  );

  const isGlobal = !selPPId;

  return (
    <div>
      <div className="page-title">Vue d'ensemble — AMDEC Intelligente</div>

      {/* ── Sélecteur produit + infos config */}
      <div className="panel" style={{marginBottom:14,padding:"10px 16px"}}>
        <div style={{display:"flex",gap:12,alignItems:"center",flexWrap:"wrap"}}>
          <div className="form-group" style={{marginBottom:0,flex:1,minWidth:260}}>
            <label style={{fontSize:11}}>Filtre produit</label>
            <select value={selPPId}
              onChange={e=>{
                setSelPPId(e.target.value);
                if(onGlobalPPChange&&e.target.value) onGlobalPPChange(e.target.value);
                if(e.target.value) chargerConfig(e.target.value);
              }}>
              <option value="">Vue générale — tous les produits ({modeles.length})</option>
              {modeles.map((m,i)=>(
                <option key={m.id} value={String(m.id)}>
                  Produit {m.numero_affichage||(i+1)} — {m.nom_produit}{m.famille?` (${m.famille})`:""}
                </option>
              ))}
            </select>
          </div>

          {/* Config produit sélectionné */}
          {selPP && config && (
            <div style={{fontSize:11,display:"flex",gap:12,flexWrap:"wrap",alignItems:"center"}}>
              <span style={{fontFamily:"monospace",fontWeight:700,color:"var(--primary)",
                background:"#eaf2fb",padding:"3px 8px",borderRadius:4}}>
                C = {formule}
              </span>
              <span style={{color:"var(--text-light)"}}>
                {params.map(p=>`${p.nom_court}(${p.min}-${p.max})`).join(" · ")}
              </span>
              <span style={{display:"flex",gap:5}}>
                {niveauxAffiches.map((n,i)=>(
                  <span key={i} style={{padding:"1px 6px",borderRadius:3,fontSize:10,fontWeight:600,
                    background:cBg(n.label),color:cText(n.label),border:`1px solid ${cText(n.label)}`}}>
                    {n.label}
                  </span>
                ))}
              </span>
            </div>
          )}
          {selPP && !config && (
            <span style={{fontSize:11,color:"#b7950b",background:"#fef9e7",padding:"3px 8px",borderRadius:4}}>
              Config AMDEC non définie — configurer dans Agent 1
            </span>
          )}

          <button className="btn btn-outline btn-sm" onClick={charger} style={{whiteSpace:"nowrap"}}>
            Actualiser
          </button>
        </div>
      </div>

      {/* ── Alerte critique */}
      {nbImm > 0 && (
        <div style={{marginBottom:12,padding:"8px 14px",background:"#fde8e8",borderRadius:5,
          fontSize:12,color:"#c0392b",fontWeight:600,borderLeft:"4px solid #c0392b"}}>
          {nbImm} mode(s) à traiter immédiatement — {
            eF.filter(e=>isStatut(e,"immediat")).slice(0,3)
              .map(e=>e.mode_defaillance?.slice(0,35)).join(" | ")
          }
          {nbImm>3&&` +${nbImm-3} autres`}
        </div>
      )}

      {/* ── KPI 4 agents */}
      <div style={{display:"grid",gridTemplateColumns:"repeat(4,1fr)",gap:12,marginBottom:14}}>
        {[
          {label:"Produits modélisés",  value: isGlobal?modeles.length:1, sub:"Agent 1",   nav:"agent1",  color:"blue"},
          {label:"Modes de défaillance",value: mF.length,                  sub:`Agent 2${selPP?" — "+selPP.nom_produit.slice(0,20):""}`, nav:"agent2", color:"orange"},
          {label:"Évaluations risques", value: eF.length,                  sub:`Agent 3${rMoy>0?` | Moy. résid. ${rMoy}`:""}`, nav:"agent3", color:"red"},
          {label:"Actions planifiées",  value: aF.length,                  sub:`Agent 4${avgAvancement>0?` | Avanc. ${avgAvancement}%`:""}`, nav:"agent4", color:"green"},
        ].map(({label,value,sub,nav,color})=>(
          <div key={label} className="card" style={{cursor:"pointer"}} onClick={()=>onNavigate&&onNavigate(nav)}>
            <div className="card-label">{label}</div>
            <div className={`card-value ${color}`}>{value}</div>
            <div style={{fontSize:10,color:"var(--text-light)",marginTop:3}}>{sub}</div>
          </div>
        ))}
      </div>

      {/* ── 3 panneaux principaux */}
      <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr",gap:12,marginBottom:14}}>

        {/* Agent 2 — Distribution criticité par niveaux config */}
        <div className="panel">
          <div className="panel-title">
            Criticité A2 — Distribution
            {selPP&&<span style={{fontSize:10,fontWeight:400,marginLeft:6,fontFamily:"monospace",
              color:"var(--primary)"}}>C={formule}</span>}
          </div>
          {mF.length===0
            ? <div style={{color:"var(--text-light)",fontSize:12,marginTop:8}}>Lancez l'Agent 2</div>
            : <>
              <div style={{display:"flex",alignItems:"center",gap:16}}>
                <Donut size={96} data={niveauxAffiches.map(n=>({
                  value: niveauCounts[n.label]||0,
                  color: cText(n.label),
                }))} center="modes"/>
                <div style={{flex:1}}>
                  {niveauxAffiches.map(n=>(
                    <MiniBar key={n.label} label={`${n.label} (>${n.seuil_min})`}
                      value={niveauCounts[n.label]||0} max={mF.length}
                      color={cText(n.label)}/>
                  ))}
                </div>
              </div>
              <div style={{marginTop:8,fontSize:11,display:"flex",gap:12}}>
                <span style={{color:"var(--text-light)"}}>
                  Max: <strong style={{color:cText(cFromScore(critMax))}}>{critMax}</strong>
                </span>
                <span style={{color:"var(--text-light)"}}>
                  Moy: <strong style={{color:cText(cFromScore(critMoy))}}>{critMoy}</strong>
                </span>
                {selPP&&params.length>0&&(
                  <span style={{color:"var(--text-light)"}}>
                    {nomP0}/{nomP1} · {formule}
                  </span>
                )}
              </div>
            </>
          }
        </div>

        {/* Agent 3 — Priorités risques résiduels */}
        <div className="panel">
          <div className="panel-title">Risques Résiduels A3 — Priorités</div>
          {eF.length===0
            ? <div style={{color:"var(--text-light)",fontSize:12,marginTop:8}}>Lancez l'Agent 3</div>
            : <>
              <div style={{display:"flex",alignItems:"center",gap:16}}>
                <Donut size={96} data={[
                  {value:nbImm, color:cText("Rouge")},
                  {value:nbPlan,color:cText("Orange")},
                  {value:nbSurv,color:cText("Jaune")},
                  {value:nbAcc, color:cText("Vert")},
                ]} center="défauts"/>
                <div style={{flex:1}}>
                  {[
                    ["Traiter immédiatement",nbImm, cText("Rouge")],
                    ["Traiter planifié",     nbPlan,cText("Orange")],
                    ["Sous surveillance",    nbSurv,cText("Jaune")],
                    ["Acceptable",           nbAcc, cText("Vert")],
                  ].map(([l,v,c])=>(
                    <MiniBar key={l} label={l} value={v} max={eF.length} color={c}/>
                  ))}
                </div>
              </div>
              <div style={{marginTop:8,fontSize:11,display:"flex",gap:12}}>
                <span style={{color:"var(--text-light)"}}>
                  Résiduel max: <strong style={{color:cText(cFromScore(rMax))}}>{rMax}</strong>
                </span>
                <span style={{color:"var(--text-light)"}}>
                  Moy: <strong style={{color:cText(cFromScore(rMoy))}}>{rMoy}</strong>
                </span>
              </div>
            </>
          }
        </div>

        {/* Agent 4 — Avancement plan d'actions */}
        <div className="panel">
          <div className="panel-title">Plan d'Actions A4 — Avancement</div>
          {aF.length===0
            ? <div style={{color:"var(--text-light)",fontSize:12,marginTop:8}}>Lancez l'Agent 4</div>
            : <>
              {/* Barre avancement global */}
              <div style={{marginBottom:10}}>
                <div style={{display:"flex",justifyContent:"space-between",fontSize:11,marginBottom:3}}>
                  <span style={{color:"var(--text-light)"}}>Avancement global</span>
                  <strong style={{color:"#2471a3"}}>{avgAvancement}%</strong>
                </div>
                <div style={{height:8,background:"#e8ecf0",borderRadius:4}}>
                  <div style={{height:"100%",width:`${avgAvancement}%`,
                    background:avgAvancement>=100?"#27ae60":"#2471a3",
                    borderRadius:4,transition:"width 0.5s"}}/>
                </div>
              </div>
              {/* Réduction risque */}
              {rMoy>0&&rMoyApres>0&&(
                <div style={{marginBottom:10,padding:"5px 8px",background:"#e8f8f0",
                  borderRadius:4,fontSize:11,display:"flex",justifyContent:"space-between"}}>
                  <span>Réduction risque</span>
                  <span>
                    <strong style={{color:cText(cFromScore(rMoy))}}>{rMoy}</strong>
                    {" → "}
                    <strong style={{color:cText(cFromScore(rMoyApres))}}>{rMoyApres}</strong>
                    <strong style={{color:"#1e8449",marginLeft:6}}>
                      -{Math.round((1-rMoyApres/rMoy)*100)}%
                    </strong>
                  </span>
                </div>
              )}
              {/* Statuts */}
              <div style={{display:"flex",gap:8,fontSize:11,marginBottom:8,flexWrap:"wrap"}}>
                {[["En attente",nbAttente,"#7f8c9a"],["En cours",nbCours,"#2471a3"],
                  ["Réalisées",nbReal,"#1e8449"]].map(([l,v,c])=>(
                  <span key={l} style={{color:c}}><strong>{v}</strong> {l}</span>
                ))}
              </div>
              {nbRetard>0&&(
                <div style={{padding:"4px 8px",background:"#fde8e8",borderRadius:4,
                  fontSize:11,color:"#c0392b",fontWeight:600,marginBottom:6}}>
                  {nbRetard} action(s) en retard
                </div>
              )}
              {/* Types */}
              {[
                ["Préventives",aF.filter(a=>a.type_action==="Preventive"||a.type_action==="Préventive").length,"#1e8449"],
                ["Correctives",aF.filter(a=>a.type_action==="Corrective").length,"#d35400"],
                ["Détection",  aF.filter(a=>a.type_action==="Detection"||a.type_action==="Détection").length,"#2471a3"],
              ].map(([l,v,c])=>(
                <MiniBar key={l} label={l} value={v} max={aF.length} color={c}/>
              ))}
            </>
          }
        </div>
      </div>

      {/* ── Top risques + top actions */}
      <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:12,marginBottom:14}}>

        {/* Top 5 risques résiduels */}
        <div className="panel">
          <div className="panel-title" style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}>
            <span>Top 5 Risques Résiduels{selPP&&<span style={{fontWeight:400,fontSize:11,marginLeft:6}}>— {selPP.nom_produit.slice(0,25)}</span>}</span>
            <button className="btn btn-outline btn-sm" onClick={()=>onNavigate&&onNavigate("agent3")} style={{fontSize:10}}>
              Voir tout
            </button>
          </div>
          {topRisques.length===0
            ? <div style={{color:"var(--text-light)",fontSize:12,marginTop:8}}>Lancez l'Agent 3</div>
            : <div style={{display:"flex",flexDirection:"column",gap:5,marginTop:8}}>
              {topRisques.map((e,i)=>{
                const niv = e.niveau_risque_residuel||cFromScore(e.risque_residuel);
                return(
                  <div key={e.id||i} style={{display:"flex",alignItems:"center",gap:8,
                    padding:"6px 8px",background:"var(--bg)",borderRadius:5}}>
                    <span style={{width:18,height:18,borderRadius:"50%",background:cBg(niv),
                      color:cText(niv),fontSize:10,fontWeight:700,display:"flex",
                      alignItems:"center",justifyContent:"center",flexShrink:0}}>{i+1}</span>
                    <div style={{flex:1,minWidth:0}}>
                      <div style={{fontSize:11,fontWeight:600,color:"#1a2e3b",
                        whiteSpace:"nowrap",overflow:"hidden",textOverflow:"ellipsis"}}>
                        {e.mode_defaillance}
                      </div>
                      <div style={{fontSize:10,color:"var(--text-light)"}}>{e.operation}</div>
                    </div>
                    <div style={{textAlign:"right",flexShrink:0}}>
                      <div style={{fontWeight:700,fontSize:13,color:cText(niv)}}>{e.risque_residuel}</div>
                      <div style={{fontSize:9,color:"var(--text-light)"}}>
                        {STATUT_LABELS[e.statut_priorite]||e.statut_priorite||""}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          }
        </div>

        {/* Top 5 actions prioritaires */}
        <div className="panel">
          <div className="panel-title" style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}>
            <span>Actions Prioritaires{selPP&&<span style={{fontWeight:400,fontSize:11,marginLeft:6}}>— {selPP.nom_produit.slice(0,25)}</span>}</span>
            <button className="btn btn-outline btn-sm" onClick={()=>onNavigate&&onNavigate("agent4")} style={{fontSize:10}}>
              Voir tout
            </button>
          </div>
          {topActions.length===0
            ? <div style={{color:"var(--text-light)",fontSize:12,marginTop:8}}>Lancez l'Agent 4</div>
            : <div style={{display:"flex",flexDirection:"column",gap:5,marginTop:8}}>
              {topActions.map((a,i)=>{
                const retard=a.echeance&&new Date(a.echeance)<now&&!["Clôturée","Vérifiée"].includes(a.statut);
                const typeCol=a.type_action==="Preventive"||a.type_action==="Préventive"?"#1e8449"
                  :a.type_action==="Corrective"?"#d35400":"#2471a3";
                return(
                  <div key={a.id||i} style={{padding:"6px 8px",background:retard?"#fff8f8":"var(--bg)",
                    borderRadius:5,borderLeft:`3px solid ${typeCol}`}}>
                    <div style={{fontSize:11,fontWeight:600,color:"#1a2e3b",marginBottom:2,
                      overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"}}>
                      {a.description_action}
                    </div>
                    <div style={{display:"flex",justifyContent:"space-between",fontSize:10,marginBottom:3}}>
                      <span style={{color:"var(--text-light)"}}>{a.responsable}</span>
                      <span style={{color:retard?"#c0392b":"var(--text-light)",fontWeight:retard?700:400}}>
                        {a.echeance||"—"}{retard&&" — RETARD"}
                      </span>
                    </div>
                    <div style={{height:4,background:"#e8ecf0",borderRadius:2}}>
                      <div style={{height:"100%",width:`${a.avancement||0}%`,
                        background:(a.avancement||0)>=100?"#1e8449":"#2471a3",borderRadius:2}}/>
                    </div>
                  </div>
                );
              })}
            </div>
          }
        </div>
      </div>

      {/* ── Résumé global multi-produits (vue générale uniquement) */}
      {isGlobal && modeles.length > 1 && (
        <div className="panel">
          <div className="panel-title">Récapitulatif par produit</div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  {["Produit","Famille","Modes A2","Éval. A3","Actions A4",
                    "Critiques imm.","Retards","Avanc. moyen"].map(h=>(
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {modeles.map((pp,i)=>{
                  const mPP = modes.filter(m=>m.produit_process_id===pp.id);
                  const ePP = evals.filter(e=>e.produit_process_id===pp.id);
                  const aPP = actions.filter(a=>a.produit_process_id===pp.id);
                  const nimm = ePP.filter(e=>isStatut(e,"immediat")).length;
                  const nret = aPP.filter(a=>a.echeance&&new Date(a.echeance)<now&&!["Clôturée","Vérifiée"].includes(a.statut)).length;
                  const avgAv = aPP.length ? Math.round(aPP.reduce((s,a)=>s+(a.avancement||0),0)/aPP.length) : 0;
                  return(
                    <tr key={pp.id} style={{cursor:"pointer"}} onClick={()=>{
                      setSelPPId(String(pp.id));
                      if(onGlobalPPChange) onGlobalPPChange(pp.id);
                      chargerConfig(pp.id);
                    }}>
                      <td><strong style={{color:"#1a2e3b"}}>{pp.nom_produit}</strong></td>
                      <td><small style={{color:"var(--text-light)"}}>{pp.famille||"—"}</small></td>
                      <td style={{textAlign:"center",fontWeight:600,color:"#2471a3"}}>{mPP.length}</td>
                      <td style={{textAlign:"center",fontWeight:600,color:"#d35400"}}>{ePP.length}</td>
                      <td style={{textAlign:"center",fontWeight:600,color:"#1e8449"}}>{aPP.length}</td>
                      <td style={{textAlign:"center"}}>
                        {nimm>0
                          ?<span className="badge badge-red">{nimm}</span>
                          :<span style={{color:"#aaa"}}>0</span>}
                      </td>
                      <td style={{textAlign:"center"}}>
                        {nret>0
                          ?<span style={{color:"#c0392b",fontWeight:600}}>{nret}</span>
                          :<span style={{color:"#aaa"}}>0</span>}
                      </td>
                      <td style={{textAlign:"center"}}>
                        {aPP.length>0?(
                          <div style={{display:"flex",alignItems:"center",gap:5,minWidth:70}}>
                            <div style={{flex:1,height:5,background:"#e8ecf0",borderRadius:3}}>
                              <div style={{height:"100%",width:`${avgAv}%`,
                                background:avgAv>=100?"#27ae60":"#2471a3",borderRadius:3}}/>
                            </div>
                            <span style={{fontSize:11,fontWeight:600}}>{avgAv}%</span>
                          </div>
                        ):"—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div style={{fontSize:11,color:"var(--text-light)",marginTop:6}}>
            Cliquez sur un produit pour voir son dashboard détaillé
          </div>
        </div>
      )}
    </div>
  );
}
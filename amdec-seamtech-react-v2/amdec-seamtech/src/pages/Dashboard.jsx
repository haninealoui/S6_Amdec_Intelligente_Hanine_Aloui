import React from "react";
import { getIPRClass, getEtatBadge } from "../utils/amdec";

export default function Dashboard({ stats, amdecRows }) {
  if (!stats) return <div style={{padding:40,color:"var(--text-light)",textAlign:"center"}}>Chargement...</div>;

  const sorted = Object.entries(stats.par_processus || {}).sort((a,b)=>b[1]-a[1]);
  const maxCount = sorted[0]?.[1] || 1;

  return (
    <div>
      <div className="page-title">Vue d'ensemble — Analyse AMDEC</div>
      <div className="cards-row">
        <div className="card"><div className="card-label">Total NC analysées</div><div className="card-value blue">{stats.total_nc}</div></div>
        <div className="card"><div className="card-label">NC Critiques (IPR &gt; 200)</div><div className="card-value red">{stats.nc_critiques}</div></div>
        <div className="card"><div className="card-label">NC En cours</div><div className="card-value orange">{stats.nc_en_cours}</div></div>
        <div className="card"><div className="card-label">NC Clôturées</div><div className="card-value green">{stats.nc_cloturees}</div></div>
        <div className="card"><div className="card-label">IPR Moyen</div><div className="card-value blue">{stats.ipr_moyen}</div></div>
      </div>

      <div className="panel">
        <div className="panel-title">📊 Répartition des NC par processus</div>
        {sorted.length === 0
          ? <div style={{color:"var(--text-light)",textAlign:"center",padding:20}}>Aucune donnée</div>
          : sorted.map(([p,c])=>(
            <div key={p} style={{display:"flex",alignItems:"center",gap:10,marginBottom:8}}>
              <div style={{width:200,fontSize:11,color:"var(--text-light)",textAlign:"right"}}>{p}</div>
              <div style={{flex:1,height:18,background:"#eaecee",borderRadius:3,overflow:"hidden"}}>
                <div style={{height:"100%",width:`${c/maxCount*100}%`,background:"var(--primary)",borderRadius:3,
                  display:"flex",alignItems:"center",paddingLeft:6,color:"white",fontSize:10,fontWeight:600}}>
                  {c > maxCount/5 ? c : ""}
                </div>
              </div>
              <div style={{width:30,fontWeight:600}}>{c}</div>
            </div>
          ))
        }
      </div>

      <div className="panel">
        <div className="panel-title">🔴 Top 10 — NC les plus critiques</div>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Référence</th><th>Processus</th><th>Non-Conformité</th><th>G</th><th>O</th><th>D</th><th>IPR</th><th>Etat</th></tr></thead>
            <tbody>
              {(stats.top10 || []).length === 0
                ? <tr><td colSpan={8} className="no-data">Aucune donnée</td></tr>
                : (stats.top10 || []).map(r=>(
                  <tr key={r.id}>
                    <td><small>{r.reference}</small></td>
                    <td><small>{(r.processus||"").replace("PROCESSUS ","")}</small></td>
                    <td style={{maxWidth:180}}><small>{r.nc}</small></td>
                    <td style={{textAlign:"center",fontWeight:600}}>{r.gravite}</td>
                    <td style={{textAlign:"center",fontWeight:600}}>{r.occurrence}</td>
                    <td style={{textAlign:"center",fontWeight:600}}>{r.detection}</td>
                    <td style={{textAlign:"center"}} className={getIPRClass(r.ipr||0)}>{r.ipr}</td>
                    <td>{getEtatBadge(r.etat)}</td>
                  </tr>
                ))
              }
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

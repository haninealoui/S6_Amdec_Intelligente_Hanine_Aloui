import React, { useState } from "react";

const PROC_OPTS = ["PROCESSUS PRODUCTION","PROCESSUS MAINTENANCE ET SÉCURITÉ","PROCESSUS SUPPLY CHAIN",
  "PROCESSUS RESSOURCES HUMAINES","PROCESSUS METHODES ET INDUSTRIALISATION",
  "PROCESSUS DEVELOPPEMENT COMMERCIAL ET RELATIONS CLIENTS"];

export default function KPIs({ kpiRows = [] }) {
  const [filterProc, setFilterProc] = useState("");
  const filtered = filterProc ? kpiRows.filter(r=>r.processus===filterProc) : kpiRows;

  return (
    <div>
      <div className="page-title">KPIs & Indicateurs de performance</div>
      <div className="alert alert-info">
        KPIs réels SEAMTECH chargés depuis PostgreSQL. Ils servent de base au calcul de la <strong>Fréquence (O)</strong> et de la <strong>Détection (D)</strong> dans l'AMDEC.
      </div>
      <div className="table-wrap">
        <div className="table-header">
          <span className="table-title">Tableau de bord des KPIs ({filtered.length})</span>
          <select value={filterProc} onChange={e=>setFilterProc(e.target.value)}>
            <option value="">Tous les processus</option>
            {PROC_OPTS.map(p=><option key={p}>{p}</option>)}
          </select>
        </div>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Processus</th><th>Indicateur</th><th>Période</th><th>Cible Min</th><th>Cible Max</th><th>Résultat</th><th>Statut</th><th>Impact AMDEC O</th></tr></thead>
            <tbody>
              {filtered.length===0
                ? <tr><td colSpan={8} className="no-data">Chargement...</td></tr>
                : filtered.map((r,i)=>{
                  const bc = r.statut==="OK"?"badge-green":r.statut==="ALERTE"?"badge-orange":"badge-red";
                  const fi = r.impact_f?.includes("élevée")?"badge-red":r.impact_f?.includes("moyenne")?"badge-orange":"badge-green";
                  return (
                    <tr key={r.id||i}>
                      <td><small>{(r.processus||"").replace("PROCESSUS ","")}</small></td>
                      <td><small>{r.indicateur}</small></td>
                      <td>{r.periode}</td>
                      <td style={{textAlign:"center"}}>{r.cible_min}</td>
                      <td style={{textAlign:"center"}}>{r.cible_max}</td>
                      <td style={{textAlign:"center",fontWeight:600}}>{r.resultat}</td>
                      <td><span className={`badge ${bc}`}>{r.statut}</span></td>
                      <td><span className={`badge ${fi}`}>{r.impact_f}</span></td>
                    </tr>
                  );
                })
              }
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

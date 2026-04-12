import React, { useState } from "react";
import { getIPRClass, getIPRPriority, getEtatBadge } from "../utils/amdec";
import { exportCSV } from "../utils/api";

const PROC_OPTIONS = ["PROCESSUS PRODUCTION","PROCESSUS MAINTENANCE ET SÉCURITÉ","PROCESSUS SUPPLY CHAIN",
  "PROCESSUS METHODES ET INDUSTRIALISATION","PROCESSUS RESSOURCES HUMAINES",
  "PROCESSUS PILOTAGE, SURVEILLANCE ET AMÉLIORATION CONTINUE"];

export default function AmdecTable({ amdecRows, onRefresh }) {
  const [filterText, setFilterText] = useState("");
  const [filterProc, setFilterProc] = useState("");
  const [filterIPR,  setFilterIPR]  = useState("");

  const filtered = amdecRows.filter(r => {
    const matchText = !filterText || JSON.stringify(r).toLowerCase().includes(filterText.toLowerCase());
    const matchProc = !filterProc || r.processus === filterProc;
    const ipr = r.ipr || 0;
    const matchIPR = !filterIPR ||
      (filterIPR==="critical" && ipr>200) ||
      (filterIPR==="high" && ipr>100 && ipr<=200) ||
      (filterIPR==="medium" && ipr>50 && ipr<=100) ||
      (filterIPR==="low" && ipr<=50);
    return matchText && matchProc && matchIPR;
  });

  return (
    <div>
      <div className="page-title">Tableau AMDEC Process</div>
      <div className="table-wrap">
        <div className="table-header">
          <span className="table-title">Registre NC ({filtered.length}/{amdecRows.length})</span>
          <div className="filter-bar">
            <input type="text" placeholder="Rechercher..." value={filterText}
              onChange={e=>setFilterText(e.target.value)} style={{minWidth:180}}/>
            <select value={filterProc} onChange={e=>setFilterProc(e.target.value)}>
              <option value="">Tous les processus</option>
              {PROC_OPTIONS.map(p=><option key={p}>{p}</option>)}
            </select>
            <select value={filterIPR} onChange={e=>setFilterIPR(e.target.value)}>
              <option value="">Tous IPR</option>
              <option value="critical">Critique (&gt;200)</option>
              <option value="high">Élevé (100-200)</option>
              <option value="medium">Moyen (50-100)</option>
              <option value="low">Faible (&lt;50)</option>
            </select>
            <button className="btn btn-outline btn-sm" onClick={()=>exportCSV(filtered)}>Export CSV</button>
            <button className="btn btn-outline btn-sm" onClick={onRefresh}>↻ Actualiser</button>
          </div>
        </div>
        <div className="table-scroll">
          <table>
            <thead><tr>
              <th>#</th><th>Référence</th><th>Processus</th><th>NC</th>
              <th>Type</th><th>Source</th><th>Effet</th>
              <th>G</th><th>Cause</th><th>O</th><th>D</th>
              <th>IPR</th><th>Priorité</th>
              <th>Action Corrective</th><th>Action Préventive</th>
              <th>Responsable</th><th>Etat</th><th>IA</th>
            </tr></thead>
            <tbody>
              {filtered.length===0
                ? <tr><td colSpan={18} className="no-data">Aucune NC — importez des fichiers ou effectuez une saisie manuelle</td></tr>
                : filtered.map((r,i)=>(
                  <tr key={r.id||i}>
                    <td>{i+1}</td>
                    <td><small style={{fontFamily:"monospace"}}>{r.reference||"—"}</small></td>
                    <td><small>{(r.processus||"").replace("PROCESSUS ","")}</small></td>
                    <td style={{maxWidth:200}}><small>{r.nc||"—"}</small></td>
                    <td>{r.type_nc?<span className="badge badge-blue">{r.type_nc}</span>:"—"}</td>
                    <td><small>{r.source||"—"}</small></td>
                    <td style={{maxWidth:160}}><small>{r.effet||"—"}</small></td>
                    <td style={{textAlign:"center",fontWeight:700}}>{r.gravite||"—"}</td>
                    <td style={{maxWidth:160}}><small>{r.cause||"—"}</small></td>
                    <td style={{textAlign:"center",fontWeight:700}}>{r.occurrence||"—"}</td>
                    <td style={{textAlign:"center",fontWeight:700}}>{r.detection||"—"}</td>
                    <td style={{textAlign:"center"}} className={getIPRClass(r.ipr||0)}>{r.ipr||"—"}</td>
                    <td>{getIPRPriority(r.ipr||0)}</td>
                    <td style={{maxWidth:180}}><small>{r.action_corrective||"—"}</small></td>
                    <td style={{maxWidth:180}}><small>{r.action_preventive||"—"}</small></td>
                    <td><small>{r.responsable||"—"}</small></td>
                    <td>{getEtatBadge(r.etat)}</td>
                    <td style={{maxWidth:160}}><small style={{color:"var(--text-light)"}}>{r.commentaire_ia?r.commentaire_ia.substring(0,80)+"...":"—"}</small></td>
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

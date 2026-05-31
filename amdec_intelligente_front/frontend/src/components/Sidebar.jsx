import React from "react";
const NAV=[
  {section:"Tableau de bord",items:[{id:"dashboard",label:"Vue d'ensemble"}]},
  {section:"Agents IA",items:[
    {id:"agent1",label:"Agent 1 — Modélisation Produit/Process"},
    {id:"agent2",label:"Agent 2 — Défauts / Causes / Effets"},
    {id:"agent3",label:"Agent 3 — Évaluation des Risques"},
    {id:"agent4",label:"Agent 4 — Traitement & Pilotage"},
  ]},
  {section:"Résultats",items:[{id:"amdec",label:"Tableau AMDEC"}]},
  {section:"Intelligence",items:[{id:"chat",label:"Assistant IA"}]},
];
export default function Sidebar({activePage,onNavigate}){
  return(
    <nav className="sidebar">
      {NAV.map(s=>(
        <React.Fragment key={s.section}>
          <div className="nav-section">{s.section}</div>
          {s.items.map(item=>(
            <div key={item.id} className={`nav-item ${activePage===item.id?"active":""}`} onClick={()=>onNavigate(item.id)}>
              {item.label}
            </div>
          ))}
        </React.Fragment>
      ))}
    </nav>
  );
}

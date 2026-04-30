import React from "react";

const NAV = [
  { section: "Tableau de bord", items: [{ id: "dashboard", label: "Vue d'ensemble" }] },
  {
    section: "Agents IA",
    items: [
      { id: "agent1", label: "Agent 1 — Modélisation Produit/Process" },
      { id: "agent2", label: "Agent 2 — Défauts / Causes / Effets" },
      { id: "agent3", label: "Agent 3 — Évaluation des Risques" },
    ],
  },
  {
    section: "Résultats",
    items: [
      { id: "amdec", label: "Tableau AMDEC" },
      { id: "kpis",  label: "KPIs & Indicateurs" },
    ],
  },
  { section: "Intelligence", items: [{ id: "chat", label: "Assistant IA" }] },
];

export default function Sidebar({ activePage, onNavigate }) {
  return (
    <nav className="sidebar">
      {NAV.map(section => (
        <React.Fragment key={section.section}>
          <div className="nav-section">{section.section}</div>
          {section.items.map(item => (
            <div key={item.id}
              className={`nav-item ${activePage === item.id ? "active" : ""}`}
              onClick={() => onNavigate(item.id)}>
              {item.label}
            </div>
          ))}
        </React.Fragment>
      ))}
    </nav>
  );
}

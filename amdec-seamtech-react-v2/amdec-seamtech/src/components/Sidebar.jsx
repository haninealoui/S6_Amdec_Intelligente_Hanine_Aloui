import React from "react";

const icons = {
  dashboard: (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z" />
    </svg>
  ),
  import: (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M19 9h-4V3H9v6H5l7 7 7-7zM5 18v2h14v-2H5z" />
    </svg>
  ),
  analyse: (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M9 11H7v2h2v-2zm4 0h-2v2h2v-2zm4 0h-2v2h2v-2zm2-7h-1V2h-2v2H8V2H6v2H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2zm0 16H5V9h14v11z" />
    </svg>
  ),
  amdec: (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M20 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h15c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm0 16H5V5h15v14zM7 10h2v7H7zm4-3h2v10h-2zm4 6h2v4h-2z" />
    </svg>
  ),
  kpis: (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm-7 14l-5-5 1.41-1.41L12 14.17l7.59-7.59L21 8l-9 9z" />
    </svg>
  ),
  chat: (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z" />
    </svg>
  ),
};

const navItems = [
  { section: "Tableau de bord", items: [{ id: "dashboard", label: "Vue d'ensemble", icon: "dashboard" }] },
  {
    section: "Import & Analyse",
    items: [
      { id: "import", label: "Importer fichiers", icon: "import" },
      { id: "analyse", label: "Saisie manuelle", icon: "analyse" },
    ],
  },
  {
    section: "Résultats",
    items: [
      { id: "amdec", label: "Tableau AMDEC", icon: "amdec" },
      { id: "kpis", label: "KPIs & Indicateurs", icon: "kpis" },
    ],
  },
  { section: "Intelligence", items: [{ id: "chat", label: "Assistant IA", icon: "chat" }] },
];

export default function Sidebar({ activePage, onNavigate }) {
  return (
    <nav className="sidebar">
      {navItems.map((section) => (
        <React.Fragment key={section.section}>
          <div className="nav-section">{section.section}</div>
          {section.items.map((item) => (
            <div
              key={item.id}
              className={`nav-item ${activePage === item.id ? "active" : ""}`}
              onClick={() => onNavigate(item.id)}
            >
              {icons[item.icon]}
              {item.label}
            </div>
          ))}
        </React.Fragment>
      ))}
    </nav>
  );
}

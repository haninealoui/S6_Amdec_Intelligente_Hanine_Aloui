import React from "react";

export default function Header() {
  const date = new Date().toLocaleDateString("fr-FR", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  });
  return (
    <header className="header">
      <h1>AMDEC Intelligent — Gestion des Risques Produit/Process</h1>
      <div style={{ display: "flex", alignItems: "center", gap: 16, color: "rgba(255,255,255,0.85)", fontSize: 12 }}>
        <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span className="status-dot" />Système actif
        </span>
        <span>{date}</span>
      </div>
    </header>
  );
}

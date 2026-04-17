import React from "react";

export default function Header() {
  const date = new Date().toLocaleDateString("fr-FR", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  });
  return (
    <header className="header">
      <h1>AMDEC Intelligent — Gestion des Risques Produit/Process</h1>
      <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
        <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span className="status-dot" />
          Système actif
        </span>
        <span style={{ fontSize: 12, opacity: 0.7 }}>{date}</span>
      </div>
    </header>
  );
}

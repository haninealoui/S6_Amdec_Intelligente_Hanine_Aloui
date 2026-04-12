import React from "react";

export default function Header() {
  const dateStr = new Date().toLocaleDateString("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });

  return (
    <header className="header">
      <h1>⚙ AMDEC Intelligent</h1>
      <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
        <span>
          <span className="status-dot" />
          Système actif
        </span>
        <span style={{ fontSize: 12, opacity: 0.7 }}>{dateStr}</span>
      </div>
    </header>
  );
}

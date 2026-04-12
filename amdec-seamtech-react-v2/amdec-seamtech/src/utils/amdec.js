// ============================================================
// AMDEC LOGIC — Barèmes basés sur données SEAMTECH
// ============================================================

export const GRAVITE_MAP = {
  Mineure: 2,
  "Point sensible": 3,
  Majeure: 5,
  Grave: 7,
  Catastrophique: 10,
};

export const FREQUENCE_MAP = {
  "FRQ-002 : Ponctuelle": 4,
  "FRQ-001 : Répétitive": 7,
  "FRQ-003 : Très fréquente": 10,
};

export const DETECTION_MAP = {
  Clôturée: 2,
  "Réalisé(e)": 3,
  "Programmé(e)": 5,
  "En cours": 7,
  "Approuvé(e)": 4,
  "Annulé(e)": 9,
};

export function computeAMDEC(nc) {
  const G = GRAVITE_MAP[nc.intensite] || 5;
  const F = FREQUENCE_MAP[nc.frequence] || 4;
  const D = DETECTION_MAP[nc.etat] || 7;
  const IPR = G * F * D;
  return { G, F, D, IPR };
}

export function getIPRClass(ipr) {
  if (ipr > 200) return "ipr-critical";
  if (ipr > 100) return "ipr-high";
  if (ipr > 50) return "ipr-medium";
  return "ipr-low";
}

export function getIPRPriority(ipr) {
  if (ipr > 200)
    return <span style={{ ...badgeStyle, background: "#fde8e8", color: "#c0392b" }}>CRITIQUE</span>;
  if (ipr > 100)
    return <span style={{ ...badgeStyle, background: "#fef3cd", color: "#d68910" }}>ÉLEVÉ</span>;
  if (ipr > 50)
    return <span style={{ ...badgeStyle, background: "#d6eaf8", color: "#1a5276" }}>MOYEN</span>;
  return <span style={{ ...badgeStyle, background: "#d5f5e3", color: "#1e8449" }}>FAIBLE</span>;
}

export function getIPRPriorityText(ipr) {
  if (ipr > 200) return "CRITIQUE";
  if (ipr > 100) return "ÉLEVÉ";
  if (ipr > 50) return "MOYEN";
  return "FAIBLE";
}

const badgeStyle = {
  display: "inline-block",
  padding: "2px 8px",
  borderRadius: 20,
  fontSize: 10,
  fontWeight: 600,
  whiteSpace: "nowrap",
};

export function getEtatBadge(etat) {
  if (!etat) return <span style={{ ...badgeStyle, background: "#eaecee", color: "#717d7e" }}>—</span>;
  if (etat.includes("Clôtur") || etat.includes("Réalisé"))
    return <span style={{ ...badgeStyle, background: "#d5f5e3", color: "#1e8449" }}>{etat}</span>;
  if (etat.includes("cours"))
    return <span style={{ ...badgeStyle, background: "#fef3cd", color: "#d68910" }}>{etat}</span>;
  return <span style={{ ...badgeStyle, background: "#d6eaf8", color: "#1a5276" }}>{etat}</span>;
}

export function getKPIStatus(row) {
  const { cible_min, cible_max, resultat } = row;
  if (cible_min === cible_max) {
    return resultat >= cible_min * 0.95 ? "OK" : resultat >= cible_min * 0.8 ? "ALERTE" : "KO";
  }
  if (resultat <= cible_max && resultat >= cible_min) return "OK";
  if (resultat > cible_max * 1.2 || resultat < cible_min * 0.8) return "KO";
  return "ALERTE";
}

export function exportCSV(rows) {
  const headers = [
    "Référence", "Processus", "Service", "NC", "Type", "Source",
    "Effet", "G", "Cause", "F", "D", "IPR", "Priorité", "Action", "Etat",
  ];
  const dataRows = rows.map((r) =>
    [
      r.reference, r.processus, r.service, r.nc, r.type, r.source,
      r.effet, r.G, r.cause, r.F, r.D, r.IPR,
      getIPRPriorityText(r.IPR || 0),
      r.action_corrective, r.etat,
    ].map((v) => `"${String(v || "").replace(/"/g, '""')}"`)
  );
  const csv = [headers.join(","), ...dataRows.map((r) => r.join(","))].join("\n");
  const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `AMDEC_SEAMTECH_${new Date().toISOString().split("T")[0]}.csv`;
  a.click();
}

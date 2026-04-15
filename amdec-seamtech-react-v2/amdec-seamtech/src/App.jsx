import React, { useState, useEffect, useCallback } from "react";
import Header from "./components/Header";
import Sidebar from "./components/Sidebar";
import Dashboard from "./pages/Dashboard";
import Import from "./pages/Import";
import ManualEntry from "./pages/ManualEntry";
import AmdecTable from "./pages/AmdecTable";
import KPIs from "./pages/KPIs";
import Chat from "./pages/Chat";
import Agent1 from "./pages/Agent1";
import Agent2 from "./pages/Agent2";
import { getDashboard, getNCs, getKPIs } from "./utils/api";

export default function App() {
  const [activePage, setActivePage] = useState("dashboard");
  const [amdecRows,  setAmdecRows]  = useState([]);
  const [kpiRows,    setKpiRows]    = useState([]);
  const [dashStats,  setDashStats]  = useState(null);
  const [loading,    setLoading]    = useState(true);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [stats, ncs, kpis] = await Promise.all([getDashboard(), getNCs({ limit: 500 }), getKPIs()]);
      setDashStats(stats);
      setAmdecRows(ncs.items || []);
      setKpiRows(kpis || []);
    } catch (e) {
      console.error("Erreur chargement:", e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const renderPage = () => {
    switch (activePage) {
      case "dashboard": return <Dashboard stats={dashStats} amdecRows={amdecRows} />;
      case "import":    return <Import onRefresh={refresh} onNavigate={setActivePage} />;
      case "analyse":   return <ManualEntry onSaved={refresh} />;
      case "agent1":    return <Agent1 />;
      case "agent2":    return <Agent2 />;
      case "amdec":     return <AmdecTable amdecRows={amdecRows} onRefresh={refresh} />;
      case "kpis":      return <KPIs kpiRows={kpiRows} />;
      case "chat":      return <Chat />;
      default:          return <Dashboard stats={dashStats} amdecRows={amdecRows} />;
    }
  };

  return (
    <>
      <Header />
      <div className="container">
        <Sidebar activePage={activePage} onNavigate={setActivePage} />
        <main className="main">
          {loading && activePage === "dashboard" ? (
            <div style={{ textAlign: "center", padding: 60, color: "var(--text-light)" }}>
              <div className="spinner" style={{ borderTopColor: "var(--primary)", borderColor: "var(--border)", width: 32, height: 32, borderWidth: 3, margin: "0 auto 12px" }} />
              <div>Chargement des données depuis PostgreSQL...</div>
            </div>
          ) : renderPage()}
        </main>
      </div>
    </>
  );
}

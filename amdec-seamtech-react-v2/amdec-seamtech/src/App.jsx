import React, { useState, useEffect, useCallback } from "react";
import Header from "./components/Header";
import Sidebar from "./components/Sidebar";
import Dashboard from "./pages/Dashboard";
import Agent1 from "./pages/Agent1";
import Agent2 from "./pages/Agent2";
import Agent3 from "./pages/Agent3";
import AmdecTable from "./pages/AmdecTable";
import KPIs from "./pages/KPIs";
import Chat from "./pages/Chat";

export default function App() {
  const [page, setPage] = useState("dashboard");
  return (
    <>
      <Header />
      <div className="container">
        <Sidebar activePage={page} onNavigate={setPage} />
        <main className="main">
          {page === "dashboard" && <Dashboard onNavigate={setPage} />}
          {page === "agent1"    && <Agent1 />}
          {page === "agent2"    && <Agent2 />}
          {page === "agent3"    && <Agent3 />}
          {page === "amdec"     && <AmdecTable />}
          {page === "kpis"      && <KPIs />}
          {page === "chat"      && <Chat />}
        </main>
      </div>
    </>
  );
}

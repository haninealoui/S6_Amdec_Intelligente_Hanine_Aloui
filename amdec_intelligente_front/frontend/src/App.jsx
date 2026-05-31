import React, { useState } from "react";
import Header    from "./components/Header";
import Sidebar   from "./components/Sidebar";
import Login     from "./pages/Login";
import Profile   from "./pages/Profile";
import Dashboard from "./pages/Dashboard";
import Agent1    from "./pages/Agent1";
import Agent2    from "./pages/Agent2";
import Agent3    from "./pages/Agent3";
import Agent4    from "./pages/Agent4";
import AmdecTable from "./pages/AmdecTable";
import Chat      from "./pages/Chat";

// Guard : si un import retourne un objet ou undefined, React plante avec
// "Element type is invalid: got object".
// Ce bloc détecte le coupable au démarrage et l'affiche dans la console.
if (process.env.NODE_ENV === "development") {
  const imports = {
    Header, Sidebar, Login, Profile,
    Dashboard, Agent1, Agent2, Agent3, Agent4,
    AmdecTable, Chat,
  };
  Object.entries(imports).forEach(([name, comp]) => {
    if (typeof comp !== "function") {
      console.error(
        `[App] Import invalide : "${name}" est de type "${typeof comp}" ` +
        `(attendu: "function"). ` +
        `Vérifiez l'export default dans le fichier correspondant.`,
        comp
      );
    }
  });
}

const INITIAL_CHAT = [
  {
    role: "ai",
    text:
      "Bonjour. Je suis l'assistant de la plateforme AMDEC Intelligente.\n\n" +
      "J'ai accès à toute la base de données :\n" +
      "Posez vos questions sur les risques, défauts, actions ou demandez une synthèse.",
    sources: [],
  },
];

export default function App() {
  const [user, setUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("amdec_user"));
    } catch {
      return null;
    }
  });
  const [token, setToken] = useState(
    () => localStorage.getItem("amdec_token") || ""
  );
  const [page, setPage] = useState("dashboard");

  // ── Chat state
  const [chatMessages,  setChatMessages]  = useState(INITIAL_CHAT);
  const [chatHistory,   setChatHistory]   = useState([]);
  const [chatLoading,   setChatLoading]   = useState(false);
  const [chatStreaming,  setChatStreaming] = useState("");

  // ── Agent states
  const [agent1State, setAgent1State] = useState({
    loading: false,
    progress: { step: 0, total: 5, message: "" },
    error: "",
    tab: "saisie",
    liste: [],
    selected: null,
    enrichirId: null,
    fichiers: [],
  });

  const [agent2State, setAgent2State] = useState({
    loading: false,
    progress: { step: 0, total: 6, message: "" },
    error: "",
    tab: "saisie",
    defauts: [],
    synthese: null,
    auditTrail: null,
    modesBase: [],
    agent1Id: "",
  });

  const [agent3State, setAgent3State] = useState({
    loading: false,
    progress: { step: 0, total: 7, message: "" },
    error: "",
    tab: "saisie",
    evaluations: [],
    evalBase: [],
    synthese: null,
    auditTrail: null,
    agent1Id: "",
    methode: "auto",
    methodeUsed: "",
  });

  const [agent4State, setAgent4State] = useState({
    loading: false,
    progress: { step: 0, total: 6, message: "" },
    error: "",
    tab: "saisie",
    newActions: [],
    actionsBase: [],
    synthese: null,
    bord: null,
    evals: [],
    selectedPPId: "",
  });

  // ── Auth handlers
  const handleLogin = (u, t) => {
    setUser(u);
    setToken(t);
    localStorage.setItem("amdec_token", t);
    localStorage.setItem("amdec_user", JSON.stringify(u));
  };

  const handleLogout = () => {
    setUser(null);
    setToken("");
    localStorage.removeItem("amdec_token");
    localStorage.removeItem("amdec_user");
    setPage("dashboard");
    setChatMessages(INITIAL_CHAT);
    setChatHistory([]);
  };

  const handleUserUpdate = (u) => {
    setUser(u);
    localStorage.setItem("amdec_user", JSON.stringify(u));
  };

  // ── Auth gate
  if (!user) return <Login onLogin={handleLogin} />;

  // ── Page router
  const renderPage = () => {
    switch (page) {
      case "dashboard":
        return <Dashboard onNavigate={setPage} />;

      case "agent1":
        return <Agent1 state={agent1State} setState={setAgent1State} />;

      case "agent2":
        return <Agent2 state={agent2State} setState={setAgent2State} />;

      case "agent3":
        return <Agent3 state={agent3State} setState={setAgent3State} />;

      case "agent4":
        return <Agent4 state={agent4State} setState={setAgent4State} />;

      case "amdec":
        return <AmdecTable />;

      case "chat":
        return (
          <Chat
            messages={chatMessages}   setMessages={setChatMessages}
            history={chatHistory}     setHistory={setChatHistory}
            loading={chatLoading}     setLoading={setChatLoading}
            streaming={chatStreaming}  setStreaming={setChatStreaming}
          />
        );

      case "profile":
        return (
          <Profile
            user={user}
            token={token}
            onLogout={handleLogout}
            onUpdate={handleUserUpdate}
          />
        );

      default:
        return <Dashboard onNavigate={setPage} />;
    }
  };

  return (
    <>
      <Header user={user} onNavigate={setPage} onLogout={handleLogout} />
      <div className="container">
        <Sidebar activePage={page} onNavigate={setPage} />
        <main className="main">{renderPage()}</main>
      </div>
    </>
  );
}
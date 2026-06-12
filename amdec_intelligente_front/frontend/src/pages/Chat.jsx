import React, { useRef, useEffect, useState } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

const QUICK_QUESTIONS = [
  "Quel est le mode de défaillance le plus critique ?",
  "Quels risques sont à traiter immédiatement ?",
  "Synthèse complète des risques résiduels",
  "Combien d'actions sont en retard ?",
  "Quelle formule est configurée pour chaque produit ?",
  "Quelles actions préventives sont planifiées ?",
];

export default function Chat({
  messages, setMessages,
  history,  setHistory,
  loading,  setLoading,
  streaming, setStreaming,
  globalPPId,
}) {
  const [input,   setInput]   = useState("");
  const [status,  setStatus]  = useState(null);
  const [ppId,    setPpId]    = useState(globalPPId ? String(globalPPId) : "");
  const [modeles, setModeles] = useState([]);
  const endRef = useRef(null);

  // Scroll automatique
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  // Chargement initial
  useEffect(() => {
    fetch(`${API}/api/chat/status`)
      .then(r => r.json()).then(setStatus).catch(() => {});
    fetch(`${API}/api/agent1/`)
      .then(r => r.json())
      .then(d => setModeles(Array.isArray(d) ? d : []))
      .catch(() => {});
  }, []);

  // Sync avec produit global choisi dans un autre agent
  useEffect(() => {
    if (globalPPId && String(globalPPId) !== ppId) {
      setPpId(String(globalPPId));
    }
  }, [globalPPId]); // eslint-disable-line

  const send = async (q) => {
    const question = (q || input).trim();
    if (!question || loading) return;
    setInput("");

    setMessages(prev => [...prev, { role: "user", text: question }]);
    const updatedHistory = [...history, { role: "user", content: question }];
    setHistory(updatedHistory);
    setLoading(true);
    setStreaming("");

    let acc = "";
    let sources = [];

    try {
      const body = {
        question,
        historique:  updatedHistory.slice(-6),
        ...(ppId ? { produit_id: parseInt(ppId) } : {}),
      };

      const res = await fetch(`${API}/api/chat/stream`, {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify(body),
      });

      if (!res.ok) throw new Error(`HTTP ${res.status}`);

      const reader = res.body.getReader();
      const dec    = new TextDecoder();
      let buf = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const lines = buf.split("\n");
        buf = lines.pop();

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const ev = JSON.parse(line.slice(6));
            if (ev.type === "token") {
              acc += ev.content;
              setStreaming(acc);
            }
            if (ev.type === "sources") {
              sources = ev.sources || [];
            }
            if (ev.type === "done") {
              setMessages(prev => [...prev, { role: "ai", text: acc, sources }]);
              setHistory(prev => [...prev, { role: "assistant", content: acc }]);
              setStreaming("");
            }
            if (ev.type === "error") {
              setMessages(prev => [
                ...prev,
                { role: "ai", text: `Erreur : ${ev.content}`, sources: [] }
              ]);
              setStreaming("");
            }
          } catch {}
        }
      }
    } catch (e) {
      setMessages(prev => [
        ...prev,
        { role: "ai", text: `Erreur de connexion : ${e.message}`, sources: [] }
      ]);
    }

    setLoading(false);
  };

  const handleKey = e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
  };

  const selM = modeles.find(m => String(m.id) === ppId);

  return (
    <div>
      <div className="page-title">Assistant IA</div>

      {/* Statut Ollama */}
      {status && (
        <div
          className={`alert ${status.ollama ? "alert-success" : "alert-error"}`}
          style={{ marginBottom: 12 }}
        >
          {status.ollama
            ? `Ollama connecté — Modèle : ${status.model} | ${status.chunks} documents RAG indexés`
            : `Ollama non disponible — lancez : ollama serve${status.error ? ` (${status.error})` : ""}`}
        </div>
      )}

      {/* Filtre produit + bouton reset */}
      <div className="panel" style={{ marginBottom: 12, padding: "10px 16px" }}>
        <div style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
          <div className="form-group" style={{ flex: 1, minWidth: 240, marginBottom: 0 }}>
            <label style={{ fontSize: 11 }}>
              Contexte produit — filtre les données de la BD
            </label>
            <select value={ppId} onChange={e => setPpId(e.target.value)}>
              <option value="">Tous les produits (vue globale)</option>
              {modeles.map((m, i) => (
                <option key={m.id} value={String(m.id)}>
                  Produit {m.numero_affichage || (i + 1)} — {m.nom_produit}
                  {m.famille ? ` (${m.famille})` : ""}
                </option>
              ))}
            </select>
          </div>
          {selM && (
            <div style={{ fontSize: 11, color: "var(--text-light)" }}>
              Questions ciblées sur{" "}
              <strong style={{ color: "var(--primary)" }}>{selM.nom_produit}</strong>
            </div>
          )}
          {messages.length > 0 && (
            <button
              className="btn btn-outline btn-sm"
              onClick={() => {
                setMessages([]); setHistory([]); setStreaming("");
              }}
              disabled={loading}
            >
              Nouvelle conversation
            </button>
          )}
        </div>
      </div>

      {/* Suggestions rapides — visibles uniquement si pas de messages */}
      {messages.length === 0 && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ fontSize: 11, color: "var(--text-light)", marginBottom: 6 }}>
            Suggestions rapides :
          </div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {QUICK_QUESTIONS.map((q, i) => (
              <button
                key={i}
                className="btn btn-outline btn-sm"
                style={{ fontSize: 11, padding: "4px 10px" }}
                onClick={() => send(q)}
                disabled={loading}
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Indicateur chargement */}
      {loading && (
        <div className="alert alert-info" style={{ marginBottom: 8, fontSize: 12 }}>
          Analyse en cours
          {selM && <> — contexte : <strong>{selM.nom_produit}</strong></>}
          ...
        </div>
      )}

      {/* Zone conversation */}
      <div className="panel" style={{ padding: 0, overflow: "hidden" }}>
        <div style={{
          height: 460, overflowY: "auto", padding: 16,
          display: "flex", flexDirection: "column", gap: 10,
        }}>
          {/* Message d'accueil */}
          {messages.length === 0 && !streaming && (
            <div style={{ textAlign: "center", color: "var(--text-light)", marginTop: 50 }}>
              <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 8 }}>
                Assistant IA AMDEC
              </div>
              <div style={{ fontSize: 12 }}>
                Posez une question sur vos produits, risques, modes de défaillance ou actions.
                {selM && (
                  <><br />Contexte actif :{" "}
                    <strong style={{ color: "var(--primary)" }}>{selM.nom_produit}</strong>
                  </>
                )}
              </div>
            </div>
          )}

          {/* Messages conversation */}
          {messages.map((m, i) => (
            <div
              key={i}
              style={{
                display: "flex",
                justifyContent: m.role === "user" ? "flex-end" : "flex-start",
              }}
            >
              <div
                className={`chat-msg ${m.role}`}
                style={{ maxWidth: "82%" }}
              >
                {m.text.split("\n").map((l, j) => (
                  <React.Fragment key={j}>
                    {l}
                    {j < m.text.split("\n").length - 1 && <br />}
                  </React.Fragment>
                ))}
                {m.sources?.length > 0 && (
                  <div style={{
                    marginTop: 5, fontSize: 10, opacity: 0.6,
                    borderTop: "1px solid rgba(0,0,0,0.1)", paddingTop: 3,
                  }}>
                    Sources : {m.sources.join(", ")}
                  </div>
                )}
              </div>
            </div>
          ))}

          {/* Streaming en cours */}
          {streaming && (
            <div style={{ display: "flex", justifyContent: "flex-start" }}>
              <div className="chat-msg ai" style={{ maxWidth: "82%" }}>
                {streaming.split("\n").map((l, j) => (
                  <React.Fragment key={j}>
                    {l}
                    {j < streaming.split("\n").length - 1 && <br />}
                  </React.Fragment>
                ))}
                <span style={{
                  display: "inline-block", width: 6, height: 13,
                  background: "var(--primary)", marginLeft: 3,
                  animation: "pulse 0.8s infinite", verticalAlign: "middle",
                }} />
              </div>
            </div>
          )}

          {/* Indicateur pendant chargement avant streaming */}
          {loading && !streaming && (
            <div style={{ display: "flex", justifyContent: "flex-start" }}>
              <div
                className="chat-msg ai"
                style={{ opacity: 0.65, display: "flex", alignItems: "center", gap: 8 }}
              >
                <span
                  className="spinner"
                  style={{
                    borderTopColor: "var(--primary)",
                    borderColor: "var(--border)",
                  }}
                />
                Interrogation base de données...
              </div>
            </div>
          )}

          <div ref={endRef} />
        </div>

        {/* Zone saisie */}
        <div style={{
          display: "flex", gap: 8, padding: "10px 14px",
          borderTop: "1px solid var(--border)",
          background: "white", alignItems: "flex-end",
        }}>
          <textarea
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKey}
            rows={1}
            style={{ flex: 1, resize: "none", minHeight: 36, maxHeight: 100 }}
            placeholder="Posez votre question... (Entrée pour envoyer, Maj+Entrée pour saut de ligne)"
          />
          <button
            className="btn btn-primary"
            onClick={() => send()}
            disabled={loading || !input.trim()}
          >
            Envoyer
          </button>
        </div>
      </div>
    </div>
  );
}
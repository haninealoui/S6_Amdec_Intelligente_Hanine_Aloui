import React, { useRef, useEffect } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

export default function Chat({ messages, setMessages, history, setHistory, loading, setLoading, streaming, setStreaming }) {
  const [input, setInput] = React.useState("");
  const [status, setStatus] = React.useState(null);
  const endRef = useRef(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, streaming]);
  useEffect(() => {
    fetch(`${API}/api/chat/status`).then(r => r.json()).then(setStatus).catch(() => {});
  }, []);

  const send = async (q) => {
    const question = q || input.trim();
    if (!question || loading) return;
    setInput("");

    const userMsg = { role: "user", text: question };
    setMessages(prev => [...prev, userMsg]);
    const updatedHistory = [...history, { role: "user", content: question }];
    setHistory(updatedHistory);
    setLoading(true);
    setStreaming("");

    let acc = "";
    let sources = [];

    try {
      const res = await fetch(`${API}/api/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, historique: updatedHistory.slice(-4) }),
      });

      if (!res.ok) throw new Error(`Erreur serveur: ${res.status}`);

      const reader = res.body.getReader();
      const dec = new TextDecoder();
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
            if (ev.type === "sources") sources = ev.sources || [];
            if (ev.type === "done") {
              const aiMsg = { role: "ai", text: acc, sources };
              setMessages(prev => [...prev, aiMsg]);
              setHistory(prev => [...prev, { role: "assistant", content: acc }]);
              setStreaming("");
            }
            if (ev.type === "error") {
              setMessages(prev => [...prev, { role: "ai", text: `Erreur: ${ev.content}`, sources: [] }]);
              setStreaming("");
            }
          } catch {}
        }
      }
    } catch (e) {
      setMessages(prev => [...prev, { role: "ai", text: `Erreur de connexion: ${e.message}`, sources: [] }]);
    }

    setLoading(false);
  };

  const handleKey = e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
  };

  return (
    <div>
      <div className="page-title">Assistant IA</div>

      {status && (
        <div className={`alert ${status.ollama ? "alert-success" : "alert-error"}`} style={{ marginBottom: 16 }}>
          {status.ollama
            ? `Ollama connecté — Modèle: ${status.model} | ${status.chunks} chunks RAG indexés`
            : "Ollama non disponible. Démarrez Ollama: tapez 'ollama serve' dans un terminal."}
        </div>
      )}

      {loading && (
        <div className="alert alert-info" style={{ marginBottom: 8, fontSize: 12 }}>
          <strong>Analyse en cours...</strong> Vous pouvez naviguer dans les autres pages, la réponse sera disponible ici à votre retour.
        </div>
      )}

      <div className="panel" style={{ padding: 0, overflow: "hidden" }}>
        <div style={{ height: 500, overflowY: "auto", padding: 16, display: "flex", flexDirection: "column", gap: 10 }}>
          {messages.map((m, i) => (
            <div key={i} style={{ display: "flex", justifyContent: m.role === "user" ? "flex-end" : "flex-start" }}>
              <div className={`chat-msg ${m.role}`}>
                {m.text.split("\n").map((l, j) => (
                  <React.Fragment key={j}>{l}{j < m.text.split("\n").length - 1 && <br />}</React.Fragment>
                ))}
                {m.sources?.length > 0 && (
                  <div style={{ marginTop: 6, fontSize: 10, opacity: 0.65, borderTop: "1px solid rgba(0,0,0,0.1)", paddingTop: 4 }}>
                    Sources: {m.sources.join(", ")}
                  </div>
                )}
              </div>
            </div>
          ))}

          {streaming && (
            <div style={{ display: "flex", justifyContent: "flex-start" }}>
              <div className="chat-msg ai">
                {streaming}
                <span style={{ display: "inline-block", width: 6, height: 14, background: "var(--primary)", marginLeft: 3, animation: "pulse 0.8s infinite", verticalAlign: "middle" }} />
              </div>
            </div>
          )}

          {loading && !streaming && (
            <div style={{ display: "flex", justifyContent: "flex-start" }}>
              <div className="chat-msg ai" style={{ opacity: 0.6, display: "flex", alignItems: "center", gap: 8 }}>
                <span className="spinner" style={{ borderTopColor: "var(--primary)", borderColor: "var(--border)" }} />
                Analyse de la base de données...
              </div>
            </div>
          )}

          <div ref={endRef} />
        </div>

        <div style={{ display: "flex", gap: 8, padding: "10px 14px", borderTop: "1px solid var(--border)", background: "white" }}>
          <textarea
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKey}
            rows={1}
            style={{ flex: 1, resize: "none", minHeight: 36 }}
            placeholder="Posez votre question... (Entrée pour envoyer, Maj+Entrée pour saut de ligne)"
          />
          <button className="btn btn-primary" onClick={() => send()} disabled={loading || !input.trim()}>
            Envoyer
          </button>
        </div>
      </div>
    </div>
  );
}

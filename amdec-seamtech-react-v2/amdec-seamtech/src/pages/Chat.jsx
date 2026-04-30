import React, { useState, useRef, useEffect } from "react";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

const QUICK = [
  "Quels sont les modes de défaillance critiques (C > 50) ?",
  "Quelles opérations sont à risque prioritaire ?",
  "Résume les évaluations de risques de l'Agent 3",
  "Quels défauts n'ont pas de contrôle détectif ?",
  "Quelles actions correctives sont recommandées en priorité ?",
  "Compare le risque brut et résiduel par opération",
];

export default function Chat() {
  const [messages,  setMessages]  = useState([{
    role: "ai",
    text: "Bonjour. Je suis l'assistant AMDEC Intelligent.\n\nJ'ai accès à toute la base de données :\n• Agent 1 — Modélisations Produit/Process\n• Agent 2 — Modes de défaillance AMDEC\n• Agent 3 — Évaluations des risques (brut vs résiduel)\n• NC historiques\n• ChromaDB RAG (documents indexés)\n\nPosez vos questions sur les risques, défauts, actions correctives ou demandez une synthèse.",
    sources: [],
  }]);
  const [input,     setInput]     = useState("");
  const [loading,   setLoading]   = useState(false);
  const [streaming, setStreaming]  = useState("");
  const [status,    setStatus]    = useState(null);
  const histRef = useRef([]);
  const endRef  = useRef(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior:"smooth" }); }, [messages, streaming]);
  useEffect(() => {
    fetch(`${API}/api/chat/status`).then(r => r.json()).then(setStatus).catch(() => {});
  }, []);

  const send = async (q) => {
    const question = q || input.trim();
    if (!question || loading) return;
    setInput("");
    setMessages(prev => [...prev, { role:"user", text:question }]);
    histRef.current = [...histRef.current, { role:"user", content:question }];
    setLoading(true); setStreaming("");

    let acc = "", sources = [];
    try {
      const res = await fetch(`${API}/api/chat/stream`, {
        method:"POST",
        headers:{ "Content-Type":"application/json" },
        body: JSON.stringify({ question, historique: histRef.current.slice(-6) }),
      });
      if (!res.ok) throw new Error(`Erreur ${res.status}`);

      const reader = res.body.getReader();
      const dec    = new TextDecoder();
      let buf = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream:true });
        const lines = buf.split("\n"); buf = lines.pop();
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const ev = JSON.parse(line.slice(6));
            if (ev.type === "token")   { acc += ev.content; setStreaming(acc); }
            if (ev.type === "sources") sources = ev.sources || [];
            if (ev.type === "done") {
              setMessages(prev => [...prev, { role:"ai", text:acc, sources }]);
              histRef.current = [...histRef.current, { role:"assistant", content:acc }];
              setStreaming("");
            }
            if (ev.type === "error") {
              setMessages(prev => [...prev, { role:"ai", text:`Erreur : ${ev.content}`, sources:[] }]);
              setStreaming("");
            }
          } catch {}
        }
      }
    } catch (e) {
      setMessages(prev => [...prev, { role:"ai", text:`Erreur : ${e.message}`, sources:[] }]);
    }
    setLoading(false);
  };

  const handleKey = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } };

  return (
    <div>
      <div className="page-title">Assistant IA</div>

      {status && (
        <div className={`alert ${status.ollama ? "alert-success" : "alert-error"}`} style={{ marginBottom:16 }}>
          {status.ollama
            ? `Ollama connecté — Modèle : ${status.model} | ${status.chunks} chunks RAG indexés`
            : "Ollama non disponible. Vérifiez qu'Ollama est démarré (ollama serve)."}
        </div>
      )}

      <div className="panel" style={{ padding:0, overflow:"hidden" }}>
        {/* Messages */}
        <div style={{ height:440, overflowY:"auto", padding:16, display:"flex", flexDirection:"column", gap:10 }}>
          {messages.map((m, i) => (
            <div key={i} style={{ display:"flex", justifyContent: m.role==="user" ? "flex-end" : "flex-start" }}>
              <div className={`chat-msg ${m.role}`}>
                {m.text.split("\n").map((l,j) => (
                  <React.Fragment key={j}>{l}{j < m.text.split("\n").length-1 && <br />}</React.Fragment>
                ))}
                {m.sources?.length > 0 && (
                  <div style={{ marginTop:6, fontSize:10, opacity:0.7, borderTop:"1px solid rgba(0,0,0,0.1)", paddingTop:4 }}>
                    Sources : {m.sources.join(", ")}
                  </div>
                )}
              </div>
            </div>
          ))}

          {streaming && (
            <div style={{ display:"flex", justifyContent:"flex-start" }}>
              <div className="chat-msg ai">
                {streaming}
                <span style={{ display:"inline-block", width:6, height:14,
                  background:"var(--primary)", marginLeft:3,
                  animation:"pulse 0.8s infinite", verticalAlign:"middle" }} />
              </div>
            </div>
          )}

          {loading && !streaming && (
            <div style={{ display:"flex", justifyContent:"flex-start" }}>
              <div className="chat-msg ai" style={{ opacity:0.6, display:"flex", alignItems:"center", gap:8 }}>
                <span className="spinner" style={{ borderTopColor:"var(--primary)", borderColor:"var(--border)" }} />
                Recherche dans la base de données...
              </div>
            </div>
          )}

          <div ref={endRef} />
        </div>

        {/* Input */}
        <div style={{ display:"flex", gap:8, padding:"10px 14px",
          borderTop:"1px solid var(--border)", background:"white" }}>
          <textarea
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKey}
            rows={1}
            style={{ flex:1, resize:"none", minHeight:36 }}
            placeholder="Posez votre question sur les risques, défauts, actions correctives... (Entrée pour envoyer)"
          />
          <button className="btn btn-primary" onClick={() => send()} disabled={loading || !input.trim()}>
            Envoyer
          </button>
        </div>
      </div>

      {/* Questions rapides */}
      <div className="panel">
        <div style={{ fontSize:12, fontWeight:600, color:"var(--text-light)", marginBottom:10, textTransform:"uppercase", letterSpacing:"0.4px" }}>
          Questions rapides
        </div>
        <div style={{ display:"flex", gap:8, flexWrap:"wrap" }}>
          {QUICK.map(q => (
            <button key={q} className="btn btn-outline btn-sm"
              style={{ fontSize:11 }}
              onClick={() => send(q)} disabled={loading}>
              {q}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

import React, { useState, useRef, useEffect } from "react";
import { chatStream, getChatStatus } from "../utils/api";

const QUICK_QUERIES = [
  { label: "Top processus critiques",    query: "Quels sont les 5 processus avec le plus de NC critiques ?" },
  { label: "NC Maintenance ouvertes",    query: "Liste toutes les NC de maintenance non clôturées et leur IPR" },
  { label: "Réclamations répétitives",   query: "Analyse les réclamations clients répétitives et leur impact AMDEC" },
  { label: "Recommandations 2025",       query: "Quelles sont les recommandations prioritaires issues des audits 2025 ?" },
  { label: "Résumé direction",           query: "Génère un résumé AMDEC complet pour le rapport de direction" },
];

export default function Chat() {
  const [messages,  setMessages]  = useState([{
    role: "ai",
    text: "Bonjour ! Je suis votre assistant AMDEC pour SEAMTECH.\n\nPosez-moi des questions :\n• \"Quels sont les processus les plus critiques ?\"\n• \"Analyse les NC du processus maintenance\"\n• \"Quelles actions correctives sont en cours ?\"\n• \"Calcule l'IPR pour la NC X\"",
    sources: [],
  }]);
  const [input,     setInput]     = useState("");
  const [loading,   setLoading]   = useState(false);
  const [status,    setStatus]    = useState(null);
  const [streaming, setStreaming] = useState("");   // token en cours d'accumulation
  const messagesEndRef = useRef(null);
  const historique = messages
    .filter(m => m.role !== "ai" || m.text !== messages[0].text)
    .map(m => ({ role: m.role === "ai" ? "assistant" : "user", content: m.text }));

  useEffect(() => { messagesEndRef.current?.scrollIntoView({ behavior:"smooth" }); }, [messages, streaming]);

  useEffect(() => {
    getChatStatus().then(setStatus).catch(() => setStatus({ ollama: false }));
  }, []);

  const sendChat = async (q) => {
    const question = q || input.trim();
    if (!question || loading) return;
    setInput("");
    setMessages(prev => [...prev, { role:"user", text:question }]);
    setLoading(true);
    setStreaming("");

    let accumulated = "";
    let sources = [];

    await chatStream(question, historique, {
      onSources: (s, n) => { sources = s; },
      onToken:   (token) => { accumulated += token; setStreaming(accumulated); },
      onDone:    () => {
        setMessages(prev => [...prev, { role:"ai", text:accumulated, sources }]);
        setStreaming("");
        setLoading(false);
      },
      onError: (err) => {
        setMessages(prev => [...prev, { role:"ai", text:`❌ Erreur : ${err}`, sources:[] }]);
        setStreaming("");
        setLoading(false);
      },
    });
  };

  return (
    <div>
      <div className="page-title">Assistant IA — Analyse AMDEC</div>

      {status && (
        <div className={`alert ${status.ollama ? "alert-success" : "alert-error"}`}>
          {status.ollama
            ? `✅ Ollama connecté — Modèle : ${status.model} | ${status.chunks_indexes || 0} chunks RAG indexés`
            : "⚠️ Ollama non disponible. Démarrez Ollama : ollama serve"}
        </div>
      )}

      <div className="alert alert-info">
        Posez des questions en français sur vos NC, les risques, les actions correctives.
        Les réponses utilisent vos documents uploadés (RAG) + la base PostgreSQL.
      </div>

      <div className="panel">
        <div className="panel-title">💬 Chat IA contextuel</div>
        <div className="chat-area">
          <div className="chat-messages">
            {messages.map((m, i) => (
              <div key={i} className={`chat-msg ${m.role}`}>
                {m.text.split("\n").map((line, j) => (
                  <React.Fragment key={j}>{line}{j < m.text.split("\n").length-1 && <br/>}</React.Fragment>
                ))}
                {m.sources?.length > 0 && (
                  <div style={{marginTop:6,fontSize:10,opacity:0.7}}>
                    📎 Sources : {m.sources.join(", ")}
                  </div>
                )}
              </div>
            ))}
            {streaming && (
              <div className="chat-msg ai">
                {streaming}
                <span style={{display:"inline-block",width:8,height:14,background:"var(--primary)",marginLeft:3,animation:"pulse 0.8s infinite"}} />
              </div>
            )}
            {loading && !streaming && (
              <div className="chat-msg ai" style={{opacity:0.6}}>
                <span className="spinner" style={{borderTopColor:"var(--primary)",borderColor:"var(--border)"}}/>
                Recherche dans les documents...
              </div>
            )}
            <div ref={messagesEndRef}/>
          </div>
          <div className="chat-input-row">
            <input type="text" value={input} onChange={e=>setInput(e.target.value)}
              placeholder="Posez votre question..." onKeyDown={e=>e.key==="Enter"&&sendChat()} />
            <button className="btn btn-primary" onClick={()=>sendChat()} disabled={loading}>Envoyer</button>
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-title">🔍 Requêtes rapides</div>
        <div style={{display:"flex",gap:8,flexWrap:"wrap"}}>
          {QUICK_QUERIES.map(q=>(
            <button key={q.label} className="btn btn-outline btn-sm"
              onClick={()=>sendChat(q.query)} disabled={loading}>{q.label}</button>
          ))}
        </div>
      </div>
    </div>
  );
}

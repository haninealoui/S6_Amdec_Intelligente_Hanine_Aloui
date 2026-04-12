import React, { useState, useRef } from "react";
import { uploadFile } from "../utils/api";

export default function Import({ onRefresh, onNavigate }) {
  const [selectedFiles, setSelectedFiles] = useState([]);
  const [dragover,  setDragover]  = useState(false);
  const [loading,   setLoading]   = useState(false);
  const [logs,      setLogs]      = useState([]);
  const [results,   setResults]   = useState([]);
  const fileInputRef = useRef();

  const addLog = (msg, type="") => {
    const t = new Date().toLocaleTimeString();
    setLogs(prev => [...prev, { msg:`[${t}] ${msg}`, type }]);
  };

  const handleFiles = (files) => { setSelectedFiles(Array.from(files)); setResults([]); setLogs([]); };

  const analyseFiles = async () => {
    if (!selectedFiles.length) return;
    setLoading(true); setLogs([]); setResults([]);
    addLog(`${selectedFiles.length} fichier(s) sélectionné(s)`, "info");

    const res = [];
    for (const file of selectedFiles) {
      addLog(`Upload + traitement : ${file.name}...`);
      try {
        const fichier = await uploadFile(file);
        addLog(`✓ ${file.name} → ${fichier.nc_extraites} NC | ${fichier.chunks_crees} chunks RAG`, "info");
        res.push(fichier);
      } catch(e) {
        addLog(`✗ ${file.name} : ${e.message}`, "err");
      }
    }
    setResults(res);
    setLoading(false);
    onRefresh?.();
  };

  return (
    <div>
      <div className="page-title">Importer des fichiers</div>
      <div className="alert alert-info">
        Formats acceptés : <strong>xlsx, csv, pdf</strong> — Chaque fichier est automatiquement :
        analysé par llama3, les NC extraites calculées (AMDEC) et sauvegardées en PostgreSQL, et indexé dans ChromaDB (RAG).
      </div>

      <div className="panel">
        <div className="panel-title">📁 Zone de dépôt</div>
        <div className={`upload-zone ${dragover?"dragover":""}`}
          onClick={() => fileInputRef.current?.click()}
          onDragOver={e=>{e.preventDefault();setDragover(true);}}
          onDragLeave={()=>setDragover(false)}
          onDrop={e=>{e.preventDefault();setDragover(false);handleFiles(e.dataTransfer.files);}}>
          <input type="file" ref={fileInputRef} accept=".xlsx,.csv,.pdf" multiple
            style={{display:"none"}} onChange={e=>handleFiles(e.target.files)}/>
          <div className="upload-icon">📂</div>
          <div className="upload-text">Glissez vos fichiers ici ou <strong>cliquez pour parcourir</strong></div>
          <div style={{fontSize:11,color:"var(--text-light)",marginTop:6}}>xlsx, csv, pdf</div>
        </div>
      </div>

      {selectedFiles.length > 0 && (
        <div className="panel">
          <div className="panel-title">Fichiers sélectionnés ({selectedFiles.length})</div>
          {selectedFiles.map(f=>(
            <div key={f.name} style={{display:"flex",alignItems:"center",gap:8,padding:"6px 0",borderBottom:"1px solid var(--border)"}}>
              <span style={{fontSize:18}}>{f.name.endsWith(".pdf")?"📄":"📊"}</span>
              <div><div style={{fontWeight:500}}>{f.name}</div>
                <div style={{fontSize:11,color:"var(--text-light)"}}>{(f.size/1024).toFixed(1)} KB</div></div>
            </div>
          ))}
          <div style={{marginTop:12,display:"flex",gap:8}}>
            <button className="btn btn-primary" onClick={analyseFiles} disabled={loading}>
              {loading ? <><span className="spinner"/>Traitement...</> : "Analyser & Sauvegarder"}
            </button>
            <button className="btn btn-outline" onClick={()=>{setSelectedFiles([]);setLogs([]);setResults([]);}}>Effacer</button>
          </div>
        </div>
      )}

      {logs.length > 0 && (
        <div className="panel">
          <div className="panel-title">⚙ Traitement</div>
          <div className="log-box">
            {logs.map((l,i)=><div key={i} className={`log-entry ${l.type}`}>{l.msg}</div>)}
          </div>
        </div>
      )}

      {results.length > 0 && (
        <div className="panel">
          <div className="panel-title">✅ Résultats</div>
          {results.map(r=>(
            <div key={r.id} className={`alert ${r.statut==="done"?"alert-success":"alert-error"}`}>
              <strong>{r.nom_original}</strong> — {r.nc_extraites} NC extraites | {r.chunks_crees} chunks RAG
              {r.erreur && <span style={{marginLeft:8,fontSize:11}}>⚠ {r.erreur}</span>}
            </div>
          ))}
          <button className="btn btn-primary" onClick={()=>onNavigate("amdec")}>Voir le tableau AMDEC</button>
        </div>
      )}
    </div>
  );
}

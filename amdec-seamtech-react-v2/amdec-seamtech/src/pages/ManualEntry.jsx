import React, { useState } from "react";
import { getIPRPriority } from "../utils/amdec";
import { createManualNC } from "../utils/api";

const PROC_OPTS = ["PROCESSUS PRODUCTION","PROCESSUS MAINTENANCE ET SÉCURITÉ","PROCESSUS SUPPLY CHAIN",
  "PROCESSUS METHODES ET INDUSTRIALISATION","PROCESSUS RESSOURCES HUMAINES",
  "PROCESSUS DEVELOPPEMENT COMMERCIAL ET RELATIONS CLIENTS",
  "PROCESSUS PILOTAGE, SURVEILLANCE ET AMÉLIORATION CONTINUE"];
const SVC_OPTS  = ["SERVICE PRODUCTION","SERVICE MAINTENANCE","SERVICE QUALITE","SERVICE VOILERIE",
  "SERVICE SELLERIE NAUTIQUE","SERVICE SELLERIE AERONAUTIQUE","SERVICE COUPE","SERVICE METHODE","SERVICE SUPPLY CHAIN","SERVICE BE"];

const DEF = { processus:"",service:"",operation:"",nc:"",description:"",type_nc:"Process",
  source:"Audit Interne",intensite:"Mineure",frequence:"FRQ-002 : Ponctuelle",etat:"En cours",
  cause:"",responsable:"",delai_action:"" };

export default function ManualEntry({ onSaved }) {
  const [form,    setForm]    = useState(DEF);
  const [loading, setLoading] = useState(false);
  const [result,  setResult]  = useState(null);
  const [error,   setError]   = useState("");

  const set = k => e => setForm(f=>({...f,[k]:e.target.value}));

  const submit = async () => {
    if (!form.processus || !form.nc.trim()) { setError("Veuillez remplir Processus et NC."); return; }
    setError(""); setLoading(true);
    try {
      const nc = await createManualNC(form);
      setResult(nc);
      onSaved?.();
    } catch(e) { setError(e.message); }
    setLoading(false);
  };

  return (
    <div>
      <div className="page-title">Saisie manuelle d'une NC</div>
      <div className="panel">
        <div className="panel-title">Nouvelle fiche AMDEC</div>
        {error && <div className="alert alert-error">{error}</div>}
        <div className="form-grid">
          <div className="form-group">
            <label>Processus *</label>
            <select value={form.processus} onChange={set("processus")}>
              <option value="">-- Choisir --</option>
              {PROC_OPTS.map(p=><option key={p}>{p}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label>Service</label>
            <select value={form.service} onChange={set("service")}>
              <option value="">-- Choisir --</option>
              {SVC_OPTS.map(s=><option key={s}>{s}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label>Opération / Étape</label>
            <input value={form.operation} onChange={set("operation")} placeholder="Ex: Soudure haute fréquence"/>
          </div>
          <div className="form-group">
            <label>Responsable</label>
            <input value={form.responsable} onChange={set("responsable")} placeholder="Nom du responsable"/>
          </div>
          <div className="form-group" style={{gridColumn:"1/-1"}}>
            <label>Intitulé de la Non-Conformité *</label>
            <textarea rows={2} value={form.nc} onChange={set("nc")} placeholder="Décrivez la non-conformité..."/>
          </div>
          <div className="form-group" style={{gridColumn:"1/-1"}}>
            <label>Description détaillée</label>
            <textarea rows={2} value={form.description} onChange={set("description")} placeholder="Détails supplémentaires..."/>
          </div>
          <div className="form-group">
            <label>Type</label>
            <select value={form.type_nc} onChange={set("type_nc")}>
              {["Process","Produit","Système","Autres"].map(t=><option key={t}>{t}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label>Source</label>
            <select value={form.source} onChange={set("source")}>
              {["Audit Interne","Audit Certification","Contrôles Qualités","Réclamations Clients","Contrôle Opérationnel","Indicateurs"].map(s=><option key={s}>{s}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label>Intensité (Gravité)</label>
            <select value={form.intensite} onChange={set("intensite")}>
              {["Mineure","Majeure","Grave","Catastrophique"].map(i=><option key={i}>{i}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label>Fréquence</label>
            <select value={form.frequence} onChange={set("frequence")}>
              {["FRQ-002 : Ponctuelle","FRQ-001 : Répétitive","FRQ-003 : Très fréquente"].map(f=><option key={f}>{f}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label>Etat</label>
            <select value={form.etat} onChange={set("etat")}>
              {["En cours","Clôturée","Programmé(e)"].map(e=><option key={e}>{e}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label>Délai d'action</label>
            <input value={form.delai_action} onChange={set("delai_action")} placeholder="Ex: 2025-12-31"/>
          </div>
          <div className="form-group" style={{gridColumn:"1/-1"}}>
            <label>Cause connue</label>
            <textarea rows={2} value={form.cause} onChange={set("cause")} placeholder="Cause identifiée si connue..."/>
          </div>
        </div>
        <div style={{marginTop:14,display:"flex",gap:8}}>
          <button className="btn btn-primary" onClick={submit} disabled={loading}>
            {loading?<><span className="spinner"/>Analyse IA...</>:"Analyser & Sauvegarder"}
          </button>
          <button className="btn btn-outline" onClick={()=>{setForm(DEF);setResult(null);setError("");}}>Réinitialiser</button>
        </div>
      </div>

      {result && (
        <div className="panel">
          <div className="panel-title">✅ NC créée et sauvegardée (Réf: {result.reference})</div>
          <div className="cards-row">
            <div className="card"><div className="card-label">Gravité (G)</div><div className="card-value orange">{result.gravite}/10</div></div>
            <div className="card"><div className="card-label">Occurrence (O)</div><div className="card-value orange">{result.occurrence}/10</div></div>
            <div className="card"><div className="card-label">Détection (D)</div><div className="card-value orange">{result.detection}/10</div></div>
            <div className="card"><div className="card-label">IPR = G×O×D</div>
              <div className={`card-value ${result.ipr>200?"red":result.ipr>100?"orange":"green"}`}>{result.ipr}</div></div>
          </div>
          <div style={{marginTop:12}}>
            <div style={{marginBottom:8}}><strong>Effet :</strong> {result.effet}</div>
            <div style={{marginBottom:8}}><strong>Analyse IA :</strong> <em>{result.commentaire_ia}</em></div>
            <div>{getIPRPriority(result.ipr)} {result.ipr>200?"— Action immédiate requise":result.ipr>100?"— Planifier action corrective":"— Surveillance recommandée"}</div>
          </div>
        </div>
      )}
    </div>
  );
}

import React,{useState} from "react";
const API=process.env.REACT_APP_API_URL||"http://localhost:8000";
export default function Profile({user,token,onLogout,onUpdate}){
  const [form,setForm]=useState({nom:user?.nom||"",prenom:user?.prenom||"",entreprise:user?.entreprise||"",poste:user?.poste||"",password:"",confirm:""});
  const [saving,setSaving]=useState(false); const [success,setSuccess]=useState(""); const [error,setError]=useState("");
  const set=k=>e=>setForm(f=>({...f,[k]:e.target.value}));
  const save=async()=>{
    if(form.password&&form.password!==form.confirm){setError("Mots de passe différents.");return;}
    setSaving(true);setError("");setSuccess("");
    const body={nom:form.nom,prenom:form.prenom,entreprise:form.entreprise,poste:form.poste};
    if(form.password)body.password=form.password;
    try{
      const res=await fetch(`${API}/api/auth/profile`,{method:"PUT",headers:{"Content-Type":"application/json","Authorization":`Bearer ${token}`},body:JSON.stringify(body)});
      const data=await res.json(); if(!res.ok)throw new Error(data.detail||"Erreur");
      setSuccess("Profil mis à jour."); setForm(f=>({...f,password:"",confirm:""}));
      onUpdate&&onUpdate({...user,...body});
    }catch(e){setError(e.message);}
    setSaving(false);
  };
  const ROLES={admin:"Administrateur",responsable_qualite:"Responsable Qualité",utilisateur:"Utilisateur",lecteur:"Lecteur"};
  return(
    <div>
      <div className="page-title">Profil utilisateur</div>
      <div style={{display:"grid",gridTemplateColumns:"280px 1fr",gap:20}}>
        <div className="panel" style={{textAlign:"center",padding:24}}>
          <div style={{width:72,height:72,borderRadius:"50%",background:"linear-gradient(135deg,#1a3a5c,#2471a3)",display:"inline-flex",alignItems:"center",justifyContent:"center",fontSize:26,fontWeight:700,color:"white",marginBottom:14}}>
            {(user?.prenom||user?.nom||"U").charAt(0).toUpperCase()}
          </div>
          <div style={{fontWeight:700,fontSize:15,marginBottom:4}}>{user?.prenom} {user?.nom}</div>
          <div style={{fontSize:12,color:"var(--text-light)",marginBottom:8}}>{user?.email}</div>
          <span className="badge badge-blue">{ROLES[user?.role]||user?.role}</span>
          {user?.entreprise&&<div style={{fontSize:12,color:"var(--text-light)",marginTop:8}}>{user.entreprise}{user.poste&&<div>{user.poste}</div>}</div>}
          <hr style={{margin:"16px 0",border:"none",borderTop:"1px solid var(--border)"}}/>
          <button onClick={onLogout} style={{width:"100%",padding:"8px",borderRadius:5,border:"1px solid #e74c3c",background:"white",color:"#e74c3c",fontSize:12.5,fontWeight:500,cursor:"pointer"}}>Se déconnecter</button>
        </div>
        <div className="panel">
          <div className="panel-title">Modifier le profil</div>
          {error&&<div className="alert alert-error" style={{marginBottom:14}}>{error}</div>}
          {success&&<div className="alert alert-success" style={{marginBottom:14}}>{success}</div>}
          <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:12}}>
            {[["nom","Nom"],["prenom","Prénom"],["entreprise","Entreprise"],["poste","Poste"]].map(([k,l])=>(
              <div key={k} className="form-group"><label>{l}</label><input value={form[k]} onChange={set(k)}/></div>
            ))}
            <div className="form-group"><label>Nouveau mot de passe</label><input type="password" value={form.password} onChange={set("password")} placeholder="Vide = pas de changement"/></div>
            <div className="form-group"><label>Confirmer</label><input type="password" value={form.confirm} onChange={set("confirm")}/></div>
          </div>
          <div style={{marginTop:16}}>
            <button className="btn btn-primary" onClick={save} disabled={saving}>
              {saving?<><span className="spinner"/>Sauvegarde...</>:"Enregistrer les modifications"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

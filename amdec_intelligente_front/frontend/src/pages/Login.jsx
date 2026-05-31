import React,{useState} from "react";
const API=process.env.REACT_APP_API_URL||"http://localhost:8000";
export default function Login({onLogin}){
  const [mode,setMode]=useState("login");
  const [form,setForm]=useState({nom:"",prenom:"",email:"",password:"",entreprise:"",poste:""});
  const [error,setError]=useState(""); const [loading,setLoading]=useState(false);
  const set=k=>e=>setForm(f=>({...f,[k]:e.target.value}));
  const submit=async()=>{
    if(!form.email||!form.password){setError("Email et mot de passe requis.");return;}
    setError("");setLoading(true);
    try{
      const endpoint=mode==="login"?"/api/auth/login":"/api/auth/register";
      const body=mode==="login"?{email:form.email,password:form.password}:form;
      const res=await fetch(`${API}${endpoint}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
      const data=await res.json(); if(!res.ok)throw new Error(data.detail||"Erreur");
      localStorage.setItem("amdec_token",data.token); localStorage.setItem("amdec_user",JSON.stringify(data.user));
      onLogin(data.user,data.token);
    }catch(e){setError(e.message);}
    setLoading(false);
  };
  const inp={width:"100%",padding:"8px 10px",border:"1px solid #dde3ea",borderRadius:5,fontSize:13,boxSizing:"border-box"};
  const lbl={display:"block",fontSize:11,fontWeight:600,color:"#7f8c9a",marginBottom:4,textTransform:"uppercase",letterSpacing:"0.3px"};
  return(
    <div style={{minHeight:"100vh",display:"flex",alignItems:"center",justifyContent:"center",background:"linear-gradient(135deg,#1a3a5c 0%,#2471a3 100%)"}}>
      <div style={{background:"white",borderRadius:12,padding:"36px 40px",width:400,boxShadow:"0 20px 60px rgba(0,0,0,0.25)"}}>
        <div style={{textAlign:"center",marginBottom:28}}>
          <div style={{width:56,height:56,borderRadius:12,background:"linear-gradient(135deg,#1a3a5c,#2471a3)",display:"inline-flex",alignItems:"center",justifyContent:"center",marginBottom:14}}>
            <span style={{color:"white",fontSize:22,fontWeight:700}}>A</span>
          </div>
          <h2 style={{fontSize:18,fontWeight:700,color:"#1a2e3b",marginBottom:4}}>AMDEC Intelligent</h2>
          <p style={{fontSize:12,color:"#7f8c9a"}}>Gestion des Risques Produit/Process</p>
        </div>
        <div style={{display:"flex",marginBottom:24,border:"1px solid #dde3ea",borderRadius:6,overflow:"hidden"}}>
          {[["login","Connexion"],["register","Créer un compte"]].map(([m,l])=>(
            <button key={m} onClick={()=>{setMode(m);setError("");}}
              style={{flex:1,padding:"8px 0",border:"none",cursor:"pointer",fontSize:12.5,fontWeight:500,
                background:mode===m?"#1a3a5c":"white",color:mode===m?"white":"#7f8c9a",transition:"all 0.15s"}}>{l}</button>
          ))}
        </div>
        {error&&<div style={{background:"#fde8e8",color:"#922b21",padding:"8px 12px",borderRadius:5,fontSize:12.5,marginBottom:14,borderLeft:"3px solid #e74c3c"}}>{error}</div>}
        <div style={{display:"flex",flexDirection:"column",gap:12}}>
          {mode==="register"&&(
            <>
              <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:10}}>
                <div><label style={lbl}>Nom *</label><input value={form.nom} onChange={set("nom")} style={inp}/></div>
                <div><label style={lbl}>Prénom</label><input value={form.prenom} onChange={set("prenom")} style={inp}/></div>
              </div>
              <div><label style={lbl}>Entreprise</label><input value={form.entreprise} onChange={set("entreprise")} style={inp}/></div>
              <div><label style={lbl}>Poste</label><input value={form.poste} onChange={set("poste")} style={inp}/></div>
            </>
          )}
          <div><label style={lbl}>Email *</label><input type="email" value={form.email} onChange={set("email")} onKeyDown={e=>e.key==="Enter"&&submit()} style={inp}/></div>
          <div><label style={lbl}>Mot de passe *</label><input type="password" value={form.password} onChange={set("password")} onKeyDown={e=>e.key==="Enter"&&submit()} style={inp}/></div>
          <button onClick={submit} disabled={loading} style={{width:"100%",padding:"10px",borderRadius:5,border:"none",background:loading?"#7f8c9a":"#1a3a5c",color:"white",fontSize:13,fontWeight:600,cursor:loading?"not-allowed":"pointer",marginTop:4}}>
            {loading?"Connexion...":mode==="login"?"Se connecter":"Créer le compte"}
          </button>
        </div>
        {mode==="login"&&<div style={{textAlign:"center",marginTop:16,fontSize:11,color:"#7f8c9a"}}></div>}
      </div>
    </div>
  );
}

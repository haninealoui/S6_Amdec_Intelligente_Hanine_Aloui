import React,{useState} from "react";
export default function Header({user,onNavigate,onLogout}){
  const [open,setOpen]=useState(false);
  const date=new Date().toLocaleDateString("fr-FR",{weekday:"long",day:"numeric",month:"long",year:"numeric"});
  return(
    <header className="header">
      <h1>AMDEC Intelligente — Gestion des Risques Produit/Process</h1>
      <div style={{display:"flex",alignItems:"center",gap:16}}>
        <span style={{display:"flex",alignItems:"center",gap:6,color:"rgba(255,255,255,0.85)",fontSize:12}}>
          <span className="status-dot"/>Système actif
        </span>
        <span style={{fontSize:12,color:"rgba(255,255,255,0.7)"}}>{date}</span>
        {user&&(
          <div style={{position:"relative"}}>
            <button onClick={()=>setOpen(!open)} style={{display:"flex",alignItems:"center",gap:8,background:"rgba(255,255,255,0.15)",border:"none",borderRadius:6,padding:"5px 10px",cursor:"pointer",color:"white",fontSize:12}}>
              <div style={{width:26,height:26,borderRadius:"50%",background:"rgba(255,255,255,0.25)",display:"flex",alignItems:"center",justifyContent:"center",fontWeight:700,fontSize:12}}>
                {(user.prenom||user.nom||"U").charAt(0).toUpperCase()}
              </div>
              <span style={{maxWidth:120,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"}}>{user.prenom||user.nom}</span>
              <span style={{fontSize:10,opacity:0.7}}>▼</span>
            </button>
            {open&&(
              <>
                <div style={{position:"fixed",inset:0,zIndex:99}} onClick={()=>setOpen(false)}/>
                <div style={{position:"absolute",top:"calc(100% + 6px)",right:0,background:"white",borderRadius:8,boxShadow:"0 8px 24px rgba(0,0,0,0.15)",minWidth:200,zIndex:100,overflow:"hidden",border:"1px solid #dde3ea"}}>
                  <div style={{padding:"12px 16px",borderBottom:"1px solid #dde3ea"}}>
                    <div style={{fontWeight:600,fontSize:13,color:"#1a2e3b"}}>{user.prenom} {user.nom}</div>
                    <div style={{fontSize:11,color:"#7f8c9a",marginTop:2}}>{user.email}</div>
                    {user.entreprise&&<div style={{fontSize:11,color:"#7f8c9a"}}>{user.entreprise}</div>}
                  </div>
                  {[["Mon profil","profile","#1a2e3b",null],["Se déconnecter",null,"#c0392b","#fde8e8"]].map(([l,p,c,bg],i)=>(
                    <button key={i} onClick={()=>{p?onNavigate&&onNavigate(p):onLogout&&onLogout();setOpen(false);}}
                      style={{width:"100%",padding:"10px 16px",border:"none"+(i>0?";borderTop:1px solid #dde3ea":""),borderTop:i>0?"1px solid #dde3ea":"none",background:"white",textAlign:"left",cursor:"pointer",fontSize:13,color:c}}
                      onMouseEnter={e=>e.currentTarget.style.background=bg||"#f5f7fa"}
                      onMouseLeave={e=>e.currentTarget.style.background="white"}>{l}</button>
                  ))}
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </header>
  );
}

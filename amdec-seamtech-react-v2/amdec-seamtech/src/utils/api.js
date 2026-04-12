// ============================================================
// Client API — FastAPI Backend SEAMTECH
// ============================================================

const API_BASE = process.env.REACT_APP_API_URL || "http://localhost:8000";

async function apiFetch(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `Erreur ${res.status}`);
  }
  return res.json();
}

export const getDashboard   = () => apiFetch("/api/nc/dashboard");
export const getNCs         = (params = {}) => {
  const qs = new URLSearchParams(Object.fromEntries(Object.entries(params).filter(([,v])=>v!=null))).toString();
  return apiFetch(`/api/nc/${qs?"?"+qs:""}`);
};
export const createManualNC = (data) => apiFetch("/api/nc/manual", { method:"POST", body:JSON.stringify(data) });
export const updateNC       = (id, data) => apiFetch(`/api/nc/${id}`, { method:"PUT", body:JSON.stringify(data) });
export const deleteNC       = (id) => apiFetch(`/api/nc/${id}`, { method:"DELETE" });

export const uploadFile = async (file) => {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/files/upload`, { method:"POST", body:formData });
  if (!res.ok) { const e = await res.json().catch(()=>{}); throw new Error(e?.detail||`Erreur ${res.status}`); }
  return res.json();
};
export const getFiles  = () => apiFetch("/api/files/");
export const deleteFile = (id) => apiFetch(`/api/files/${id}`, { method:"DELETE" });

export const getKPIs   = (processus) =>
  apiFetch(`/api/kpis/${processus?"?processus="+encodeURIComponent(processus):""}`);

export const getChatStatus = () => apiFetch("/api/chat/status");

export async function chatStream(question, historique=[], { onToken, onSources, onDone, onError }) {
  try {
    const res = await fetch(`${API_BASE}/api/chat/stream`, {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({ question, historique }),
    });
    if (!res.ok) { const e=await res.json().catch(()=>{}); onError?.(e?.detail||`Erreur ${res.status}`); return; }
    const reader  = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream:true });
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        try {
          const ev = JSON.parse(line.slice(6));
          if (ev.type==="token")   onToken?.(ev.content);
          if (ev.type==="sources") onSources?.(ev.sources, ev.chunks);
          if (ev.type==="done")    onDone?.();
          if (ev.type==="error")   onError?.(ev.content);
        } catch {}
      }
    }
  } catch(e) { onError?.(e.message); }
}

export function exportCSV(rows) {
  const headers = ["Référence","Processus","Service","NC","Type","Source","Effet",
    "G","Occurrence","D","IPR","Priorité","Action Corrective","Action Préventive","Etat","Responsable","Délai"];
  const data = rows.map(r=>[
    r.reference,r.processus,r.service,r.nc,r.type_nc,r.source,r.effet,
    r.gravite,r.occurrence,r.detection,r.ipr,r.priorite,
    r.action_corrective,r.action_preventive,r.etat,r.responsable,r.delai_action,
  ].map(v=>`"${String(v??"").replace(/"/g,'""')}"`));
  const csv=[headers.join(","),...data.map(r=>r.join(","))].join("\n");
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob(["\uFEFF"+csv],{type:"text/csv;charset=utf-8;"}));
  a.download=`AMDEC_SEAMTECH_${new Date().toISOString().split("T")[0]}.csv`;
  a.click();
}

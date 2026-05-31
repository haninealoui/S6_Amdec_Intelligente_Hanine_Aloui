import json,logging,hashlib,os,base64,hmac,time
from datetime import datetime,timedelta
from fastapi import APIRouter,Depends,HTTPException
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import Optional
from app.db.database import get_db
from app.models.all_models import Utilisateur
logger=logging.getLogger(__name__); router=APIRouter(prefix="/api/auth",tags=["Auth"]); security=HTTPBearer(auto_error=False)
try:
    import bcrypt
    def hash_pw(p): return bcrypt.hashpw(p.encode(),bcrypt.gensalt(12)).decode()
    def verify_pw(p,h): return bcrypt.checkpw(p.encode(),h.encode())
except:
    def hash_pw(p):
        salt=os.urandom(32).hex(); return f"sha256${salt}${hashlib.sha256((salt+p).encode()).hexdigest()}"
    def verify_pw(p,h):
        if not h.startswith("sha256$"): return False
        _,s,hh=h.split("$"); return hashlib.sha256((s+p).encode()).hexdigest()==hh
SECRET="amdec-secret-2025"
def create_token(uid,email,role):
    payload=json.dumps({"sub":str(uid),"email":email,"role":role,"exp":int(time.time())+86400})
    enc=base64.b64encode(payload.encode()).decode(); sig=hmac.new(SECRET.encode(),enc.encode(),hashlib.sha256).hexdigest()
    return f"{enc}.{sig}"
def decode_token(token):
    try:
        enc,sig=token.rsplit(".",1); expected=hmac.new(SECRET.encode(),enc.encode(),hashlib.sha256).hexdigest()
        if sig!=expected: raise ValueError("Invalid")
        payload=json.loads(base64.b64decode(enc).decode())
        if payload.get("exp",0)<int(time.time()): raise ValueError("Expired")
        return payload
    except Exception as e: raise HTTPException(401,f"Token invalide: {e}")
class LoginReq(BaseModel): email:str; password:str
class RegisterReq(BaseModel): nom:str; prenom:Optional[str]=""; email:str; password:str; entreprise:Optional[str]=""; poste:Optional[str]=""
class UpdateReq(BaseModel): nom:Optional[str]=None; prenom:Optional[str]=None; entreprise:Optional[str]=None; poste:Optional[str]=None; password:Optional[str]=None
async def get_current_user(credentials:Optional[HTTPAuthorizationCredentials]=Depends(security),db:AsyncSession=Depends(get_db)):
    if not credentials: return None
    try:
        payload=decode_token(credentials.credentials); uid=int(payload.get("sub",0))
        r=await db.execute(select(Utilisateur).where(Utilisateur.id==uid)); return r.scalar_one_or_none()
    except: return None
@router.post("/login")
async def login(req:LoginReq,db:AsyncSession=Depends(get_db)):
    r=await db.execute(select(Utilisateur).where(Utilisateur.email==req.email.lower()))
    user=r.scalar_one_or_none()
    if not user or not verify_pw(req.password,user.password_hash): raise HTTPException(401,"Email ou mot de passe incorrect")
    if not user.actif: raise HTTPException(403,"Compte désactivé")
    user.last_login=datetime.utcnow(); await db.commit()
    return {"token":create_token(user.id,user.email,user.role),"user":{"id":user.id,"nom":user.nom,"prenom":user.prenom,"email":user.email,"role":user.role,"entreprise":user.entreprise,"poste":user.poste}}
@router.post("/register")
async def register(req:RegisterReq,db:AsyncSession=Depends(get_db)):
    r=await db.execute(select(Utilisateur).where(Utilisateur.email==req.email.lower()))
    if r.scalar_one_or_none(): raise HTTPException(400,"Email déjà utilisé")
    user=Utilisateur(nom=req.nom,prenom=req.prenom,email=req.email.lower(),password_hash=hash_pw(req.password),role="utilisateur",entreprise=req.entreprise,poste=req.poste)
    db.add(user); await db.commit(); await db.refresh(user)
    return {"token":create_token(user.id,user.email,user.role),"user":{"id":user.id,"nom":user.nom,"prenom":user.prenom,"email":user.email,"role":user.role}}
@router.get("/me")
async def get_me(user:Utilisateur=Depends(get_current_user)):
    if not user: raise HTTPException(401,"Non authentifié")
    return {"id":user.id,"nom":user.nom,"prenom":user.prenom,"email":user.email,"role":user.role,"entreprise":user.entreprise,"poste":user.poste}
@router.put("/profile")
async def update_profile(req:UpdateReq,user:Utilisateur=Depends(get_current_user),db:AsyncSession=Depends(get_db)):
    if not user: raise HTTPException(401,"Non authentifié")
    if req.nom: user.nom=req.nom
    if req.prenom: user.prenom=req.prenom
    if req.entreprise: user.entreprise=req.entreprise
    if req.poste: user.poste=req.poste
    if req.password: user.password_hash=hash_pw(req.password)
    await db.commit(); return {"ok":True}
@router.post("/logout")
async def logout(): return {"ok":True}

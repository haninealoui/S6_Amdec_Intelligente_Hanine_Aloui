from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from app.db.database import get_db
from app.models.all_models import Fichier
from app.models.all_models import NonConformite
from app.models.all_models import RagChunk
from app.services.upload_service import process_uploaded_file
from app.schemas.schemas import FichierResponse
from app.core.config import get_settings
from pathlib import Path
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/files", tags=["Fichiers"])
settings = get_settings()
ALLOWED = {"xlsx", "xls", "csv", "pdf"}


@router.post("/upload", response_model=FichierResponse)
async def upload_file(file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    ext = Path(file.filename).suffix.lstrip(".").lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"Extension non supportée: .{ext}")
    content = await file.read()
    if len(content) > settings.max_file_size_mb * 1024 * 1024:
        raise HTTPException(413, f"Fichier trop volumineux (max {settings.max_file_size_mb}MB)")
    fichier = await process_uploaded_file(db, content, file.filename,
                                          file.content_type or "application/octet-stream")
    await db.commit()
    return fichier


@router.get("/", response_model=list[FichierResponse])
async def list_files(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(Fichier).order_by(Fichier.created_at.desc()))
    return r.scalars().all()


@router.get("/{file_id}", response_model=FichierResponse)
async def get_file(file_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(Fichier).where(Fichier.id == file_id))
    f = r.scalar_one_or_none()
    if not f:
        raise HTTPException(404, "Fichier introuvable")
    return f


@router.delete("/{file_id}")
async def delete_file(file_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(Fichier).where(Fichier.id == file_id))
    f = r.scalar_one_or_none()
    if not f:
        raise HTTPException(404, "Fichier introuvable")
    await db.execute(delete(NonConformite).where(NonConformite.fichier_id == file_id))
    await db.execute(delete(RagChunk).where(RagChunk.fichier_id == file_id))
    try:
        Path(f.chemin).unlink(missing_ok=True)
    except Exception:
        pass
    await db.delete(f)
    await db.commit()
    return {"message": f"'{f.nom_original}' et ses données supprimés"}

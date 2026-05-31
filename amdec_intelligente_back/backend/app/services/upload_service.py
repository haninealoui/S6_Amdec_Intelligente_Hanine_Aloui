"""
Pipeline complet d'upload :
1. Sauvegarde disque
2. Extraction texte + NC structurées (Excel/CSV) ou via LLM (PDF)
3. Calcul AMDEC pour chaque NC
4. Sauvegarde NC en PostgreSQL
5. Chunking + indexation RAG (ChromaDB)
"""
import uuid
import logging
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.all_models import Fichier
from app.models.all_models import RagChunk
from app.models.all_models import NonConformite
from app.services.file_parser import extract_text_and_ncs, chunk_text, handle_missing
from app.services.amdec_service import compute_amdec
from app.rag.rag_service import index_chunks, extract_ncs_via_llm, generate_nc_effet
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


async def process_uploaded_file(
    db: AsyncSession,
    file_content: bytes,
    filename: str,
    content_type: str,
) -> Fichier:
    """
    Pipeline complet. Retourne le Fichier sauvegardé.
    """
    # ── 1. Sauvegarde disque ─────────────────────────────────
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    extension = Path(filename).suffix.lstrip(".")
    nom_stockage = f"{uuid.uuid4().hex}.{extension}"
    chemin = upload_dir / nom_stockage
    chemin.write_bytes(file_content)
    logger.info(f"Fichier sauvegardé : {chemin} ({len(file_content)//1024}KB)")

    # ── 2. Entrée BD ─────────────────────────────────────────
    fichier = Fichier(
        nom_original=filename, nom_stockage=nom_stockage,
        chemin=str(chemin), taille_bytes=len(file_content),
        type_mime=content_type, extension=extension, statut="processing",
    )
    db.add(fichier)
    await db.flush()
    await db.refresh(fichier)

    try:
        # ── 3. Extraction texte + NC structurées ─────────────
        logger.info(f"Extraction texte : {filename}")
        texte, ncs_structurees = extract_text_and_ncs(str(chemin), extension, filename)
        fichier.contenu_texte = texte[:100_000]

        # ── 4. Si PDF → extraction NC via LLM ────────────────
        if extension.lower() == "pdf" and not ncs_structurees:
            logger.info("PDF détecté → extraction NC via llama3...")
            ncs_structurees = extract_ncs_via_llm(texte)
            logger.info(f"{len(ncs_structurees)} NC extraites par LLM")

        # ── 5. Calcul AMDEC + génération effet + sauvegarde NC ─
        nc_count = 0
        for nc_dict in ncs_structurees:
            try:
                # Calcul AMDEC (utilise G/O/D numériques si présents, sinon libellés)
                amdec = compute_amdec(
                    intensite=nc_dict.get("intensite") or "",
                    frequence=nc_dict.get("frequence") or "",
                    etat=nc_dict.get("etat") or "",
                    g_raw=nc_dict.get("gravite"),
                    f_raw=nc_dict.get("occurrence"),
                    d_raw=nc_dict.get("detection"),
                )
                nc_dict.update(amdec)

                # Effet si manquant
                if not nc_dict.get("effet"):
                    nc_dict["effet"] = generate_nc_effet(
                        nc_dict.get("nc", ""),
                        nc_dict.get("processus", "")
                    )

                nc_dict["fichier_id"] = fichier.id
                if not nc_dict.get("commentaire_ia"):
                    nc_dict["commentaire_ia"] = (
                        f"IPR={amdec['ipr']} [{amdec['priorite']}] — "
                        f"Extrait de {filename}"
                    )

                # Nettoyer les clés inconnues du modèle
                valid_cols = {c.name for c in NonConformite.__table__.columns}
                nc_dict_clean = {k: v for k, v in nc_dict.items() if k in valid_cols}

                nc = NonConformite(**nc_dict_clean)
                db.add(nc)
                nc_count += 1
            except Exception as e:
                logger.error(f"Erreur NC #{nc_count}: {e}")
                continue

        await db.flush()
        logger.info(f"{nc_count} NC sauvegardées en BD")

        # ── 6. Chunking + Indexation RAG ─────────────────────
        logger.info("Indexation RAG (ChromaDB)...")
        chunks = chunk_text(texte, chunk_size=800, overlap=150)
        chroma_ids = index_chunks(chunks, filename, fichier.id)

        # Référence chunks en BD
        for i, (chunk_val, chroma_id) in enumerate(zip(chunks, chroma_ids)):
            db.add(RagChunk(
                fichier_id=fichier.id,
                chroma_id=chroma_id,
                contenu=chunk_val[:2000],
                source=filename,
                chunk_index=i,
            ))

        # ── 7. Mise à jour statut ─────────────────────────────
        fichier.statut = "done"
        fichier.nc_extraites = nc_count
        fichier.chunks_crees = len(chunks)
        fichier.rag_indexe = True
        fichier.processed_at = datetime.now(timezone.utc)
        await db.flush()
        logger.info(f"✓ {filename} → {nc_count} NC | {len(chunks)} chunks RAG")

    except Exception as e:
        logger.error(f"Erreur pipeline {filename}: {e}", exc_info=True)
        fichier.statut = "error"
        fichier.erreur = str(e)[:500]
        await db.flush()

    return fichier

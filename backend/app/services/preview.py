"""Render dei documenti per l'anteprima visiva nel frontend.

Le anteprime sono derivate dall'originale e quindi altrettanto sensibili:
vengono salvate cifrate e i file temporanei usati da LibreOffice esistono solo
per la durata della conversione. I byte restituiti alle API restano in memoria.
"""

import asyncio
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

import fitz

from app.config import settings
from app.services.secure_storage import (
    StorageEncryptionError,
    read_decrypted,
    read_source,
    write_encrypted,
)

_locks: dict[uuid.UUID, asyncio.Lock] = {}


def _preview_dir(document_id: uuid.UUID) -> Path:
    return Path(settings.upload_dir) / "preview" / str(document_id)


def _cached_pdf(cache: Path, source: Path) -> bytes | None:
    if (
        not cache.is_file()
        or cache.stat().st_size == 0
        or cache.stat().st_mtime < source.stat().st_mtime
    ):
        return None
    try:
        return read_decrypted(cache)
    except (OSError, StorageEncryptionError):
        return None


async def render_to_pdf(source: Path, document_id: uuid.UUID) -> bytes:
    """Converte DOCX/XLSX in PDF, restituendo i byte senza copie plaintext."""
    soffice = shutil.which("soffice")
    if not soffice:
        raise RuntimeError(
            "LibreOffice non è disponibile: impossibile generare l'anteprima PDF"
        )
    if not source.is_file():
        raise FileNotFoundError("File originale non disponibile")

    cache = _preview_dir(document_id) / f"{document_id}.pdf.enc"
    cached = _cached_pdf(cache, source)
    if cached is not None:
        return cached

    lock = _locks.setdefault(document_id, asyncio.Lock())
    async with lock:
        cached = _cached_pdf(cache, source)
        if cached is not None:
            return cached

        data = read_source(source)
        with tempfile.TemporaryDirectory(prefix="docusense-render-") as folder:
            workdir = Path(folder)
            original = workdir / f"document{source.suffix}"
            original.write_bytes(data)
            profile = workdir / "lo-profile"
            command = [
                soffice,
                "--headless",
                "--norestore",
                "--convert-to",
                "pdf",
                "--outdir",
                str(workdir),
                str(original),
                f"-env:UserInstallation={profile.as_uri()}",
            ]
            result = await asyncio.to_thread(
                subprocess.run,
                command,
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            converted = workdir / "document.pdf"
            if (
                result.returncode != 0
                or not converted.is_file()
                or converted.stat().st_size == 0
            ):
                detail = (result.stderr or result.stdout or "errore sconosciuto").strip()[:300]
                raise RuntimeError(f"Conversione PDF fallita: {detail}")
            pdf = converted.read_bytes()

        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.unlink(missing_ok=True)
        write_encrypted(cache, pdf)
        return pdf


def render_page(data: bytes, page_number: int) -> bytes:
    """Renderizza una pagina del PDF come PNG, senza cache su disco."""
    if page_number < 1:
        raise IndexError("Numero di pagina non valido")

    with fitz.open(stream=data, filetype="pdf") as document:
        if page_number > document.page_count:
            raise IndexError("Pagina non presente nel documento")
        pixmap = document.load_page(page_number - 1).get_pixmap(
            matrix=fitz.Matrix(1.4, 1.4),
            alpha=False,
        )
        return pixmap.tobytes("png")

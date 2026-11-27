"""Render dei documenti per l'anteprima visiva nel frontend."""

import asyncio
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

import fitz

from app.config import settings

_locks: dict[uuid.UUID, asyncio.Lock] = {}


def _preview_dir(document_id: uuid.UUID) -> Path:
    return Path(settings.upload_dir) / "preview" / str(document_id)


async def render_to_pdf(path: Path, document_id: uuid.UUID) -> Path:
    """Converte DOCX/XLSX in PDF, riutilizzando la copia già generata."""
    soffice = shutil.which("soffice")
    if not soffice:
        raise RuntimeError(
            "LibreOffice non è disponibile: impossibile generare l'anteprima PDF"
        )
    if not path.is_file():
        raise FileNotFoundError("File originale non disponibile")

    destination_dir = _preview_dir(document_id)
    destination_dir.mkdir(parents=True, exist_ok=True)
    output = destination_dir / f"{document_id}.pdf"
    if (
        output.is_file()
        and output.stat().st_size > 0
        and output.stat().st_mtime >= path.stat().st_mtime
    ):
        return output

    lock = _locks.setdefault(document_id, asyncio.Lock())
    async with lock:
        if (
            output.is_file()
            and output.stat().st_size > 0
            and output.stat().st_mtime >= path.stat().st_mtime
        ):
            return output
        profile = Path(tempfile.gettempdir()) / f"docusense-lo-{uuid.uuid4()}"
        command = [
            soffice,
            "--headless",
            "--norestore",
            "--convert-to",
            "pdf",
            "--outdir",
            str(destination_dir),
            str(path),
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
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        detail = (result.stderr or result.stdout or "errore sconosciuto").strip()[:300]
        raise RuntimeError(f"Conversione PDF fallita: {detail}")
    return output


def render_page(path: Path, document_id: uuid.UUID, page_number: int) -> bytes:
    """Renderizza una pagina del PDF come PNG, con cache su disco."""
    if page_number < 1:
        raise IndexError("Numero di pagina non valido")
    if not path.is_file():
        raise FileNotFoundError("File PDF non disponibile")

    cache = _preview_dir(document_id) / f"page-{page_number}.png"
    if (
        cache.is_file()
        and cache.stat().st_size > 0
        and cache.stat().st_mtime >= path.stat().st_mtime
    ):
        return cache.read_bytes()

    with fitz.open(str(path)) as document:
        if page_number > document.page_count:
            raise IndexError("Pagina non presente nel documento")
        pixmap = document.load_page(page_number - 1).get_pixmap(
            matrix=fitz.Matrix(1.4, 1.4),
            alpha=False,
        )
        data = pixmap.tobytes("png")

    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(data)
    return data

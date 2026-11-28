"""Estrazione del testo da PDF, DOCX, XLSX e TXT con metadati di posizione."""

import io
import re
from dataclasses import dataclass
from pathlib import Path

import fitz
import pytesseract
from docx import Document as DocxDocument
from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader

from app.config import settings
from app.services.secure_storage import read_source

SUPPORTED_EXTENSIONS = {"pdf", "docx", "xlsx", "txt"}


@dataclass
class Segment:
    content: str
    page_number: int | None = None
    sheet_name: str | None = None
    paragraph_index: int | None = None
    row_number: int | None = None
    section: str | None = None


@dataclass
class ChunkDraft:
    content: str
    location: str
    page_number: int | None = None
    sheet_name: str | None = None
    paragraph_index: int | None = None
    row_number: int | None = None


def _clean(text: object) -> str:
    return " ".join(str(text).split())


def _split_text(text: str, size: int, overlap: int) -> list[str]:
    """Suddivide il testo in finestre di parole con sovrapposizione."""
    words = text.split()
    if len(text) <= size or not words:
        return [text]

    pieces: list[str] = []
    start = 0
    while start < len(words):
        end, length = start, 0
        while end < len(words) and length + len(words[end]) + 1 <= size:
            length += len(words[end]) + 1
            end += 1
        if end == start:
            end = start + 1
        pieces.append(" ".join(words[start:end]))
        if end >= len(words):
            break

        back, new_start = 0, end
        while new_start > start and back < overlap:
            new_start -= 1
            back += len(words[new_start]) + 1
        start = new_start
    return pieces


def extract_pdf(data: bytes) -> tuple[list[Segment], int, bool]:
    """Estrae testo dai PDF; usa OCR sulle pagine con testo selezionabile assente."""
    reader = PdfReader(io.BytesIO(data))
    segments: list[Segment] = []
    used_ocr = False

    with fitz.open(stream=data, filetype="pdf") as rendered:
        for page_no, page in enumerate(reader.pages, start=1):
            text = _clean(page.extract_text() or "")
            if len(text) < 40 and page_no <= len(rendered):
                pixmap = rendered[page_no - 1].get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                image = Image.open(io.BytesIO(pixmap.tobytes("png")))
                try:
                    text = _clean(
                        pytesseract.image_to_string(image, lang="ita+eng")
                    )
                except pytesseract.TesseractError:
                    text = _clean(pytesseract.image_to_string(image, lang="eng"))
                used_ocr = True

            for para_no, raw in enumerate(re.split(r"\n\s*\n", text), start=1):
                content = _clean(raw)
                if len(content) >= 15:
                    segments.append(
                        Segment(content, page_number=page_no, paragraph_index=para_no)
                    )
    return segments, len(reader.pages), used_ocr


def extract_docx(data: bytes) -> tuple[list[Segment], int, bool]:
    document = DocxDocument(io.BytesIO(data))
    segments: list[Segment] = []

    for para_no, paragraph in enumerate(document.paragraphs, start=1):
        content = _clean(paragraph.text)
        if len(content) >= 15:
            style = paragraph.style.name if paragraph.style is not None else None
            if style and not any(
                key in style.lower() for key in ("heading", "titolo", "intestazione")
            ):
                style = None
            segments.append(
                Segment(content, paragraph_index=para_no, section=style)
            )

    for table_no, table in enumerate(document.tables, start=1):
        section = f"Tabella {table_no}"
        for row_no, row in enumerate(table.rows, start=1):
            cells = [_clean(cell.text) for cell in row.cells]
            cells = [cell for cell in cells if cell]
            if not cells:
                continue
            content = f"{section}, riga {row_no}: " + " | ".join(cells)
            segments.append(
                Segment(content, row_number=row_no, section=section)
            )

    # Intestazioni e piè di pagina possono contenere nominativi che non compaiono
    # nel corpo: vanno indicizzati (e quindi sanificati) come il resto del testo.
    for section_no, doc_section in enumerate(document.sections, start=1):
        for label, container in (
            ("Intestazione", doc_section.header),
            ("Piè di pagina", doc_section.footer),
        ):
            section_name = f"{label} {section_no}"
            for para_no, paragraph in enumerate(container.paragraphs, start=1):
                content = _clean(paragraph.text)
                if len(content) >= 15:
                    segments.append(
                        Segment(
                            content,
                            paragraph_index=para_no,
                            section=section_name,
                        )
                    )
            for table in container.tables:
                for row_no, row in enumerate(table.rows, start=1):
                    cells = [_clean(cell.text) for cell in row.cells]
                    cells = [cell for cell in cells if cell]
                    if not cells:
                        continue
                    content = f"{section_name}, riga {row_no}: " + " | ".join(cells)
                    segments.append(
                        Segment(content, row_number=row_no, section=section_name)
                    )

    return segments, 0, False


def extract_xlsx(data: bytes) -> tuple[list[Segment], int, bool]:
    workbook = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    segments: list[Segment] = []
    sheet_count = len(workbook.worksheets)

    for sheet in workbook.worksheets:
        headers: list[str] = []
        for row_no, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            values = [_clean(value) for value in row if value is not None]
            values = [value for value in values if value]
            if not values:
                continue

            if row_no == 1:
                headers = values
                content = f"{sheet.title}, riga 1 (intestazioni): " + " | ".join(values)
            elif headers:
                fields = []
                for index, value in enumerate(values):
                    key = headers[index] if index < len(headers) else f"Colonna {index + 1}"
                    fields.append(f"{key}: {value}")
                content = f"{sheet.title}, riga {row_no}: " + "; ".join(fields)
            else:
                content = f"{sheet.title}, riga {row_no}: " + " | ".join(values)

            segments.append(
                Segment(content, sheet_name=sheet.title, row_number=row_no)
            )

    workbook.close()
    return segments, sheet_count, False


def extract_txt(data: bytes) -> tuple[list[Segment], int, bool]:
    raw = data
    text = ""
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if not text:
        text = raw.decode("utf-8", errors="replace")

    segments: list[Segment] = []
    for para_no, raw_paragraph in enumerate(re.split(r"\n\s*\n", text), start=1):
        content = _clean(raw_paragraph)
        if len(content) >= 15:
            segments.append(Segment(content, paragraph_index=para_no))
    return segments, 0, False


def _location_of(segments: list[Segment]) -> str:
    first, last = segments[0], segments[-1]
    parts: list[str] = []

    if first.sheet_name:
        label = f"Foglio '{first.sheet_name}'"
        if first.row_number is not None:
            if last.row_number is not None and last.row_number != first.row_number:
                label += f" · Righe {first.row_number}-{last.row_number}"
            else:
                label += f" · Riga {first.row_number}"
        parts.append(label)
    elif first.page_number is not None:
        if last.page_number != first.page_number:
            parts.append(f"Pagine {first.page_number}-{last.page_number}")
        else:
            parts.append(f"Pagina {first.page_number}")
        if first.paragraph_index is not None:
            if last.paragraph_index != first.paragraph_index:
                parts.append(
                    f"Paragrafi {first.paragraph_index}-{last.paragraph_index}"
                )
            else:
                parts.append(f"Paragrafo {first.paragraph_index}")
    elif first.section:
        parts.append(first.section)
        if first.row_number is not None:
            parts.append(f"Riga {first.row_number}")
        elif first.paragraph_index is not None:
            parts.append(f"Paragrafo {first.paragraph_index}")
    elif first.paragraph_index is not None:
        if last.paragraph_index != first.paragraph_index:
            parts.append(
                f"Paragrafi {first.paragraph_index}-{last.paragraph_index}"
            )
        else:
            parts.append(f"Paragrafo {first.paragraph_index}")

    return " · ".join(parts) if parts else "Documento"


def _same_source(current: list[Segment], incoming: list[Segment]) -> bool:
    """Evita di unire chunk provenienti da pagine o fogli diversi."""
    if not current or not incoming:
        return False
    first, next_first = current[0], incoming[0]
    return (
        first.page_number == next_first.page_number
        and first.sheet_name == next_first.sheet_name
    )


def extract_segments(
    source: Path | bytes, file_type: str
) -> tuple[list[Segment], int, bool]:
    """Estrae segmenti grezzi, conteggio pagine/fogli e flag OCR.

    ``source`` può essere un percorso (cifrato o legacy) oppure byte già in
    memoria: in entrambi i casi i parser ricevono solo byte, mai un file
    plaintext temporaneo.
    """
    extractors = {
        "pdf": extract_pdf,
        "docx": extract_docx,
        "xlsx": extract_xlsx,
        "txt": extract_txt,
    }
    extractor = extractors.get(file_type)
    if extractor is None:
        raise ValueError(f"Formato non supportato: {file_type}")
    return extractor(read_source(source))


def chunk_segments(segments: list[Segment]) -> list[ChunkDraft]:
    """Trasforma i segmenti estratti in chunk pronti per l'embedding."""
    if not segments:
        return []

    # Ogni segmento viene eventualmente diviso in finestre con overlap.
    pieces: list[tuple[list[Segment], str]] = []
    for segment in segments:
        for part in _split_text(segment.content, settings.chunk_size, settings.chunk_overlap):
            pieces.append(([segment], part))

    # Unisce segmenti brevi adiacenti per ridurre il numero di chunk.
    merged: list[tuple[list[Segment], str]] = []
    buffer_segments: list[Segment] = []
    buffer_text = ""
    for owners, text in pieces:
        candidate = f"{buffer_text}\n{text}" if buffer_text else text
        if buffer_segments and (
            not _same_source(buffer_segments, owners)
            or len(candidate) > settings.chunk_size
        ):
            merged.append((buffer_segments, buffer_text))
            buffer_segments, buffer_text = [], ""
        buffer_segments.extend(owners)
        buffer_text = f"{buffer_text}\n{text}" if buffer_text else text
    if buffer_segments:
        merged.append((buffer_segments, buffer_text))

    drafts = [
        ChunkDraft(
            content=text.strip(),
            location=_location_of(owners),
            page_number=owners[0].page_number,
            sheet_name=owners[0].sheet_name,
            paragraph_index=owners[0].paragraph_index,
            row_number=owners[0].row_number,
        )
        for owners, text in merged
        if text.strip()
    ]
    return drafts


def extract_and_chunk(
    source: Path | bytes, file_type: str
) -> tuple[list[ChunkDraft], int, bool]:
    """Restituisce chunk pronti per l'embedding, pagine/fogli e flag OCR."""
    segments, page_count, used_ocr = extract_segments(source, file_type)
    return chunk_segments(segments), page_count, used_ocr

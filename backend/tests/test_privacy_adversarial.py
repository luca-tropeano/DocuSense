"""Test avversariali della modalità anonima.

I pattern noti non bastano: il testo proveniente da OCR, DOCX e XLSX può
contenere identificativi con separatori insoliti, spaziature irregolari e
metadati liberi. Ogni caso deve essere sanificato oppure bloccare l'elaborazione.
"""

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytesseract
from docx import Document as DocxDocument
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont

from app.config import settings
from app.services import ollama, privacy
from app.services.ingestion import extract_segments
from app.services.jobs import sanitize_anonymous_segments
from app.services.privacy import (
    SanitizationError,
    sanitize_filename,
    sanitize_text,
    verify_clean,
)

OBFUSCATED_VALUES = (
    "mario . rossi @ example . com",
    "mario.rossi(at)example.com",
    "IT60\u00a0X054\u200b2811101000000123456",
    "4111 1111 1111 1111",
    "+39\u200b333 1234567",
)
CANONICAL_VALUES = (
    "mario.rossi@example.com",
    "IT60X0542811101000000123456",
    "4111111111111111",
    "+39 333 1234567",
)
IDENTIFIABLE_VALUES = CANONICAL_VALUES + ("Mario Rossi", "Roma", "RSSMRA80A01H501U")


def _serialized_segments(segments: list[object]) -> str:
    return json.dumps([vars(segment) for segment in segments], ensure_ascii=False)


class PrivacyAdversarialTests(unittest.TestCase):
    def test_obfuscated_separators_are_not_persisted(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(privacy, "ner_available", return_value=True),
        ):
            text = "Contatti: " + "; ".join(OBFUSCATED_VALUES) + "."
            clean = sanitize_text(text).text
            verify_clean(clean)
            for value in OBFUSCATED_VALUES + CANONICAL_VALUES:
                self.assertNotIn(value, clean)

    def test_context_only_identifiers_are_not_persisted(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(privacy, "ner_available", return_value=True),
        ):
            text = (
                "Il paziente nato il 12/04/1980 a Milano è dipendente "
                "della Ditta Rossi Srl."
            )
            clean = sanitize_text(text).text
            verify_clean(clean)
            for value in ("12/04/1980", "Milano", "Rossi Srl"):
                self.assertNotIn(value, clean)

    def test_docx_header_footer_and_table_are_sanitized(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            document = DocxDocument()
            document.add_paragraph("Il paziente Mario Rossi è stato visitato a Roma.")
            table = document.add_table(rows=1, cols=2)
            table.rows[0].cells[0].text = "Contatto mario.rossi@example.com"
            table.rows[0].cells[1].text = "Codice RSSMRA80A01H501U"
            document.sections[0].header.paragraphs[0].text = "Intestazione Mario Rossi"
            document.sections[0].footer.paragraphs[0].text = (
                "Redatto a Roma il 28 novembre"
            )
            path = Path(folder) / "documento.docx"
            document.save(path)

            segments, _, _ = extract_segments(path, "docx")
            self.assertTrue(
                any("Intestazione" in (item.section or "") for item in segments)
            )
            self.assertTrue(
                any("Piè di pagina" in (item.section or "") for item in segments)
            )
            with (
                patch.object(settings, "privacy_mode", "anon"),
                patch.object(privacy, "ner_available", return_value=True),
            ):
                serialized = _serialized_segments(sanitize_anonymous_segments(segments))
            for value in IDENTIFIABLE_VALUES:
                self.assertNotIn(value, serialized)

    def test_xlsx_sheet_name_header_and_cells_are_sanitized(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "Mario Rossi"
            sheet.append(["email", "luogo"])
            sheet.append(["mario.rossi@example.com", "Roma"])
            path = Path(folder) / "documento.xlsx"
            workbook.save(path)

            segments, _, _ = extract_segments(path, "xlsx")
            with (
                patch.object(settings, "privacy_mode", "anon"),
                patch.object(privacy, "ner_available", return_value=True),
            ):
                serialized = _serialized_segments(sanitize_anonymous_segments(segments))
            for value in IDENTIFIABLE_VALUES:
                self.assertNotIn(value, serialized)

    def test_ocr_text_is_sanitized(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            image = Image.new("RGB", (1000, 220), "white")
            draw = ImageDraw.Draw(image)
            font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
            font = ImageFont.truetype(font_path, 34)
            draw.text((20, 20), "Mario Rossi", fill="black", font=font)
            draw.text((20, 100), "mario.rossi@example.com", fill="black", font=font)
            path = Path(folder) / "scansione.png"
            image.save(path)
            ocr = " ".join(pytesseract.image_to_string(image, lang="ita+eng").split())
            self.assertTrue(
                any(value in ocr for value in ("Mario Rossi", "mario.rossi@example.com"))
            )

            with (
                patch.object(settings, "privacy_mode", "anon"),
                patch.object(privacy, "ner_available", return_value=True),
            ):
                clean = sanitize_text(ocr).text
                verify_clean(clean)
            for value in ("Mario Rossi", "mario.rossi@example.com"):
                self.assertNotIn(value, clean)

    def test_ollama_payloads_contain_only_sanitized_text(self) -> None:
        async def scenario() -> None:
            client = AsyncMock()
            response = MagicMock()
            response.status_code = 200
            response.json.return_value = {"embeddings": [[0.1]]}
            client.post.return_value = response

            with (
                patch.object(settings, "privacy_mode", "anon"),
                patch.object(settings, "embedding_dim", 1),
                patch.object(privacy, "ner_available", return_value=True),
                patch.object(ollama, "get_client", return_value=client),
            ):
                await ollama.embed(["Contatto mario.rossi@example.com"])
                embedded = json.dumps(client.post.call_args.kwargs["json"])
                self.assertNotIn("mario.rossi@example.com", embedded)

                response.json.return_value = {"message": {"content": "risposta"}}
                await ollama.generate("system", "Domanda di Mario Rossi")
                generated = json.dumps(client.post.call_args.kwargs["json"])
                self.assertNotIn("Mario Rossi", generated)

        asyncio.run(scenario())

    def test_unreliable_sanitization_blocks_instead_of_indexing(self) -> None:
        text = "; ".join(OBFUSCATED_VALUES)
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(privacy, "ner_available", return_value=True),
            # Simula una redaction che non sostituisce davvero il valore:
            # verify_clean deve comunque bloccare il documento.
            patch.object(privacy, "_token", side_effect=lambda _kind, value: value),
        ):
            with self.assertRaises(SanitizationError):
                sanitize_text(text)
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(privacy, "ner_available", return_value=False),
        ):
            with self.assertRaises(SanitizationError):
                sanitize_text(text)

    def test_adversarial_filename_is_opaque(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(settings, "jwt_secret", "chiave-di-test"),
        ):
            filename = sanitize_filename(
                "contratto Mario Rossi (at) example.com.pdf"
            )
            self.assertTrue(filename.endswith(".pdf"))
            for value in ("Mario", "Rossi", "example.com"):
                self.assertNotIn(value, filename)


if __name__ == "__main__":
    unittest.main()

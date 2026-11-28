"""Test della cifratura at-rest degli originali in modalità non anonima."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from docx import Document as DocxDocument
from openpyxl import Workbook

from app.config import settings
from app.services import preview
from app.services.excel import analyze_workbook, preview_workbook
from app.services.ingestion import extract_segments
from app.services.jobs import _fingerprint
from app.services.secure_storage import (
    MAGIC,
    StorageEncryptionError,
    decrypt_bytes,
    encrypt_bytes,
    is_encrypted,
    migrate_legacy_originals,
    read_decrypted,
    validate_storage_key,
    write_encrypted,
)

KEY = "chiave-di-test-lunga-e-casuale-1234567890"


def _pdf_bytes(text: str) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text, fontsize=11)
    data = document.tobytes()
    document.close()
    return data


def _docx_bytes(text: str) -> bytes:
    document = DocxDocument()
    document.add_paragraph(text)
    table = document.add_table(rows=1, cols=1)
    table.rows[0].cells[0].text = text
    with tempfile.TemporaryFile() as handle:
        document.save(handle)
        handle.seek(0)
        return handle.read()


def _xlsx_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Cervelletto", "Altro"])
    sheet.append([42, 1])
    with tempfile.TemporaryFile() as handle:
        workbook.save(handle)
        handle.seek(0)
        return handle.read()


class EncryptedStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.key_patch = patch.object(settings, "storage_encryption_key", KEY)
        self.key_patch.start()
        self.addCleanup(self.key_patch.stop)

    def test_roundtrip_and_random_salt(self) -> None:
        first = encrypt_bytes(b"contenuto riservato")
        second = encrypt_bytes(b"contenuto riservato")
        self.assertTrue(first.startswith(MAGIC))
        self.assertNotEqual(first, second)
        self.assertEqual(decrypt_bytes(first), b"contenuto riservato")

    def test_tampering_and_wrong_key_are_rejected(self) -> None:
        data = encrypt_bytes(b"contenuto riservato")
        tampered = data[:-1] + bytes([data[-1] ^ 0x01])
        with self.assertRaises(StorageEncryptionError):
            decrypt_bytes(tampered)
        with patch.object(settings, "storage_encryption_key", KEY + "-sbagliata"):
            with self.assertRaises(StorageEncryptionError):
                decrypt_bytes(data)

    def test_missing_or_short_key_fails_closed(self) -> None:
        with patch.object(settings, "storage_encryption_key", ""):
            with self.assertRaises(StorageEncryptionError):
                encrypt_bytes(b"segreto")
            with self.assertRaises(StorageEncryptionError):
                validate_storage_key()
        with patch.object(settings, "storage_encryption_key", "corta"):
            with self.assertRaises(StorageEncryptionError):
                encrypt_bytes(b"segreto")
        with patch.object(
            settings,
            "storage_encryption_key",
            "cambia-questa-chiave-di-cifratura-lunga-e-casuale",
        ):
            with self.assertRaises(StorageEncryptionError):
                encrypt_bytes(b"segreto")
            with self.assertRaises(StorageEncryptionError):
                validate_storage_key()

    def test_write_is_atomic_and_leaves_no_plaintext(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "documento.pdf"
            write_encrypted(path, b"contenuto riservato")
            self.assertTrue(is_encrypted(path))
            self.assertNotIn(b"contenuto riservato", path.read_bytes())
            self.assertEqual(read_decrypted(path), b"contenuto riservato")
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_ciphertext_cannot_be_moved_to_another_document(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "documento-a.pdf"
            write_encrypted(path, b"contenuto riservato")
            copied = Path(folder) / "documento-b.pdf"
            copied.write_bytes(path.read_bytes())
            with self.assertRaises(StorageEncryptionError):
                read_decrypted(copied)

    def test_legacy_plaintext_is_readable(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "legacy.txt"
            path.write_bytes(b"testo in chiaro pre-esistente")
            self.assertFalse(is_encrypted(path))
            self.assertEqual(read_decrypted(path), b"testo in chiaro pre-esistente")

    def test_plaintext_starting_with_old_magic_is_not_mistaken_for_ciphertext(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "appunti.txt"
            path.write_bytes(b"DCS1 e il resto del testo in chiaro")
            self.assertFalse(is_encrypted(path))
            self.assertEqual(read_decrypted(path), b"DCS1 e il resto del testo in chiaro")

    def test_ingestion_works_on_encrypted_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cases = (
                ("txt", b"Il paziente e' stato visitato a Roma nel reparto.", "txt"),
                ("docx", _docx_bytes("Il paziente e' stato visitato a Roma nel reparto."), "docx"),
                ("xlsx", _xlsx_bytes(), "xlsx"),
                ("pdf", _pdf_bytes("Il paziente e' stato visitato a Roma nel reparto."), "pdf"),
            )
            for name, data, file_type in cases:
                with self.subTest(file_type=file_type):
                    plain = root / f"plain-{name}.{file_type}"
                    encrypted = root / f"safe-{name}.{file_type}"
                    plain.write_bytes(data)
                    write_encrypted(encrypted, data)
                    self.assertEqual(
                        extract_segments(plain, file_type),
                        extract_segments(encrypted, file_type),
                    )
                    self.assertNotIn(data, encrypted.read_bytes())

    def test_fingerprint_matches_plaintext_and_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = b"contenuto di prova per fingerprint"
            plain = root / "plain.txt"
            safe = root / "safe.txt"
            plain.write_bytes(data)
            write_encrypted(safe, data)
            payload = {"focus": "cervelletto"}
            self.assertEqual(
                _fingerprint(plain, payload, True), _fingerprint(safe, payload, True)
            )
            self.assertEqual(
                _fingerprint(safe, payload, True), _fingerprint(safe, dict(payload), True)
            )
            self.assertNotEqual(
                _fingerprint(safe, payload, True), _fingerprint(safe, payload, False)
            )

    def test_excel_analysis_uses_decrypted_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dati.xlsx"
            write_encrypted(path, _xlsx_bytes())
            self.assertIn("Cervelletto", preview_workbook(path))
            result = analyze_workbook(path, "Quanto vale il cervelletto?")
            self.assertIsNotNone(result)
            self.assertIn("42", result["answer"])

    def test_page_render_accepts_decrypted_bytes(self) -> None:
        data = _pdf_bytes("Documento di prova con testo sufficiente.")
        image = preview.render_page(data, 1)
        self.assertTrue(image.startswith(b"\x89PNG"))
        with self.assertRaises(IndexError):
            preview.render_page(data, 99)

    def test_migration_encrypts_legacy_files_in_place(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with (
                patch.object(settings, "upload_dir", folder),
                patch.object(settings, "privacy_mode", "off"),
            ):
                original = root / "documento.pdf"
                original.write_bytes(b"contenuto legacy")
                legacy_preview = root / "preview" / "vecchio.pdf"
                legacy_preview.parent.mkdir(parents=True)
                legacy_preview.write_bytes(b"anteprima legacy")

                self.assertEqual(migrate_legacy_originals(), 1)
                self.assertTrue(is_encrypted(original))
                self.assertEqual(read_decrypted(original), b"contenuto legacy")
                self.assertFalse(legacy_preview.exists())
                self.assertEqual(migrate_legacy_originals(), 0)


if __name__ == "__main__":
    unittest.main()

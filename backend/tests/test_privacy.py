"""Test di leakage e fail-closed della modalità anonima."""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.config import settings
from app.schemas import EvalRunIn
from app.services import privacy
from app.services.accounts import account_email, account_full_name
from app.services.ingestion import Segment
from app.services.jobs import sanitize_anonymous_segments
from app.services.privacy import (
    SanitizationError,
    cleanup_staging,
    safe_audit_details,
    safe_log_value,
    safe_search_filters,
    sanitize_filename,
    sanitize_or_raise,
    sanitize_text,
    verify_clean,
)

PII = (
    "Contatto: mario.rossi@example.com, tel. +39 333 1234567. "
    "CF RSSMRA80A01H501U, IBAN IT60X0542811101000000123456, "
    "carta 4111111111111111."
)
PII_VALUES = (
    "mario.rossi@example.com",
    "+39 333 1234567",
    "RSSMRA80A01H501U",
    "IT60X0542811101000000123456",
    "4111111111111111",
)


class PrivacyTests(unittest.TestCase):
    def test_known_pii_is_removed_before_every_persistence_sink(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(privacy, "ner_available", return_value=True),
        ):
            # Chunk, risposte e focus dei job passano tutti da qui.
            clean = sanitize_text(PII).text
            verify_clean(clean)
            for value in PII_VALUES:
                self.assertNotIn(value, clean)

            self.assertEqual(
                sanitize_or_raise("Domanda di mario.rossi@example.com"),
                sanitize_or_raise("Domanda di mario.rossi@example.com"),
            )
            self.assertNotIn(
                "mario.rossi@example.com",
                sanitize_or_raise("Domanda di mario.rossi@example.com"),
            )

            # Audit, eval extra e filtri salvati passano da qui, anche annidati.
            details = safe_audit_details(
                {
                    "focus": PII,
                    "nested": {"email": "mario.rossi@example.com"},
                    "items": ["tel. +39 333 1234567"],
                    "count": 2,
                }
            )
            serialized = json.dumps(details, ensure_ascii=False)
            for value in PII_VALUES:
                self.assertNotIn(value, serialized)
            self.assertEqual(details["count"], 2)

    def test_unknown_filter_keys_are_rejected(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(privacy, "ner_available", return_value=True),
        ):
            with self.assertRaises(SanitizationError):
                safe_search_filters({"mario.rossi@example.com": "valore"})
            cleaned = safe_search_filters(
                {"tags": ["mario.rossi@example.com"], "date_from": "2024-01-01"}
            )
            self.assertNotIn("mario.rossi@example.com", json.dumps(cleaned))
            self.assertEqual(cleaned["date_from"], "2024-01-01")

    def test_missing_italian_ner_fails_closed(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(privacy, "ner_available", return_value=False),
        ):
            with self.assertRaises(SanitizationError):
                sanitize_or_raise("testo senza dati strutturati")

    def test_off_mode_leaves_text_untouched(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "off"),
            patch.object(privacy, "ner_available", return_value=False),
        ):
            self.assertEqual(sanitize_or_raise(PII), PII)

    def test_filename_and_accounts_are_opaque_in_anon(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(settings, "jwt_secret", "chiave-di-test"),
        ):
            filename = sanitize_filename("contratto_mario_rossi.pdf")
            self.assertTrue(filename.endswith(".pdf"))
            self.assertNotIn("mario", filename)
            self.assertNotIn("rossi", filename)

            first = account_email("Mario.Rossi@Example.com")
            second = account_email("mario.rossi@example.com")
            self.assertEqual(first, second)
            self.assertNotIn("@", first)
            self.assertIsNone(account_full_name("Mario Rossi"))

    def test_ingestion_metadata_is_opaque_in_anon(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(settings, "jwt_secret", "chiave-di-test"),
            patch.object(privacy, "ner_available", return_value=True),
        ):
            segment = Segment(
                content="Mario Rossi lavora a Roma",
                sheet_name="Mario Rossi - 2026",
                section="Contratto di Mario Rossi",
            )
            cleaned = sanitize_anonymous_segments([segment])[0]
            for field in (cleaned.content, cleaned.sheet_name, cleaned.section):
                self.assertIsNotNone(field)
                self.assertNotIn("Mario Rossi", str(field))
                self.assertNotIn("Roma", str(field))

    def test_eval_config_fails_closed_and_sanitizes_labels(self) -> None:
        from app.services.rag_eval import build_config

        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(privacy, "ner_available", return_value=True),
        ):
            config = build_config(
                EvalRunIn(
                    label="Run di mario.rossi@example.com",
                    group_name="Gruppo Mario Rossi",
                )
            )
            self.assertNotIn("mario.rossi@example.com", json.dumps(config))
            self.assertNotIn("Mario Rossi", json.dumps(config))
            with patch.object(privacy, "ner_available", return_value=False):
                with self.assertRaises(SanitizationError):
                    build_config(EvalRunIn(label="Run", group_name="Generale"))

    def test_preview_is_forced_off_in_anon(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(settings, "privacy_preview", "full"),
            patch.object(settings, "privacy_keep_original", True),
        ):
            self.assertFalse(settings.preview_enabled)
            self.assertFalse(settings.keep_original)

    def test_url_path_is_sanitized_before_logging(self) -> None:
        with (
            patch.object(settings, "privacy_mode", "anon"),
            patch.object(privacy, "ner_available", return_value=True),
        ):
            clean = safe_log_value("/utenti/mario.rossi@example.com")
            self.assertNotIn("mario.rossi@example.com", clean)
            with patch.object(privacy, "ner_available", return_value=False):
                self.assertEqual(safe_log_value("/utenti/qualcuno"), "[VALORE_NON_DISPONIBILE]")

    def test_public_http_urls_require_https_with_sso(self) -> None:
        with (
            patch.object(settings, "google_client_id", "client-id"),
            patch.object(settings, "google_client_secret", "secret"),
            patch.object(settings, "oauth_redirect_base_url", "http://example.com/api"),
            patch.object(settings, "frontend_url", "http://example.com"),
        ):
            with self.assertRaises(ValueError):
                settings.require_https_public_urls()
            with (
                patch.object(settings, "oauth_redirect_base_url", "http://localhost:8000/api"),
                patch.object(settings, "frontend_url", "http://localhost:3000"),
            ):
                settings.require_https_public_urls()

    def test_staging_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(settings, "upload_dir", folder):
                staging = Path(folder) / "staging"
                staging.mkdir()
                raw = staging / "documento.pdf"
                raw.write_bytes(b"contenuto grezzo")
                # All'avvio DocuSense passa 0: dopo un crash tutto lo staging è orfano.
                self.assertEqual(cleanup_staging(0), 1)
                self.assertFalse(raw.exists())

    def test_staging_ttl_keeps_recent_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with (
                patch.object(settings, "upload_dir", folder),
                patch.object(settings, "staging_cleanup_max_age_seconds", 60),
            ):
                staging = Path(folder) / "staging"
                staging.mkdir()
                recent = staging / "recente.pdf"
                old = staging / "vecchio.pdf"
                recent.write_bytes(b"occupato")
                old.write_bytes(b"orfano")
                old_time = time.time() - 7200
                os.utime(old, (old_time, old_time))

                self.assertEqual(cleanup_staging(), 1)
                self.assertTrue(recent.exists())
                self.assertFalse(old.exists())


if __name__ == "__main__":
    unittest.main()

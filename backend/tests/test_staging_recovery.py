"""Test di crash, riavvio, annullamento e cleanup dello staging anonimo."""

import asyncio
import tempfile
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.config import settings
from app.services import jobs
from app.services.ingestion import Segment
from app.services.jobs import (
    _check_cancelled,
    _fingerprint,
    run_job,
    sanitize_anonymous_segments,
)
from app.services.privacy import (
    SanitizationError,
    cleanup_document_staging,
    cleanup_staging,
    sanitized_storage_path,
    staging_path,
)


class StagingRecoveryTests(unittest.TestCase):
    def test_crash_during_upload_removes_orphan_at_startup(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(settings, "upload_dir", folder):
                raw = staging_path(uuid.uuid4(), "pdf")
                raw.parent.mkdir(parents=True, exist_ok=True)
                raw.write_bytes(b"grezzo dopo crash")

                self.assertEqual(cleanup_staging(0), 1)
                self.assertFalse(raw.exists())
                self.assertFalse(any(raw.parent.iterdir()))

    def test_crash_during_ocr_leaves_no_persistent_original(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(settings, "upload_dir", folder):
                document_id = uuid.uuid4()
                raw = staging_path(document_id, "txt")
                raw.parent.mkdir(parents=True, exist_ok=True)
                raw.write_bytes(b"testo grezzo da OCR")
                safe = sanitized_storage_path(document_id)

                cleanup_staging(0)
                self.assertFalse(raw.exists())
                self.assertFalse(safe.exists())

    def test_startup_cleanup_preserves_resumed_jobs(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(settings, "upload_dir", folder):
                active_id = uuid.uuid4()
                orphan_id = uuid.uuid4()
                active = staging_path(active_id, "pdf")
                orphan = staging_path(orphan_id, "docx")
                for path in (active, orphan):
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(b"grezzo")

                self.assertEqual(cleanup_staging(0, {str(active_id)}), 1)
                self.assertTrue(active.exists())
                self.assertFalse(orphan.exists())

    def test_job_cleanup_removes_raw_after_stored_path_changed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(settings, "upload_dir", folder):
                document_id = uuid.uuid4()
                raw = staging_path(document_id, "pdf")
                safe = sanitized_storage_path(document_id)
                raw.parent.mkdir(parents=True, exist_ok=True)
                raw.write_bytes(b"grezzo")
                safe.write_text("testo anonimizzato", encoding="utf-8")

                self.assertEqual(cleanup_document_staging(document_id), 1)
                self.assertFalse(raw.exists())
                self.assertTrue(safe.exists())

    def test_failed_job_cleans_staging(self) -> None:
        async def scenario() -> None:
            with tempfile.TemporaryDirectory() as folder:
                with (
                    patch.object(settings, "upload_dir", folder),
                    patch.object(settings, "privacy_mode", "anon"),
                    patch("app.services.privacy.ner_available", return_value=True),
                ):
                    document_id = uuid.uuid4()
                    raw = staging_path(document_id, "txt")
                    raw.parent.mkdir(parents=True, exist_ok=True)
                    raw.write_bytes(b"grezzo")

                    job = SimpleNamespace(
                        id=uuid.uuid4(),
                        kind="tipo-sconosciuto",
                        status="queued",
                        progress=0,
                        message="",
                        attempts=0,
                        max_attempts=1,
                        document_id=document_id,
                        user_id=None,
                        payload={},
                        error=None,
                        started_at=None,
                        finished_at=None,
                    )
                    db = AsyncMock()
                    db.scalar.return_value = False
                    db.get.return_value = SimpleNamespace(stored_path=str(raw))

                    await run_job(db, job)
                    self.assertEqual(job.status, "failed")
                    self.assertFalse(raw.exists())

        asyncio.run(scenario())

    def test_cancelled_job_cleans_staging(self) -> None:
        async def scenario() -> None:
            with tempfile.TemporaryDirectory() as folder:
                with (
                    patch.object(settings, "upload_dir", folder),
                    patch.object(settings, "privacy_mode", "anon"),
                    patch("app.services.privacy.ner_available", return_value=True),
                ):
                    document_id = uuid.uuid4()
                    raw = staging_path(document_id, "txt")
                    raw.parent.mkdir(parents=True, exist_ok=True)
                    raw.write_bytes(b"grezzo")

                    job = SimpleNamespace(
                        id=uuid.uuid4(),
                        kind="process",
                        status="queued",
                        progress=0,
                        message="",
                        attempts=0,
                        max_attempts=1,
                        document_id=document_id,
                        user_id=None,
                        payload={},
                        error=None,
                        started_at=None,
                        finished_at=None,
                    )
                    db = AsyncMock()
                    db.scalar.return_value = True
                    db.get.return_value = SimpleNamespace(stored_path=str(raw))

                    await run_job(db, job)
                    self.assertEqual(job.status, "done")
                    self.assertEqual(job.message, "Annullato")
                    self.assertFalse(raw.exists())

        asyncio.run(scenario())

    def test_sanitization_error_does_not_create_sanitized_copy(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with (
                patch.object(settings, "upload_dir", folder),
                patch.object(settings, "privacy_mode", "anon"),
                patch("app.services.privacy.ner_available", return_value=False),
            ):
                document_id = uuid.uuid4()
                raw = staging_path(document_id, "txt")
                raw.parent.mkdir(parents=True, exist_ok=True)
                raw.write_bytes(b"Mario Rossi")

                with self.assertRaises(SanitizationError):
                    sanitize_anonymous_segments(
                        [Segment(content="Mario Rossi lavora a Roma")]
                    )
                self.assertFalse(sanitized_storage_path(document_id).exists())
                cleanup_staging(0)
                self.assertFalse(raw.exists())

    def test_restart_uses_stable_fingerprint_without_duplicate_indexing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(settings, "upload_dir", folder):
                safe = sanitized_storage_path(uuid.uuid4())
                safe.write_text("testo anonimizzato", encoding="utf-8")
                payload = {"focus": None, "skip_security": False}

                first = _fingerprint(safe, payload, False)
                self.assertEqual(first, _fingerprint(safe, payload, False))
                self.assertEqual(first, _fingerprint(safe, dict(payload), False))

                safe.write_text("testo diverso", encoding="utf-8")
                self.assertNotEqual(first, _fingerprint(safe, payload, False))

    def test_worker_runs_periodic_staging_cleanup(self) -> None:
        class FakeSession:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            async def scalars(self, _statement):
                return SimpleNamespace(all=lambda: [])

        async def scenario() -> None:
            with (
                patch.object(settings, "privacy_mode", "anon"),
                patch.object(settings, "staging_cleanup_interval_seconds", 0),
                patch.object(jobs, "AsyncSessionLocal", return_value=FakeSession()),
                patch.object(
                    jobs, "claim_next_job", side_effect=asyncio.CancelledError
                ),
                patch.object(jobs, "cleanup_staging", return_value=0) as cleanup,
            ):
                with self.assertRaises(asyncio.CancelledError):
                    await jobs.worker_loop()
                cleanup.assert_called_once_with(None, set())

        asyncio.run(scenario())

    def test_cancel_check_uses_database_flag(self) -> None:
        async def scenario() -> None:
            db = AsyncMock()
            db.scalar.return_value = True
            with self.assertRaises(jobs.JobCancelled):
                await _check_cancelled(db, SimpleNamespace(id=uuid.uuid4()))
            db.scalar.return_value = False
            await _check_cancelled(db, SimpleNamespace(id=uuid.uuid4()))

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()

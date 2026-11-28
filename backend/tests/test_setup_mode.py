"""Test della modalità desktop single-user e del primo avvio."""

import asyncio
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from app.config import settings, Settings
from app.database import get_db
from app.main import app
from app.services.setup import registration_allowed, setup_required, setup_status


class _CountSession:
    """Sessione minima che restituisce solo il conteggio degli utenti."""

    def __init__(self, count: int) -> None:
        self.count = count

    async def scalar(self, statement: object) -> int:
        return self.count


class _BrokenSession:
    """Sessione che simula un errore di rete verso il database."""

    async def scalar(self, statement: object) -> object:
        raise OSError("database non raggiungibile")


class _RegistrationSession:
    """Sessione minima per verificare il controllo prima della creazione."""

    def __init__(self, count: int) -> None:
        self.count = count
        self.calls = 0

    async def scalar(self, statement: object) -> object:
        self.calls += 1
        if self.calls == 1:
            return None  # nessun account con questa email
        return self.count


class SetupModeTests(unittest.TestCase):
    def test_web_mode_keeps_public_registration(self) -> None:
        self.assertFalse(setup_required("web", 0))
        self.assertTrue(registration_allowed("web", 0))
        self.assertTrue(registration_allowed("web", 5))

    def test_single_user_allows_only_the_owner(self) -> None:
        self.assertTrue(setup_required("single_user", 0))
        self.assertFalse(setup_required("single_user", 1))
        self.assertTrue(registration_allowed("single_user", 0))
        self.assertFalse(registration_allowed("single_user", 1))

    def test_app_mode_is_normalized(self) -> None:
        self.assertEqual(Settings(app_mode=" SINGLE_USER ").app_mode, "single_user")
        with self.assertRaises(ValueError):
            Settings(app_mode="altro")

    def test_public_config_survives_database_outage(self) -> None:
        with mock.patch.object(settings, "app_mode", "single_user"):
            app.dependency_overrides[get_db] = lambda: _BrokenSession()
            try:
                response = TestClient(app).get("/api/config")
                self.assertEqual(response.status_code, 200)
                body = response.json()
                self.assertEqual(body["app_mode"], "single_user")
                self.assertIs(body["setup_required"], True)
                status_response = TestClient(app).get("/api/setup/status")
                self.assertEqual(status_response.status_code, 200)
                self.assertIs(status_response.json()["database"], False)
            finally:
                app.dependency_overrides.clear()

    def test_register_is_blocked_after_owner(self) -> None:
        with mock.patch.object(settings, "app_mode", "single_user"):
            app.dependency_overrides[get_db] = lambda: _RegistrationSession(1)
            try:
                response = TestClient(app).post(
                    "/api/auth/register",
                    json={"email": "nuovo@esempio.it", "password": "password123"},
                )
                self.assertEqual(response.status_code, 403)
                self.assertIn("proprietario", response.json()["detail"])
            finally:
                app.dependency_overrides.clear()

    def test_setup_status_summarizes_local_checks(self) -> None:
        checks = {
            "check_database": mock.AsyncMock(return_value=True),
            "check_ollama": mock.AsyncMock(
                return_value={
                    "reachable": True,
                    "models_ready": True,
                    "missing_models": [],
                }
            ),
            "check_disk": mock.Mock(return_value=(True, 50.0)),
        }
        with mock.patch.multiple("app.services.setup", **checks):
            status = asyncio.run(setup_status(_CountSession(1)))
        self.assertTrue(status["ready"])
        self.assertTrue(status["database"])
        self.assertTrue(status["ollama"])
        self.assertTrue(status["models_ready"])
        self.assertTrue(status["disk_ok"])

    def test_setup_status_fails_closed(self) -> None:
        checks = {
            "check_database": mock.AsyncMock(return_value=False),
            "check_ollama": mock.AsyncMock(
                return_value={"reachable": False, "models_ready": False, "missing_models": []}
            ),
            "check_disk": mock.Mock(return_value=(False, 0.0)),
        }
        with mock.patch.multiple("app.services.setup", **checks):
            status = asyncio.run(setup_status(_CountSession(1)))
        self.assertFalse(status["ready"])
        self.assertFalse(status["database"])
        self.assertFalse(status["ollama"])

    def test_public_config_reports_setup_state(self) -> None:
        with mock.patch.object(settings, "app_mode", "single_user"):
            for count, expected in ((0, True), (1, False)):
                app.dependency_overrides[get_db] = lambda count=count: _CountSession(count)
                try:
                    response = TestClient(app).get("/api/config")
                    self.assertEqual(response.status_code, 200)
                    body = response.json()
                    self.assertEqual(body["app_mode"], "single_user")
                    self.assertIs(body["setup_required"], expected)
                finally:
                    app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()

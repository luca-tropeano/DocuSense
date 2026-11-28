"""Test del frontend statico servito dal backend nella build desktop."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import mount_desktop


class DesktopStaticTests(unittest.TestCase):
    def test_serves_index_and_spa_routes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "index.html").write_text("<h1>DocuSense</h1>", encoding="utf-8")
            (root / "dashboard.html").write_text("<h1>Dashboard</h1>", encoding="utf-8")

            app = FastAPI()
            self.assertTrue(mount_desktop(app, folder))
            client = TestClient(app)

            self.assertIn("DocuSense", client.get("/").text)
            self.assertIn("Dashboard", client.get("/dashboard").text)

    def test_missing_directory_does_not_mount(self) -> None:
        app = FastAPI()
        self.assertFalse(mount_desktop(app, ""))
        self.assertFalse(mount_desktop(app, "/percorso/inesistente"))

    def test_real_app_keeps_api_before_static_mount(self) -> None:
        """Il mount statico non deve intercettare le API dell'app reale."""
        backend = Path(__file__).resolve().parents[1]
        script = """
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
print(client.get('/api/config').status_code)
print(client.get('/').text.strip())
"""
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "index.html").write_text(
                "<h1>DocuSense desktop</h1>", encoding="utf-8"
            )
            env = os.environ.copy()
            env["DESKTOP_STATIC_DIR"] = folder
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=backend,
                env=env,
                capture_output=True,
                text=True,
                timeout=90,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        status, body = result.stdout.strip().splitlines()
        self.assertEqual(status, "200")
        self.assertIn("DocuSense desktop", body)

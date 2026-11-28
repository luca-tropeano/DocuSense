"""Prepara una cartella distribuibile di DocuSense Desktop per Windows.

Lo script non copia mai `.env`: ogni macchina deve generare le proprie chiavi.
Prerequisiti: Node.js, Rust con MSVC, Python 3.11 e PyInstaller nel venv desktop.
"""

from __future__ import annotations

import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / "desktop"
RELEASE = DESKTOP / "release"
FRONTEND = ROOT / "frontend"
NPM = "npm.cmd" if sys.platform == "win32" else "npm"


def run(command: list[str], cwd: Path) -> None:
    print(f"\n> {' '.join(command)}  ({cwd})")
    subprocess.run(command, cwd=cwd, check=True)


def clean_dir(path: Path) -> None:
    """Rimuove output generati anche se alcuni file sono in sola lettura."""

    def fix_permissions(function: object, target: str, _error: object) -> None:
        try:
            Path(target).chmod(stat.S_IWRITE)
            function(target)  # type: ignore[operator]
        except OSError:
            pass

    if path.exists():
        shutil.rmtree(path, onerror=fix_permissions)


def python_executable() -> Path:
    candidates = [
        DESKTOP / ".venv" / "Scripts" / "python.exe",
        DESKTOP / ".venv" / "bin" / "python",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit(
        "Ambiente virtuale desktop mancante. Crea desktop/.venv e installa "
        "backend/requirements.txt più pyinstaller."
    )


def build_backend(python: Path) -> None:
    output = RELEASE / "backend"
    clean_dir(output)
    output.mkdir(parents=True, exist_ok=True)
    workpath = DESKTOP / "build" / "pyinstaller"
    clean_dir(workpath)

    command = [
        str(python),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "backend-server",
        "--distpath",
        str(output),
        "--workpath",
        str(workpath),
        "--specpath",
        str(DESKTOP / "build"),
        "--paths",
        str(ROOT / "backend"),
        "--collect-submodules",
        "app",
        "--collect-all",
        "uvicorn",
        "--collect-all",
        "spacy",
        "--collect-all",
        "it_core_news_sm",
        "--collect-all",
        "pgvector",
        "--collect-all",
        "email_validator",
        "--collect-all",
        "cryptography",
        "--hidden-import",
        "fitz",
        "--hidden-import",
        "pytesseract",
        str(ROOT / "backend" / "desktop_server.py"),
    ]
    run(command, ROOT)


def build() -> None:
    python = python_executable()
    clean_dir(FRONTEND / ".next")
    run([NPM, "run", "build:desktop"], ROOT / "frontend")
    run([NPM, "run", "tauri", "--", "build"], DESKTOP)
    build_backend(python)

    # PyInstaller crea una sottocartella con exe e _internal: la appiattiamo
    # così il launcher trova backend/backend-server.exe accanto alle risorse.
    onedir = RELEASE / "backend" / "backend-server"
    if onedir.is_dir():
        for item in onedir.iterdir():
            shutil.move(str(item), str(RELEASE / "backend" / item.name))
        onedir.rmdir()

    static_source = FRONTEND / "out-desktop"
    static_target = RELEASE / "frontend" / "out-desktop"
    clean_dir(static_target)
    static_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(static_source, static_target)

    exe_source = (
        DESKTOP / "src-tauri" / "target" / "release" / "docusense-desktop.exe"
    )
    exe_target = RELEASE / "DocuSense Desktop.exe"
    shutil.copy2(exe_source, exe_target)

    print(
        "\nBuild pronta in desktop/release.\n"
        "Prima di avviarla: genera un .env locale con "
        "`python scripts/setup_local_env.py` e copialo in desktop/release/.env.\n"
        "PostgreSQL e Ollama devono essere raggiungibili su 127.0.0.1:5432 "
        "e 127.0.0.1:11434 (per esempio con `docker compose up -d db ollama`).\n"
        "Non distribuire .env né chiavi generate."
    )


if __name__ == "__main__":
    try:
        build()
    except subprocess.CalledProcessError as error:
        sys.exit(f"comando fallito con codice {error.returncode}: {error.cmd}")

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


def flatten_backend() -> None:
    # PyInstaller crea una sottocartella con exe e _internal: la appiattiamo
    # così il launcher trova backend/backend-server.exe accanto alle risorse.
    onedir = RELEASE / "backend" / "backend-server"
    if onedir.is_dir():
        for item in onedir.iterdir():
            shutil.move(str(item), str(RELEASE / "backend" / item.name))
        onedir.rmdir()


def copy_frontend_static() -> None:
    static_source = FRONTEND / "out-desktop"
    static_target = RELEASE / "frontend" / "out-desktop"
    clean_dir(static_target)
    static_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(static_source, static_target)


def copy_tools() -> None:
    target = RELEASE / "tools"
    clean_dir(target)
    target.mkdir(parents=True, exist_ok=True)
    for name in (
        "backup_data.ps1",
        "restore_data.ps1",
        "remove_data.ps1",
        "docker-compose.desktop.yml",
    ):
        shutil.copy2(DESKTOP / "scripts" / name, target / name)


def copy_launcher() -> None:
    exe_source = (
        DESKTOP / "src-tauri" / "target" / "release" / "docusense-desktop.exe"
    )
    exe_target = RELEASE / "DocuSense Desktop.exe"
    shutil.copy2(exe_source, exe_target)


def copy_installer() -> Path:
    bundle_dir = DESKTOP / "src-tauri" / "target" / "release" / "bundle" / "nsis"
    installers = sorted(
        bundle_dir.glob("*-setup.exe"), key=lambda path: path.stat().st_mtime
    )
    if not installers:
        raise SystemExit(f"Installer NSIS non trovato in {bundle_dir}")
    target_dir = RELEASE / "installer"
    clean_dir(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / installers[-1].name
    shutil.copy2(installers[-1], target)
    return target


def build() -> None:
    python = python_executable()
    clean_dir(FRONTEND / ".next")
    run([NPM, "run", "build:desktop"], ROOT / "frontend")

    # Il backend e il frontend devono esistere prima del bundle Tauri: sono
    # risorse dell'installer, non file scaricati al primo avvio.
    build_backend(python)
    flatten_backend()
    copy_frontend_static()
    copy_tools()

    run([NPM, "run", "tauri", "--", "build"], DESKTOP)
    copy_launcher()
    installer = copy_installer()

    print(
        "\nBuild pronta in desktop/release.\n"
        f"Installer: {installer}\n"
        "La cartella desktop/release resta utilizzabile come versione portable.\n"
        "Al primo avvio l'app genera in %LOCALAPPDATA%\\DocuSense\\.env le chiavi "
        "locali, senza includerle nell'installer.\n"
        "PostgreSQL e Ollama devono essere raggiungibili su 127.0.0.1:5432 "
        "e 127.0.0.1:11434 (per esempio con `docker compose up -d db ollama`).\n"
        "Non distribuire .env né chiavi generate."
    )


if __name__ == "__main__":
    try:
        build()
    except subprocess.CalledProcessError as error:
        sys.exit(f"comando fallito con codice {error.returncode}: {error.cmd}")

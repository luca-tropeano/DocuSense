"""Prepara il runtime locale incluso nell'installer di DocuSense Desktop.

Il runtime non viene versionato nel repository: viene scaricato una sola volta
in una cache locale (gitignored) e poi copiato in ``desktop/release/runtime``.
Contiene PostgreSQL 16 con pgvector, Ollama per Windows e i due modelli usati
dal backend. In questo modo l'installer non richiede Docker, PostgreSQL,
pgvector o Ollama già installati sul PC.

Uso:
    python desktop/scripts/prepare_runtime.py

Cache predefinita: ``desktop/.cache/runtime``. Si può usare un'altra cartella
con ``DOCUSENSE_RUNTIME_CACHE``. Se i modelli non sono presenti vengono
scaricati con il binario Ollama incluso (serve una connessione la prima volta).
"""

from __future__ import annotations

import hashlib
import os
import shutil
import socket
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / "desktop"
DEFAULT_CACHE = DESKTOP / ".cache" / "runtime"
CACHE_ENV = "DOCUSENSE_RUNTIME_CACHE"

POSTGRES_ARCHIVE = "postgresql-16-binaries.zip"
POSTGRES_URL = "https://sbp.enterprisedb.com/getfile.jsp?fileid=1260785"
POSTGRES_SHA256 = "AEF2668E9CAF7CB7106335B57B098CB400AFE9796912A28F9404DE0F5D075AC1"

PGVECTOR_ARCHIVE = "vector.v0.8.7-pg16.zip"
PGVECTOR_URL = (
    "https://github.com/andreiramani/pgvector_pgsql_windows/releases/"
    "download/0.8.7/vector.v0.8.7-pg16.zip"
)
PGVECTOR_SHA256 = "69DEE8F237966A5B87EC109EC8ED619613432940A8E6150A1D0DA627FC0F2F7E"

OLLAMA_ARCHIVE = "ollama-windows-amd64.zip"
OLLAMA_URL = (
    "https://github.com/ollama/ollama/releases/download/v0.40.21/"
    "ollama-windows-amd64.zip"
)
OLLAMA_SHA256 = "FA72024C5EFEA1161A595D09838E045F2A100FEB8AB0C01F4D5B3C9D92C64130"

NSISBI_ARCHIVE = "nsisbi-electronbuilder-3.10.3.7z"
NSISBI_URL = (
    "https://github.com/SoundSafari/NSISBI-ElectronBuilder/releases/download/"
    "1.0.0/nsisbi-electronbuilder-3.10.3.7z"
)
NSISBI_SHA256 = "374CFC092FD1BD1898472DF627549ECC165B0D6BA88E82DEBA085673AEC95336"

# Toolchain NSIS standard attesa dalla versione di Tauri CLI usata dalla build.
# Serve solo come base: sopra viene sovrapposto NSISBI, che è un makensis a
# 64 bit e supera il limite di 2 GB degli installer NSIS normali.
TAURI_NSIS_URL = (
    "https://github.com/tauri-apps/binary-releases/releases/download/"
    "nsis-3.13/nsis-3.13.zip"
)
TAURI_NSIS_SHA1 = "DB14F8AF2EA346B786C6AE19343F61AAF5E09B8E"
TAURI_NSIS_EXE_SHA1 = "6D45D4E8CCF18FE1FDAC9164058F356102A2ECF2"
TAURI_NSIS_PLUGIN_URL = (
    "https://github.com/tauri-apps/nsis-tauri-utils/releases/download/"
    "nsis_tauri_utils-v0.5.3/nsis_tauri_utils.dll"
)
TAURI_NSIS_PLUGIN_SHA1 = "75197FEE3C6A814FE035788D1C34EAD39349B860"

SEVENZR_ARCHIVE = "7zr.exe"
SEVENZR_URL = "https://www.7-zip.org/a/7zr.exe"
SEVENZR_SHA256 = "256FECA8E274E5DA655E2A284FABAFD9F554365EB164862089DACD4E8276D282"

MODELS = ("llama3.2:latest", "nomic-embed-text:latest")
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def log(message: str) -> None:
    print(f"[runtime] {message}", flush=True)


def _make_writable(function: object, target: str, _error: object) -> None:
    """Rende scrivibile un elemento e ritenta la cancellazione (Windows)."""
    try:
        os.chmod(target, stat.S_IWRITE)
        function(target)  # type: ignore[operator]
    except OSError:
        pass


def remove_tree(path: Path) -> None:
    """Rimuove una cartella anche con file in sola lettura o placeholder cloud.

    ``desktop/release`` può trovarsi dentro OneDrive: i file scaricati possono
    diventare segnaposto di sola lettura e ``shutil.rmtree`` da solo fallisce
    con ``PermissionError``. Qui l'attributo viene azzerato e l'operazione
    ritentata.
    """
    if not path.exists():
        return
    shutil.rmtree(path, onerror=_make_writable)


def cache_root() -> Path:
    configured = os.environ.get(CACHE_ENV)
    path = Path(configured) if configured else DEFAULT_CACHE
    path.mkdir(parents=True, exist_ok=True)
    return path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _download_verified(
    url: str, target: Path, expected: str, algorithm: str
) -> Path:
    """Scarica un file verificandone l'hash, senza lasciare file parziali."""
    if target.is_file():
        actual = sha256(target) if algorithm == "sha256" else sha1(target)
        if actual == expected:
            log(f"cache valida: {target.name}")
            return target
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    partial.unlink(missing_ok=True)
    log(f"scarico {target.name}...")
    request = urllib.request.Request(url, headers={"User-Agent": "DocuSense-Build/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    actual = sha256(partial) if algorithm == "sha256" else sha1(partial)
    if actual != expected:
        partial.unlink(missing_ok=True)
        raise SystemExit(
            f"Hash non valido per {target.name}: atteso {expected}, ricevuto {actual}"
        )
    partial.replace(target)
    return target


def download(url: str, target: Path, expected: str) -> Path:
    """Scarica un archivio verificando l'hash, senza lasciare file parziali."""
    if target.is_file() and sha256(target) == expected:
        log(f"cache valida: {target.name}")
        return target
    # Le cache create dalle prime prove tenevano gli archivi nella radice.
    legacy = target.parent.parent / target.name
    if legacy != target and legacy.is_file() and sha256(legacy) == expected:
        log(f"cache valida: {legacy.name}")
        return legacy
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    partial.unlink(missing_ok=True)
    log(f"scarico {target.name}...")
    request = urllib.request.Request(url, headers={"User-Agent": "DocuSense-Build/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    actual = sha256(partial)
    if actual != expected:
        partial.unlink(missing_ok=True)
        raise SystemExit(
            f"Hash non valido per {target.name}: atteso {expected}, ricevuto {actual}"
        )
    partial.replace(target)
    return target


def _copy_zip_entry(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path
) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with archive.open(info) as source, target.open("wb") as destination:
        shutil.copyfileobj(source, destination, 1024 * 1024)


def extract_postgres(cache: Path) -> Path:
    """Estrae solo i componenti PostgreSQL necessari, senza pgAdmin e docs."""
    destination = cache / "postgres"
    if (destination / "bin" / "postgres.exe").is_file():
        log("PostgreSQL già estratto")
    else:
        archive_path = download(
            POSTGRES_URL, cache / "downloads" / POSTGRES_ARCHIVE, POSTGRES_SHA256
        )
        log("estraggo PostgreSQL 16...")
        if destination.exists():
            remove_tree(destination)
        destination.mkdir(parents=True)
        with zipfile.ZipFile(archive_path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                parts = info.filename.split("/")
                if len(parts) < 2 or parts[0] != "pgsql":
                    continue
                top = parts[1]
                # pgAdmin, documentazione e header non servono a runtime.
                if top in {"pgAdmin 4", "doc", "include", "symbols"}:
                    continue
                if top == "share" and len(parts) > 2 and parts[2] == "locale":
                    continue
                base = parts[-1].lower()
                if top == "bin" and (
                    base.startswith("wx") or base in {"stackbuilder.exe", "pg_config.exe"}
                ):
                    continue
                if top in {"bin", "lib"} and base.endswith((".lib", ".a")):
                    continue
                relative = "/".join(parts[1:])
                _copy_zip_entry(archive, info, destination / relative)
        log(f"PostgreSQL pronto ({_tree_size(destination):.1f} MB)")

    control = destination / "share" / "extension" / "vector.control"
    if not control.is_file():
        archive_path = download(
            PGVECTOR_URL, cache / "downloads" / PGVECTOR_ARCHIVE, PGVECTOR_SHA256
        )
        log("aggiungo pgvector 0.8.7...")
        with zipfile.ZipFile(archive_path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                _copy_zip_entry(archive, info, destination / info.filename)
    if not (destination / "lib" / "vector.dll").is_file():
        raise SystemExit("pgvector non è stato estratto correttamente")
    return destination


def extract_ollama(cache: Path) -> Path:
    """Estrae Ollama senza le librerie CUDA/ROCm: restano CPU e Vulkan."""
    destination = cache / "ollama"
    if (destination / "ollama.exe").is_file():
        log("Ollama già estratto")
        return destination
    legacy = cache / "ollama-runtime"
    if (legacy / "ollama.exe").is_file():
        log("Ollama già estratto (cartella legacy)")
        return legacy
    archive_path = download(
        OLLAMA_URL, cache / "downloads" / OLLAMA_ARCHIVE, OLLAMA_SHA256
    )
    log("estraggo Ollama (CPU/Vulkan, senza CUDA)...")
    if destination.exists():
        remove_tree(destination)
    destination.mkdir(parents=True)
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            lowered = name.lower()
            if any(
                marker in lowered
                for marker in ("lib/ollama/cuda", "lib/ollama/rocm", "lib/ollama/mlx")
            ):
                continue
            _copy_zip_entry(archive, info, destination / name)
    if not (destination / "ollama.exe").is_file():
        raise SystemExit("Ollama non è stato estratto correttamente")
    log(f"Ollama pronto ({_tree_size(destination):.1f} MB)")
    return destination


def _free_port(preferred: int = 11550) -> int:
    for port in range(preferred, preferred + 100):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise SystemExit("nessuna porta libera per il download dei modelli")


def _models_ready(models: Path) -> bool:
    """Riconosce i layout dei manifesti usati dalle diverse versioni Ollama."""
    if not (models / "blobs").is_dir():
        return False
    manifest_roots = [
        models / "manifests-v2" / registry
        for registry in ("ollama.com", "registry.ollama.ai")
    ] + [
        models / "manifests" / registry
        for registry in ("ollama.com", "registry.ollama.ai")
    ]
    for model in MODELS:
        name, _, tag = model.partition(":")
        tag = tag or "latest"
        if not any(
            (root / "library" / name / tag).is_file() for root in manifest_roots
        ):
            return False
    return True


def ensure_models(cache: Path, ollama: Path) -> Path:
    """Scarica i modelli con lo stesso Ollama che verrà incluso nell'app."""
    destination = cache / "ollama-models"
    if _models_ready(destination):
        log("modelli Ollama già presenti")
        return destination

    seed = os.environ.get("DOCUSENSE_OLLAMA_MODELS")
    if seed and Path(seed).is_dir():
        log(f"copio i modelli da {seed}...")
        if destination.exists():
            remove_tree(destination)
        shutil.copytree(Path(seed), destination)
        if _models_ready(destination):
            return destination

    log("scarico i modelli Ollama (llama3.2 e nomic-embed-text)...")
    destination.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    environment = os.environ.copy()
    environment["OLLAMA_MODELS"] = str(destination)
    environment["OLLAMA_HOST"] = f"127.0.0.1:{port}"
    process = subprocess.Popen(
        [str(ollama / "ollama.exe"), "serve"],
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW,
    )
    try:
        _wait_for_port(port, timeout=60)
        for model in MODELS:
            log(f"pull {model}...")
            subprocess.run(
                [str(ollama / "ollama.exe"), "pull", model],
                env=environment,
                check=True,
                creationflags=CREATE_NO_WINDOW,
            )
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=15)

    if not _models_ready(destination):
        raise SystemExit("i modelli Ollama non sono stati scaricati correttamente")
    return destination


def _wait_for_port(port: int, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.4)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.3)
    raise SystemExit(f"Ollama non ha aperto la porta {port} entro {timeout:.0f}s")


def _tree_size(path: Path) -> float:
    total = sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
    return total / (1024 * 1024)


def ensure_nsisbi(cache: Path) -> Path:
    """Restituisce una toolchain NSISBI per installer oltre il limite di 2 GB."""
    configured = os.environ.get("NSIS_PATH")
    if configured:
        candidate = Path(configured)
        if (candidate / "makensis.exe").is_file():
            log(f"uso NSISBI da NSIS_PATH: {candidate}")
            return candidate
        raise SystemExit("NSIS_PATH non contiene makensis.exe")

    destination = cache / "nsisbi"
    if (destination / "makensis.exe").is_file():
        return destination

    seven_zip = download(
        SEVENZR_URL, cache / "downloads" / SEVENZR_ARCHIVE, SEVENZR_SHA256
    )
    archive = download(
        NSISBI_URL, cache / "downloads" / NSISBI_ARCHIVE, NSISBI_SHA256
    )
    log("estraggo NSISBI 3.10.3...")
    if destination.exists():
        remove_tree(destination)
    destination.mkdir(parents=True)
    subprocess.run(
        [str(seven_zip), "x", str(archive), f"-o{destination}", "-y"],
        check=True,
        creationflags=CREATE_NO_WINDOW,
    )
    if not (destination / "makensis.exe").is_file():
        raise SystemExit("NSISBI non è stato estratto correttamente")
    return destination


def _overlay_tree(source: Path, target: Path) -> None:
    """Sovrappone i file di NSISBI alla toolchain Tauri senza perdere NSIS.exe."""
    for item in source.iterdir():
        destination = target / item.name
        if item.is_dir():
            shutil.copytree(item, destination, dirs_exist_ok=True)
        elif item.name.lower() != "nsis.exe":
            shutil.copy2(item, destination)


def provision_tauri_nsis(tools_dir: Path, nsisbi: Path, cache: Path) -> Path:
    """Prepara la toolchain NSIS nella cartella locale usata da Tauri.

    La versione di Tauri CLI usata dalla build non legge ``NSIS_PATH`` su
    Windows: cerca ``NSIS`` sotto la propria cartella di tool. Con
    ``bundle.useLocalToolsDir`` questa è ``target/.tauri`` (non
    ``target/release/.tauri``). Qui viene creata una toolchain standard valida
    per i controlli di Tauri (NSIS.exe e plugin con gli hash attesi) e poi vi si
    sovrappone NSISBI, così makensis è a 64 bit e può scrivere installer oltre
    2 GB.
    """
    target = tools_dir / "NSIS"
    standard_exe = target / "NSIS.exe"
    if not standard_exe.is_file() or sha1(standard_exe) != TAURI_NSIS_EXE_SHA1:
        archive = _download_verified(
            TAURI_NSIS_URL,
            cache / "downloads" / "nsis-3.13.zip",
            TAURI_NSIS_SHA1,
            "sha1",
        )
        staging = tools_dir / "NSIS-standard.tmp"
        if staging.exists():
            remove_tree(staging)
        tools_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(staging)
        extracted = staging / "nsis-3.13"
        source = extracted if extracted.is_dir() else staging
        if target.exists():
            remove_tree(target)
        shutil.move(str(source), str(target))
        if staging.exists():
            remove_tree(staging)
        log("NSIS standard pronto per Tauri")

    plugin = target / "Plugins" / "x86-unicode" / "additional" / "nsis_tauri_utils.dll"
    if not plugin.is_file() or sha1(plugin) != TAURI_NSIS_PLUGIN_SHA1:
        _download_verified(
            TAURI_NSIS_PLUGIN_URL, plugin, TAURI_NSIS_PLUGIN_SHA1, "sha1"
        )

    _overlay_tree(nsisbi, target)
    if not (target / "Bin" / "makensis.exe").is_file():
        raise SystemExit("NSISBI non è stato copiato nella toolchain Tauri")
    log(f"toolchain NSISBI pronta in {target}")
    return target



def assemble(release_runtime: Path | None = None) -> Path:
    """Copia il runtime pronto nella cartella che verrà inclusa nell'installer."""
    cache = cache_root()
    postgres = extract_postgres(cache)
    ollama = extract_ollama(cache)
    models = ensure_models(cache, ollama)

    target = release_runtime or (DESKTOP / "release" / "runtime")
    if target.exists():
        remove_tree(target)
    target.mkdir(parents=True)
    log("copio PostgreSQL nell'installer...")
    shutil.copytree(postgres, target / "postgres")
    log("copio Ollama nell'installer...")
    shutil.copytree(ollama, target / "ollama")
    log("copio i modelli nell'installer...")
    shutil.copytree(models, target / "ollama-models")
    notices = DESKTOP / "THIRD_PARTY_NOTICES.txt"
    if notices.is_file():
        shutil.copyfile(notices, target / "THIRD_PARTY_NOTICES.txt")
    else:
        log("avviso: desktop/THIRD_PARTY_NOTICES.txt mancante, uso elenco minimo")
        (target / "THIRD_PARTY_NOTICES.txt").write_text(
            "DocuSense Desktop include componenti di terze parti:\n"
            "- PostgreSQL 16 (PostgreSQL License)\n"
            "- pgvector 0.8.7 (PostgreSQL License)\n"
            "- Ollama 0.40.21 (MIT License)\n"
            "- llama3.2 e nomic-embed-text (vedi le licenze nei manifesti Ollama)\n",
            encoding="utf-8",
        )
    log(f"runtime pronto in {target} ({_tree_size(target):.1f} MB)")
    return target


def main() -> int:
    try:
        target = assemble()
    except (OSError, subprocess.CalledProcessError, urllib.error.URLError) as error:
        print(f"[runtime] errore: {error}", file=sys.stderr)
        return 1
    print(f"Runtime pronto: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


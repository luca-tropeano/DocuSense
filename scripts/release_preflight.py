"""Verifica i prerequisiti del checkpoint release-candidate.

Non stampa mai valori di segreti: controlla solo presenza, forma e coerenza.

Uso:
    python scripts/release_preflight.py [percorso_.env]

Senza argomenti usa `.env` nella radice del repository. Su un server di deploy
passa il file d'ambiente che userà effettivamente Compose.
"""

from __future__ import annotations

import ipaddress
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent

OK = "OK"
MANUALE = "MANUALE"
KO = "KO"

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "db", "postgres"}


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def git(*args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout.strip() if completed.returncode == 0 else ""


def report(state: str, label: str, detail: str = "") -> bool:
    suffix = f" — {detail}" if detail else ""
    print(f"[{state:<7}] {label}{suffix}")
    return state == OK


def main() -> int:
    env_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".env"
    print(f"Preflight release-candidate — ambiente: {env_path}")
    print("")

    ready = True

    print("Prerequisiti automatici")
    if not env_path.is_file():
        ready &= report(KO, "File d'ambiente presente", str(env_path))
        env: dict[str, str] = {}
    else:
        ready &= report(OK, "File d'ambiente presente", str(env_path))
        env = load_env(env_path)

    ready &= report(
        OK if not git("ls-files", ".env") else KO,
        ".env non tracciato da Git",
    )

    database = urlparse(env.get("DATABASE_URL", ""))
    db_host = database.hostname or ""
    db_query = database.query.lower()
    db_ok = (
        bool(db_host)
        and db_host not in LOCAL_HOSTS
        and ("ssl=require" in db_query or "sslmode=require" in db_query or "sslmode=verify-full" in db_query)
    )
    ready &= report(
        OK if db_ok else KO,
        "Database remoto con TLS",
        f"host {db_host or 'mancante'}" if db_host else "URL mancante o non valido",
    )

    site = env.get("SITE_ADDRESS", "")
    site_ok = bool(site) and site not in LOCAL_HOSTS and "." in site and " " not in site
    ready &= report(
        OK if site_ok else KO,
        "Dominio pubblico SITE_ADDRESS",
        "configurato" if site_ok else "assente o localhost",
    )

    api_url = env.get("NEXT_PUBLIC_API_URL", "")
    ready &= report(
        OK if api_url == "" else KO,
        "API same-origin",
        "NEXT_PUBLIC_API_URL vuoto" if api_url == "" else "NEXT_PUBLIC_API_URL deve essere vuoto",
    )

    key_length = len(env.get("STORAGE_ENCRYPTION_KEY", ""))
    ready &= report(
        OK if key_length >= 16 else KO,
        "Chiave di cifratura storage",
        "lunghezza sufficiente" if key_length >= 16 else "mancante o più corta di 16 caratteri",
    )

    ollama_host = urlparse(env.get("OLLAMA_BASE_URL", "")).hostname or ""
    ollama_public = False
    if ollama_host:
        try:
            address = ipaddress.ip_address(ollama_host)
            ollama_public = not (address.is_private or address.is_loopback)
        except ValueError:
            ollama_public = ollama_host not in {"ollama", "host.docker.internal"} and "." in ollama_host
    ready &= report(
        OK if ollama_host and not ollama_public else KO,
        "Ollama non pubblico",
        "host interno o privato" if ollama_host and not ollama_public else f"verificare host {ollama_host or 'mancante'}",
    )

    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    branches_ok = "[main, master]" in workflow and "refs/heads/master" in workflow
    ready &= report(
        OK if branches_ok else KO,
        "CI abilitata sul branch attivo",
        "main e master" if branches_ok else "il workflow non include master",
    )

    remotes = git("remote")
    ready &= report(
        OK if remotes else KO,
        "Remote Git configurato",
        remotes.splitlines()[0] if remotes else "nessun remote: push e GHCR impossibili",
    )

    print("")
    print("Azioni manuali obbligatorie")
    ready &= report(MANUALE, "Password Neon ruotata", "usare Neon Console/CLI: non è automabile senza credenziali")
    ready &= report(MANUALE, "IP di uscita del backend noto", "serve prima di impostare l'allowlist Neon")
    ready &= report(MANUALE, "Deploy HTTPS end-to-end verificato", "curl /api/health e chat con dati sintetici")
    ready &= report(
        OK if shutil.which("gh") else MANUALE,
        "GHCR verificato",
        "gh CLI disponibile" if shutil.which("gh") else "gh CLI assente: verificare publishing da GitHub",
    )

    print("")
    if ready:
        print("Checkpoint release-candidate pronto.")
        return 0
    print("Checkpoint release-candidate NON pronto: risolvere le voci KO e MANUALE.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

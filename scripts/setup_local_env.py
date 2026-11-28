"""Crea il file `.env` locale con chiavi casuali, senza stampare segreti.

Uso:
    python scripts/setup_local_env.py

Legge `.env.example`, genera un `JWT_SECRET` e uno `STORAGE_ENCRYPTION_KEY`
casuali e scrive `.env`. Se `.env` esiste già non sovrascrive nulla: le
credenziali dell'utente e i documenti cifrati devono restare invariati.
"""

from __future__ import annotations

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / ".env.example"
TARGET = ROOT / ".env"
GENERATED = {
    "JWT_SECRET": secrets.token_urlsafe(48),
    "STORAGE_ENCRYPTION_KEY": secrets.token_urlsafe(48),
}


def main() -> int:
    if TARGET.exists():
        print(".env già presente: nessuna modifica. Rimuovilo solo per ricrearlo.")
        return 0
    if not TEMPLATE.is_file():
        print(f"Template mancante: {TEMPLATE}")
        return 1

    lines = TEMPLATE.read_text(encoding="utf-8").splitlines()
    replaced: set[str] = set()
    output: list[str] = []
    for line in lines:
        key = ""
        if "=" in line and not line.lstrip().startswith("#"):
            key = line.split("=", 1)[0].strip()
        if key in GENERATED:
            line = f"{key}={GENERATED[key]}"
            replaced.add(key)
        output.append(line)

    missing = set(GENERATED) - replaced
    if missing:
        print(f"Template incompleto, chiavi mancanti: {', '.join(sorted(missing))}")
        return 1

    TARGET.write_text("\n".join(output) + "\n", encoding="utf-8")
    try:
        TARGET.chmod(0o600)
    except OSError:
        pass  # Windows non supporta i permessi POSIX.
    print("Creato .env con chiavi casuali. Nessun segreto stampato.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

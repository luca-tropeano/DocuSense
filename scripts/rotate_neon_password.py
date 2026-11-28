r"""Ruota la password del ruolo Neon tramite API key temporanea.

La nuova password non viene mai stampata: viene scritta solo nel file indicato
con --password-file. Elimina il file dopo aver aggiornato DATABASE_URL.

Variabili d'ambiente:
    NEON_API_KEY   obbligatoria, chiave API temporanea
    NEON_ORG_ID    facoltativa; se assente viene usata l'unica organizzazione disponibile
    NEON_PROJECT_ID  facoltativa; se assente cerca il progetto "docusense-test"
    NEON_BRANCH_ID   facoltativa; se assente la deduce dall'endpoint noto
    NEON_ROLE_NAME   facoltativa; default "neondb_owner"

Uso:
    python scripts/rotate_neon_password.py --password-file C:\percorso\neon-password.txt
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API = "https://console.neon.tech/api/v2"
PROJECT_NAME = "docusense-test"
ENDPOINT_HOST = "ep-jolly-wildflower-bgh97266.c-9.eu-central-1.aws.neon.tech"


class RotationError(RuntimeError):
    pass


def api(method: str, path: str, api_key: str, org_id: str = "") -> Any:
    if org_id:
        separator = "&" if "?" in path else "?"
        path = f"{path}{separator}org_id={urllib.parse.quote(org_id)}"
    request = urllib.request.Request(
        f"{API}{path}",
        method=method,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RotationError(f"HTTP {error.code} su {method} {path}: {redact(body)}") from None
    except urllib.error.URLError as error:
        raise RotationError(f"rete non raggiungibile: {error.reason}") from None


def redact(body: str) -> str:
    """Rimuove eventuali password da un corpo di errore prima della stampa."""
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return "[corpo non JSON, non stampato]"

    def scrub(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: "***" if "password" in key.lower() else scrub(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [scrub(item) for item in value]
        return value

    return json.dumps(scrub(data), ensure_ascii=False)[:400]


def find_org(api_key: str) -> str:
    explicit = os.environ.get("NEON_ORG_ID", "").strip()
    if explicit:
        return explicit
    organizations = api("GET", "/users/me/organizations", api_key).get("organizations", [])
    if len(organizations) != 1:
        names = ", ".join(f"{item.get('name', '?')}={item.get('id', '?')}" for item in organizations)
        raise RotationError(
            f"organizzazione non univoca: {names or 'nessuna'}. Imposta NEON_ORG_ID."
        )
    return organizations[0]["id"]


def find_project(api_key: str, org_id: str) -> str:
    explicit = os.environ.get("NEON_PROJECT_ID", "").strip()
    if explicit:
        return explicit
    projects = api("GET", "/projects", api_key, org_id).get("projects", [])
    matches = [item for item in projects if item.get("name") == PROJECT_NAME]
    if len(matches) != 1:
        names = ", ".join(sorted(item.get("name", "?") for item in projects))
        raise RotationError(
            f"progetto {PROJECT_NAME} non trovato in modo univoco; progetti: {names or 'nessuno'}. "
            "Imposta NEON_PROJECT_ID."
        )
    return matches[0]["id"]


def find_branch(project_id: str, api_key: str, org_id: str) -> str:
    explicit = os.environ.get("NEON_BRANCH_ID", "").strip()
    if explicit:
        return explicit
    endpoints = api("GET", f"/projects/{project_id}/endpoints", api_key, org_id).get("endpoints", [])
    matches = [
        item for item in endpoints
        if item.get("host") == ENDPOINT_HOST or item.get("id") == ENDPOINT_HOST.split(".")[0]
    ]
    if not matches:
        raise RotationError(
            f"endpoint {ENDPOINT_HOST} non trovato; imposta NEON_BRANCH_ID esplicitamente."
        )
    return matches[0]["branch_id"]


def wait_for_operations(project_id: str, operations: list[dict[str, Any]], api_key: str, org_id: str) -> None:
    for operation in operations:
        operation_id = operation.get("id")
        if not operation_id:
            continue
        state = operation.get("status", "running")
        for _ in range(30):
            if state in {"finished", "completed"}:
                break
            if state in {"failed", "error"}:
                raise RotationError(f"operazione {operation_id} fallita: {state}")
            time.sleep(2)
            response = api(
                "GET",
                f"/projects/{project_id}/operations/{operation_id}",
                api_key,
                org_id,
            )
            state = response.get("operation", response).get("status", "unknown")
        if state not in {"finished", "completed"}:
            raise RotationError(f"operazione {operation_id} non completata: {state}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--password-file",
        required=True,
        type=Path,
        help="file locale dove scrivere la nuova password (non stampata, non tracciato da Git)",
    )
    args = parser.parse_args()

    api_key = os.environ.get("NEON_API_KEY", "").strip()
    if not api_key:
        print("NEON_API_KEY non impostata nell'ambiente.", file=sys.stderr)
        return 2

    try:
        org_id = find_org(api_key)
        project_id = find_project(api_key, org_id)
        branch_id = find_branch(project_id, api_key, org_id)
        role = os.environ.get("NEON_ROLE_NAME", "neondb_owner").strip() or "neondb_owner"

        print(f"Organizzazione: {org_id} · progetto: {project_id} · branch: {branch_id} · ruolo: {role}")
        result = api(
            "POST",
            f"/projects/{project_id}/branches/{branch_id}/roles/{role}/reset_password",
            api_key,
            org_id,
        )
        password = result.get("role", {}).get("password", "")
        if not password:
            raise RotationError("risposta API senza password; verificare manualmente su Neon")

        wait_for_operations(project_id, result.get("operations", []), api_key, org_id)

        args.password_file.parent.mkdir(parents=True, exist_ok=True)
        args.password_file.write_text(password + "\n", encoding="utf-8")
        try:
            os.chmod(args.password_file, 0o600)
        except OSError:
            pass

        fingerprint = hashlib.sha256(password.encode("utf-8")).hexdigest()[:8]
        print("Rotazione completata. La vecchia password non è più valida.")
        print(f"Nuova password scritta su: {args.password_file}")
        print(f"Impronta della nuova password (verifica, non segreto): {fingerprint}")
        print("Aggiorna DATABASE_URL, poi elimina il file della password.")
        return 0
    except RotationError as error:
        print(f"Rotazione non riuscita: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

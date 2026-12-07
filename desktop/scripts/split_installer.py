#!/usr/bin/env python3
"""Suddivide l'installer in parti compatibili con GitHub Releases.

GitHub Releases accetta al massimo 2 GiB per singolo asset. L'installer
DocuSense supera quel limite, quindi va pubblicato come più parti da
ricomporre in locale. Lo script produce:

- ``<nome>.part01``, ``<nome>.part02``, ...
- ``MANIFEST.txt`` con dimensioni e SHA-256 di ogni parte e del file originale;
- ``join_installer.ps1`` per ricomporre e verificare l'eseguibile su Windows.

Uso:
    python desktop/scripts/split_installer.py "desktop/release/installer/DocuSense Desktop_0.1.0_x64-setup.exe"
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

GITHUB_ASSET_LIMIT = 2 * 1024**3
DEFAULT_PART_SIZE = 1900 * 1024**2  # 1,9 GiB: margine sotto il limite GitHub.
CHUNK = 8 * 1024**2


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def split(source: Path, outdir: Path, part_size: int) -> list[Path]:
    parts: list[Path] = []
    with source.open("rb") as handle:
        index = 1
        while True:
            part = outdir / f"{source.name}.part{index:02d}"
            written = 0
            with part.open("wb") as out:
                while written < part_size:
                    block = handle.read(min(CHUNK, part_size - written))
                    if not block:
                        break
                    out.write(block)
                    written += len(block)
            if written == 0:
                part.unlink()
                break
            parts.append(part)
            index += 1
    return parts


JOIN_SCRIPT = """\
param(
    [string]$Target = "{target}",
    [string]$PartsDir = $PSScriptRoot
)

$ErrorActionPreference = "Stop"
$parts = Get-ChildItem -Path $PartsDir -Filter "*.part??" | Sort-Object Name
if (-not $parts) {{ throw "Nessuna parte trovata in $PartsDir" }}

$output = Join-Path $PartsDir $Target
$stream = [System.IO.File]::Create($output)
try {{
    foreach ($part in $parts) {{
        $input = [System.IO.File]::OpenRead($part.FullName)
        try {{ $input.CopyTo($stream) }} finally {{ $input.Dispose() }}
    }}
}} finally {{
    $stream.Dispose()
}}

$hash = (Get-FileHash -Algorithm SHA256 -Path $output).Hash
Write-Host "Creato: $output"
Write-Host "SHA-256: $hash"
Write-Host "Confronta l'hash con MANIFEST.txt prima di eseguire l'installer."
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path, help="Percorso dell'installer da suddividere")
    parser.add_argument(
        "--outdir",
        type=Path,
        default=None,
        help="Cartella di output (default: <installer>-parts accanto all'installer)",
    )
    parser.add_argument(
        "--part-size",
        type=int,
        default=DEFAULT_PART_SIZE,
        help="Dimensione massima di ogni parte in byte (default: 1,9 GiB)",
    )
    args = parser.parse_args()

    source = args.installer
    if not source.is_file():
        print(f"errore: installer non trovato: {source}", file=sys.stderr)
        return 1
    if args.part_size <= 0 or args.part_size >= GITHUB_ASSET_LIMIT:
        print(
            f"errore: --part-size deve essere tra 1 e {GITHUB_ASSET_LIMIT - 1} byte",
            file=sys.stderr,
        )
        return 1

    outdir = args.outdir or source.with_name(f"{source.name}-parts")
    outdir.mkdir(parents=True, exist_ok=True)
    for old in outdir.glob("*.part??"):
        old.unlink()

    parts = split(source, outdir, args.part_size)
    if not parts:
        print("errore: installer vuoto", file=sys.stderr)
        return 1

    lines = [
        f"file: {source.name}",
        f"size: {source.stat().st_size}",
        f"sha256: {sha256(source)}",
        f"parts: {len(parts)}",
        "",
    ]
    for part in parts:
        lines.append(f"{part.name}  {part.stat().st_size}  {sha256(part)}")
    lines.extend(
        [
            "",
            "Nota: GitHub Releases sostituisce gli spazi nei nomi degli asset con punti",
            "(es. 'DocuSense Desktop' diventa 'DocuSense.Desktop'). Gli hash non cambiano.",
        ]
    )
    (outdir / "MANIFEST.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (outdir / "join_installer.ps1").write_text(
        JOIN_SCRIPT.format(target=source.name), encoding="utf-8"
    )

    print(f"create {len(parts)} parti in {outdir}")
    print(f"sha256 installer: {lines[2].split(': ', 1)[1]}")
    for part in parts:
        print(f"  {part.name}  {part.stat().st_size} byte")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

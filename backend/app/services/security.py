"""Analisi di privacy e sicurezza dei documenti prima dell'indicizzazione."""

import re
from dataclasses import dataclass
from pathlib import Path

from app.services.ingestion import Segment, _location_of, extract_segments


@dataclass
class SecurityFindingDraft:
    kind: str
    severity: str
    location: str
    snippet: str


PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("private_key", "high", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
    ("aws_access_key", "high", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github_token", "high", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("jwt", "high", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    (
        "credential",
        "high",
        re.compile(
            r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?token)\b\s*[:=]\s*[\"']?([^\s\"',;]{6,})"
        ),
    ),
    ("credit_card", "high", re.compile(r"\b(?:\d[ -]*?){13,19}\b")),
    ("fiscal_code", "medium", re.compile(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b")),
    ("iban", "medium", re.compile(r"\bIT\d{2}[A-Z]\d{10}[A-Z0-9]{12}\b")),
    ("email", "medium", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("phone", "low", re.compile(r"(?<!\w)(?:\+39[\s.-]?)?(?:3\d{2}[\s.-]?\d{6,7}|0\d{1,4}[\s.-]?\d{5,8})\b")),
    ("confidential", "low", re.compile(r"(?i)\b(confidenziale|riservato|internal only|do not share)\b")),
]


def _luhn_ok(value: str) -> bool:
    digits = [int(char) for char in value if char.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _redact(value: str, kind: str) -> str:
    if kind == "email":
        local, _, domain = value.partition("@")
        return f"{local[:1]}***@{domain}" if domain else "***"
    if len(value) <= 4:
        return "••••"
    return f"{value[:2]}{'•' * min(10, len(value) - 4)}{value[-2:]}"


def _location(segment: Segment) -> str:
    try:
        return _location_of([segment])
    except Exception:  # noqa: BLE001 - fallback descrittivo
        return "Documento"


def scan_segments(segments: list[Segment]) -> list[SecurityFindingDraft]:
    findings: list[SecurityFindingDraft] = []
    seen: set[tuple[str, str]] = set()

    for segment in segments:
        for kind, severity, pattern in PATTERNS:
            for match in pattern.finditer(segment.content):
                value = match.group(0)
                if kind == "credit_card" and not _luhn_ok(value):
                    continue
                if kind == "credential":
                    value = match.group(0)
                redacted = _redact(value, kind)
                key = (kind, redacted)
                if key in seen:
                    continue
                seen.add(key)
                findings.append(
                    SecurityFindingDraft(
                        kind=kind,
                        severity=severity,
                        location=_location(segment),
                        snippet=f"Possibile {kind.replace('_', ' ')}: {redacted}",
                    )
                )
                if len(findings) >= 50:
                    return findings
    return findings


def scan_document(path: Path, file_type: str) -> list[SecurityFindingDraft]:
    segments, _, _ = extract_segments(path, file_type)
    return scan_segments(segments)

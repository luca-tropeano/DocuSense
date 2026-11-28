"""Sanificazione fail-closed dei dati identificabili.

In modalità ``PRIVACY_MODE=anon`` nessun valore identificabile può essere
persistito o inviato a Ollama. La mappa dei token vive solo in memoria: non
viene scritta su DB, log o filesystem e si perde al riavvio del processo.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.services.security import PATTERNS, _luhn_ok

# Sale process-locale: rende i token stabili durante una stessa esecuzione ma
# impossibili da collegare ai valori originali dopo il riavvio.
_SALT = secrets.token_bytes(32)

# "confidenziale" è una parola chiave, non un dato identificabile.
_SKIP_KINDS = {"confidential"}

_LABELS = {
    "private_key": "CHIAVE",
    "aws_access_key": "CHIAVE_AWS",
    "github_token": "TOKEN_GITHUB",
    "jwt": "TOKEN",
    "credential": "CREDENZIALE",
    "credit_card": "CARTA",
    "fiscal_code": "CODICE_FISCALE",
    "iban": "IBAN",
    "email": "EMAIL",
    "phone": "TELEFONO",
    "person": "PERSONA",
    "location": "LUOGO",
    "organization": "ORGANIZZAZIONE",
    "birth_date": "DATA_NASCITA",
    "document": "DOCUMENTO",
}

_NER_LABELS = {
    "PER": "person",
    "PERSON": "person",
    "LOC": "location",
    "GPE": "location",
    "ORG": "organization",
}

_DATE_CONTEXT = re.compile(
    r"(nascit|nato il|data di nascita|rilasciat|numero documento|documento d'identit)",
    re.IGNORECASE,
)
_DATE_RE = re.compile(r"\b\d{1,2}[\s./-]\d{1,2}[\s./-]\d{2,4}\b")

# Il modello italiano etichetta erroneamente alcune sigle e etichette di campo.
_NER_FALSE_POSITIVES = {"IBAN", "CF", "TEL", "TEL.", "P.IVA", "PIVA"}
_NER_FALSE_POSITIVE_RE = re.compile(
    r"^(?:TABELLA|CODICE|CONTATTO|RIGA|FOGLIO|PAGINA|PARAGRAFO|INTESTAZIONE)"
    r"(?:\s*\d+)?$",
    re.IGNORECASE,
)

# I token generati non sono dati: il NER può etichettarli come entità (es. "TELEFONO_x").
_TOKEN_RE = re.compile(r"\[[A-Z_]+_[0-9a-f]{8}\]")

# OCR e testo copiato da PDF possono inserire spazi attorno ai separatori o
# scrivere "(at)"/"(dot)". Questi pattern strutturati vengono cercati anche in
# una vista compatta del testo, con una mappa degli indici originali.
_OBFUSCATED_SEPARATOR_RE = re.compile(
    r"(?i)(?:\(\s*at\s*\)|\[\s*at\s*\]|\(\s*dot\s*\)|\[\s*dot\s*\])"
)
_ZERO_WIDTH = {"\u200b", "\u200c", "\u200d", "\ufeff"}
_COMPACT_KINDS = {
    "private_key",
    "aws_access_key",
    "github_token",
    "jwt",
    "credit_card",
    "fiscal_code",
    "iban",
    "email",
    "phone",
}


class SanitizationError(RuntimeError):
    """La sanificazione non è affidabile: l'elaborazione deve essere bloccata."""

    def __init__(self, reason: str) -> None:
        # Non includere mai il testo originale nel messaggio: finirebbe nei log.
        super().__init__(f"Anonimizzazione non riuscita: {reason}")


@dataclass(frozen=True)
class SanitizationResult:
    text: str
    counts: dict[str, int]


@lru_cache(maxsize=1)
def _ner():
    """Carica il NER italiano. Restituisce None se non è installato."""
    try:
        import spacy  # type: ignore[import-not-found]

        return spacy.load(
            "it_core_news_sm",
            disable=["tagger", "parser", "lemmatizer", "attribute_ruler"],
        )
    except Exception:  # noqa: BLE001 - dipendenza opzionale a runtime
        return None


def ner_available() -> bool:
    return _ner() is not None


def _token(kind: str, value: str) -> str:
    digest = hashlib.sha256(_SALT + value.strip().lower().encode("utf-8")).hexdigest()[:8]
    return f"[{_LABELS.get(kind, 'DATO')}_{digest}]"


def _regex_spans(
    text: str, kinds: set[str] | None = None
) -> list[tuple[int, int, str, str]]:
    spans: list[tuple[int, int, str, str]] = []
    for kind, _severity, pattern in PATTERNS:
        if kind in _SKIP_KINDS or (kinds is not None and kind not in kinds):
            continue
        for match in pattern.finditer(text):
            value = match.group(0)
            if kind == "credit_card" and not _luhn_ok(value):
                continue
            spans.append((match.start(), match.end(), kind, value))
    return _resolve_overlaps(spans)


def _ner_spans(text: str) -> list[tuple[int, int, str, str]]:
    nlp = _ner()
    if nlp is None:
        return []
    spans: list[tuple[int, int, str, str]] = []
    for ent in nlp(text).ents:
        label = ent.text.strip().upper()
        if label in _NER_FALSE_POSITIVES or _NER_FALSE_POSITIVE_RE.fullmatch(label):
            continue
        kind = _NER_LABELS.get(ent.label_)
        if kind is None:
            context = text[max(0, ent.start_char - 80) : ent.end_char + 40]
            if ent.label_ in {"DATE", "TIME"} and _DATE_CONTEXT.search(context):
                kind = "birth_date"
        if kind is not None and ent.text.strip():
            spans.append((ent.start_char, ent.end_char, kind, ent.text))
    return spans


def _resolve_overlaps(spans: list[tuple[int, int, str, str]]) -> list[tuple[int, int, str, str]]:
    # Le corrispondenze più lunghe e più a sinistra hanno la priorità.
    ordered = sorted(spans, key=lambda item: (item[0], -(item[1] - item[0])))
    chosen: list[tuple[int, int, str, str]] = []
    occupied_to = -1
    for start, end, kind, value in ordered:
        if start < occupied_to:
            continue
        chosen.append((start, end, kind, value))
        occupied_to = end
    return chosen


def _compact_text(text: str) -> tuple[str, list[int]]:
    """Vista compatta per OCR/testo copiato, con mappa degli indici originali."""
    chars: list[str] = []
    mapping: list[int] = []
    position = 0

    def append_plain(start: int, end: int) -> None:
        for index in range(start, end):
            char = text[index]
            if char.isspace() or char in _ZERO_WIDTH:
                continue
            chars.append(char)
            mapping.append(index)

    for match in _OBFUSCATED_SEPARATOR_RE.finditer(text):
        append_plain(position, match.start())
        hint = "@" if "at" in match.group(0).lower() else "."
        chars.append(hint)
        mapping.append(match.start())
        position = match.end()
    append_plain(position, len(text))
    return "".join(chars), mapping


def _context_date_spans(text: str) -> list[tuple[int, int, str, str]]:
    """Date di nascita/esposizione documento riconosciute dal contesto."""
    spans: list[tuple[int, int, str, str]] = []
    for match in _DATE_RE.finditer(text):
        context = text[max(0, match.start() - 80) : match.end() + 40]
        if _DATE_CONTEXT.search(context):
            spans.append((match.start(), match.end(), "birth_date", match.group(0)))
    return spans


def _all_spans(text: str) -> list[tuple[int, int, str, str]]:
    # I pattern strutturati valgono più del NER: se si sovrappongono, vince il regex.
    tokens = [(match.start(), match.end()) for match in _TOKEN_RE.finditer(text)]

    def inside_token(start: int, end: int) -> bool:
        return any(token_start <= start and end <= token_end for token_start, token_end in tokens)

    spans = [span for span in _regex_spans(text) if not inside_token(span[0], span[1])]
    spans.extend(
        span for span in _context_date_spans(text) if not inside_token(span[0], span[1])
    )

    compact, mapping = _compact_text(text)
    if compact != text:
        compact_spans = list(_regex_spans(compact, _COMPACT_KINDS))
        compact_spans.extend(_context_date_spans(compact))
        for start, end, kind, _value in compact_spans:
            if start >= len(mapping) or end - 1 >= len(mapping):
                continue
            original_start = mapping[start]
            original_end = mapping[end - 1] + 1
            if inside_token(original_start, original_end):
                continue
            spans.append(
                (original_start, original_end, kind, text[original_start:original_end])
            )

    occupied = [(start, end) for start, end, _kind, _value in spans]
    for start, end, kind, value in _ner_spans(text):
        if inside_token(start, end):
            continue
        if any(start < existing_end and end > existing_start for existing_start, existing_end in occupied):
            continue
        spans.append((start, end, kind, value))
    return _resolve_overlaps(spans)


def verify_clean(text: str) -> None:
    """Blocca se resta anche un solo dato identificabile rilevabile."""
    kinds = sorted({kind for _start, _end, kind, _value in _all_spans(text)})
    if kinds:
        raise SanitizationError(f"dati non sanificati: {', '.join(kinds)}")


def sanitize_text(text: str) -> SanitizationResult:
    """Sostituisce ogni dato rilevato con un token opaco e verifiche il risultato."""
    if not text:
        return SanitizationResult(text="", counts={})
    if not ner_available():
        raise SanitizationError("modello NER italiano non disponibile")

    counts: dict[str, int] = {}
    result = text
    for start, end, kind, value in reversed(_all_spans(text)):
        result = result[:start] + _token(kind, value) + result[end:]
        counts[kind] = counts.get(kind, 0) + 1
    verify_clean(result)
    return SanitizationResult(text=result, counts=counts)


def _stable_token(kind: str, value: str) -> str:
    """Token stabile tra riavvi: serve a far funzionare il versioning dei file."""
    digest = hmac.new(
        settings.jwt_secret.encode("utf-8"),
        f"{kind}:{value}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:8]
    return f"[{_LABELS.get(kind, 'DATO')}_{digest}]"


def sanitize_filename(filename: str) -> str:
    """In anon il nome originale diventa opaco: può contenere nomi e cognomi."""
    suffix = Path(filename).suffix.lower()
    return _stable_token("document", filename or "documento") + suffix


def staging_path(document_id: object, extension: str) -> Path:
    """File grezzo in transito: il job lo elimina sempre al termine."""
    return Path(settings.upload_dir) / "staging" / f"{document_id}.{extension}"


def sanitized_storage_path(document_id: object) -> Path:
    """Copia persistente del solo testo sanificato, usata per reindicizzare."""
    return Path(settings.upload_dir) / f"{document_id}.anon.txt"


def cleanup_document_staging(document_id: object) -> int:
    """Rimuove ogni grezzo di un documento, anche dopo il cambio di stored_path."""
    root = Path(settings.upload_dir) / "staging"
    if not root.is_dir():
        return 0
    removed = 0
    for path in root.glob(f"{document_id}.*"):
        if path.is_file():
            path.unlink(missing_ok=True)
            removed += 1
    return removed


def cleanup_staging(
    max_age_seconds: float | None = None, preserve: set[str] | None = None
) -> int:
    """Elimina i grezzi rimasti in staging dopo un arresto improvviso.

    Con ``max_age_seconds=None`` usa la soglia configurata: il cleanup periodico
    lascia intatti i file dei job ancora in corso. Passare ``0`` all'avvio per
    rimuovere gli orfani, preservando però i documenti dei job ripristinati.
    """
    root = Path(settings.upload_dir) / "staging"
    if not root.is_dir():
        return 0
    ttl = (
        settings.staging_cleanup_max_age_seconds
        if max_age_seconds is None
        else max_age_seconds
    )
    protected = preserve or set()
    now = time.time()
    removed = 0
    for path in root.iterdir():
        if not path.is_file():
            continue
        if path.stem in protected:
            continue
        if ttl > 0 and now - path.stat().st_mtime <= ttl:
            continue
        path.unlink(missing_ok=True)
        removed += 1
    return removed


def sanitize_or_raise(value: str) -> str:
    """Restituisce il valore sanificato in anon, invariato altrimenti."""
    if not settings.privacy_anon:
        return value
    return sanitize_text(value).text


def sanitize_optional(value: str | None) -> str | None:
    """Sanifica i metadati opzionali (nomi foglio, sezioni, etichette)."""
    if value is None:
        return None
    return sanitize_or_raise(value)


def safe_log_value(value: str) -> str:
    """Sanifica valori non attendibili (es. path URL) prima di loggarli."""
    if not settings.privacy_anon:
        return value
    try:
        return sanitize_text(value).text
    except SanitizationError:
        return "[VALORE_NON_DISPONIBILE]"


def _safe_value(value: object) -> object:
    if isinstance(value, str):
        return sanitize_text(value).text
    if isinstance(value, dict):
        return {key: _safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe_value(item) for item in value]
    return value


def safe_audit_details(details: dict[str, object]) -> dict[str, object]:
    """Sanifica ricorsivamente i valori liberi prima di persisterli."""
    if not settings.privacy_anon:
        return details
    return {key: _safe_value(value) for key, value in details.items()}


_SEARCH_FILTER_KEYS = {
    "document_id",
    "project_id",
    "file_type",
    "date_from",
    "date_to",
    "tags",
}


def safe_search_filters(filters: dict[str, object]) -> dict[str, object]:
    """Conserva solo filtri noti: le chiavi libere potrebbero essere identificabili."""
    if not settings.privacy_anon:
        return filters
    cleaned: dict[str, object] = {}
    for key, value in filters.items():
        if key not in _SEARCH_FILTER_KEYS:
            raise SanitizationError("filtro non consentito in modalità anonima")
        if key == "tags" and isinstance(value, list):
            cleaned[key] = [sanitize_or_raise(str(item)) for item in value]
        else:
            cleaned[key] = _safe_value(value)
    return cleaned

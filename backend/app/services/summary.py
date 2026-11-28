"""Generazione di riassunto e tag automatici per i documenti indicizzati."""

import json
import logging
import re

from app.config import settings
from app.services.ingestion import ChunkDraft
from app.services.ollama import OllamaError, generate
from app.services.privacy import sanitize_or_raise

logger = logging.getLogger(__name__)

SUMMARY_PROMPT = """Analizza il seguente estratto di un documento e restituisci SOLO un oggetto JSON con questa forma:
{"summary": "riassunto in italiano di massimo 250 caratteri", "tags": ["tag1", "tag2", "tag3", "tag4", "tag5"]}

Regole:
- il riassunto deve essere fedele al testo, senza inventare informazioni;
- se è indicato un focus, il riassunto deve concentrarsi solo su quel tema;
- i tag devono essere parole o brevi frasi in italiano, massimo 5, ordinate per importanza;
- non aggiungere markdown, commenti o testo prima/dopo il JSON.

Nome file: {filename}
Focus richiesto: {focus}

Estratto:
{text}

JSON:"""


def _parse_payload(text: str) -> tuple[str | None, list[str]]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("JSON non trovato")
    data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("Formato JSON non valido")

    summary = data.get("summary")
    summary = str(summary).strip()[:250] if summary else None
    raw_tags = data.get("tags")
    tags: list[str] = []
    if isinstance(raw_tags, list):
        for item in raw_tags:
            tag = str(item).strip()[:60]
            if tag and tag.lower() not in {existing.lower() for existing in tags}:
                tags.append(tag)
            if len(tags) == 5:
                break
    return summary or None, tags


def _fallback_tags(filename: str) -> list[str]:
    stem = re.sub(r"\.[^.]+$", "", filename)
    words = [word.lower() for word in re.findall(r"[\w]{3,}", stem)]
    unique: list[str] = []
    for word in words:
        if word not in {item.lower() for item in unique}:
            unique.append(word)
        if len(unique) == 5:
            break
    return unique


async def summarize_and_tag(
    filename: str, drafts: list[ChunkDraft], focus: str | None = None
) -> tuple[str | None, list[str]]:
    """Restituisce riassunto e tag. Non interrompe l'indicizzazione se il LLM fallisce."""
    sample = "\n\n".join(draft.content for draft in drafts[:12])[:6000]
    clean_focus = " ".join((focus or "").split())[:500] or "nessuno"
    try:
        # Anche il riassunto passa dal confine Ollama: in anon nessun nome file
        # o testo identificabile può raggiungere il modello.
        safe_filename = sanitize_or_raise(filename)[:255]
        prompt = (
            SUMMARY_PROMPT.replace("{filename}", safe_filename)
            .replace("{focus}", sanitize_or_raise(clean_focus))
            .replace("{text}", sanitize_or_raise(sample))
        )
        raw = await generate(
            "Sei DocuSense, un assistente che restituisce SOLO JSON valido.",
            prompt,
        )
        summary, tags = _parse_payload(raw)
        if summary:
            return (
                sanitize_or_raise(summary),
                [sanitize_or_raise(tag) for tag in tags] if tags else [],
            )
    except (OllamaError, ValueError, json.JSONDecodeError) as exc:
        if settings.privacy_anon:
            logger.warning("Riassunto automatico non disponibile per il documento")
        else:
            logger.warning("Riassunto automatico non disponibile per il documento: %s", exc)
    return None, []

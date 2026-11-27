import asyncio
import json
import logging
from collections.abc import AsyncGenerator

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_client: httpx.AsyncClient | None = None


class OllamaError(Exception):
    """Errore durante una chiamata al servizio Ollama."""


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            base_url=settings.ollama_base_url,
            timeout=httpx.Timeout(300.0, connect=10.0),
        )
    return _client


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def is_ready() -> bool:
    try:
        response = await get_client().get("/api/tags", timeout=5.0)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


async def wait_until_ready(attempts: int = 30, delay: float = 2.0) -> bool:
    for attempt in range(attempts):
        if await is_ready():
            return True
        if attempt < attempts - 1:
            await asyncio.sleep(delay)
    return False


def _task_prefix(kind: str) -> str:
    """nomic-embed-text richiede prefissi diversi per documenti e query."""
    if "nomic-embed" not in settings.ollama_embed_model:
        return ""
    return "search_document: " if kind == "document" else "search_query: "


async def embed(texts: list[str], kind: str = "document") -> list[list[float]]:
    """Genera embeddings. Usa /api/embed (batch) con fallback a /api/embeddings."""
    if not texts:
        return []
    prefix = _task_prefix(kind)
    texts = [f"{prefix}{text}" for text in texts]
    client = get_client()
    vectors: list[list[float]] | None = None

    try:
        response = await client.post(
            "/api/embed",
            json={"model": settings.ollama_embed_model, "input": texts},
        )
        if response.status_code == 200:
            vectors = response.json().get("embeddings")
    except httpx.HTTPError as exc:
        logger.warning("Batch embeddings non disponibili: %s", exc)

    if not vectors:
        vectors = []
        for text in texts:
            try:
                response = await client.post(
                    "/api/embeddings",
                    json={"model": settings.ollama_embed_model, "prompt": text},
                )
                response.raise_for_status()
                vectors.append(response.json()["embedding"])
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                raise OllamaError(f"Embedding non riuscito: {exc}") from exc

    if len(vectors) != len(texts):
        raise OllamaError(
            f"Il modello {settings.ollama_embed_model} ha restituito "
            f"{len(vectors)} embeddings per {len(texts)} testi"
        )

    for vector in vectors:
        if len(vector) != settings.embedding_dim:
            raise OllamaError(
                f"Dimensione embedding errata: {len(vector)} invece di "
                f"{settings.embedding_dim}. Verifica che EMBEDDING_DIM corrisponda "
                f"al modello {settings.ollama_embed_model}."
            )
    return vectors


async def embed_query(text: str) -> list[float]:
    return (await embed([text], kind="query"))[0]


async def generate(system_prompt: str, user_prompt: str) -> str:
    """Genera una risposta con il modello LLM configurato."""
    try:
        response = await get_client().post(
            "/api/chat",
            json={
                "model": settings.ollama_llm_model,
                "stream": False,
                "options": {"temperature": 0.2},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPError as exc:
        raise OllamaError(f"Generazione non riuscita: {exc}") from exc

    content = data.get("message", {}).get("content") or data.get("response", "")
    if not content:
        raise OllamaError("Il modello LLM ha restituito una risposta vuota")
    return content


async def generate_stream(system_prompt: str, user_prompt: str) -> AsyncGenerator[str, None]:
    """Genera una risposta in streaming, restituendo i frammenti di testo."""
    try:
        async with get_client().stream(
            "POST",
            "/api/chat",
            json={
                "model": settings.ollama_llm_model,
                "stream": True,
                "options": {"temperature": 0.2},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                piece = data.get("message", {}).get("content") or data.get("response", "")
                if piece:
                    yield piece
                if data.get("done"):
                    break
    except httpx.HTTPError as exc:
        raise OllamaError(f"Generazione streaming non riuscita: {exc}") from exc


async def ensure_models() -> None:
    """Scarica i modelli richiesti se non sono già presenti (in background)."""
    if not await wait_until_ready():
        logger.warning("Ollama non raggiungibile: i modelli non saranno verificati")
        return

    try:
        tags = (await get_client().get("/api/tags")).json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Impossibile leggere i modelli Ollama: %s", exc)
        return

    available = {
        model.get("name", "").split(":")[0] for model in tags.get("models", [])
    }
    for model in (settings.ollama_embed_model, settings.ollama_llm_model):
        if model.split(":")[0] in available:
            logger.info("Modello Ollama già disponibile: %s", model)
            continue
        logger.info("Download del modello Ollama %s in corso...", model)
        try:
            await get_client().post(
                "/api/pull",
                json={"name": model, "stream": False},
                timeout=httpx.Timeout(None, connect=10.0),
            )
            logger.info("Modello Ollama pronto: %s", model)
        except httpx.HTTPError as exc:
            logger.error("Download del modello %s fallito: %s", model, exc)

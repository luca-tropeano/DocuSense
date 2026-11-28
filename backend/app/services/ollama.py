import asyncio
import json
import logging
from collections.abc import AsyncGenerator

import httpx

from app.config import settings
from app.services.privacy import sanitize_or_raise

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


async def embed(
    texts: list[str], kind: str = "document", keep_alive: str | None = None
) -> list[list[float]]:
    """Genera embeddings. Usa /api/embed (batch) con fallback a /api/embeddings."""
    if not texts:
        return []
    # Confine finale verso il modello: in anon nessun testo identificabile
    # può attraversare questo confine, indipendentemente dal chiamante.
    texts = [sanitize_or_raise(text) for text in texts]
    prefix = _task_prefix(kind)
    texts = [f"{prefix}{text}" for text in texts]
    client = get_client()
    vectors: list[list[float]] | None = None
    batch_payload: dict = {"model": settings.ollama_embed_model, "input": texts}
    if keep_alive is not None:
        batch_payload["keep_alive"] = keep_alive

    try:
        response = await client.post("/api/embed", json=batch_payload)
        if response.status_code == 200:
            vectors = response.json().get("embeddings")
    except httpx.HTTPError as exc:
        if settings.privacy_anon:
            logger.warning("Batch embeddings non disponibili")
        else:
            logger.warning("Batch embeddings non disponibili: %s", exc)

    if not vectors:
        vectors = []
        for text in texts:
            try:
                single_payload: dict = {
                    "model": settings.ollama_embed_model,
                    "prompt": text,
                }
                if keep_alive is not None:
                    single_payload["keep_alive"] = keep_alive
                response = await client.post("/api/embeddings", json=single_payload)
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


_query_embedding_cache: dict[str, tuple[float, ...]] = {}
_QUERY_CACHE_MAX = 256


async def embed_query(text: str) -> list[float]:
    """Embedding della query con cache LRU e scarico del modello dopo l'uso."""
    safe_text = sanitize_or_raise(text)
    key = safe_text.strip().lower()
    cached = _query_embedding_cache.get(key)
    if cached is not None:
        return list(cached)
    vector = (
        await embed(
            [safe_text], kind="query", keep_alive=settings.ollama_embed_keep_alive
        )
    )[0]
    if len(_query_embedding_cache) >= _QUERY_CACHE_MAX:
        _query_embedding_cache.pop(next(iter(_query_embedding_cache)))
    _query_embedding_cache[key] = tuple(vector)
    return vector


def _llm_options(options: dict | None) -> dict:
    merged = {"temperature": 0.2}
    if options:
        merged.update(options)
    return merged


async def generate(
    system_prompt: str,
    user_prompt: str,
    *,
    options: dict | None = None,
    keep_alive: str | None = None,
) -> str:
    """Genera una risposta con il modello LLM configurato."""
    user_prompt = sanitize_or_raise(user_prompt)
    payload: dict = {
        "model": settings.ollama_llm_model,
        "stream": False,
        "options": _llm_options(options),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if keep_alive is not None:
        payload["keep_alive"] = keep_alive
    try:
        response = await get_client().post("/api/chat", json=payload)
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPError as exc:
        raise OllamaError(f"Generazione non riuscita: {exc}") from exc

    content = data.get("message", {}).get("content") or data.get("response", "")
    if not content:
        raise OllamaError("Il modello LLM ha restituito una risposta vuota")
    return content


async def generate_stream(
    system_prompt: str,
    user_prompt: str,
    *,
    options: dict | None = None,
    keep_alive: str | None = None,
) -> AsyncGenerator[str, None]:
    """Genera una risposta in streaming, restituendo i frammenti di testo."""
    user_prompt = sanitize_or_raise(user_prompt)
    payload: dict = {
        "model": settings.ollama_llm_model,
        "stream": True,
        "options": _llm_options(options),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if keep_alive is not None:
        payload["keep_alive"] = keep_alive
    try:
        async with get_client().stream("POST", "/api/chat", json=payload) as response:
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
        if settings.privacy_anon:
            logger.warning("Impossibile leggere i modelli Ollama")
        else:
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
            if settings.privacy_anon:
                logger.error("Download del modello %s fallito", model)
            else:
                logger.error("Download del modello %s fallito: %s", model, exc)

    # Precarica il LLM con keep_alive lungo: il primo messaggio della chat non
    # paga il caricamento del modello, che resta pronto per le richieste successive.
    try:
        await generate(
            "Rispondi solo con OK.",
            "ping",
            options={"num_predict": 1},
            keep_alive=settings.ollama_llm_keep_alive,
        )
        logger.info("LLM Ollama precaricato per la chat")
    except OllamaError as exc:
        if settings.privacy_anon:
            logger.warning("Precaricamento LLM non riuscito")
        else:
            logger.warning("Precaricamento LLM non riuscito: %s", exc)

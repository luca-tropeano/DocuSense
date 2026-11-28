from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlparse, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = (
        "postgresql+asyncpg://documentsense:documentsense@db:5432/documentsense"
    )
    jwt_secret: str = "cambia-questa-chiave-in-produzione"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7

    ollama_base_url: str = "http://ollama:11434"
    ollama_llm_model: str = "llama3.2"
    ollama_embed_model: str = "nomic-embed-text"
    embedding_dim: int = 768
    # Il modello di embedding viene scaricato subito dopo l'uso: su CPU evita
    # che due modelli contemporanei si contendano i core durante la generazione.
    ollama_embed_keep_alive: str = "0s"
    ollama_llm_keep_alive: str = "10m"
    ollama_max_tokens: int = 256
    ollama_aux_tokens: int = 256

    chunk_size: int = 1000
    chunk_overlap: int = 150
    top_k: int = 6
    max_upload_mb: int = 50
    upload_dir: str = "/app/uploads"
    # Desktop: se impostato, il backend serve anche il frontend esportato in
    # statico, mantenendo API e UI sullo stesso origin loopback.
    desktop_static_dir: str = ""
    # "web" mantiene registrazione pubblica e interfaccia admin completa.
    # "single_user" consente solo il primo account (proprietario) e nasconde
    # l'amministrazione nella UI, lasciando intatte le autorizzazioni backend.
    app_mode: str = "web"

    # Privacy by design. In "anon" nessun dato identificabile viene scritto su
    # DB/log o inviato a Ollama: se la sanificazione non riesce, si blocca.
    privacy_mode: str = "off"  # "off" | "anon"
    privacy_keep_original: bool = False
    privacy_preview: str = "full"  # "full" | "disabled"
    # Chiave per la cifratura at-rest degli originali nelle modalità non anonime.
    # In anon gli originali non vengono mai memorizzati, quindi non serve.
    storage_encryption_key: str = ""

    # Qualità RAG: il reranking LLM opt-in tramite RAG_RERANK=false.
    rag_rerank: bool = True
    # Chat: meno chiamate LLM possibili (hybrid pesato invece del rerank LLM).
    rag_chat_mode: str = "hybrid"
    rag_rerank_chat: bool = False
    # Pesi della ricerca ibrida e versione dello schema di chunking:
    # confluiscono nello snapshot dei benchmark per il regression testing.
    rag_vector_weight: float = 0.65
    rag_text_weight: float = 0.35
    rag_chunking_version: str = "v1"

    # Coda job persistente (worker in-process, senza Redis/Celery).
    job_max_attempts: int = 3
    job_poll_seconds: float = 1.0
    # I grezzi in staging non devono sopravvivere a un arresto improvviso.
    # La soglia deve essere maggiore della durata massima di un job: il cleanup
    # periodico rimuove solo file più vecchi di questo intervallo.
    staging_cleanup_max_age_seconds: int = 3600
    staging_cleanup_interval_seconds: int = 300

    cors_origins: str = "http://localhost:3000"

    # OAuth / SSO. I provider sono abilitati solo se hanno client id e secret.
    oauth_redirect_base_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"
    oauth_state_ttl_seconds: int = 600
    oauth_require_verified_email: bool = True

    google_client_id: str = ""
    google_client_secret: str = ""

    github_client_id: str = ""
    github_client_secret: str = ""

    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    oidc_issuer: str = ""
    oidc_authorization_url: str = ""
    oidc_token_url: str = ""
    oidc_userinfo_url: str = ""
    oidc_scopes: str = "openid email profile"
    oidc_name: str = "SSO OIDC"

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    @field_validator("database_url")
    @classmethod
    def normalize_asyncpg_tls(cls, value: str) -> str:
        """Adatta le URL Neon al dialetto asyncpg di SQLAlchemy.

        Neon fornisce `sslmode=require&channel_binding=require`, che è corretto
        per libpq/psql ma non per `postgresql+asyncpg://`: qui il parametro
        equivalente è `ssl=require` e `channel_binding` non è supportato.
        """
        if "postgresql+asyncpg" not in value:
            return value
        parts = urlsplit(value)
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        has_ssl = any(key == "ssl" for key, _ in pairs)
        normalized: list[tuple[str, str]] = []
        for key, item in pairs:
            if key == "sslmode":
                if not has_ssl:
                    normalized.append(("ssl", item))
            elif key == "channel_binding":
                continue
            else:
                normalized.append((key, item))
        return urlunsplit(
            (
                parts.scheme,
                parts.netloc,
                parts.path,
                urlencode(normalized),
                parts.fragment,
            )
        )

    @field_validator("app_mode")
    @classmethod
    def normalize_app_mode(cls, value: str) -> str:
        mode = value.strip().lower()
        if mode not in {"web", "single_user"}:
            raise ValueError("APP_MODE deve essere 'web' o 'single_user'")
        return mode

    @property
    def single_user(self) -> bool:
        return self.app_mode == "single_user"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def privacy_anon(self) -> bool:
        return self.privacy_mode.strip().lower() == "anon"

    @property
    def preview_enabled(self) -> bool:
        # In modalità anonima l'originale non può essere mostrato in nessun caso:
        # una redaction incompleta darebbe una falsa sensazione di sicurezza.
        if self.privacy_anon:
            return False
        return self.privacy_preview.strip().lower() != "disabled"

    @property
    def keep_original(self) -> bool:
        return self.privacy_keep_original and not self.privacy_anon

    @property
    def storage_encryption_required(self) -> bool:
        """In non anon l'originale può essere salvato solo cifrato."""
        return not self.privacy_anon

    def require_https_public_urls(self) -> None:
        """Blocca URL pubblici HTTP fuori dallo sviluppo locale (SSO e redirect)."""
        if not self.oauth_enabled:
            return
        for name, value in (
            ("OAUTH_REDIRECT_BASE_URL", self.oauth_redirect_base_url),
            ("FRONTEND_URL", self.frontend_url),
        ):
            parsed = urlparse(value)
            if parsed.scheme == "http" and parsed.hostname not in {
                "localhost",
                "127.0.0.1",
            }:
                raise ValueError(f"{name} deve usare HTTPS in produzione")

    @property
    def oauth_enabled(self) -> bool:
        return bool(
            (self.google_client_id and self.google_client_secret)
            or (self.github_client_id and self.github_client_secret)
            or (
                self.oidc_client_id
                and (self.oidc_issuer or self.oidc_authorization_url)
            )
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

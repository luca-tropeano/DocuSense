from functools import lru_cache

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

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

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

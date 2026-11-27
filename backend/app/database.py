from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.models import Base

engine = create_async_engine(settings.database_url, pool_pre_ping=True, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def _column_exists(conn, table: str, column: str) -> bool:
    result = await conn.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = :table "
            "AND column_name = :column"
        ),
        {"table": table, "column": column},
    )
    return result.first() is not None


async def _migrate_users(conn) -> None:
    """Consente account SSO senza password e aggiunge il provider predefinito."""
    await conn.execute(text("ALTER TABLE users ALTER COLUMN hashed_password DROP NOT NULL"))
    if not await _column_exists(conn, "users", "auth_provider"):
        await conn.execute(
            text(
                "ALTER TABLE users ADD COLUMN auth_provider VARCHAR(30) "
                "DEFAULT 'local' NOT NULL"
            )
        )


async def _migrate_documents(conn) -> None:
    """Aggiunge le colonne nuove ai database creati prima delle feature avanzate."""
    columns = {
        "project_id": "UUID",
        "parent_document_id": "UUID",
        "version": "INTEGER DEFAULT 1 NOT NULL",
        "is_current": "BOOLEAN DEFAULT TRUE NOT NULL",
        "used_ocr": "BOOLEAN DEFAULT FALSE NOT NULL",
        "security_reviewed": "BOOLEAN DEFAULT FALSE NOT NULL",
        "summary": "TEXT",
        "summary_focus": "TEXT",
        "tags": "JSONB DEFAULT '[]'::jsonb",
    }
    for name, definition in columns.items():
        if not await _column_exists(conn, "documents", name):
            await conn.execute(text(f"ALTER TABLE documents ADD COLUMN {name} {definition}"))

    await conn.execute(
        text(
            """
            DO $$ BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_documents_project_id') THEN
                ALTER TABLE documents ADD CONSTRAINT fk_documents_project_id
                  FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL;
              END IF;
            END $$;
            """
        )
    )
    await conn.execute(
        text(
            """
            DO $$ BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_documents_parent_id') THEN
                ALTER TABLE documents ADD CONSTRAINT fk_documents_parent_id
                  FOREIGN KEY (parent_document_id) REFERENCES documents(id) ON DELETE SET NULL;
              END IF;
            END $$;
            """
        )
    )
    await conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_documents_project_id ON documents(project_id)")
    )
    await conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_documents_parent_id ON documents(parent_document_id)"
        )
    )


async def _migrate_chat_sessions(conn) -> None:
    columns = {
        "document_id": "UUID",
        "tags": "JSONB DEFAULT '[]'::jsonb",
    }
    for name, definition in columns.items():
        if not await _column_exists(conn, "chat_sessions", name):
            await conn.execute(
                text(f"ALTER TABLE chat_sessions ADD COLUMN {name} {definition}")
            )
    await conn.execute(
        text(
            "DO $$ BEGIN "
            "IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_chat_sessions_document_id') THEN "
            "ALTER TABLE chat_sessions ADD CONSTRAINT fk_chat_sessions_document_id "
            "FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE SET NULL; "
            "END IF; END $$;"
        )
    )
    await conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_chat_sessions_document_id "
            "ON chat_sessions(document_id)"
        )
    )


async def _migrate_engineering_columns(conn) -> None:
    """Colonne aggiunte dalla fase di hardening: idempotenti come le altre."""
    columns = {
        "documents": {"index_fingerprint": "VARCHAR(255)"},
        "jobs": {"cancel_requested": "BOOLEAN DEFAULT FALSE NOT NULL"},
        "chat_sessions": {
            "parent_session_id": "UUID",
            "branch_message_id": "UUID",
        },
    }
    for table, definitions in columns.items():
        for name, definition in definitions.items():
            if not await _column_exists(conn, table, name):
                await conn.execute(
                    text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
                )
    await conn.execute(
        text(
            "DO $$ BEGIN "
            "IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_chat_sessions_parent') THEN "
            "ALTER TABLE chat_sessions ADD CONSTRAINT fk_chat_sessions_parent "
            "FOREIGN KEY (parent_session_id) REFERENCES chat_sessions(id) ON DELETE SET NULL; "
            "END IF; END $$;"
        )
    )
    await conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_chat_sessions_parent "
            "ON chat_sessions(parent_session_id)"
        )
    )
    await conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_documents_index_fingerprint "
            "ON documents(index_fingerprint)"
        )
    )


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
        await _migrate_users(conn)
        await _migrate_documents(conn)
        await _migrate_chat_sessions(conn)
        await _migrate_engineering_columns(conn)
        # Job interrotti da un riavvio tornano in coda.
        await conn.execute(
            text(
                "UPDATE jobs SET status = 'queued', message = 'Ripristinato dopo riavvio' "
                "WHERE status = 'running'"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_chunks_embedding_hnsw "
                "ON chunks USING hnsw (embedding vector_cosine_ops)"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_chunks_content_fts "
                "ON chunks USING gin (to_tsvector('simple', content))"
            )
        )

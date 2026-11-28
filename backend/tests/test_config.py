"""Test della configurazione di deploy remoto."""

import unittest

from app.config import Settings


class ConfigTests(unittest.TestCase):
    def test_neon_url_is_normalized_for_asyncpg(self) -> None:
        settings = Settings(
            database_url=(
                "postgresql+asyncpg://utente:password@ep-test.eu-central-1.aws.neon.tech/docusense"
                "?sslmode=require&channel_binding=require"
            )
        )
        self.assertEqual(
            settings.database_url,
            "postgresql+asyncpg://utente:password@ep-test.eu-central-1.aws.neon.tech/docusense?ssl=require",
        )

    def test_explicit_ssl_is_not_duplicated(self) -> None:
        settings = Settings(
            database_url="postgresql+asyncpg://utente:password@host/db?ssl=require&sslmode=require"
        )
        self.assertEqual(
            settings.database_url,
            "postgresql+asyncpg://utente:password@host/db?ssl=require",
        )

    def test_local_database_url_is_untouched(self) -> None:
        url = "postgresql+asyncpg://documentsense:documentsense@db:5432/documentsense"
        self.assertEqual(Settings(database_url=url).database_url, url)


if __name__ == "__main__":
    unittest.main()

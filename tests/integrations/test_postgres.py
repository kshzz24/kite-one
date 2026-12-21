import os

import psycopg
import pytest


@pytest.mark.integration
def test_postgres_has_pgvector_extension() -> None:
    db_url = os.environ["DATABASE_URL"]
    with psycopg.connect(db_url, connect_timeout=5, autocommit=True) as connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        result = connection.execute(
            """
                      SELECT extversion
                      FROM pg_extension
                      WHERE extname = 'vector'
                      """
        ).fetchone()

        assert result is not None

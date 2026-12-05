from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app.migrate import MIGRATIONS_DIR, MigrationError, apply_migrations


@pytest.fixture
def empty_database(database_roles: tuple[str, str]) -> Iterator[str]:
    owner_connection, _ = database_roles
    database_name = f"migrate_{uuid4().hex[:12]}"
    with psycopg.connect(owner_connection, autocommit=True) as connection:
        connection.execute(f'CREATE DATABASE "{database_name}"')

    params = conninfo_to_dict(owner_connection)
    params["dbname"] = database_name
    try:
        yield make_conninfo(**params)
    finally:
        with psycopg.connect(owner_connection, autocommit=True) as connection:
            connection.execute(f'DROP DATABASE "{database_name}" WITH (FORCE)')


def test_applies_every_migration_once_in_order(empty_database: str) -> None:
    expected = sorted(path.name for path in MIGRATIONS_DIR.glob("*.sql"))

    first_run = apply_migrations(empty_database)
    second_run = apply_migrations(empty_database)

    assert first_run == expected
    assert second_run == []
    with psycopg.connect(empty_database) as connection:
        recorded = [
            row[0]
            for row in connection.execute(
                "SELECT filename FROM schema_migrations ORDER BY filename"
            ).fetchall()
        ]
        active_catalog = connection.execute(
            "SELECT version_id FROM catalog_versions WHERE is_active"
        ).fetchone()
    assert recorded == expected
    assert active_catalog == ("catalog-v1",)


def test_refuses_database_prepared_without_tracking(empty_database: str) -> None:
    first_migration = sorted(MIGRATIONS_DIR.glob("*.sql"))[0]
    with psycopg.connect(empty_database) as connection:
        connection.execute(first_migration.read_text(encoding="utf-8"))

    with pytest.raises(MigrationError, match="docker compose down -v"):
        apply_migrations(empty_database)

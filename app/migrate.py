"""Aplica as migrações SQL em ordem, uma única vez cada.

Uso:  python -m app.migrate

A conexão usa a role dona do banco (itsm_owner), montada a partir do .env:
POSTGRES_OWNER_PASSWORD e POSTGRES_PORT. Defina MIGRATION_DATABASE_URL para
usar outra conexão.
"""

import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"

_CREATE_TRACKING_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    filename TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


class MigrationError(RuntimeError):
    pass


def apply_migrations(
    connection_string: str,
    migrations_dir: Path = MIGRATIONS_DIR,
) -> list[str]:
    migration_paths = sorted(migrations_dir.glob("*.sql"))
    applied_now: list[str] = []

    with psycopg.connect(connection_string, autocommit=True) as connection:
        _reject_untracked_schema(connection)
        connection.execute(_CREATE_TRACKING_TABLE)
        already_applied = {
            row[0]
            for row in connection.execute(
                "SELECT filename FROM schema_migrations"
            ).fetchall()
        }

        for path in migration_paths:
            if path.name in already_applied:
                continue
            with connection.transaction():
                connection.execute(path.read_text(encoding="utf-8"))
                connection.execute(
                    "INSERT INTO schema_migrations (filename) VALUES (%s)",
                    (path.name,),
                )
            applied_now.append(path.name)

    return applied_now


def _reject_untracked_schema(connection: psycopg.Connection) -> None:
    tracking_exists, tickets_exists = connection.execute(
        """
        SELECT
            to_regclass('public.schema_migrations') IS NOT NULL,
            to_regclass('public.tickets') IS NOT NULL
        """
    ).fetchone()
    if tickets_exists and not tracking_exists:
        raise MigrationError(
            "O banco já tem tabelas, mas não tem o controle de migrações "
            "(foi preparado manualmente). Para um ambiente de desenvolvimento, "
            "recrie o banco com 'docker compose down -v' e 'docker compose up -d' "
            "e rode este comando de novo. Isso apaga os dados locais."
        )


def owner_connection_string() -> str:
    explicit = os.environ.get("MIGRATION_DATABASE_URL", "").strip()
    if explicit:
        return explicit

    password = os.environ.get("POSTGRES_OWNER_PASSWORD", "").strip()
    if not password:
        raise MigrationError(
            "POSTGRES_OWNER_PASSWORD não está configurada. Copie .env.example "
            "para .env e preencha as senhas. Veja docs/02-instalacao.md."
        )
    port = os.environ.get("POSTGRES_PORT", "55432").strip() or "55432"
    return (
        f"host=127.0.0.1 port={port} dbname=itsm "
        f"user=itsm_owner password={password}"
    )


def main() -> int:
    load_dotenv()
    try:
        applied = apply_migrations(owner_connection_string())
    except MigrationError as error:
        print(f"ERRO: {error}", file=sys.stderr)
        return 1
    except psycopg.OperationalError as error:
        print(
            "ERRO: não foi possível conectar ao PostgreSQL. O container está "
            f"rodando ('docker compose ps')? Detalhe: {error}",
            file=sys.stderr,
        )
        return 1

    if applied:
        for name in applied:
            print(f"Aplicada: {name}")
    else:
        print("Banco já está atualizado. Nenhuma migração pendente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

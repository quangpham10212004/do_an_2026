"""Create the MentorHub RDS databases and login roles before service startup."""

import os

import psycopg
from psycopg import sql


APP_ROLE = "mentorhub_app"
MATCHING_READER = "matching_reader"
DATABASES = (
    "auth_db",
    "profile_db",
    "mentoring_db",
    "payment_db",
    "learning_db",
    "matching_db",
    "ai_db",
)
BOOTSTRAP_LOCK = 728_326_410


def required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Missing environment variable {name}")
    return value


def ensure_login(conn: psycopg.Connection, role: str, password: str) -> None:
    existing = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
    # Send PostgreSQL a SCRAM verifier so statement logs cannot contain the plaintext.
    verifier = conn.pgconn.encrypt_password(password.encode(), role.encode(), b"scram-sha-256")
    statement = sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}" if existing else "CREATE ROLE {} LOGIN PASSWORD {}")
    conn.execute(statement.format(sql.Identifier(role), sql.Literal(verifier.decode())))


def ensure_database(conn: psycopg.Connection, name: str) -> None:
    owner = conn.execute(
        "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s",
        (name,),
    ).fetchone()
    database = sql.Identifier(name)
    if owner is None:
        conn.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(database, sql.Identifier(APP_ROLE)))
    elif owner[0] != APP_ROLE:
        raise RuntimeError(f"Database {name} already exists with an unexpected owner")

    conn.execute(sql.SQL("REVOKE CONNECT, TEMPORARY ON DATABASE {} FROM PUBLIC").format(database))
    if name == "profile_db":
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(database, sql.Identifier(MATCHING_READER)))


def main() -> None:
    master = required_env("DB_MASTER_USERNAME")
    if master in (APP_ROLE, MATCHING_READER):
        raise SystemExit("The RDS master username must differ from the application login names")

    connection = {
        "host": required_env("DB_HOST"),
        "port": os.environ.get("DB_PORT", "5432"),
        "user": master,
        "password": required_env("DB_MASTER_PASSWORD"),
        "sslmode": "verify-full",
        "sslrootcert": "/app/rds-ca.pem",
        "connect_timeout": 15,
        "autocommit": True,
    }
    app_password = required_env("DB_APP_PASSWORD")
    reader_password = required_env("DB_MATCHING_READER_PASSWORD")

    with psycopg.connect(dbname="postgres", **connection) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (BOOTSTRAP_LOCK,))
        with conn.transaction():
            ensure_login(conn, APP_ROLE, app_password)
            ensure_login(conn, MATCHING_READER, reader_password)
            # PostgreSQL 16 requires SET to create a database for another role.
            # INHERIT lets the master retain bootstrap access once PUBLIC is revoked.
            conn.execute(
                sql.SQL("GRANT {} TO {} WITH INHERIT TRUE, SET TRUE").format(
                    sql.Identifier(APP_ROLE), sql.Identifier(master)
                )
            )

        for name in DATABASES:
            ensure_database(conn, name)

        with psycopg.connect(dbname="matching_db", **connection) as matching_conn:
            matching_conn.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")

    # Profile Flyway migrations grant the reader access to the required tables.
    print("MentorHub database bootstrap complete")


if __name__ == "__main__":
    main()

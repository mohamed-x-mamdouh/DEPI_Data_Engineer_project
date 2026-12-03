"""Shared SQL Server connection factory for the E-Commerce Pipeline.

Windows Authentication is used by default. Optional environment variables:
    SQLSERVER_SERVER
    SQLSERVER_DATABASE
    SQLSERVER_DRIVER
    SQLSERVER_TRUST_SERVER_CERTIFICATE
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL


DEFAULT_SERVER = r"Mohamed-Mamdouh\SQLEXPRESS"
DEFAULT_DATABASE = "ECommerceDW"
DEFAULT_DRIVER = "ODBC Driver 18 for SQL Server"


def get_engine(database: str | None = None) -> Engine:
    """Create an SQLAlchemy engine for the configured SQL Server database."""
    server = os.getenv("SQLSERVER_SERVER", DEFAULT_SERVER)
    target_database = database or os.getenv("SQLSERVER_DATABASE", DEFAULT_DATABASE)
    driver = os.getenv("SQLSERVER_DRIVER", DEFAULT_DRIVER)
    trust_certificate = os.getenv("SQLSERVER_TRUST_SERVER_CERTIFICATE", "yes")

    connection_url = URL.create(
        "mssql+pyodbc",
        host=server,
        database=target_database,
        query={
            "driver": driver,
            "trusted_connection": "yes",
            "TrustServerCertificate": trust_certificate,
        },
    )

    return create_engine(
        connection_url,
        pool_pre_ping=True,
        fast_executemany=True,
    )


def test_database_connection() -> dict[str, object]:
    """Open a connection and return basic server/database information."""
    engine = get_engine()
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT
                        @@SERVERNAME AS ServerName,
                        DB_NAME() AS DatabaseName,
                        1 AS ConnectionTest
                    """
                )
            ).mappings().one()
            return dict(row)
    finally:
        engine.dispose()

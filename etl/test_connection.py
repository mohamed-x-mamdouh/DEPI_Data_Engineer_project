
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


SERVER = r"Mohamed-Mamdouh\SQLEXPRESS"
DATABASE = "ECommerceDW"

connection_url = URL.create(
    "mssql+pyodbc",
    host=SERVER,
    database=DATABASE,
    query={
        "driver": "ODBC Driver 18 for SQL Server",
        "trusted_connection": "yes",
        "TrustServerCertificate": "yes",
    },
)


def test_connection():
    engine = create_engine(
        connection_url,
        pool_pre_ping=True,
    )

    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("""
                    SELECT
                        @@SERVERNAME AS ServerName,
                        DB_NAME() AS DatabaseName,
                        1 AS ConnectionTest
                """)
            ).mappings().one()

            print("SQL Server connection successful!")
            print(f"Server: {result['ServerName']}")
            print(f"Database: {result['DatabaseName']}")
            print(f"Test: {result['ConnectionTest']}")

    except Exception as error:
        print("SQL Server connection failed:")
        print(error)
        raise

    finally:
        engine.dispose()


if __name__ == "__main__":
    test_connection()

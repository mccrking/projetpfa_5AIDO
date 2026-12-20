"""Run API tests in an isolated disposable PostgreSQL database, never the app DB."""

import os, subprocess, sys
from uuid import uuid4
from dotenv import dotenv_values
import psycopg
from psycopg import sql

if __name__ == "__main__":
    password = dotenv_values(".env")["POSTGRES_PASSWORD"]
    name = "pfa_test_" + uuid4().hex
    with psycopg.connect(
        host="127.0.0.1",
        port=54329,
        dbname="postgres",
        user="ressenti",
        password=password,
        autocommit=True,
    ) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            env = {
                **os.environ,
                "PFA_TEST_DATABASE_URL": f"postgresql+psycopg://ressenti:{password}@127.0.0.1:54329/{name}",
            }
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "backend/tests", "-q"], env=env
            )
        finally:
            conn.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
            )
    sys.exit(result.returncode)

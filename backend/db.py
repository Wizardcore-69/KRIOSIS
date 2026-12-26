import os

import psycopg
from psycopg.rows import dict_row

URL = os.getenv("DATABASE_URL", "postgresql://news:news@localhost:5432/news")


def connect():
    """One short-lived connection; `with` commits and closes it."""
    return psycopg.connect(URL, row_factory=dict_row)


def init():
    with connect() as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute("""CREATE TABLE IF NOT EXISTS articles (
            id SERIAL PRIMARY KEY, url TEXT UNIQUE NOT NULL, category TEXT NOT NULL,
            source TEXT NOT NULL, title TEXT NOT NULL, image TEXT, description TEXT,
            published TIMESTAMPTZ NOT NULL, summary TEXT, embedding vector(768))""")

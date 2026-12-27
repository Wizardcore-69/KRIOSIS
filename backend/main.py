
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

import ai
import collector
import db

FIELDS = "id, url, category, source, title, image, description, published, summary"


@asynccontextmanager
async def lifespan(app):
    db.init()
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        collector.collect,
        "interval",
        hours=1,
        next_run_time=datetime.now()
    )
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="My News", lifespan=lifespan)


# CORS CONFIGURATION
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://anmol-kriosis-g1lu.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/news")
def list_news(category: str = "", q: str = ""):
    where, args, order = [], [], "published DESC"

    if category:
        where.append("category = %s")
        args.append(category)

    q = q.strip()[:200]

    if q:
        vector = None

        if ai.KEY:
            try:
                vector = ai.embed_query(q)
            except (httpx.HTTPError, KeyError):
                pass

        if vector:
            where.append("embedding IS NOT NULL")
            order = "embedding <=> %s::vector"
        else:
            where.append("(title ILIKE %s OR description ILIKE %s)")
            args += [f"%{q}%", f"%{q}%"]

    sql = f"SELECT {FIELDS} FROM articles"

    if where:
        sql += " WHERE " + " AND ".join(where)

    if "<=>" in order:
        args.append(vector)

    with db.connect() as conn:
        return conn.execute(
            f"{sql} ORDER BY {order} LIMIT 60",
            args
        ).fetchall()


@app.get("/api/trending-x")
def trending_x(category: str = ""):
    """Return recent public X posts collected by the official X API."""

    args = []
    sql = f"SELECT {FIELDS} FROM articles WHERE source LIKE 'X · %'"

    if category in ("football", "tech"):
        sql += " AND category = %s"
        args.append(category)

    sql += " ORDER BY published DESC LIMIT 12"

    with db.connect() as conn:
        return conn.execute(sql, args).fetchall()


def find(article_id):
    with db.connect() as conn:
        row = conn.execute(
            f"SELECT {FIELDS} FROM articles WHERE id=%s",
            (article_id,)
        ).fetchone()

    if not row:
        raise HTTPException(404, "Story not found")

    return row


@app.get("/api/news/{article_id}")
def get_news(article_id: int):
    article = find(article_id)

    with db.connect() as conn:
        article["related"] = conn.execute(
            "SELECT b.id, b.title, b.source FROM articles a JOIN articles b "
            "ON b.id <> a.id AND b.category = a.category "
            "WHERE a.id = %s AND (a.embedding <=> b.embedding) < 0.25 "
            "ORDER BY a.embedding <=> b.embedding LIMIT 4",
            (article_id,)
        ).fetchall()

    return article


@app.post("/api/news/{article_id}/summary")
def make_summary(article_id: int):
    article = find(article_id)

    if article["summary"]:
        return {"summary": article["summary"]}

    if not ai.KEY:
        raise HTTPException(
            503,
            "Add GEMINI_API_KEY to .env and restart to get AI summaries."
        )

    if article["source"].startswith("X · "):
        text = article["description"].split("\n\nLikes:", 1)[0]
    else:
        text = collector.article_text(article["url"])

    minimum_length = (
        20 if article["source"].startswith("X · ") else 300
    )

    if len(text) < minimum_length:
        raise HTTPException(
            422,
            "The full article could not be read. Open the original below."
        )

    try:
        summary = ai.summarize(article["title"], text)
    except (httpx.HTTPError, KeyError, IndexError) as error:
        raise HTTPException(
            502,
            "The AI summary failed. Wait a minute and try again."
        ) from error

    with db.connect() as conn:
        conn.execute(
            "UPDATE articles SET summary=%s WHERE id=%s",
            (summary, article_id)
        )

    return {"summary": summary}


# SERVE REACT FRONTEND IF BUILT
static = Path(__file__).parent / "static"

if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")

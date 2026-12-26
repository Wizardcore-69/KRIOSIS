"""RSS collection and article scraping."""
import calendar
import logging
import os
from datetime import datetime, timedelta, timezone

import feedparser
import httpx
import trafilatura
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

import ai
import db

log = logging.getLogger("uvicorn.error")

# RSS sources. A failed feed is logged and skipped without stopping other sources.
# ESPN is included via Google News RSS because direct ESPN feeds can intermittently
# reject automated requests.
FEEDS = [
    # Technology
    ("tech", "BBC", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
    ("tech", "The Verge", "https://www.theverge.com/rss/index.xml"),
    ("tech", "TechCrunch", "https://techcrunch.com/feed/"),
    ("tech", "Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
    ("tech", "Wired", "https://www.wired.com/feed/rss"),
    ("tech", "Engadget", "https://www.engadget.com/rss.xml"),
    ("tech", "MIT Technology Review", "https://www.technologyreview.com/feed/"),
    ("tech", "Reuters Technology", "https://news.google.com/rss/search?q=site%3Areuters.com%2Ftechnology&hl=en-US&gl=US&ceid=US:en"),
    # Football / soccer
    ("football", "BBC Sport", "https://feeds.bbci.co.uk/sport/football/rss.xml"),
    ("football", "The Guardian", "https://www.theguardian.com/football/rss"),
    ("football", "Sky Sports", "https://www.skysports.com/rss/11095"),
    ("football", "ESPN", "https://news.google.com/rss/search?q=site%3Aespn.com%2Fsoccer&hl=en-US&gl=US&ceid=US:en"),
    ("football", "The Athletic", "https://www.nytimes.com/athletic/rss/news/"),
    ("football", "CBS Sports", "https://www.cbssports.com/rss/headlines/soccer/"),
    ("football", "Reuters Football", "https://news.google.com/rss/search?q=site%3Areuters.com%2Fsports%2Fsoccer&hl=en-US&gl=US&ceid=US:en"),
]
KEEP = timedelta(days=7)

def is_web_url(url):
    return bool(url) and url.startswith(("http://", "https://"))


def fetch(url):
    response = httpx.get(url, headers={"User-Agent": "Mozilla/5.0 (personal news reader)"},
                         follow_redirects=True, timeout=15)
    response.raise_for_status()
    return response


def plain_text(html):
    return BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)


def scrape_image(url):
    try:
        tag = BeautifulSoup(fetch(url).text, "html.parser").find("meta", property="og:image")
        return tag.get("content") if tag else None
    except httpx.HTTPError:
        return None


def feed_image(entry):
    media = list(entry.get("media_content", [])) + list(entry.get("media_thumbnail", []))
    media.sort(key=lambda m: int(m.get("width") or 0), reverse=True)
    for item in media:
        if is_web_url(item.get("url")):
            return item["url"]
    for link in entry.get("enclosures", []):
        if link.get("type", "").startswith("image") and is_web_url(link.get("href")):
            return link["href"]
    html = entry.get("summary", "") + "".join(c.get("value", "") for c in entry.get("content", []))
    img = BeautifulSoup(html, "html.parser").find("img")
    return img.get("src") if img and is_web_url(img.get("src")) else None


def render_page(url):
    """Load a page in a real browser, for sites that need JavaScript."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(2000)
            return page.content()
        finally:
            browser.close()


def article_text(url):
    text = ""
    try:
        text = trafilatura.extract(fetch(url).text) or ""
    except httpx.HTTPStatusError:
        return ""  # the site refused the request, so leave it alone
    except httpx.HTTPError as error:
        log.warning("Fetch failed for %s: %s", url, error)
    if len(text) >= 300:
        return text
    try:
        return trafilatura.extract(render_page(url)) or text
    except Exception as error:
        log.warning("Browser fetch failed for %s: %s", url, error)
        return text


def save_feed(category, source, feed_url):
    added, cutoff = 0, datetime.now(timezone.utc) - KEEP
    for entry in feedparser.parse(fetch(feed_url).content).entries[:20]:
        url, title = entry.get("link"), plain_text(entry.get("title"))
        if not is_web_url(url) or not title:
            continue
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        published = (datetime.fromtimestamp(calendar.timegm(stamp), timezone.utc)
                     if stamp else datetime.now(timezone.utc))
        if published < cutoff:
            continue
        with db.connect() as conn:
            if conn.execute("SELECT 1 FROM articles WHERE url=%s", (url,)).fetchone():
                continue
        image = feed_image(entry) or scrape_image(url)
        with db.connect() as conn:
            added += conn.execute(
                "INSERT INTO articles (url, category, source, title, image, description, published) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (url) DO NOTHING",
                (url, category, source, title, image if is_web_url(image) else None,
                 plain_text(entry.get("summary")), published)).rowcount
    return added


def save_x_posts(category, query, min_likes=50, min_reposts=10):
    """Collect public X posts through the official X API (never scrape X HTML).

    X_BEARER_TOKEN is optional. Recent search covers the previous seven days;
    API usage may be billable depending on the developer account.
    """
    token = os.getenv("X_BEARER_TOKEN", "").strip()
    if not token:
        return 0
    params = {
        "query": query,
        "max_results": 50,
        "sort_order": "relevancy",
        "tweet.fields": "created_at,public_metrics,entities,author_id",
        "expansions": "author_id",
        "user.fields": "username,name,verified",
    }
    response = httpx.get(
        "https://api.x.com/2/tweets/search/recent",
        headers={"Authorization": f"Bearer {token}"},
        params=params,
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    users = {
        user["id"]: user
        for user in payload.get("includes", {}).get("users", [])
    }
    added = 0
    cutoff = datetime.now(timezone.utc) - KEEP
    for post in payload.get("data", []):
        metrics = post.get("public_metrics", {})
        if metrics.get("like_count", 0) < min_likes and metrics.get("retweet_count", 0) < min_reposts:
            continue
        published = datetime.fromisoformat(post["created_at"].replace("Z", "+00:00"))
        if published < cutoff:
            continue
        user = users.get(post.get("author_id"), {})
        username = user.get("username", "unknown")
        text = plain_text(post.get("text", ""))
        if not text:
            continue
        post_url = f"https://x.com/{username}/status/{post['id']}"
        title = text[:180].rsplit(" ", 1)[0] + ("…" if len(text) > 180 else "")
        description = f"{text}\n\nLikes: {metrics.get('like_count', 0)} · Reposts: {metrics.get('retweet_count', 0)}"
        with db.connect() as conn:
            added += conn.execute(
                "INSERT INTO articles (url, category, source, title, image, description, published) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (url) DO NOTHING",
                (post_url, category, f"X · @{username}", title, None, description, published),
            ).rowcount
    return added


def collect_x():
    """Fetch relevant, higher-engagement public posts in each Kriosis category."""
    searches = [
        ("football", '(football OR soccer OR "Premier League" OR "Champions League" OR transfer) lang:en -is:retweet -is:reply'),
        ("tech", '("artificial intelligence" OR AI OR cybersecurity OR startup OR technology OR software) lang:en -is:retweet -is:reply'),
    ]
    for category, query in searches:
        try:
            added = save_x_posts(category, query)
            log.info("X %s: %d new high-engagement posts", category, added)
        except Exception as error:
            # Missing credentials, rate limits, or API errors must not stop RSS collection.
            log.warning("X %s collection skipped/failed: %s", category, error)


def add_embeddings():
    if not ai.KEY:
        return
    with db.connect() as conn:
        rows = conn.execute("SELECT id, title, description FROM articles "
                            "WHERE embedding IS NULL ORDER BY published DESC LIMIT 100").fetchall()
    for row in rows:
        try:
            vector = ai.embed_article(row["title"], row["description"])
        except (httpx.HTTPError, KeyError) as error:
            log.warning("Embedding stopped, will retry next hour: %s", error)
            return
        with db.connect() as conn:
            conn.execute("UPDATE articles SET embedding=%s::vector WHERE id=%s", (vector, row["id"]))


def collect():
    for category, source, url in FEEDS:
        try:
            log.info("%s: %d new", source, save_feed(category, source, url))
        except Exception as error:  # one broken source must not stop the others
            log.warning("%s: failed (%s)", source, error)
    collect_x()
    with db.connect() as conn:
        conn.execute("DELETE FROM articles WHERE published < %s", (datetime.now(timezone.utc) - KEEP,))
    add_embeddings()

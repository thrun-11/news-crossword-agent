"""Two dated WordPress feeds, plus local articles in the same format."""

import re
import time as clock
from datetime import datetime, time, timedelta, timezone
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup
from pydantic import ValidationError

from .models import TOPICS, Article
from .storage import read, write

HOSTS = ("www.thestatesman.com", "www.newsonair.gov.in")


def plain(html):
    doc = BeautifulSoup(html, "html.parser")
    for item in doc.select(
        "script,style,aside,figure,iframe,.advertisement,.adslot,.related-posts"
    ):
        item.decompose()
    return " ".join(doc.get_text(" ", strip=True).split())


def parse_post(row, host):
    if row["content"].get("protected"):
        return
    url = row["link"]
    u = urlsplit(url)
    if (u.hostname or "").removeprefix("www.") != host.removeprefix("www."):
        return
    title = plain(row["title"]["rendered"])
    if len(re.findall(r"[A-Za-z]", title)) < len(title) * 0.55:
        return
    path = u.path.strip("/").split("/")[0]
    if host == HOSTS[0]:
        topic = {
            "sports": "sports",
            "entertainment": "entertainment",
            "bollywood": "entertainment",
            "business": "current_affairs",
            "technology": "current_affairs",
            "politics": "current_affairs",
        }.get(path)
    elif 11 in row["categories"]:
        topic = "sports"
    elif set(row["categories"]) & {39, 41706, 33}:
        topic = "current_affairs"
    else:
        return
    if not topic:
        return
    return Article(
        title=title,
        url=url,
        published_at=datetime.fromisoformat(row["date_gmt"]).replace(
            tzinfo=timezone.utc
        ),
        body=plain(row["content"]["rendered"]),
        topic=topic,
    )


def page_of(host, params):
    """Retry a slow feed. A partial day must never pass as a complete one."""
    for wait in (3, 8, 20, None):
        try:
            response = requests.get(
                f"https://{host}/wp-json/wp/v2/posts", params=params, timeout=25
            )
            response.raise_for_status()
            return response, response.json()
        except requests.RequestException as err:
            print(f"{host} unavailable ({type(err).__name__})", flush=True)
            if wait is None:
                raise RuntimeError(
                    f"{host} did not answer. Nothing was saved for this day. Run again later."
                ) from None
            clock.sleep(wait)


def fetch(day):
    start = datetime.combine(day, time.min)
    articles = []
    for host in HOSTS:
        for page in range(1, 5):
            params = {
                "after": (start - timedelta(seconds=1)).isoformat(),
                "before": (start + timedelta(days=1)).isoformat(),
                "page": page,
                "per_page": 100,
                "_fields": "date_gmt,link,categories,title,content",
            }
            response, rows = page_of(host, params)
            for row in rows:
                try:
                    article = parse_post(row, host)
                    if article and article.source().published_date == day:
                        articles.append(article)
                except (ValueError, KeyError, TypeError, ValidationError):
                    continue
            if page >= int(response.headers.get("X-WP-TotalPages", 1)):
                break
    return articles


def select(day, articles, per_topic=6):
    by_topic = {k: [] for k in TOPICS + ("other",)}
    seen_urls, seen_text, seen_titles = set(), set(), []
    # Short reports fit more complete stories in each reader's context.
    for art in sorted(articles, key=lambda a: (len(a.body), a.url)):
        if art.source().published_date != day:
            raise ValueError(f"Wrong publication day for {art.url}")
        tokens = set(re.findall(r"[a-z0-9]+", art.title.lower()))
        if (
            art.url in seen_urls
            or art.body in seen_text
            or any(
                len(tokens & old) / max(1, len(tokens | old)) >= 0.7
                for old in seen_titles
            )
        ):
            continue
        if len(by_topic[art.topic]) >= per_topic:
            continue
        seen_urls.add(art.url)
        seen_text.add(art.body)
        seen_titles.append(tokens)
        by_topic[art.topic].append(art)
    out = sorted((a for batch in by_topic.values() for a in batch), key=lambda a: a.url)
    if len(out) < 8 or not all(by_topic[t] for t in TOPICS):
        counts = {t: len(v) for t, v in by_topic.items()}
        raise ValueError(
            f"{day} has insufficient full articles {counts}. Supply a local archive with --news-dir."
        )
    return out


def collect(day, cache, news_dir=None):
    path = cache / "articles.json"
    if path.exists():
        return select(day, [Article.model_validate(x) for x in read(path)])
    if news_dir:
        file = news_dir / f"{day}.jsonl"
        articles = [
            Article.model_validate_json(line)
            for line in file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    else:
        articles = fetch(day)
    articles = select(day, articles)
    write(path, [a.model_dump(mode="json") for a in articles])
    return articles

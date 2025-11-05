# main.py — scraper mode v2.1
# - Nitter RSS -> HTML -> proxy fallback
# - Discord: shows tweet time + first 20 words + link

import os
import time
import re
import requests
from urllib.parse import urljoin
from xml.etree import ElementTree as ET
from html import unescape
from email.utils import parsedate_to_datetime
from datetime import timezone
from dotenv import load_dotenv, find_dotenv
from bs4 import BeautifulSoup

from db import DB
from discord_forwarder import send_to_discord

# Load .env from current working directory (bulletproof)
load_dotenv(find_dotenv(filename=".env", usecwd=True), override=True)

DB_PATH = os.getenv("DB_PATH", "./xwatcher.db")
WATCH_LIST = [u.strip() for u in os.getenv("WATCH_LIST", "").split(",") if u.strip()]
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "45"))
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL") or os.getenv("DISCORD_WEBHOOK")

# Nitter mirrors (add/remove if you want)
NITTER_MIRRORS = [
    "https://nitter.net",
    "https://nitter.poast.org",
    "https://nitter.fdn.fr",
    "https://nitter.domain.glass",
    "https://nitter.lucabased.xyz",
]

# Readability proxy for last-resort HTML extraction
READABILITY_PROXY = "https://r.jina.ai/http://"

db = DB(DB_PATH)

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Connection": "close",
})


# ---------- helpers ----------

def first_words(s: str, n: int = 20) -> str:
    s = (s or "").strip()
    if not s:
        return ""
    words = s.split()
    if len(words) <= n:
        return s
    return " ".join(words[:n]) + " …"

def norm_username(u: str) -> str:
    return u.strip().lstrip("@").lower()

def parse_time_to_utc_str(raw: str) -> str | None:
    """Parse a variety of times to 'YYYY-MM-DD HH:MM UTC'. Returns None if unknown."""
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)  # handles RSS pubDate
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        # Some mirrors might have slightly different 'title' strings; ignore if unparsable.
        return None

def resolve_username_scrape(username: str):
    """Return normalized username and a pseudo id (syndication if available)."""
    uname = norm_username(username)
    try:
        r = session.get(
            "https://cdn.syndication.twimg.com/widgets/followbutton/info.json",
            params={"screen_names": uname},
            timeout=10,
        )
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list) and data:
                id_str = str(data[0].get("id_str") or data[0].get("id"))
                return uname, id_str
    except Exception:
        pass
    return uname, f"uid_{uname}"


# ---------- fetchers ----------

def parse_text_from_html(html_text: str) -> str:
    if not html_text:
        return ""
    soup = BeautifulSoup(html_text, "lxml")
    return soup.get_text(" ", strip=True)

def fetch_from_nitter_rss(mirror: str, username: str, max_count: int = 10):
    url = f"{mirror.rstrip('/')}/{username}/rss"
    try:
        r = session.get(url, timeout=15)
        if r.status_code != 200 or not r.text.strip():
            return []
        root = ET.fromstring(r.text)
        items = []
        for item in root.findall(".//item"):
            link = (item.findtext("link") or "").strip()
            guid = (item.findtext("guid") or "").strip()
            title = (item.findtext("title") or "").strip()
            desc = (item.findtext("description") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()

            tid = None
            m = re.search(r"/status/(\d+)", link)
            if m:
                tid = m.group(1)
            elif guid:
                m2 = re.search(r"/status/(\d+)", guid)
                if m2:
                    tid = m2.group(1)
            if not tid:
                continue

            text_html = desc if desc else title
            text = parse_text_from_html(unescape(text_html))
            items.append({
                "id": tid,
                "text": text,
                "created_at": pub,  # RFC2822 format most of the time
                "permalink": link if link else urljoin(mirror, f"/{username}/status/{tid}")
            })
        return items[:max_count]
    except Exception:
        return []

def fetch_from_nitter_html(mirror: str, username: str, max_count: int = 10):
    url = f"{mirror.rstrip('/')}/{username}"
    try:
        r = session.get(url, timeout=15)
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "lxml")
        items = []
        for item in soup.select("div.timeline-item"):
            a = item.select_one("a.tweet-date")
            if not a or not a.get("href"):
                continue
            href = a.get("href")
            m = re.search(r"/status/(\d+)", href)
            if not m:
                continue
            tid = m.group(1)
            created = a.get("title") or a.get("aria-label") or ""  # might be natural language
            content = item.select_one(".tweet-content")
            text = content.get_text(" ", strip=True) if content else ""
            items.append({
                "id": tid,
                "text": text,
                "created_at": created,
                "permalink": urljoin(mirror, href),
            })
        return items[:max_count]
    except Exception:
        return []

def fetch_from_proxy(username: str, max_count: int = 10):
    proxied_url = f"{READABILITY_PROXY}nitter.net/{username}"
    try:
        r = session.get(proxied_url, timeout=15)
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "lxml")
        items = []
        for a in soup.find_all("a", href=True):
            m = re.search(r"/status/(\d+)", a["href"])
            if not m:
                continue
            tid = m.group(1)
            parent = a.find_parent()
            text = parent.get_text(" ", strip=True) if parent else ""
            items.append({
                "id": tid,
                "text": text,
                "created_at": "",
                "permalink": "https://x.com" + a["href"] if a["href"].startswith("/") else a["href"]
            })
        # dedupe by id
        uniq = {}
        for it in items:
            uniq[it["id"]] = it
        return list(uniq.values())[:max_count]
    except Exception:
        return []

def fetch_user_tweets_scrape(username: str, max_count: int = 10):
    # 1) Try RSS first (most reliable)
    for mirror in NITTER_MIRRORS:
        items = fetch_from_nitter_rss(mirror, username, max_count=max_count)
        if items:
            return items
    # 2) Fallback to HTML
    for mirror in NITTER_MIRRORS:
        items = fetch_from_nitter_html(mirror, username, max_count=max_count)
        if items:
            return items
    # 3) Last resort proxy
    return fetch_from_proxy(username, max_count=max_count)


# ---------- main loop ----------

def main_loop():
    if not WATCH_LIST:
        print("WATCH_LIST empty. Set WATCH_LIST in .env (comma-separated usernames).")
        return

    mapping = {}
    for u in WATCH_LIST:
        uname, uid = resolve_username_scrape(u)
        mapping[uname] = uid
        row = db.get_user_row(uname)
        last = row[1] if row else None
        db.upsert_user(uname, uid, last)

    print("Discord webhook loaded:", "yes" if DISCORD_WEBHOOK else "no")
    print("Monitoring (scrape mode):", mapping)

    while True:
        for username, user_id in mapping.items():
            row = db.get_user_row(username)
            last_id = row[1] if row and row[1] else None

            tweets = fetch_user_tweets_scrape(username, max_count=12)

            # process oldest -> newest
            try:
                tweets_sorted = sorted(tweets, key=lambda t: int(re.findall(r"\d+", t["id"])[0]))
            except Exception:
                tweets_sorted = tweets

            for t in tweets_sorted:
                tid = t["id"]
                try:
                    if last_id and int(tid) <= int(last_id):
                        continue
                except Exception:
                    if last_id and str(tid) <= str(last_id):
                        continue

                raw_text = (t.get("text") or "").strip()
                snippet = first_words(raw_text, 20)

                created_raw = t.get("created_at", "")
                created_utc = parse_time_to_utc_str(created_raw)  # 'YYYY-MM-DD HH:MM UTC' or None
                when_str = created_utc if created_utc else "time unknown"

                # What gets posted to Discord:
                # [YYYY-MM-DD HH:MM UTC] <first 20 words>
                discord_text = f"[{when_str}] {snippet}" if snippet else f"[{when_str}] (no text)"

                permalink = t.get("permalink") or f"https://x.com/{username}/status/{tid}"

                added = db.add_post(tid, user_id, username, raw_text, created_raw)
                if added:
                    print("New tweet:", username, tid)
                    if DISCORD_WEBHOOK:
                        ok = send_to_discord(DISCORD_WEBHOOK, username, tid, discord_text, permalink)
                        if not ok:
                            print(f"[warn] Discord forward failed for {username} {tid}")
                    db.set_last_tweet(username, tid)
                else:
                    if not last_id or str(tid) > str(last_id):
                        db.set_last_tweet(username, tid)

        time.sleep(POLL_INTERVAL)

if __name__ == "__main__":
    main_loop()

import requests

MAX_LEN = 1900  # rezerva pod 2000 (Discord limit)

def _truncate(s: str, limit: int = MAX_LEN) -> str:
    s = s or ""
    if len(s) <= limit:
        return s
    return s[:limit - 3] + "..."

def send_to_discord(webhook_url: str, username: str, tweet_id: str, text: str, tweet_url: str = None) -> bool:
    if not webhook_url:
        print("[discord] Webhook URL is empty — skipping.")
        return False

    body = f"**{username}** posted:\n{_truncate(text)}"
    if tweet_url:
        body += f"\n{tweet_url}"

    try:
        r = requests.post(webhook_url, json={"content": body}, headers={"Content-Type":"application/json"}, timeout=15)
        if r.status_code in (200, 204):
            return True
        print(f"[discord] HTTP {r.status_code}: {r.text[:200]}")
        return False
    except Exception as e:
        print("[discord] send error:", e)
        return False

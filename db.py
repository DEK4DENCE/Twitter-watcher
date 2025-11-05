import sqlite3
from contextlib import closing
from datetime import datetime

class DB:
    def __init__(self, path="xwatcher.db"):
        self.path = path
        self._init()

    def _init(self):
        with closing(sqlite3.connect(self.path)) as c:
            cur = c.cursor()
            cur.execute('''CREATE TABLE IF NOT EXISTS seen (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                user_id TEXT NOT NULL,
                last_tweet_id TEXT,
                resolved_at TEXT)''')
            cur.execute('''CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tweet_id TEXT NOT NULL UNIQUE,
                user_id TEXT,
                username TEXT,
                text TEXT,
                created_at TEXT)''')
            c.commit()

    def get_user_row(self, username):
        with closing(sqlite3.connect(self.path)) as c:
            cur = c.cursor()
            cur.execute("SELECT user_id, last_tweet_id FROM seen WHERE username = ?", (username.lower(),))
            return cur.fetchone()

    def upsert_user(self, username, user_id, last_tweet_id=None):
        now = datetime.utcnow().isoformat()
        with closing(sqlite3.connect(self.path)) as c:
            cur = c.cursor()
            cur.execute("SELECT 1 FROM seen WHERE username = ?", (username.lower(),))
            if cur.fetchone():
                cur.execute("UPDATE seen SET user_id=?, last_tweet_id=?, resolved_at=? WHERE username=?",
                            (user_id, last_tweet_id, now, username.lower()))
            else:
                cur.execute("INSERT INTO seen(username,user_id,last_tweet_id,resolved_at) VALUES(?,?,?,?)",
                            (username.lower(), user_id, last_tweet_id, now))
            c.commit()

    def set_last_tweet(self, username, last_tweet_id):
        with closing(sqlite3.connect(self.path)) as c:
            cur = c.cursor()
            cur.execute("UPDATE seen SET last_tweet_id=? WHERE username=?", (last_tweet_id, username.lower()))
            c.commit()

    def add_post(self, tweet_id, user_id, username, text, created_at):
        with closing(sqlite3.connect(self.path)) as c:
            cur = c.cursor()
            try:
                cur.execute("INSERT INTO posts (tweet_id, user_id, username, text, created_at) VALUES (?, ?, ?, ?, ?)",
                            (tweet_id, user_id, username, text, created_at))
                c.commit()
                return True
            except Exception:
                return False

    def recent_posts(self, limit=100):
        with closing(sqlite3.connect(self.path)) as c:
            cur = c.cursor()
            cur.execute("SELECT tweet_id, username, text, created_at FROM posts ORDER BY id DESC LIMIT ?", (limit,))
            return cur.fetchall()

import os
from flask import Flask, render_template_string
from db import DB
from dotenv import load_dotenv

load_dotenv()
DB_PATH = os.getenv("DB_PATH","./xwatcher.db")
app = Flask(__name__)
db = DB(DB_PATH)

TEMPLATE = '''
<!doctype html>
<title>X Watcher</title>
<h2>X Watcher - recent posts</h2>
<table border="1" cellpadding="6" cellspacing="0">
<tr><th>Username</th><th>Tweet</th><th>Created</th><th>Link</th></tr>
{% for tweet_id, username, text, created in rows %}
<tr>
  <td>{{username}}</td>
  <td style="max-width:600px">{{text}}</td>
  <td>{{created}}</td>
  <td><a href="https://x.com/{{username}}/status/{{tweet_id}}" target="_blank">open</a></td>
</tr>
{% endfor %}
</table>
'''

@app.route("/")
def index():
    rows = db.recent_posts(200)
    return render_template_string(TEMPLATE, rows=rows)

@app.route("/health")
def health():
    return "ok", 200

if __name__ == "__main__":
    host = os.getenv("FLASK_HOST","0.0.0.0")
    port = int(os.getenv("FLASK_PORT","8080"))
    app.run(host=host, port=port)

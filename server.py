import http.server
import json
import sqlite3
import urllib.parse
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ideas.db")


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS ideas
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  content TEXT NOT NULL,
                  created_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    conn.close()


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>灵感捕捉</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; max-width: 700px; margin: 0 auto; padding: 24px; background: #fafafa; color: #222; }
  h1 { font-size: 20px; font-weight: 600; margin-bottom: 16px; }
  textarea { width: 100%; height: 120px; padding: 12px; font-size: 16px; border: 2px solid #ddd; border-radius: 8px; resize: vertical; outline: none; font-family: inherit; }
  textarea:focus { border-color: #4a90d9; }
  .hint { font-size: 12px; color: #999; margin-top: 6px; }
  .search { width: 100%; padding: 10px; font-size: 14px; border: 1px solid #ddd; border-radius: 6px; margin-top: 20px; outline: none; }
  .search:focus { border-color: #4a90d9; }
  .list { margin-top: 16px; }
  .item { background: #fff; padding: 12px 14px; border-radius: 6px; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: flex-start; box-shadow: 0 1px 2px rgba(0,0,0,0.05); }
  .item-content { flex: 1; white-space: pre-wrap; word-break: break-word; font-size: 14px; line-height: 1.5; }
  .item-meta { font-size: 11px; color: #aaa; margin-top: 4px; }
  .item-del { background: none; border: none; color: #ccc; font-size: 18px; cursor: pointer; padding: 4px 8px; margin-left: 8px; }
  .item-del:hover { color: #e74c3c; }
  .empty { text-align: center; color: #bbb; padding: 24px; font-size: 14px; }
</style>
</head>
<body>
<h1>💡 灵感捕捉</h1>
<textarea id="input" placeholder="记录此刻的想法..."></textarea>
<div class="hint">Ctrl+Enter 快速提交</div>
<input type="text" class="search" id="search" placeholder="搜索...">
<div class="list" id="list"></div>
<script>
  const input = document.getElementById('input');
  const listEl = document.getElementById('list');
  const searchEl = document.getElementById('search');

  async function api(method, path, data) {
    const opts = { method };
    if (data) { opts.headers = {'Content-Type':'application/json'}; opts.body = JSON.stringify(data); }
    const r = await fetch(path, opts);
    return r.json();
  }

  async function load() {
    const q = searchEl.value.trim();
    const url = q ? '/api/ideas/search?q=' + encodeURIComponent(q) : '/api/ideas';
    const items = await api('GET', url);
    if (!items.length) {
      listEl.innerHTML = '<div class="empty">还没有记录</div>';
      return;
    }
    listEl.innerHTML = items.map(it => `
      <div class="item">
        <div>
          <div class="item-content"></div>
          <div class="item-meta">${it.created_at}</div>
        </div>
        <button class="item-del" data-id="${it.id}" title="删除">✕</button>
      </div>
    `).join('');
    items.forEach((it, i) => {
      listEl.children[i].querySelector('.item-content').textContent = it.content;
    });
  }

  input.addEventListener('keydown', async e => {
    if (e.ctrlKey && e.key === 'Enter') {
      const content = input.value.trim();
      if (!content) return;
      await api('POST', '/api/ideas', { content });
      input.value = '';
      input.focus();
      load();
    }
  });

  searchEl.addEventListener('input', load);

  listEl.addEventListener('click', async e => {
    if (e.target.classList.contains('item-del')) {
      if (confirm('删除这条？')) {
        await api('DELETE', '/api/ideas/' + e.target.dataset.id);
        load();
      }
    }
  });

  document.addEventListener('DOMContentLoaded', () => input.focus());
  load();
</script>
</body>
</html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, data, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode())

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML.encode())
            return
        if parsed.path == "/api/ideas":
            today = datetime.now().date().isoformat()
            conn = get_db()
            rows = conn.execute(
                "SELECT id, content, created_at FROM ideas WHERE date(created_at) = ? ORDER BY id DESC",
                (today,),
            ).fetchall()
            conn.close()
            self._send_json([dict(r) for r in rows])
            return
        if parsed.path == "/api/ideas/search":
            qs = urllib.parse.parse_qs(parsed.query)
            q = qs.get("q", [""])[0]
            conn = get_db()
            rows = conn.execute(
                "SELECT id, content, created_at FROM ideas WHERE content LIKE ? ORDER BY id DESC",
                (f"%{q}%",),
            ).fetchall()
            conn.close()
            self._send_json([dict(r) for r in rows])
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if self.path == "/api/ideas":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            content = body.get("content", "").strip()
            if not content:
                self._send_json({"error": "empty"}, 400)
                return
            now = datetime.now().isoformat(sep=" ", timespec="seconds")
            conn = get_db()
            cur = conn.execute("INSERT INTO ideas (content, created_at) VALUES (?, ?)", (content, now))
            conn.commit()
            row = conn.execute("SELECT id, content, created_at FROM ideas WHERE id=?", (cur.lastrowid,)).fetchone()
            conn.close()
            self._send_json(dict(row), 201)
            return
        self.send_response(404)
        self.end_headers()

    def do_DELETE(self):
        if self.path.startswith("/api/ideas/"):
            try:
                idea_id = int(self.path.split("/")[-1])
            except ValueError:
                self._send_json({"error": "bad id"}, 400)
                return
            conn = get_db()
            conn.execute("DELETE FROM ideas WHERE id=?", (idea_id,))
            conn.commit()
            conn.close()
            self._send_json({"ok": True})
            return
        self.send_response(404)
        self.end_headers()


if __name__ == "__main__":
    init_db()
    server = http.server.HTTPServer(("127.0.0.1", 8080), Handler)
    print("灵感捕捉已启动 http://127.0.0.1:8080")
    server.serve_forever()

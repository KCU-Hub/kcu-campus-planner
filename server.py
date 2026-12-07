import argparse
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import planner

WEB = Path(__file__).parent / "web"
ASSETS = {
    "index.html": "text/html",
    "app.js": "text/javascript",
    "style.css": "text/css",
}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data, mime="application/json"):
        if mime == "application/json":
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.local():
            return self.reply(403, {})
        path = urlsplit(self.path).path
        if path == "/api/agenda":
            return self.reply(200, planner.agenda())
        if path == "/api/pair":
            return self.reply(200, {"token": self.server.token})
        name = path[1:] or "index.html"
        if name in ASSETS:
            return self.reply(200, (WEB / name).read_bytes(), ASSETS[name])
        self.reply(404, {})

    def do_POST(self):
        if not self.local() or self.headers.get_content_type() != "application/json":
            return self.reply(403, {})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1500000:
                return self.reply(413, {})
            if self.path in ("/api/sync", "/api/course"):
                if not secrets.compare_digest(
                    self.headers.get("Authorization", "").encode(),
                    ("Bearer " + self.server.token).encode(),
                ):
                    return self.reply(
                        403, {"error": "플래너 연결 코드를 다시 확인하세요."}
                    )
                items = json.loads(self.rfile.read(size))
                count = (
                    planner.course_progress(items)
                    if self.path == "/api/course"
                    else planner.merge(items)
                )
                return self.reply(200, {"count": count})
            if (
                self.path == "/api/change"
                and self.headers.get("Origin")
                == f"http://127.0.0.1:{self.server.server_port}"
            ):
                body = json.loads(self.rfile.read(size))
                planner.update(body["id"], body["action"], body["value"])
                return self.reply(200, {"ok": True})
            self.reply(403, {})
        except (ValueError, TypeError, KeyError) as error:
            self.reply(400, {"error": str(error)})

    def log_message(self, *args):
        pass


def serve(port):
    with planner.connect() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS pairing(id INTEGER PRIMARY KEY, token TEXT NOT NULL)"
        )
        db.execute(
            "INSERT OR IGNORE INTO pairing VALUES (1,?)", (secrets.token_urlsafe(32),)
        )
        token = db.execute("SELECT token FROM pairing WHERE id=1").fetchone()[0]
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as http:
        http.token = token
        print(f"개인 플래너 http://127.0.0.1:{http.server_port}/", flush=True)
        http.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=3137)
    serve(parser.parse_args().port)

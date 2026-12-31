"""The door between Igris and his window. It opens only to this laptop, and only with the secret of this run."""
import hmac
import json
import logging
import queue
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import keybox, window

DESIGN = {"css": "text/css", "svg": "image/svg+xml", "png": "image/png", "webp": "image/webp", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "woff2": "font/woff2", "ttf": "font/ttf"}
log = logging.getLogger("igris")
UI = Path(__file__).parent / "ui"
PAGES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/app.css": ("app.css", "text/css"), "/igris.svg": ("igris.svg", "image/svg+xml")}


class Door(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, igris, port=0, token=None):
        self.igris, self.token = igris, token or secrets.token_urlsafe(24)
        try:
            super().__init__(("127.0.0.1", port), Handler)
        except OSError:
            super().__init__(("127.0.0.1", 0), Handler)
        self.port = self.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/?k={self.token}"


class Handler(BaseHTTPRequestHandler):
    server: Door
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", kind="application/json", **head):
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        for k, v in head.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code=200):
        self._send(code, json.dumps(data).encode())

    def _known(self):
        """Only this laptop's own address, and only with the secret. Web pages from outside have neither."""
        if self.headers.get("Host") not in (f"127.0.0.1:{self.server.port}", f"localhost:{self.server.port}"):
            return False
        cookies = dict(c.strip().split("=", 1) for c in (self.headers.get("Cookie") or "").split(";") if "=" in c)
        given = cookies.get(f"igris{self.server.port}") or self.headers.get("X-Igris") or ""
        return hmac.compare_digest(given.encode(), self.server.token.encode())

    def do_GET(self):
        u = urlsplit(self.path)
        k = parse_qs(u.query).get("k", [""])[0]
        if u.path == "/" and k and hmac.compare_digest(k.encode(), self.server.token.encode()):
            return self._send(303, Location="/", Set_Cookie=f"igris{self.server.port}={self.server.token}; HttpOnly; SameSite=Strict; Path=/")
        if not self._known():
            return self._send(403, b"Please open Igris with his own icon on your desktop.", "text/plain")
        if u.path in PAGES:
            name, kind = PAGES[u.path]
            return self._send(200, (UI / name).read_bytes(), kind)
        m = re.fullmatch(r"/design/([\w-]+\.(\w+))", u.path)
        if m and m[2].lower() in DESIGN and (window.design() / m[1]).is_file():
            return self._send(200, (window.design() / m[1]).read_bytes(), DESIGN[m[2].lower()])
        if u.path == "/api/state":
            return self._json({**self.server.igris.state(), "talk": self.server.igris.mem.talk(), "autostart": window.autostart(), "face": window.face()})
        if u.path == "/api/events":
            return self._events()
        self._send(404)

    def _events(self):
        me = self.server.igris
        q = me.listen()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(b"event: hello\ndata: null\n\n")
            self.wfile.flush()
            while not me.stopping.is_set():
                try:
                    kind, data = q.get(timeout=5)
                    if kind == "state":
                        data = me.state()
                    self.wfile.write(f"event: {kind}\ndata: {json.dumps(data)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": still here\n\n")
                self.wfile.flush()
        except OSError:
            pass
        finally:
            me.ears.discard(q)

    def do_POST(self):
        origin = self.headers.get("Origin")
        size = int(self.headers.get("Content-Length") or 0)
        picture = self.path == "/api/face"
        ok = (self._known() and size <= (12_000_000 if picture else 100_000)
              and self.headers.get("Content-Type", "").startswith("application/octet-stream" if picture else "application/json")
              and origin in (None, f"http://127.0.0.1:{self.server.port}", f"http://localhost:{self.server.port}"))
        if not ok:
            self.close_connection = True
            return self._send(403)
        try:
            if picture:
                return self._json({"face": window.put_face(self.rfile.read(size))})
            a = json.loads(self.rfile.read(size) or b"{}")
            self._json(self._act(self.path, a) or {"ok": True})
        except (KeyError, TypeError, ValueError) as e:
            self._json({"error": str(e) or "something is missing"}, 400)
        except Exception:
            log.exception("door")
            self._json({"error": "Something went wrong inside me."}, 500)

    def _act(self, path, a):
        me = self.server.igris

        def later(fn, *x):
            threading.Thread(target=fn, args=x, daemon=True).start()

        def by_hand(action, args):
            """A button pressed by the Monarch, who has already said yes in the window."""
            from .rules import Refused
            with me.busy:
                try:
                    return {"text": me.do(action, args, said_yes=True)}
                except Refused as e:
                    raise ValueError(str(e))

        if path == "/api/say":
            later(me.hear, str(a["text"]))
        elif path == "/api/wake":
            later(me.wake)
        elif path == "/api/rest":
            later(me.rest)
        elif path == "/api/answer":
            later(me.answer, int(a["id"]), a["yes"] is True)
        elif path in ("/api/remember", "/api/add_order", "/api/forget", "/api/cancel_order", "/api/check_self", "/api/repair_self", "/api/check_update", "/api/restore_backup", "/api/clear_talk"):
            return by_hand(path[5:], a)
        elif path == "/api/install_update":
            with me.busy:
                return {"text": me.tell(me.do("install_update", {}))["text"]}
        elif path == "/api/key":
            keybox.save(str(a["id"]), str(a["key"]))
            problem = me.brain.test(a["id"]) if a["key"].strip() else ""
            me.send("state")
            return {"problem": problem}
        elif path == "/api/settings":
            if "me" in a:
                name = " ".join(str(a["me"]).split())[:40]
                if not name:
                    raise ValueError("Please write what I should call you.")
                me.set(me=name)
            if "look" in a:
                me.set(look={**me.settings()["look"], **{k: str(v).lower() for k, v in dict(a["look"]).items()}} if a["look"] else {})
            if "autostart" in a:
                window.set_autostart(a["autostart"] is True)
        elif path == "/api/design":
            later(window.open_design)
            return {"folder": window.real_design()}
        elif path == "/api/first_look":
            window.drop_face()
            me.set(look={})
        elif path == "/api/icon":
            return {"text": window.desktop_icon()}
        elif path == "/api/quit":
            threading.Timer(0.5, me.stopping.set).start()
        elif path == "/api/show":
            later(window.show, self.server.url)
        else:
            raise ValueError("I do not know that")

"""The remote control of the hidden browser: open a page, read what a person would see there, press, type and take a picture."""
import base64
import http.client
import json
import logging
import os
import queue
import socket
import struct
import threading
import time
from urllib.parse import urlsplit

from .. import hidden, paths

log = logging.getLogger("igris")
IDLE = 600  # the hidden browser is closed after ten minutes without work
WAKE = 3.0  # a page that gives no sign of life for so long is stuck


ADS = [f"*{x}*" for x in ("doubleclick.net", "googlesyndication.com", "googletagmanager.com", "google-analytics.com", "googletagservices.com", "adservice.google.", "amazon-adsystem.com", "adnxs.com", "criteo.", "taboola.com",
                          "outbrain.com", "pubmatic.com", "rubiconproject.com", "scorecardresearch.com", "connect.facebook.net", "izooto.com", "moatads.com", "openx.net", "hotjar.com", "clarity.ms")]  # nothing to read there, and they make pages slow


class Lost(Exception):
    """The page or the browser did not answer."""


class Closed(Lost):
    """The page was closed, because nobody needs it any more."""


class Stuck(Lost):
    """The browser took the address, but its page never came and does not answer. It was seen when a page was called away while it was still loading."""


class Wire:
    """One line to the browser, shared by all pages (the DevTools protocol over a small websocket)."""
    def __init__(self, port):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        c.request("GET", "/json/version")
        where = urlsplit(json.loads(c.getresponse().read())["webSocketDebuggerUrl"])
        c.close()
        self.s = socket.create_connection(("127.0.0.1", port), 5)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.s.sendall((f"GET {where.path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.rest = b""
        while b"\r\n\r\n" not in self.rest:
            self._more()
        head, self.rest = self.rest.split(b"\r\n\r\n", 1)
        if b" 101 " not in head[:20]:
            raise Lost("the browser did not open its line")
        self.s.settimeout(None)
        self.lock, self.n, self.waiting, self.on, self.open = threading.Lock(), 0, {}, {}, True
        threading.Thread(target=self._read, daemon=True).start()

    def _more(self):
        data = self.s.recv(1 << 16)
        if not data:
            raise OSError("closed")
        self.rest += data

    def _take(self, n):
        while len(self.rest) < n:
            self._more()
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def _read(self):
        try:
            data = b""
            while True:
                a, b = self._take(2)
                n = b & 127
                n = struct.unpack(">H", self._take(2))[0] if n == 126 else struct.unpack(">Q", self._take(8))[0] if n == 127 else n
                piece = self._take(n)
                if a & 15 == 8:
                    break
                if a & 15 in (9, 10):
                    continue
                data += piece
                if not a & 128:
                    continue
                m, data = json.loads(data), b""
                box, _ = self.waiting.get(m.get("id"), (None, None))
                if box:
                    box.put(m)
                elif "method" in m and m.get("sessionId") in self.on:
                    try:
                        self.on[m["sessionId"]](m["method"], m.get("params") or {})
                    except (Lost, KeyError, TypeError) as e:
                        log.info("hidden browser: %s %s", m.get("method"), e)
        except (OSError, ValueError):
            pass
        finally:
            self.open = False
            self.drop(None, "the browser is closed")

    def drop(self, session, why):
        """Nobody has to wait any longer for answers of this page, or of any page."""
        for box, s in list(self.waiting.values()):
            if session in (None, s):
                box.put({"error": {"message": why}})

    def send(self, method, params=None, session=None, box=None):
        with self.lock:
            self.n += 1
            i = self.n
            if box:
                self.waiting[i] = box, session
            d = json.dumps({"id": i, "method": method, "params": params or {}, **({"sessionId": session} if session else {})}).encode()
            mask = os.urandom(4)
            whole = (mask * (len(d) // 4 + 1))[:len(d)]
            d2 = (int.from_bytes(d, "big") ^ int.from_bytes(whole, "big")).to_bytes(len(d), "big")
            size = bytes([0x80 | len(d)]) if len(d) < 126 else b"\xfe" + struct.pack(">H", len(d)) if len(d) < 65536 else b"\xff" + struct.pack(">Q", len(d))
            try:
                self.s.sendall(b"\x81" + size + mask + d2)
            except OSError:
                raise Lost("the browser is closed")
        return i

    def call(self, method, params=None, session=None, timeout=8.0, look=None):
        """look: asked four times a second while the answer is not there. It may raise when waiting makes no sense any more."""
        box, end = queue.Queue(), time.time() + timeout
        i = self.send(method, params, session, box)
        try:
            if not self.open:
                raise Lost("the browser is closed")
            while True:
                try:
                    m = box.get(timeout=max(.01, min(.25 if look else timeout, end - time.time())))
                    break
                except queue.Empty:
                    if time.time() >= end:
                        raise Lost(f"{method} took too long")
                    if look:
                        look()
        finally:
            self.waiting.pop(i, None)
        if "error" in m:
            raise Lost(str(m["error"].get("message")))
        return m.get("result") or {}

    def close(self):
        self.open = False
        try:
            self.s.close()
        except OSError:
            pass


class Browser:
    """The one hidden browser. It starts when it is needed, stays warm for a while and is closed when nobody uses it."""
    def __init__(self):
        self.lock, self.wire, self.p, self.used, self.tabs, self.quiet = threading.RLock(), None, None, 0.0, [], False
        self.broken, self.spare, self.ended = 0.0, None, False

    def possible(self):
        return bool(hidden.browser()) and time.time() - self.broken > 300

    def _start(self):
        exe = hidden.browser()
        if not exe or self.ended:
            raise Lost("I found neither Edge nor Chrome on this laptop" if not exe else "Igris is going to stop")
        for quiet in ([True] if self.quiet else [False, True]):  # when a hidden desktop is not possible, without any window
            port, began = hidden.free_port(), time.time()
            try:
                self.p = hidden.start(exe, paths.sub("ghosts"), port, quiet)
            except OSError as e:
                log.warning("hidden browser: %s", e)
                continue
            while time.time() - began < 20 and self.p.alive():
                try:
                    self.wire = Wire(port)
                    self.wire.call("Browser.setDownloadBehavior", {"behavior": "deny"})
                    while not any(t["type"] == "page" for t in self.wire.call("Target.getTargets")["targetInfos"]):  # it answers a moment before its first window is there, and no page can be opened until then
                        if time.time() - began > 20:
                            raise Lost("its window did not come")
                        time.sleep(.03)
                    self.quiet = quiet
                    log.info("hidden browser ready after %.1f s%s", time.time() - began, " (without a desktop)" if quiet else "")
                    return
                except (OSError, ValueError, KeyError, http.client.HTTPException, Lost):
                    if self.wire:
                        self.wire.close()
                    self.wire = None
                    time.sleep(.05)
            log.warning("the hidden browser did not answer (%s)", "no window" if quiet else "hidden desktop")
            self.p.kill()
        self.broken = time.time()
        raise Lost("the hidden browser did not start")

    def well(self):
        wire, p = self.wire, self.p
        return bool(wire and wire.open and p and p.alive())

    def warm(self):
        """Start it before it is needed."""
        with self.lock:
            self.used = time.time()
            if not self.well():
                self.close()
                self._start()

    def ready(self, url):
        """Keep one page open with a line to this address, so that the next search starts at once. No words are sent."""
        with self.lock:
            self.warm()
            if not self.spare:
                self.spare = Tab(self)
                self.wire.send("Page.navigate", {"url": url}, self.spare.session)

    def tab(self, stage=None):
        self.warm()
        with self.lock:
            t = None
            if stage is None:
                t, self.spare = self.spare, None
        t = t or Tab(self, stage)
        self.tabs.append(t)
        return t

    def rest(self):
        """Called now and then: close it when it was not used for a while."""
        if self.wire and not self.tabs and time.time() - self.used > IDLE:
            self.close()

    def close(self, last=False):
        """last: Igris stops, so nothing may start it again."""
        with self.lock:
            self.ended = self.ended or last
            wire, p, self.wire, self.p, self.tabs, self.spare = self.wire, self.p, None, None, [], None
            if wire:
                try:
                    wire.call("Browser.close", timeout=2)
                except Lost:
                    pass
                wire.close()
            if p:
                for _ in range(20):
                    if not p.alive():
                        break
                    time.sleep(.05)
                p.kill()


# What a person would see on the page, line by line, with a number before everything that can be pressed or filled in.
# Words that are hidden from people (too small, see-through, off the page, in the colour of the background) are left out: that is where tricks hide.
SEE = r"""(() => {
const things = globalThis.igris = [], out = [], known = new Map();
let line = '', size = 0;
const put = t => { line += t; }, flush = () => { const t = line.replace(/\s+/g, ' ').trim(); line = ''; if (t && t !== out[out.length - 1] && size < 60000) { out.push(t); size += t.length; } };
const rgb = c => { const m = c.match(/[\d.]+/g); return m ? m.map(Number) : [0, 0, 0, 0]; };
const ground = e => { if (!e || e.nodeType !== 1) return [255, 255, 255]; if (known.has(e)) return known.get(e); const s = getComputedStyle(e), c = rgb(s.backgroundColor);
  const g = s.backgroundImage !== 'none' ? null : c.length > 3 && c[3] < .6 ? ground(e.parentElement || e.getRootNode().host) : c; known.set(e, g); return g; };
const wide = Math.max(document.documentElement.scrollWidth, innerWidth) + 40;
const plain = (e, s) => { if (s.visibility !== 'visible' || parseFloat(s.fontSize) < 6) return false; const c = rgb(s.color); if (c.length > 3 && c[3] < .15) return false;
  const r = e.getBoundingClientRect(); if ((r.width < 3 || r.height < 3) && s.display !== 'contents' || r.right + scrollX <= 0 || r.bottom + scrollY <= 0 || r.left + scrollX > wide) return false;
  const g = ground(e); return !g || Math.max(Math.abs(c[0] - g[0]), Math.abs(c[1] - g[1]), Math.abs(c[2] - g[2])) > 14; };
const words = t => (t || '').replace(/\s+/g, ' ').trim().slice(0, 90);
const visit = (e, op) => {
  const t = e.tagName;
  if (/^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|svg|CANVAS|IFRAME|OBJECT|VIDEO|AUDIO|IMG|PICTURE)$/i.test(t)) return;
  const s = getComputedStyle(e); if (s.display === 'none') return;
  op *= +s.opacity; if (op < .12) return;
  const role = e.getAttribute('role') || '', field = /^(INPUT|TEXTAREA|SELECT)$/.test(t) && !/^(hidden|submit|button|reset|image)$/.test(e.type) || e.isContentEditable && !e.parentElement?.isContentEditable;
  const link = t === 'A' && /^https?:/.test(e.href), button = !link && (t === 'BUTTON' || t === 'SUMMARY' || t === 'INPUT' && /^(submit|button)$/.test(e.type) || /^(button|link|tab|menuitem|option|switch|checkbox)$/.test(role));
  const block = !/^(inline|contents)/.test(s.display) || t === 'BR';
  if (block && s.display !== 'table-cell') flush();
  if ((field || link || button) && s.visibility === 'visible' && e.getClientRects().length) {
    things.push(e);
    if (field) { const w = e.type === 'password' ? '' : t === 'SELECT' ? e.selectedOptions[0]?.text : e.value; put(` [${things.length} field: ${words(e.getAttribute('aria-label') || e.labels?.[0]?.innerText || e.placeholder || e.name)}${w ? ' = ' + words(w) : ''}] `); return; }
    const own = words(e.innerText || e.value);
    put(link ? ` [${things.length}] ` : ` [${things.length} button${own ? '' : ': ' + words(e.getAttribute('aria-label') || e.title)}] `);
  }
  const kids = e.shadowRoot ? e.shadowRoot.childNodes : t === 'SLOT' && e.assignedNodes().length ? e.assignedNodes() : e.childNodes;
  let ok = null;
  for (const k of kids) {
    if (k.nodeType === 1) visit(k, op);
    else if (k.nodeType === 3 && k.data.trim()) { ok ??= plain(e, s); if (ok) put(k.data); }
    else if (k.nodeType === 3) put(' ');
  }
  if (s.display === 'table-cell') put(' | '); else if (block) flush();
};
if (document.body) visit(document.body, 1);
flush();
return {url: location.href, title: document.title.slice(0, 200), lines: out, things: things.map(e => ({name: words(e.getAttribute('aria-label') || e.innerText || e.placeholder || e.value || e.title),
  href: e.href && /^https?:/.test(e.href) ? e.href : '', field: /^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName) && !/^(submit|button)$/.test(e.type) || e.isContentEditable, secret: e.type === 'password',
  hint: [e.type, e.name, e.id, e.placeholder, e.autocomplete].filter(x => typeof x === 'string').join(' ').slice(0, 120)}))};
})()"""


class Tab:
    """One page in the hidden browser."""
    def __init__(self, browser, stage=None):
        self.b, self.wire, self.stage, self.closed = browser, browser.wire, stage, False
        self.moved, self.loading = 0, False  # how often another page came, and whether one is on its way
        self.step, self.since = "", 0.0  # how far the way to a new page is, and since when
        self._open()

    def _open(self):
        self.came = set()  # the numbers that the browser gave to the pages that arrived here
        self.target = self.wire.call("Target.createTarget", {"url": "about:blank", "width": 1200, "height": 900, "newWindow": True})["targetId"]
        self.session = self.wire.call("Target.attachToTarget", {"targetId": self.target, "flatten": True})["sessionId"]
        self.wire.on[self.session] = self._event
        self.world, self.page = None, {"url": "", "title": "", "lines": [], "things": []}
        for method, p in (("Page.enable", {}), ("Emulation.setFocusEmulationEnabled", {"enabled": True}), ("Network.enable", {}),
                          ("Network.setBlockedURLs", {"urls": ["*.mp4*", "*.webm*", "*.m3u8*", "*.woff2*", "*.woff*", *ADS]})):
            self.wire.send(method, p, self.session)
        if self.stage is not None:
            self._call("Fetch.enable", {"patterns": [{"urlPattern": "*"}]})

    def _call(self, method, params=None, timeout=8.0, look=None):
        self.b.used = time.time()
        try:
            if not self.closed:
                return self.wire.call(method, params, self.session, timeout, look)
        except Lost:
            if not self.closed:
                raise
        raise Closed("the page is closed")

    def _event(self, method, p):
        """Runs in the reader's thread, so it only sends and never waits."""
        if method == "Page.javascriptDialogOpening":
            self.wire.send("Page.handleJavaScriptDialog", {"accept": False}, self.session)
        elif method in ("Page.frameStartedLoading", "Page.frameStoppedLoading") and p.get("frameId") == self.target:
            self.loading = method.endswith("StartedLoading")
        elif method == "Page.frameNavigated" and not p["frame"].get("parentId"):
            self.moved, self.world = self.moved + 1, None
            self.came.add(p["frame"].get("loaderId"))
        elif method in ("Network.requestWillBeSent", "Network.responseReceived") and p.get("type") == "Document" and p.get("frameId") == self.target:
            self.step, self.since = "asked" if method.endswith("Sent") else "answered", time.time()
        elif method == "Fetch.requestPaused" and self.stage is not None:
            body = self.stage.answer(p["request"]["url"], p["request"]["method"])
            if body is ...:  # a page that never comes
                return
            self.wire.send("Fetch.fulfillRequest", {"requestId": p["requestId"], "responseCode": 200 if body is not None else 404,
                                                    "responseHeaders": [{"name": "Content-Type", "value": "text/html; charset=utf-8"}],
                                                    "body": base64.b64encode((body or "").encode()).decode()}, self.session)

    def js(self, code, timeout=6.0):
        """Ask the page something, in a room of our own where the page's own program cannot interfere."""
        for again in (True, False):
            try:
                if self.world is None:
                    frame = self._call("Page.getFrameTree", timeout=timeout)["frameTree"]["frame"]["id"]
                    self.world = self._call("Page.createIsolatedWorld", {"frameId": frame, "worldName": "igris"})["executionContextId"]
                r = self._call("Runtime.evaluate", {"expression": code, "contextId": self.world, "returnByValue": True, "awaitPromise": True}, timeout)
                if "exceptionDetails" in r:
                    raise Lost("the page could not be read")
                return r["result"].get("value")
            except Lost as e:
                self.world = None  # the page has moved on, so our room is gone
                if not again or self.closed or "too long" in str(e):
                    raise

    def go(self, url, most=8.0, stop=None):
        """Open an address and wait until it can be read."""
        try:
            return self._go(url, most, stop)
        except Stuck as e:
            log.warning("hidden browser: a page did not wake up (%s), so a new one takes its place", e)
            old, self.loading = (self.session, self.target), False
            self.wire.on.pop(old[0], None)
            self._open()
            self.wire.send("Target.closeTarget", {"targetId": old[1]})
            return self._go(url, most, stop)

    def _go(self, url, most, stop):
        self.world, self.step, self.since = None, "", time.time()
        r = self._call("Page.navigate", {"url": url}, most, self._alive)
        if r.get("errorText") and "ABORTED" not in r["errorText"]:
            raise Lost(f"the page did not open ({r['errorText']})")
        return self.settle(most, stop, r.get("loaderId"))

    def _alive(self):
        """A slow website may take its time. But when the browser did not even ask it, or has the answer and shows nothing, this page will never come."""
        if self.step != "asked" and time.time() - self.since > WAKE:
            raise Stuck("its address was never asked" if not self.step else "the answer was there, but not the page")

    def settle(self, most=8.0, stop=None, number=None):
        """Wait only until the words on the page stand still, then read them. number: the page that has to come first."""
        end, last, calm = time.time() + most, -1, 0
        while time.time() < end and not (stop.wait(.07) if stop else time.sleep(.07)):
            try:
                done, n = self.js("[document.readyState, document.body ? document.body.innerText.length : 0]", 3)
            except Lost as e:
                if self.closed or not self.wire.open:
                    raise
                if number and number not in self.came and "too long" in str(e):
                    raise Stuck(str(e))
                continue
            calm = calm + 1 if n > 0 and abs(n - last) <= n // 50 else 0  # a clock or a running price may change all the time
            last = n
            if calm >= (1 if done == "complete" and n > 200 else 3 if done == "complete" or done == "interactive" and n > 400 else 5 if n > 400 else 99):
                break
        return self.read()

    def read(self):
        self.page = self.js(SEE) or self.page
        return self.page

    def press(self, n, most=5.0, stop=None):
        """Press the thing with this number. A link is opened by its address, so nothing else can happen."""
        t = self.page["things"][n - 1]
        if t["href"]:
            return self.go(t["href"], most + 3, stop)
        at = self.js(f"(() => {{ const e = globalThis.igris?.[{n - 1}]; if (!e?.isConnected) return null; e.scrollIntoView({{block: 'center'}}); const r = e.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;"
                     " const top = e.getRootNode().elementFromPoint(x, y); if (top && (e === top || e.contains(top))) return [x, y]; e.click(); return []; })()")
        if at is None:
            raise Lost("that is not on the page any more")
        if at:
            for kind in ("mousePressed", "mouseReleased"):
                self._call("Input.dispatchMouseEvent", {"type": kind, "x": at[0], "y": at[1], "button": "left", "clickCount": 1})
        return self._after(most, stop)

    def write(self, n, text, enter=True, most=6.0, stop=None):
        """Fill in the field with this number, and send it with Enter."""
        ok = self.js(f"(() => {{ const e = globalThis.igris?.[{n - 1}]; if (!e?.isConnected) return false; e.scrollIntoView({{block: 'center'}}); e.focus(); e.select ? e.select() : getSelection().selectAllChildren(e); return true; }})()")
        if not ok:
            raise Lost("that field is not on the page any more")
        self._call("Input.insertText", {"text": text})
        self.read()
        if enter:
            for kind in ("keyDown", "keyUp"):
                self._call("Input.dispatchKeyEvent", {"type": kind, "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, **({"text": "\r"} if kind == "keyDown" else {})})
        return self._after(most, stop)

    def _after(self, most, stop):
        """After a press another page may come, the page may change in place, or nothing happens."""
        moved, before, began = self.moved, self.page["lines"], time.time()
        while time.time() - began < (most if self.loading else .6) and self.moved == moved and not (stop.wait(.05) if stop else time.sleep(.05)):
            try:
                if not self.loading and time.time() - began > .15 and self.read()["lines"] != before:
                    break
            except Lost:
                pass
        return self.settle(most, stop)

    def picture(self, quality=55):
        return base64.b64decode(self._call("Page.captureScreenshot", {"format": "jpeg", "quality": quality, "optimizeForSpeed": True}, 5)["data"])

    def close(self):
        self.closed = True
        self.wire.drop(self.session, "the page is closed")
        self.wire.on.pop(self.session, None)
        if self in self.b.tabs:
            self.b.tabs.remove(self)
        try:
            self.wire.send("Target.closeTarget", {"targetId": self.target})
        except Lost:
            pass


class Stage:
    """Pages of our own in place of the internet, for the tests and the Traitor. Nothing leaves the laptop, and every address that is asked for is written down."""
    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def answer(self, url, method="GET"):
        self.asked.append(url)
        for start, page in self.pages.items():
            if url == start or url.startswith(start) and start.endswith(("=", "?")):
                return page(url) if callable(page) else page
        return None

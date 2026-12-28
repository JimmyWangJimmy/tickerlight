"""TickerLight local service. Only the loopback interface is supported."""

import argparse
import json
import os
import platform
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import assistant, feeds, market, opend
from .device import Board
from .engine import Engine, check, uid

WEB = Path(__file__).resolve().parents[1] / "web"
APPLESCRIPT = """on run argv
display notification (item 1 of argv) with title "TickerLight"
end run"""


def local_output(text, speech=False):
    if platform.system() != "Darwin":
        return

    def work():
        try:
            # Never interpolate fetched text into source code or run speech directives.
            if speech:
                cmd = [
                    "say",
                    "-v",
                    "Tingting",
                    "--",
                    text.replace("[", "").replace("]", "")[:260],
                ]
            else:
                cmd = ["osascript", "-e", APPLESCRIPT, "--", text[:180]]
            subprocess.run(cmd, timeout=40, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            pass

    threading.Thread(target=work, daemon=True).start()


class Runtime:
    def __init__(self, path, model=None):
        self.e = Engine(path)
        self.model = model
        self.lock = threading.RLock()
        self.want = False
        self.identity = None
        self.generation = 0
        self.e.on_notice = self.notify
        self.poll = threading.Event()
        self.opend_python = sys.executable
        self.next_opend = 0

    def notify(self, item):
        if self.e.cfg["notify"]:
            local_output(item["source"] + " · " + item["title"] + " " + item["body"])

    def clock(self):
        last = time.monotonic()
        while True:
            with self.lock:
                now = time.time()
                self.e.tick(now)
                if time.monotonic() - last >= 6:
                    last = time.monotonic()
                    if self.e.cfg["source"] == "demo" and not self.e.paused:
                        self.e.step(now)
            time.sleep(0.5)

    def refresh(self):
        with self.lock:
            mode = self.e.cfg["source"]
            if mode == "demo":
                return
            codes = list(self.e.cfg["watch"])
            gen = self.generation
            old = self.e.quotes.copy()
        local = [c for c in codes if market.provider(mode, c) == "opend"]
        public = [c for c in codes if market.provider(mode, c) == "tencent"]
        batch, errors = {}, {}
        if local:
            # Configuration changes cannot force bursts of SDK calls.
            if self.poll.wait(max(0, self.next_opend - time.monotonic())):
                return
            self.next_opend = time.monotonic() + 17
            batch, errors = opend.read(local, self.opend_python)
        if public and not self.poll.is_set():
            try:
                batch.update(market.quotes(public))
            except Exception:
                pass
            for c in public:
                if c not in batch:
                    errors[c] = "腾讯报价不可用，请检查代码或连接"
        with self.lock:
            if gen != self.generation:
                return
            for c, q in batch.items():
                market.merge(q, old.get(c))
            self.e.errors = errors
            self.e.message = (
                "" if len(batch) == len(codes) else "部分报价不可用，请检查代码或连接"
            )
            self.e.accept(batch, time.time())
        # Chart backfill must never become an input tick to crossing decisions.
        for c, q in batch.items():
            if self.poll.is_set():
                return
            if c not in public or len(q["history"]) > 1 or c in old:
                continue
            try:
                series = market.minutes(q)
            except Exception:
                continue
            with self.lock:
                if gen != self.generation:
                    return
                market.merge(q, None, series)
                q.update(market.metrics(q))

    def prices(self):
        while True:
            self.poll.clear()
            self.refresh()
            self.poll.wait(20)

    def news(self):
        due = {}
        while True:
            with self.lock:
                sources = {
                    r["id"]: r["url"]
                    for r in self.e.cfg["rules"]
                    if r["kind"] == "news" and r["enabled"]
                }
            for rid, url in sources.items():
                if time.monotonic() < due.get(rid, 0):
                    continue
                due[rid] = time.monotonic() + 300
                try:
                    result = feeds.read(url)
                except Exception:
                    result = None
                with self.lock:
                    self.e.ingest_news(rid, result, time.time())
            time.sleep(2)

    def key(self, key):
        if key == "quiet":
            self.e.configure(
                "settings", {"quiet": not self.e.cfg["quiet"]}, time.time()
            )
        else:
            text = assistant.why(self.e, time.time())
            self.e.detail = dict(id=uid(), text=text, ts=time.time())
            if self.e.cfg["voice"] and not self.e.cfg["quiet"]:
                local_output(text, True)

    def usb(self):
        board = None
        while True:
            with self.lock:
                wanted = self.want
                light = self.e.light(time.time())
            try:
                if not wanted:
                    if board:
                        board.send(dict(peak=[0, 0, 0], period=4000, mode=0))
                        board.close()
                        board = None
                    with self.lock:
                        self.e.device.update(connected=False, status="仅预览")
                else:
                    if not board:
                        board = Board.open(self.identity)
                        self.identity = board.identity
                    keys = board.send(light)
                    with self.lock:
                        self.e.device.update(
                            connected=True,
                            status="已连接",
                            frames=board.frames,
                            errors=board.errors,
                            presses=board.last_key,
                        )
                        for key in keys:
                            self.key(key)
            except (ValueError, OSError):
                if board:
                    board.close()
                    board = None
                with self.lock:
                    self.e.device.update(connected=False, status="等待 TL1 设备")
                time.sleep(2)
            time.sleep(0.35)

    def start(self):
        for task in (self.clock, self.prices, self.news, self.usb):
            threading.Thread(target=task, daemon=True).start()

    def view(self):
        with self.lock:
            return dict(
                self.e.view(time.time()),
                model=bool(self.model),
                want=self.want,
                mac=platform.system() == "Darwin",
            )

    def action(self, op, data):
        check(isinstance(data, dict))
        if op == "ask":
            text = str(data.get("text", "")).strip()
            check(0 < len(text) <= 500, "请输入 1–500 个字符")
            if data.get("model"):
                try:
                    return dict(answer=assistant.ollama(text, self.model))
                except Exception:
                    raise ValueError("无法使用本机 Ollama，请检查模型和服务") from None
            with self.lock:
                return dict(answer=assistant.answer(self.e, text, time.time()))
        with self.lock:
            if op == "device":
                check(type(data.get("connect")) is bool)
                self.want = data["connect"]
                if not self.want:
                    self.identity = None
                self.e.device["status"] = "正在连接" if self.want else "仅预览"
            elif op == "why":
                self.key("why")
            else:
                self.e.configure(op, data, time.time())
                if op in ("add", "source", "remove"):
                    self.generation += 1
                    self.poll.set()
            return self.view()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, code=200, mime="application/json; charset=utf-8"):
        raw = (
            data
            if isinstance(data, bytes)
            else json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        )
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(raw)

    def allowed(self):
        host = self.headers.get("Host", "")
        return host in [
            f"{name}:{self.server.server_port}" for name in ("localhost", "127.0.0.1")
        ] and self.headers.get("Origin") in (None, "http://" + host)

    def do_GET(self):
        if not self.allowed():
            return self.reply({}, 403)
        if self.path == "/api/state":
            return self.reply(self.server.runtime.view())
        files = {
            "/": ("index.html", "text/html"),
            "/app.js": ("app.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"),
            "/logo.svg": ("logo.svg", "image/svg+xml"),
        }
        if self.path not in files:
            return self.reply({}, 404)
        file, mime = files[self.path]
        self.reply((WEB / file).read_bytes(), mime=mime + "; charset=utf-8")

    def do_POST(self):
        if not self.allowed() or self.headers.get("X-TickerLight") != "1":
            return self.reply({}, 403)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            check(0 < n <= 8192 and self.path.startswith("/api/"))
            data = json.loads(self.rfile.read(n))
            self.reply(self.server.runtime.action(self.path[5:], data))
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
            message = (
                str(exc)
                if type(exc) is ValueError and not str(exc).isascii()
                else "请求参数无效"
            )
            self.reply(dict(error=message), 400)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8781)
    parser.add_argument("--home", type=Path, default=Path.home() / ".tickerlight")
    parser.add_argument("--ollama", metavar="LOCAL_MODEL")
    parser.add_argument("--opend-python", default=sys.executable, metavar="PYTHON")
    parser.add_argument("--device", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.runtime = Runtime(args.home / "state.json", args.ollama)
    server.runtime.opend_python = args.opend_python
    server.runtime.want = args.device
    server.runtime.start()
    print(f"TickerLight → http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()

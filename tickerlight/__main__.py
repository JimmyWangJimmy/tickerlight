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

from . import assistant, feeds, history, intraday, market, opend
from .device import Board
from .wifi import Pairing
from .terminal import Terminal, VIEWS, paint
from .voice import Voice, panel
from .briefing import Desk
from .radar import Radar
from .lookup import Lookup
from .handheld import Handheld
from . import subjects
from .edge import Edge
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
        self.wifi = Pairing(path)
        self.model = model
        self.lock = threading.RLock()
        self.want = False
        self.identity = self.wifi.pair["identity"] if self.wifi.pair else None
        self.generation = 0
        self.e.on_notice = self.notify
        self.poll = threading.Event()
        self.opend_python = sys.executable
        self.next_opend = 0
        self.chart_path = Path(path).with_name("minutes.json") if path else None
        self.voice = Voice(self)
        self.terminal = Terminal(self)
        self.desk = Desk(self)
        self.lookup = Lookup(self)
        self.edge = Edge(self)
        self.radar = Radar(self, path)
        self.hand = Handheld(self)
        from .journal import Journal

        self.journal = Journal(self)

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
        # Local chart cache is never processed as a new threshold observation.
        saved = {}
        if self.chart_path and (len(old) < len(codes) or len(batch) < len(codes)):
            try:
                saved = json.loads(self.chart_path.read_text()).get(mode, {})
                if not isinstance(saved, dict):
                    saved = {}
            except (ValueError, OSError, AttributeError):
                pass
        with self.lock:
            if gen != self.generation:
                return
            # Temporary quote failures must not evict a healthy minute cache.
            snapshot = {c: saved[c] for c in codes if c in saved and c not in batch}
            for c, q in batch.items():
                q["received_at"] = int(time.time())
                key = market.provider(mode, c), c
                cached = old.get(c) or saved.get(c)
                if not isinstance(cached, dict):
                    cached = None
                if cached and c not in old:
                    # Keep display bars separate from live samples. A cold start
                    # must not turn a chart crossing into an alert observation.
                    if not intraday.restore(q, ["分时", cached.get("history")]):
                        cached = {}
                    chart = intraday.restore(q, cached.get("chart"))
                    if chart:
                        self.terminal.intraday.setdefault(key, chart)
                if cached and (
                    not isinstance(cached.get("ts"), (int, float))
                    or cached["ts"] != cached["history"][-1][0]
                    or cached["ts"] > q["ts"]
                ):
                    cached = None
                market.merge(q, cached)
                snapshot[c] = dict(ts=q["ts"], history=q["history"])
                chart = self.terminal.intraday.get(key)
                if (
                    chart
                    and market.local(c, chart[1][-1][0]).date()
                    == market.local(c, q["ts"]).date()
                ):
                    snapshot[c]["chart"] = chart
            self.e.errors = errors
            self.e.message = (
                "" if len(batch) == len(codes) else "部分报价不可用，请检查代码或连接"
            )
            self.e.accept(batch, time.time())
        # Historical chart data is fetched independently in Terminal.backfill.
        # Only live snapshots participate in alert baselines and engine metrics.
        if self.chart_path and batch:
            try:
                self.chart_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                tmp = self.chart_path.with_suffix(".tmp")
                with tmp.open("w") as f:
                    os.fchmod(f.fileno(), 0o600)
                    json.dump({mode: snapshot}, f)
                os.replace(tmp, self.chart_path)
            except OSError:
                pass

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
        self.radar.last_touch = time.time()
        if key == "quiet":
            self.e.configure(
                "settings", {"quiet": not self.e.cfg["quiet"]}, time.time()
            )
        else:
            if (self.desk.live() or {}).get("key") == "RAD" and not self.e.active(
                time.time()
            ):
                item = self.desk.active
                if any(
                    x["id"] == item["report"] for x in self.radar.available(time.time())
                ):
                    self.radar.control({"id": item["report"]})
                    return
            text = assistant.why(self.e, time.time())
            self.e.detail = dict(id=uid(), text=text, ts=time.time())
            if not self.desk.live():
                self.hand.hint(text)
            if (
                self.e.cfg["voice"]
                and not self.e.cfg["quiet"]
                and not self.e.device.get("adv")
                and not self.voice.ai
            ):
                local_output(text, True)

    def usb(self):
        board = None
        deadline = 0
        while True:
            try:
                with self.lock:
                    wanted = self.want
                    light = self.e.light(time.time())
                if not wanted:
                    self.wifi.usb = None
                    self.wifi.job = None
                    if board:
                        if board.adv:
                            board.request("TL2 V 0 OFFLINE", ["TL2", "OK"])
                        board.send(dict(peak=[0, 0, 0], period=4000, mode=0))
                        board.close()
                        board = None
                        with self.lock:
                            self.voice.reset()
                    with self.lock:
                        self.e.device = dict(
                            connected=False, status="仅预览", frames=0, errors=0
                        )
                else:
                    prev = board
                    board = self.wifi.step(
                        board, self.voice.stage in ("idle", "quiet", "off", "error")
                    )
                    if prev is not board:
                        deadline = 0
                    if not board:
                        board = Board.open(self.identity)
                        self.identity = board.identity
                        deadline = 0
                    if time.monotonic() >= deadline:
                        if board.adv:
                            with self.lock:
                                controls = self.voice.controls()
                                light = self.voice.light(light)
                                display = panel(
                                    self.e,
                                    time.time(),
                                    (self.voice.result or {}).get("code")
                                    if self.voice.stage == "speak"
                                    else None,
                                )
                        keys = board.send(light)
                        if board.adv:
                            board.sync(display, controls)
                            self.edge.pump(board)
                            with self.lock:
                                v = self.desk.live()
                                frame = (
                                    self.desk.images[v["id"]][2]
                                    if v and not self.hand.overlay
                                    else self.hand.frame
                                    if self.hand.enabled or self.hand.overlay
                                    else self.terminal.frame
                                )
                                can_draw = self.voice.stage in (
                                    "idle",
                                    "quiet",
                                    "off",
                                ) or (
                                    self.voice.stage == "think"
                                    and v
                                    and self.voice.result
                                    and self.voice.result.get("visual") == v
                                )
                            if can_draw and not board.info.get("mic"):
                                board.bitmap(frame)
                        with self.lock:
                            self.e.device.update(
                                connected=True,
                                status="Wi-Fi 已连接"
                                if board.wireless
                                else "USB 已连接",
                                transport="wifi" if board.wireless else "usb",
                                confirmed=bool(
                                    board.sent and board.info.get("shown") == board.sent
                                ),
                                frames=board.frames,
                                errors=board.errors,
                                presses=board.last_key,
                                linked=board.linked,
                                gpio38=board.gpio38,
                                ack_time=time.time(),
                                ack_peak=light["peak"],
                                ack_mode=light["mode"],
                                ack_period=light["period"],
                                **board.info,
                            )
                            for key in keys:
                                self.key(key)
                        # While streaming, let the FIFO refill before routine status
                        # exchanges. Keys and cancellation also arrive with audio ACKs.
                        streaming = (
                            board.wireless
                            and board.adv
                            and self.voice.pcm
                            and self.voice.audio
                        )
                        deadline = time.monotonic() + (
                            0.35 if streaming or not board.adv else 0.14
                        )
                    if board.adv:
                        self.voice.pump(board)
            except (ValueError, OSError) as exc:
                if board:
                    error = exc.__traceback__
                    while error.tb_next:
                        error = error.tb_next
                    print(
                        "link reset",
                        "wifi" if board.wireless else "usb",
                        type(exc).__name__,
                        Path(error.tb_frame.f_code.co_filename).name,
                        error.tb_lineno,
                        file=sys.stderr,
                        flush=True,
                    )
                    board.close()
                    board = None
                with self.lock:
                    self.voice.reset()
                    self.wifi.usb = None
                    self.e.device = dict(
                        connected=False,
                        status="等待 Wi-Fi 或 USB" if self.wifi.pair else "等待 USB",
                        frames=0,
                        errors=0,
                    )
                time.sleep(1)
            # launchd background timers can turn a nominal 9 ms sleep into
            # 40+ ms. The device queue provides pacing via synchronous ACKs.
            if not (board and board.adv and self.voice.audio):
                time.sleep(0.035 if board else 0.3)

    def start(self):
        self.terminal.start()
        self.radar.start()
        for task in (self.clock, self.prices, self.news, self.usb):
            threading.Thread(target=task, daemon=True).start()

    def view(self):
        with self.lock:
            return dict(
                self.terminal.chart_view(),
                model=bool(self.model or self.voice.ai),
                talk=self.voice.view(),
                want=self.want,
                mac=platform.system() == "Darwin",
            )

    def action(self, op, data):
        check(isinstance(data, dict))
        if op == "research":
            return self.journal.report(data)
        if op == "wifi":
            check(
                self.want and self.voice.stage in ("idle", "quiet", "off", "error"),
                "请先连接掌机并结束语音",
            )
            self.wifi.action(data)
            return {"ok": True}
        if op == "edge":
            if data.get("action") in ("read", "peers", "news"):
                with self.lock:
                    check(self.edge.view()["ready"], "请先连接掌机")
                    self.edge.follow(
                        data["action"].upper(), boost=data.get("boost") is True
                    )
                    return dict(ok=True)
            check(data.get("action") in ("recall", "back"), "不支持的操作")
            check(self.edge.view()["ready"], "请连接掌机")
            out = self.edge.command("RECALL" if data["action"] == "recall" else "BACK")
            check(out != ["CACHE", "0"], "掌机暂无十分钟内的缓存，或正在播放")
            return dict(ok=True, reply=out)
        if op == "ask":
            text = str(data.get("text", "")).strip()
            check(0 < len(text) <= 500, "请输入 1–500 个字符")
            if data.get("model") and self.voice.ai:
                result = self.voice.ai.answer(text)
                return dict(
                    answer=result["answer"],
                    refs=result["refs"],
                    visual=result.get("visual"),
                )
            text = subjects.clean(text)
            with self.lock:
                proposal = self.hand.offer(text)
            result = (
                proposal
                or self.journal.ask(text)
                or self.edge.ask(text)
                or self.lookup.request(text)
                or self.desk.request(text)
            )
            if result:
                return dict(
                    answer=result["answer"],
                    refs=result["refs"],
                    visual=result.get("visual"),
                )
            if data.get("model") and self.model:
                try:
                    return dict(answer=assistant.ollama(text, self.model))
                except Exception:
                    raise ValueError("无法使用本机 Ollama，请检查模型和服务") from None
            with self.lock:
                return dict(answer=assistant.answer(self.e, text, time.time()))
        with self.lock:
            if op == "bars":
                # Explicit user choice only. Reuse the handheld cache and never
                # route the chart response to the engine or price alerts.
                code = data.get("code")
                check(
                    code == self.e.cfg["selected"]
                    and data.get("period") in ("day", "week")
                )
                check(self.e.cfg["source"] != "demo", "演示仅提供分时")
                pair = self.hand.charts.get(code)
                if pair is None:
                    return dict(pending=True)
                check(pair and pair[0], "腾讯财经暂未返回有效日线")
                rows = history.weekly(pair[0]) if data["period"] == "week" else pair[0]
                return dict(rows=rows[-60:], source="腾讯财经 · " + pair[1])
            if op == "hand":
                key = data.get("key")
                if "find" in data:
                    self.hand.find(data["find"])
                else:
                    check(key in tuple("123456wasdx!"))
                    self.hand.key(key, shown=data.get("shown"))
                return dict(ok=True)
            if op == "confirm":
                self.hand.confirm(data.get("id"))
                return self.view()
            if op == "ack":
                item = self.e.active(time.time())
                check(item and item["id"] == data.get("id"), "提醒已更新或已恢复")
                self.e.alerts = [
                    (end, a) for end, a in self.e.alerts if a["id"] != item["id"]
                ]
                self.terminal.changed()
                return self.view()
            if op == "radar":
                self.radar.last_touch = time.time()
                return self.radar.control(data)
            if op == "terminal":
                if "key" in data:
                    check(data["key"] in ("w", "s", "k", "l", "z", "0"))
                    self.terminal.key(data["key"])
                else:
                    self.terminal.set(data)
                return dict(ok=True)
            elif op == "dismiss":
                self.desk.dismiss()
                return dict(ok=True)
            elif op == "cancel":
                self.desk.dismiss()
                self.voice.reset()
                self.voice.off = True
            elif op == "clear":
                self.hand.last = None
                self.desk.dismiss(clear=True)
                self.voice.result = None
                if self.voice.ai:
                    self.voice.ai.history.clear()
            elif op == "device":
                check(type(data.get("connect")) is bool)
                self.want = data["connect"]
                if not self.want:
                    self.identity = (
                        self.wifi.pair["identity"] if self.wifi.pair else None
                    )
                self.e.device["status"] = "正在连接" if self.want else "仅预览"
            elif op == "why":
                self.key("why")
            else:
                self.e.configure(op, data, time.time())
                self.terminal.changed()
                if op == "source":
                    self.hand.page = 1
                    self.hand.period = 0
                if op in ("select", "source", "remove", "add"):
                    self.desk.dismiss(clear=True)
                    self.hand.level = 0
                    self.hand.index = 0
                    self.hand.last = None
                    self.terminal.offset = 0
                    self.terminal.zoom = False
                if op in ("add", "source", "remove"):
                    self.journal.clear()
                    self.edge.last = None
                    self.radar.since.clear()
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
        if self.path == "/api/wifi":
            rt = self.server.runtime
            return self.reply(rt.wifi.view(rt.e.device))
        if self.path == "/api/state":
            return self.reply(self.server.runtime.view())
        if self.path == "/api/research":
            return self.reply(self.server.runtime.journal.report({}))
        if self.path.startswith("/api/observations/"):
            try:
                return self.reply(
                    self.server.runtime.journal.resolve(self.path.split("/")[-1])
                )
            except ValueError:
                return self.reply({"error": "快照不可用"}, 404)
        if self.path == "/api/terminal":
            return self.reply(self.server.runtime.terminal.view())
        if self.path.partition("?")[0] == "/api/lcd":
            png = self.server.runtime.hand.png
            if not png:
                return self.reply({}, 404)
            return self.reply(png, mime="image/png")
        if self.path.startswith("/api/visual/"):
            rt = self.server.runtime
            with rt.lock:
                png = rt.desk.image(self.path[len("/api/visual/") :])
            if png is None:
                return self.reply({}, 404)
            return self.reply(png, mime="image/png")
        if self.path.startswith("/api/frame/"):
            key = self.path.split("?")[0].split("/")[-1]
            if key not in VIEWS:
                return self.reply({}, 404)
            ops = self.server.runtime.terminal.snapshot()[2][key].ops
            return self.reply(paint(tuple(ops)), mime="image/png")
        files = {
            "/wifi": ("wifi.html", "text/html"),
            "/wifi.js": ("wifi.js", "text/javascript"),
            "/terminal": ("terminal.html", "text/html"),
            "/today.js": ("today.js", "text/javascript"),
            "/today.css": ("today.css", "text/css"),
            "/workspace.js": ("workspace.js", "text/javascript"),
            "/workspace.css": ("workspace.css", "text/css"),
            "/terminal.js": ("terminal.js", "text/javascript"),
            "/terminal.css": ("terminal.css", "text/css"),
            "/": ("index.html", "text/html"),
            "/app.js": ("app.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"),
            "/favicon.ico": ("logo.svg", "image/svg+xml"),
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
    parser.add_argument("--voice-models", type=Path)
    parser.add_argument("--device", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.runtime = Runtime(args.home / "state.json", args.ollama)
    server.runtime.opend_python = args.opend_python
    server.runtime.want = args.device
    if args.voice_models:
        threading.Thread(
            target=server.runtime.voice.load, args=(args.voice_models,), daemon=True
        ).start()
    server.runtime.start()
    print(f"TickerLight → http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()

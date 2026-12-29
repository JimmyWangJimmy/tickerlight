"""Cardputer-Adv full-duplex USB transport with half-duplex audio."""

import base64
import threading
import time
from . import market
from .engine import uid, check

STATUS = {
    "idle": "HOLD G0 TO TALK",
    "listen": "LISTENING / RELEASE",
    "hear": "TRANSCRIBING",
    "think": "THINKING / X CANCEL",
    "speak": "SPEAKING / G0 STOP",
    "error": "TRY AGAIN",
    "wait": "LOADING AI",
    "off": "VOICE OFF",
    "quiet": "QUIET / Q TO RESUME",
}


def panel(e, now, focus=None):
    code = focus if focus in e.cfg["watch"] else e.cfg["selected"]
    q = e.quotes.get(code)
    src = market.provider(e.cfg["source"], code)
    source = {"demo": "REPLAY", "opend": "OpenD", "tencent": "Tencent"}[src]
    state = e.state(code, now).upper().replace("DELAYED", "DELAY")
    display = code[:2].upper() + "." + code[2:]
    if not q:
        return f"{display} -- -- -- {source} OFFLINE -"
    ts = market.local(code, q["ts"]).strftime("%m%d/%H:%M:%S")
    values = [item[1] for item in q["history"][-72:]]
    lo, hi = min(values), max(values)
    points = "".join(
        chr(65 + round(33 * (v - lo) / (hi - lo))) if hi > lo else "Q" for v in values
    )
    return (
        f"{display} {q['last']:.2f} {q['change']:+.2f}% {ts} {source} {state} {points}"
    )


class Voice:
    def __init__(self, rt):
        self.rt = rt
        self.speech = None
        self.ai = None
        self.stage = "off"
        self.result = None
        self.turn = 0
        self.epoch = 0
        self.since = time.monotonic()
        self.buffer = bytearray()
        self.pcm = False
        self.audio = b""
        self.message = ""
        self.off = False
        self.busy = threading.BoundedSemaphore(1)
        self.depth = 0
        self.stream = {}
        self.last_accept = None

    def stage_to(self, status):
        if status == "speak":
            self.depth = 0
            self.last_accept = None
            self.stream = dict(
                accepted=0,
                waits=0,
                batches=0,
                max_gap_ms=0,
                expected_samples=len(self.audio) // 2 if self.pcm else 0,
                ended=False,
            )
        self.stage = status
        self.since = time.monotonic()

    def load(self, folder):
        self.stage_to("wait")
        try:
            from .speech import Speech, Chat
            from .dialogue import Dialogue

            speech = Speech(folder)
            ai = Dialogue(self.rt, Chat(folder))
            with self.rt.lock:
                self.speech = speech
                self.ai = ai
                self.stage_to("idle")
        except Exception as ex:
            self.message = "模型初始化失败 · " + type(ex).__name__
            self.stage_to("off")

    def reset(self, reason=""):
        self.epoch += 1
        self.audio = b""
        self.buffer.clear()
        self.message = reason
        self.stage_to("error" if reason else "idle" if self.ai else "off")

    def view(self):
        if self.result and time.time() - self.result["ts"] > 600:
            self.result = None
        return dict(
            stage="quiet" if self.rt.e.cfg["quiet"] else self.stage,
            ready=bool(self.ai),
            message=self.message,
            latest=self.result,
            stream=dict(self.stream),
        )

    def controls(self):
        quiet = self.rt.e.cfg["quiet"]
        if quiet and self.stage in ("listen", "hear", "think", "speak"):
            self.reset()
        delay = time.monotonic() - self.since
        if self.stage == "error" and delay > 6 and self.ai:
            self.reset()
        if self.stage in ("listen", "hear", "think", "speak") and delay > (
            17 if self.stage == "listen" else 45
        ):
            self.reset("对话超时，请重试")
            self.off = True
        status = "quiet" if quiet else self.stage
        return ("1 " if self.ai and not quiet else "0 ") + STATUS[status]

    def light(self, light):
        if light["mode"] != 1 or self.rt.e.cfg["quiet"]:
            return light
        accent = {
            "listen": [8, 255, 184],
            "think": [174, 100, 255],
            "hear": [174, 100, 255],
            "speak": [56, 167, 255],
            "error": [255, 98, 38],
        }.get(self.stage)
        if not accent:
            return light
        gain = self.rt.e.cfg["brightness"] * 0.52
        return dict(light, peak=[round(v * gain / 255) for v in accent], period=1400)

    def event(self, event):
        kind, *args = event
        e = self.rt.e
        if (
            kind == "EDGE"
            and len(args) == 2
            and args[0] == "QUOTE"
            and args[1].isdigit()
            and e.device.get("edge") == 1
        ):
            self.rt.edge.on_button(int(args[1]))
            return
        if (
            kind == "EDGE"
            and len(args) == 1
            and args[0] in ("PEERS", "NEWS", "READ")
            and e.device.get("edge") == 1
        ):
            try:
                self.rt.edge.follow(args[0])
            except ValueError:
                pass
            return
        if kind in ("PAGE", "EDIT", "FIND") and len(args) == 1:
            hand = self.rt.hand
            try:
                if kind == "EDIT" and (
                    args[0] == "_"
                    or (args[0].replace(".", "").isalnum() and len(args[0]) <= 12)
                ):
                    if hand.edit is None:
                        hand.reset()
                    hand.edit = "" if args[0] == "_" else args[0]
                    self.rt.terminal.changed()
                elif kind == "FIND":
                    hand.edit = None
                    hand.find(args[0])
                elif kind == "PAGE" and len(args[0]) == 1:
                    if e.device.get("os"):
                        hand.key(args[0], physical=True)
                    else:
                        self.rt.terminal.key(args[0])
            except ValueError as ex:
                hand.hint(str(ex))
            return
        if kind == "MUTE":
            self.rt.key("quiet")
            return
        if kind == "NAV" and args in (["1"], ["-1"]):
            self.rt.hand.key("d" if args[0] == "1" else "a", physical=True)
            return
        if not args or not args[0].isdigit():
            return
        turn = int(args[0])
        if kind == "START":
            self.reset()
            self.turn = turn
            if self.ai and not e.cfg["quiet"]:
                self.stage_to("listen")
        elif turn != self.turn:
            return
        elif kind in ("CANCEL", "DONE"):
            if kind == "DONE" and self.stage == "speak" and not self.audio:
                self.stream["ended"] = True
            self.reset()
        elif self.stage == "listen" and kind == "MIC":
            try:
                if len(args) != 3 or int(args[1]) * 640 != len(self.buffer):
                    raise ValueError
                block = base64.b64decode(args[2], validate=True)
                if len(block) != 640 or len(self.buffer) + 640 > 240000:
                    raise ValueError
                self.buffer.extend(block)
            except ValueError:
                self.reset("音频包缺失，已放弃本次提问")
                self.off = True
        elif self.stage == "listen" and kind == "END":
            if (
                len(args) != 2
                or not args[1].isdigit()
                or int(args[1]) * 640 != len(self.buffer)
                or len(self.buffer) < 4800
            ):
                self.reset("语音太短或不完整，请按住说完再松开")
                return
            if not self.busy.acquire(blocking=False):
                self.reset("模型忙，请稍后重试")
                return
            data = bytes(self.buffer)
            self.buffer.clear()
            self.stage_to("hear")
            threading.Thread(
                target=self.process, args=(data, self.epoch), daemon=True
            ).start()

    def process(self, data, epoch):
        import audioop

        try:
            transcript = self.speech.hear(audioop.ulaw2lin(data, 2))
            del data
            with self.rt.lock:
                if epoch != self.epoch:
                    return
                if not transcript:
                    self.reset("没有听清，请靠近设备再试")
                    return
                self.stage_to("think")
                msg_id = uid()
                self.result = dict(
                    id=msg_id, ts=time.time(), text=transcript, answer="", refs=[]
                )
            result = self.ai.answer(transcript, epoch=epoch)
            with self.rt.lock:
                if epoch != self.epoch:
                    return
                result["id"] = msg_id
                self.result = result
            self.deliver(result, epoch)
        except Exception as ex:
            with self.rt.lock:
                if self.epoch == epoch:
                    self.reset("语音处理失败 · " + type(ex).__name__)
        finally:
            self.busy.release()

    def deliver(self, result, epoch, boost=False):
        import audioop
        from .speech import synth

        with self.rt.lock:
            lossless = self.rt.e.device.get("pcm_hz") == 24000
        raw = synth(result["spoken"], rate=24000 if lossless else 16000)
        if boost and raw:
            # A single user-requested briefing, with digital headroom for the onboard speaker.
            gain = min(1.26, 30000 / max(1, audioop.max(raw, 2)))
            raw = audioop.mul(raw, 2, gain)
        visual = result.get("visual")
        if visual:
            until = time.monotonic() + 2.5
            while time.monotonic() < until:
                with self.rt.lock:
                    if epoch != self.epoch:
                        return
                    device = self.rt.e.device
                    if (
                        not device.get("connected")
                        or not self.rt.desk.live()
                        or device.get("shown") == visual["checksum"]
                    ):
                        break
                time.sleep(0.05)
        if not lossless:
            raw = audioop.lin2ulaw(raw, 2)
        with self.rt.lock:
            if epoch != self.epoch:
                return
            if self.rt.e.cfg["quiet"] or not raw:
                self.reset()
                return
            self.audio = memoryview(raw)
            self.pcm = lossless
            self.stage_to("speak")

    def announce(self, report, spoken, boost=False, *, prepared=None):
        """Explicit, single playback of a server-generated radar report under the runtime lock."""
        d = self.rt.e.device
        check(not self.rt.e.cfg["quiet"], "免打扰已开启")
        check(
            d.get("connected")
            and d.get("codec")
            and d.get("pcm_hz") == 24000
            and self.ai,
            "请先连接支持语音的掌机",
        )
        check(
            self.stage == "idle"
            and not d.get("mic")
            and not d.get("speaker")
            and not self.rt.e.active(time.time()),
            "掌机正忙，请稍后再试",
        )
        check(self.busy.acquire(blocking=False), "语音正忙")
        try:
            result = prepared if prepared is not None else self.rt.radar.show(report)
            result.update(text="掌机汇报", spoken=spoken)
            self.result = result
            self.turn = d["turn"]
            self.stage_to("think")
            epoch = self.epoch

            def run():
                try:
                    self.deliver(result, epoch, boost)
                except Exception as exc:
                    with self.rt.lock:
                        if self.epoch == epoch:
                            self.reset("汇报失败 · " + type(exc).__name__)
                finally:
                    self.busy.release()

            threading.Thread(target=run, daemon=True).start()
        except Exception:
            self.busy.release()
            self.reset()
            raise

    def pump(self, board):
        with self.rt.lock:
            for event in board.events:
                self.event(event)
            board.events = []
            burst = self.pcm and board.wireless is True and board.info.get("os") == 1
            chunk = self.audio[: 5760 if burst else 1920 if self.pcm else 640]
            depth = self.depth
            turn = self.turn
            epoch = self.epoch
            stop = self.off
            self.off = False
            if self.rt.e.cfg["quiet"]:
                chunk = b""
        if stop:
            board.request("TL2 STOP", ["TL2", "OK"])
        if chunk and burst:
            consumed, depth = board.pcm_burst(turn, chunk, depth)
            with self.rt.lock:
                if epoch != self.epoch:
                    return
                if not depth:
                    self.reset("设备已取消播放")
                    return
                self.depth = depth
                self.stream["batches"] += 1
                if consumed:
                    now = time.monotonic()
                    if self.last_accept is not None:
                        self.stream["max_gap_ms"] = max(
                            self.stream["max_gap_ms"],
                            round((now - self.last_accept) * 1000),
                        )
                    self.last_accept = now
                    self.audio = self.audio[consumed:]
                    self.stream["accepted"] += (consumed + 1919) // 1920
                else:
                    self.stream["waits"] += 1
                finish = not self.audio
            if finish:
                board.request("TL2 FIN", ["TL2", "OK"])
            elif depth >= 9 and not board.events:
                # Pace only with at least 360 ms in the FIFO. No per-frame delay.
                time.sleep(0.021)
            return
        if chunk:
            data = base64.b64encode(chunk).decode("ascii")
            mode = "B" if self.pcm else "P"
            ack = board.request(f"TL2 {mode} {self.turn} {data}", ["TL2", "BUF"])
            with self.rt.lock:
                if epoch != self.epoch:
                    return
                if ack == ["WAIT"]:
                    return
                if not ack or ack[0] != "OK":
                    self.reset("设备已取消播放")
                    return
                self.audio = self.audio[len(chunk) :]
            if not self.audio:
                board.request("TL2 FIN", ["TL2", "OK"])

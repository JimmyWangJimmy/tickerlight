"""Bounded USB serial request/ack exchange. No firmware writes."""

import time
import base64

import serial
from serial.tools.list_ports import comports


def candidates():
    return [p for p in comports() if (p.vid, p.pid) == (0x303A, 0x1001)]


class Board:
    def __init__(self, handle):
        self.port = handle
        self.wireless = False
        self.seq = 0
        self.last_key = 0
        self.keys = []
        self.adv = False
        self.events = []
        self.info = {}
        self.last_panel = ""
        self.last_voice = ""
        self.sent = None
        self.retry_after = 0
        self.frames = self.errors = 0

    @classmethod
    def open(cls, identity=None):
        found = [
            p for p in candidates() if identity is None or identity == p.serial_number
        ]
        if len(found) != 1:
            raise OSError("需要唯一的 USB 设备")
        s = serial.Serial(
            baudrate=115200, timeout=0.15, write_timeout=0.5, exclusive=True
        )
        s.dtr, s.rts, s.port = True, False, found[0].device
        try:
            s.open()
            s.reset_input_buffer()
            obj = cls(s)
            obj.hello(first=True)
            obj.identity = found[0].serial_number
            return obj
        except Exception:
            s.close()
            raise

    def request(self, line, prefix):
        raw = (line + "\n").encode("ascii")
        self.port.write(raw)
        # A serial timeout may split one line. Never replay pairing, audio
        # or image chunks. Only probes and sequenced lamp states are idempotent.
        retry = not self.wireless and (
            line in ("TL1 ?", "TL2 ?") or line.startswith("TL1 S ")
        )
        return self.receive(prefix, raw if retry else None)

    def receive(self, prefix, retry=None):
        end = time.monotonic() + 1.4
        pending = b""
        while time.monotonic() < end:
            if retry and time.monotonic() > end - 0.85 and not pending:
                self.port.write(retry)
                retry = None
            pending += self.port.read_until(size=1024 - len(pending))
            if not pending.endswith(b"\n"):
                if len(pending) >= 1024:
                    raise OSError("设备响应过长")
                continue
            parts = pending.decode("ascii", "replace").strip().split()
            pending = b""
            if parts[: len(prefix)] == prefix:
                return parts[len(prefix) :]
            if self.adv and parts[:1] == ["TL2"] and len(parts) >= 2:
                if len(self.events) >= 100:
                    raise OSError("设备数据过载")
                self.events.append(parts[1:])
            if (
                len(parts) == 4
                and parts[:2] == ["TL1", "KEY"]
                and parts[2].isdigit()
                and parts[3] in ("why", "quiet")
                and int(parts[2]) > self.last_key
            ):
                self.last_key = int(parts[2])
                self.keys.append(parts[3])
        raise OSError("没有收到 TL1 确认")

    def pcm_burst(self, turn, pcm, depth):
        """Batch at most three complete commands under one Wi-Fi write.

        The Cardputer reserves three mixer slots, leaving nine in its FIFO.
        It reports depth after each enqueue. Playback can only increase free
        space between responses. When full, probe with ONE packet so WAIT
        never creates a gap before another accepted packet.
        """
        window = max(1, min(3, 9 - depth))
        packets = [
            pcm[i : i + 1920] for i in range(0, min(len(pcm), window * 1920), 1920)
        ]
        self.port.write(
            b"".join(b"TL2 B %d " % turn + base64.b64encode(x) + b"\n" for x in packets)
        )
        # Drain all replies before issuing a heartbeat or any other command.
        replies = [self.receive(["TL2", "BUF"]) for _ in packets]
        if replies == [["WAIT"]]:
            return 0, 9
        if any(x == ["DROP"] for x in replies):
            return 0, 0
        if not all(
            len(x) == 2 and x[0] == "OK" and x[1].isdigit() and 1 <= int(x[1]) <= 9
            for x in replies
        ):
            raise OSError("音频批次回执异常，停止本轮播放")
        return sum(map(len, packets)), int(replies[-1][1])

    def hello(self, first=False):
        reply = self.request("TL1 ?", ["TL1", "HELLO"])
        self.adv = reply[:2] == ["cardputer-adv", "2"]
        if not self.adv and reply[:2] != ["stamp-s3a", "1"]:
            raise OSError("设备型号错误")
        data = reply[2:]
        if len(data) != 5 or data[-1] != "1":
            raise OSError("设备信息无效")
        self.frames, self.errors, count, linked, _ = map(int, data)
        self.linked = bool(linked)
        self.gpio38 = int(data[-1])
        if first:
            self.last_key = count
        if self.errors:
            raise OSError("设备报告错误")

    def send(self, light):
        self.seq = (self.seq + 1) % 1000000
        line = "TL1 S " + " ".join(
            map(str, [self.seq, *light["peak"], light["period"], light["mode"]])
        )
        if self.request(line, ["TL1", "OK", str(self.seq)]):
            raise OSError("异常确认")
        if self.seq % 8 == 0:
            self.hello()
        out, self.keys = self.keys, []
        return out

    def inspect(self):
        fields = self.request("TL2 ?", ["TL2", "INFO"])
        if len(fields) not in (10, 18, 20, 23, 29, 30):
            raise OSError("设备状态错误")
        self.info = dict(
            zip(
                (
                    "adv",
                    "codec",
                    "keyboard",
                    "lcd",
                    "draws",
                    "played",
                    "mic",
                    "speaker",
                    "turn",
                    "heap",
                    "pcm_hz",
                    "volume",
                    "underruns",
                    "samples",
                    "duration_ms",
                    "peak",
                    "mic_blocks",
                    "mic_peak",
                    "bitmap",
                    "shown",
                    "radio",
                    "address",
                    "rssi",
                    "edge",
                    "decisions",
                    "job",
                    "recalls",
                    "recalling",
                    "plan",
                    "os",
                ),
                map(int, fields),
            )
        )
        return self.info

    def sync(self, panel, voice):
        if panel != self.last_panel:
            self.request("TL2 D " + panel, ["TL2", "OK"])
            self.last_panel = panel
        if voice != self.last_voice or self.seq % 10 == 0:
            self.request("TL2 V " + voice, ["TL2", "OK"])
            self.last_voice = voice
        if not self.info or self.seq % 5 == 0:
            self.inspect()

    def bitmap(self, frame):
        if self.info.get("recalling") or not self.info.get("bitmap") or not frame:
            return
        checksum, chunks = frame
        if self.sent == checksum and (
            self.info.get("shown") == checksum or time.monotonic() < self.retry_after
        ):
            return
        for i, body in enumerate(chunks):
            if self.events:
                return
            if self.request(f"TL2 F {checksum} {i} {body}", ["TL2", "IMG"]) != [
                str(checksum),
                str(i),
            ]:
                raise OSError("屏幕传输校验失败")
        self.sent = checksum
        self.retry_after = time.monotonic() + 2

    def close(self):
        self.port.close()

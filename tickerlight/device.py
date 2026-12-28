"""Bounded USB serial request/ack exchange. No firmware writes."""

import time

import serial
from serial.tools.list_ports import comports


def candidates():
    return [p for p in comports() if (p.vid, p.pid) == (0x303A, 0x1001)]


class Board:
    def __init__(self, handle):
        self.port = handle
        self.seq = 0
        self.last_key = 0
        self.keys = []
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
        self.port.write((line + "\n").encode("ascii"))
        end = time.monotonic() + 1.2
        while time.monotonic() < end:
            parts = (
                self.port.read_until(size=100)
                .decode("ascii", "replace")
                .strip()
                .split()
            )
            if parts[: len(prefix)] == prefix:
                return parts[len(prefix) :]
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

    def hello(self, first=False):
        data = self.request("TL1 ?", ["TL1", "HELLO", "stamp-s3a", "1"])
        if len(data) != 5 or data[-1] != "1":
            raise OSError("设备信息无效")
        self.frames, self.errors, count, linked, _ = map(int, data)
        self.linked = bool(linked)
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

    def close(self):
        self.port.close()

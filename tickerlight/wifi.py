"""Manage one paired Cardputer without opening a listening socket on the Mac."""

import base64
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time

from .device import Board
from .wifi_tls import local


def encode(raw):
    return base64.b64encode(raw).decode("ascii")


def profile(ssid, password, pair):
    if (
        not isinstance(ssid, str)
        or not isinstance(password, str)
        or not 1 <= len(ssid.encode()) <= 32
        or not 8 <= len(password.encode()) <= 63
        or any(ord(c) < 32 for c in ssid + password)
    ):
        raise ValueError("请输入有效的网络名称和 8–63 字节的个人网络密码")
    return (
        "JOIN "
        + pair["name"]
        + " "
        + encode(ssid.encode())
        + " "
        + encode(password.encode())
        + " "
        + encode(bytes.fromhex(pair["key"]))
    )


class Port:
    def __init__(self, python, config):
        self.sock, child = socket.socketpair()
        with child:
            self.proc = subprocess.Popen(
                [
                    python,
                    "-I",
                    str(Path(__file__).with_name("wifi_tls.py")),
                    str(child.fileno()),
                ],
                pass_fds=(child.fileno(),),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        self.sock.settimeout(6)
        self.stream = self.sock.makefile("rb")
        try:
            self.write((json.dumps(config) + "\n").encode())
            if self.read_until(10) != b"READY\n":
                raise OSError("配对未完成")
            self.sock.settimeout(1.5)
        except OSError:
            self.close()
            raise

    def write(self, data):
        self.sock.sendall(data)

    def read_until(self, size):
        line = self.stream.readline(size)
        if not line or not line.endswith(b"\n"):
            raise OSError("无线已断开")
        return line

    def close(self):
        self.stream.close()
        self.sock.close()
        if self.proc.poll() is None:
            self.proc.terminate()
        try:
            self.proc.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()


def diagnosis(state):
    if state is None:
        return ""
    if state <= -1000:
        r = -1000 - state
        msg = {
            201: "没有找到所选 2.4 GHz 网络，请重新扫描并从列表选择",
            202: "路由器拒绝认证，请核对所选网络及密码",
            203: "路由器拒绝关联，请检查接入限制或终端数量",
            204: "密钥握手超时，请核对密码和 WPA2 个人模式",
            15: "密钥握手超时，请核对密码和 WPA2 个人模式",
            2: "认证超时，请检查信号及路由器配置",
            200: "接入点信号中断，请靠近路由器",
            500: "无线驱动未能启动连接，请重试",
        }.get(r, "接入点断开了连接")
        return f"{msg}（代码 {r}）"
    return {
        2: "正在连接 2.4 GHz 接入点",
        5: "无线认证已通过，正在等待路由器分配 IP 地址",
        -3: "已通过无线认证，路由器未分配 IP 地址，请检查 DHCP",
        -1: "尚未连接到接入点，请核对网络和密码",
    }.get(state, "")


class Pairing:
    def __init__(self, path):
        self.path = Path(path).with_name("cardputer.local.json") if path else None
        self.pair = None
        self.python = next(
            (
                p
                for p in (
                    sys.executable if sys.version_info >= (3, 13) else None,
                    shutil.which("python3.14"),
                    shutil.which("python3.13"),
                )
                if p
            ),
            None,
        )
        if self.path and self.path.is_file():
            try:
                data = json.loads(self.path.read_text())
                if (
                    len(bytes.fromhex(data["key"])) == 32
                    and data["identity"]
                    and data["name"]
                ):
                    self.pair = data
            except (OSError, ValueError, KeyError, TypeError):
                pass
        self.job = None
        self.ready = None
        self.running = False
        self.next = 0
        self.message = ""
        self.networks = []
        self.paused = False
        self.tries = 0
        self.usb = None
        self.lock = threading.Lock()

    def save(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            os.fchmod(fd, 0o600)
            json.dump(self.pair, f)
        os.replace(temp, self.path)

    def view(self, device):
        return dict(
            paired=bool(self.pair),
            pending=bool(self.job),
            message=(
                diagnosis(device.get("radio"))
                if not self.job and not self.paused
                else ""
            )
            or self.message,
            paused=self.paused,
            networks=self.networks,
            usb=bool(self.usb),
            helper=bool(self.python),
            connected=bool(device.get("connected")),
            transport=device.get("transport"),
            state=device.get("radio"),
            signal=device.get("rssi"),
            shown=bool(device.get("confirmed") and device.get("linked")),
        )

    def action(self, data):
        op = data.get("action")
        with self.lock:
            if op in ("usb", "auto"):
                self.paused = op == "usb"
                self.next = 0
                self.message = ""
                return
            if not self.usb or self.job or not self.path:
                raise ValueError("请先用 USB 连接掌机并等待当前操作完成")
            if op == "join":
                if not self.python:
                    raise ValueError("需要支持 TLS-PSK 的 Python 3.13 或新版")
                pair = self.pair or dict(
                    name="tl-" + secrets.token_hex(6),
                    key=secrets.token_hex(32),
                    identity=self.usb,
                    ip="",
                )
                if pair["identity"] != self.usb:
                    raise ValueError("设备与配对记录不符")
                cmd = profile(data.get("ssid"), data.get("password"), pair)
                self.pair = pair
                self.pair["ip"] = ""
                try:
                    self.save()
                except OSError:
                    raise ValueError("不能保存本地配对信息") from None
                self.paused = False
                self.message = "正在通过 USB 配对"
                self.networks = []
            elif op == "scan":
                cmd = "SCAN"
                self.networks = []
                self.message = "正在查找 2.4 GHz 网络"
            elif op == "clear":
                cmd = "CLEAR"
                self.message = "正在清除掌机上的配网信息"
            else:
                raise ValueError("不支持的操作")
            self.job = (self.usb, cmd, time.monotonic() + 12)

    def provision(self, board):
        self.usb = (
            board.identity
            if board and not board.wireless and "radio" in board.info
            else None
        )
        job = self.job
        if not job:
            return
        identity, cmd, end = job
        if time.monotonic() > end or identity != self.usb:
            self.job = None
            self.message = "USB 连接已变化，请重试"
            return
        try:
            result = board.request("TL3 " + cmd, ["TL3", "R"])
            if cmd == "LIST" and result == ["WAIT"]:
                return
            if cmd == "LIST" and result[:1] == ["LIST"]:
                names = []
                for word in result[1:]:
                    try:
                        name = base64.b64decode(word, validate=True).decode()
                        if name and name not in names:
                            names.append(name)
                    except ValueError:
                        continue
                self.networks = names
                self.message = "请选择网络，也可手动填写名称"
            elif result != ["OK"]:
                self.message = "掌机拒绝操作，请检查网络或重新连接 USB"
            elif cmd == "SCAN":
                self.job = (identity, "LIST", end)
                return
            elif cmd == "CLEAR":
                self.pair = None
                self.path.unlink(missing_ok=True)
                self.networks = []
                self.message = "已清除"
            else:
                self.message = "等待掌机入网"
                self.tries = 0
                self.next = 0
            self.job = None
        except (OSError, ValueError):
            self.job = None
            self.message = "配对命令未确认，请保持 USB 连接并重试"
            raise

    def connect(self, pair):
        port = None
        try:
            port = Port(self.python, pair)
            with self.lock:
                if self.pair and self.pair["key"] == pair["key"] and not self.paused:
                    self.ready = port
                    port = None
        except OSError:
            self.message = "未连通，请检查同一局域网、客户端隔离和本地网络权限"
        finally:
            if port:
                port.close()
            self.running = False

    def step(self, board, idle):
        if board and board.wireless:
            self.usb = None
            if self.paused:
                board.close()
                return None
            return board
        if self.job and time.monotonic() > self.job[2]:
            self.job = None
            self.message = "配网超时，请重新提交"
        if idle:
            self.provision(board)
        if self.ready and (not idle or self.paused or not self.pair):
            self.ready.close()
            self.ready = None
        if not self.pair or self.paused or self.job or not idle or not self.python:
            return board
        if self.ready:
            candidate = Board(self.ready)
            self.ready = None
            candidate.wireless = True
            candidate.identity = self.pair["identity"]
            try:
                candidate.hello(first=True)
                if not candidate.adv:
                    raise OSError("不支持的设备")
            except (ValueError, OSError):
                candidate.close()
                return board
            if board:
                board.close()
            self.usb = None
            self.message = "已验证加密通道"
            self.tries = 0
            return candidate
        if board:
            if board.identity != self.pair["identity"] or board.info.get("radio") != 3:
                return board
            addr = socket.inet_ntoa(struct.pack("<I", board.info["address"]))
            if not local(addr):
                self.message = "仅支持私有局域网地址"
                return board
            if self.pair.get("ip") != addr:
                self.pair["ip"] = addr
                self.save()
        if not self.pair.get("ip"):
            return board
        if not self.running and time.monotonic() >= self.next:
            self.next = time.monotonic() + 6
            target = self.pair.copy()
            if not board and self.tries % 2:
                target["ip"] = ""
            self.tries += 1
            self.running = True
            threading.Thread(target=self.connect, args=(target,), daemon=True).start()
        return board

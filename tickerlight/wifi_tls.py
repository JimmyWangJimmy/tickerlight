"""Private Python 3.13+ TLS-PSK helper, connected to the app by inherited socket."""

import ipaddress
import json
import re
import select
import socket
import ssl
import sys


def context(key):
    if len(key) != 32:
        raise ValueError("pairing")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.check_hostname = False
    # PSK is the authentication mechanism, with no certificate suites enabled.
    tls.verify_mode = ssl.CERT_NONE
    tls.minimum_version = tls.maximum_version = ssl.TLSVersion.TLSv1_2
    tls.set_ciphers("PSK-AES128-GCM-SHA256")
    tls.set_psk_client_callback(lambda hint: ("tl3", key))
    return tls


def local(ip):
    addr = ipaddress.IPv4Address(ip)
    return any(
        addr in ipaddress.ip_network(net)
        for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    )


def bridge(channel):
    data = b""
    while len(data) < 512:
        b = channel.recv(1)
        if not b:
            return
        if b == b"\n":
            break
        data += b
    config = json.loads(data)
    tls = context(bytes.fromhex(config["key"]))
    name = config["name"]
    if not re.fullmatch("tl-[a-f0-9]{12}", name):
        return
    if config.get("ip"):
        addr = config["ip"]
    else:
        addr = socket.gethostbyname(name + ".local.")
    if not local(addr):
        return
    with socket.create_connection((addr, 8782), timeout=2.5) as raw:
        raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with tls.wrap_socket(raw) as conn:
            channel.sendall(b"READY\n")
            while True:
                ready = (
                    [conn]
                    if conn.pending()
                    else select.select([channel, conn], [], [], 10)[0]
                )
                if not ready:
                    return
                for s in ready:
                    block = s.recv(4096)
                    if not block:
                        return
                    (channel if s is conn else conn).sendall(block)


if __name__ == "__main__":
    try:
        with socket.socket(fileno=int(sys.argv[1])) as local_socket:
            bridge(local_socket)
    except (OSError, ValueError, AttributeError, KeyError):
        sys.exit(1)

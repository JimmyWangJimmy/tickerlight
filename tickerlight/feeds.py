"""Small, HTTPS-only RSS/Atom reader. No proxies, redirects or external entities."""

import hashlib
import http.client
import ipaddress
import socket
import ssl
import time
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from defusedxml import ElementTree

# Exact preset URLs also work on networks with synthetic DNS (198.18.0.0/15).
# Keep normal TLS verification and no redirects. No arbitrary host/path exception.
PRESETS = (
    "https://www.federalreserve.gov/feeds/press_all.xml",
    "https://feeds.bbci.co.uk/news/business/rss.xml",
)
LIMIT = 1024 * 1024


def check_url(url):
    u = urlsplit(url)
    if (
        len(url) > 1024
        or u.scheme != "https"
        or not u.hostname
        or u.username is not None
        or u.port not in (443, None)
        or u.fragment
        or "%" in u.netloc
        or "\\" in url
        or not url.isascii()
        or any(ord(x) <= 32 for x in url)
        or u.hostname.rstrip(".").endswith((".local", "localhost"))
    ):
        raise ValueError("仅支持公开 HTTPS 订阅地址，请勿填入密钥")
    try:
        ip = ipaddress.ip_address(u.hostname)
    except ValueError:
        return u
    if not public(ip):
        raise ValueError("不支持内网地址")
    return u


def public(ip):
    return (
        ip.is_global
        and not ip.is_multicast
        and not ip.is_reserved
        and not getattr(ip, "ipv4_mapped", None)
        and not getattr(ip, "sixtofour", None)
        and not getattr(ip, "teredo", None)
    )


def read(url):
    u = check_url(url)
    addresses = [
        ipaddress.ip_address(x[4][0])
        for x in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
    ]

    def allowed(ip):
        return public(ip) or (
            url in PRESETS and ip in ipaddress.ip_network("198.18.0.0/15")
        )

    if not addresses or not all(map(allowed, addresses)):
        raise ValueError("非公网来源")
    ip = min(addresses, key=lambda addr: addr.version)
    ctx = ssl.create_default_context()
    conn = http.client.HTTPSConnection(u.hostname, timeout=6, context=ctx)
    # Pin the validated address but verify the TLS name against the original host.
    with socket.create_connection((str(ip), 443), timeout=6) as sock:
        conn.sock = ctx.wrap_socket(sock, server_hostname=u.hostname)
        try:
            conn.request(
                "GET",
                (u.path or "/") + ("?" + u.query if u.query else ""),
                headers={
                    "User-Agent": "TickerLight/1.0",
                    "Accept-Encoding": "identity",
                },
            )
            resp = conn.getresponse()
            if (
                resp.status != 200
                or resp.getheader("Content-Encoding", "identity") != "identity"
            ):
                raise ValueError("订阅源未直接返回 XML")
            return parse(resp.read(LIMIT + 1), time.time())
        finally:
            conn.close()


def parse(data, now):
    if len(data) > LIMIT:
        raise ValueError("订阅源超过 1 MiB")
    root = ElementTree.fromstring(data, forbid_dtd=True)
    if root.tag.split("}")[-1] not in ("rss", "feed", "RDF"):
        raise ValueError("需要 RSS 或 Atom")
    result = {}
    for entry in root.iter():
        if entry.tag.split("}")[-1] not in ("item", "entry"):
            continue
        fields = {}
        for e in entry:
            key = e.tag.split("}")[-1]
            if key == "link" and e.get("rel", "alternate") != "alternate":
                continue
            fields[key] = (e.get("href") or e.text or "").strip()
        try:
            title, link = fields["title"][:180], fields["link"]
            check_url(link)
            raw = (
                fields.get("pubDate")
                or fields.get("published")
                or fields.get("updated", "")
            )
            try:
                dt = datetime.fromisoformat(raw)
            except ValueError:
                dt = parsedate_to_datetime(raw)
            if not title or not dt.tzinfo or not 0 <= now - dt.timestamp() < 86400:
                continue
            uid = fields.get("guid") or fields.get("id") or link
            result[hashlib.sha256(uid.encode()).hexdigest()] = (
                title,
                link,
                dt.timestamp(),
            )
        except (TypeError, ValueError, KeyError, OverflowError):
            continue
        if len(result) >= 100:
            break
    return result

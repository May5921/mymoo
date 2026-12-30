"""Bounded client for the isolated, socket-activated Obscura worker."""
import os
import socket
import stat
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

SLOTS = BoundedSemaphore(3)
LIMIT = 2 * 1024 * 1024


def ready():
    try:
        return stat.S_ISSOCK(os.stat(os.environ["MAY_OBSCURA_SOCKET"]).st_mode)
    except (KeyError, OSError, ValueError):
        return False


def read(url):
    from .research import public_url
    if not url or public_url(url) != url or not ready() or not SLOTS.acquire(False):
        return None
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(16)
            client.connect(os.environ["MAY_OBSCURA_SOCKET"])
            client.sendall(url.encode() + b"\n")
            client.shutdown(socket.SHUT_WR)
            with client.makefile("rb") as stream:
                raw = stream.read(LIMIT + 1)
        if not raw or len(raw) > LIMIT:
            return None
        from .mio_reader import parse_article
        data = parse_article(url, raw)
        if data.get("mode") == "extracted":
            return dict(data, provider="Obscura")
        if data.get("reason") == "原文包含访问限制":
            return data
    except (OSError, ValueError, ImportError, RuntimeError):
        return None
    finally:
        SLOTS.release()


def batch(urls):
    if not urls or not ready():
        return {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        return {url: page for url, page in zip(urls, pool.map(read, urls)) if page}

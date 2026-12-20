"""LAN discovery (UDP broadcast, stdlib only). Only SUGGESTS peers on the pairing page; a URL always works.

Responder:  ``python manage.py sync_listen``  (answers DISCOVER with this device's id/name/url)
Scanner:    ``scan()`` broadcasts DISCOVER and collects replies for ~1 s.
"""
from __future__ import annotations

import json
import socket
import time

from django.conf import settings

PORT = 47017
MAGIC = "todo-sync-discover/1"


def local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))   # no packet is sent; just picks the outbound interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def own_url(port: int | None = None) -> str:
    port = port or getattr(settings, "SYNC_HTTP_PORT", 8000)
    return getattr(settings, "SYNC_PUBLIC_URL", "") or f"http://{local_ip()}:{port}"


def scan(timeout: float = 1.0, *, target: str = "255.255.255.255", port: int = PORT,
         skip_device: str = "") -> list[dict]:
    found: dict[str, dict] = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(0.2)
        s.sendto(json.dumps({"magic": MAGIC}).encode(), (target, port))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                data, _ = s.recvfrom(2048)
                msg = json.loads(data)
            except (TimeoutError, OSError, ValueError):
                continue
            if msg.get("magic") == MAGIC + "-reply" and msg.get("device_id") != skip_device:
                found[msg["device_id"]] = {k: msg.get(k, "") for k in ("device_id", "name", "url")}
    except OSError:
        pass
    finally:
        s.close()
    return list(found.values())


def serve(device_id: str, name: str, url: str, *, port: int = PORT, stop=lambda: False,
          bind: str = "") -> None:
    """Blocking responder loop (run in a thread or via the management command)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((bind, port))
    s.settimeout(0.3)
    reply = json.dumps({"magic": MAGIC + "-reply", "device_id": device_id, "name": name, "url": url}).encode()
    try:
        while not stop():
            try:
                data, addr = s.recvfrom(2048)
            except TimeoutError:
                continue
            try:
                if json.loads(data).get("magic") == MAGIC:
                    s.sendto(reply, addr)
            except ValueError:
                continue
    finally:
        s.close()

"""HTTP client side. Tests inject any object with the same ``request`` signature."""
from __future__ import annotations

import json
from dataclasses import dataclass

import requests

from .auth import signed_headers
from .models import Device, Peer

TIMEOUT = (3, 20)   # connect, read seconds: unreachable peers must fail fast


class SyncError(Exception):
    pass


@dataclass
class Reply:
    status_code: int
    body: bytes = b""
    headers: dict | None = None
    stream: object = None   # optional iterator of byte chunks (large downloads)

    def json(self):
        return json.loads(self.body or b"{}")

    def chunks(self):
        return self.stream if self.stream is not None else iter([self.body])


class HttpTransport:
    def __init__(self, peer: Peer):
        self.peer = peer
        self.me = str(Device.get().device_id)

    def request(self, method: str, path: str, body: bytes | None = None, headers: dict | None = None,
                stream: bool = False) -> Reply:
        data = body or b""
        signed = b"" if method == "PUT" else data      # PUT = streamed blob, verified by sha256
        hdrs = {**signed_headers(self.peer.shared_key, self.me, method, path, signed),
                "Content-Type": "application/json", **(headers or {})}
        try:
            r = requests.request(method, self.peer.base_url.rstrip("/") + path, data=data or None,
                                 headers=hdrs, timeout=TIMEOUT, stream=stream)
        except requests.RequestException as exc:
            raise SyncError(f"unreachable: {type(exc).__name__}") from exc
        if stream:
            return Reply(r.status_code, b"", dict(r.headers), r.iter_content(262144))
        return Reply(r.status_code, r.content, dict(r.headers))

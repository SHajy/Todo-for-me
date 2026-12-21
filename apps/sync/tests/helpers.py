"""Simulate several devices inside one test database by swapping the whole synced dataset in and out."""
from __future__ import annotations

import datetime as dt

from django.apps import apps
from django.core import serializers
from django.core.serializers.json import DjangoJSONEncoder

from apps.sync import apply as apply_mod
from apps.sync import tracking, wire
from apps.sync.models import Device

DUMP_APPS = {"meetings", "projects", "labels", "tasks", "filters", "notes", "reminders", "calendars", "sync"}


class _FullPrecision(DjangoJSONEncoder):
    """DjangoJSONEncoder truncates to milliseconds, which would fake local changes after a restore."""

    def default(self, o):
        if isinstance(o, dt.datetime):
            return o.isoformat()
        return super().default(o)


def _models(through=False):
    return [m for m in apps.get_models(include_auto_created=through) if m._meta.app_label in DUMP_APPS]


class FakeClock:
    """Every now() call moves forward 1 ms; ``freeze`` pins it (to force timestamp ties)."""

    def __init__(self):
        self.t = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
        self.frozen = False

    def now(self):
        if not self.frozen:
            self.t += dt.timedelta(milliseconds=1)
        return self.t

    def jump(self, seconds):
        self.t += dt.timedelta(seconds=seconds)


class Devices:
    def __init__(self, user):
        self.user = user
        self.dumps: dict[str, str] = {}
        self.active = None
        self.ids: dict[str, str] = {}

    def use(self, name: str) -> str:
        if self.active == name:
            return self.ids[name]
        if self.active:
            self.dumps[self.active] = serializers.serialize(
                "json", [o for m in _models() for o in m._base_manager.all()], cls=_FullPrecision)
        for m in _models(through=True):
            m._base_manager.all()._raw_delete("default")
        with tracking.applying():
            for item in serializers.deserialize("json", self.dumps.get(name, "[]")):
                item.save()
        self.active = name
        self.ids[name] = str(Device.get().device_id)
        return self.ids[name]

    def send(self, src: str, dst: str, *, since: int = 0, limit: int = 500):
        """Everything ``src`` has (after ``since``) is applied on ``dst``. Returns apply result."""
        self.use(dst)
        dst_id = self.ids[dst]
        self.use(src)
        batch = wire.export_changes(self.user, since, limit, exclude_source=dst_id)
        self.use(dst)
        return apply_mod.apply_batch(self.user, batch, self.ids[src])

    def sync(self, a: str, b: str):
        self.send(a, b)
        self.send(b, a)
        self.send(a, b)   # second pass lets echo-guarded clocks settle


def pair_devices(dev, host: str, guest: str):
    """Pairing flow (guest enters host's code). Returns (peer_on_guest, peer_on_host)."""
    from apps.sync import auth, services
    dev.use(host)
    code = auth.encode_code(auth.create_offer(dev.user), f"http://{host.lower()}.lan:8000")
    dev.use(guest)

    def post(url, body):
        dev.use(host)
        reply = auth.accept_pairing(body)
        dev.use(guest)
        return reply

    on_guest = services.join_pairing(dev.user, code, f"http://{guest.lower()}.lan:8000", post=post)
    dev.use(host)
    from apps.sync.models import Peer
    on_host = Peer.objects.get()
    dev.use(guest)
    return on_guest, on_host


class DeviceTransport:
    """Runs each request against ANOTHER simulated device through Django's test client."""

    def __init__(self, dev, me: str, remote: str, peer):
        self.dev, self.me, self.remote, self.peer = dev, me, remote, peer

    def request(self, method, path, body=None, headers=None, stream=False):
        from django.test import Client

        from apps.sync.auth import signed_headers
        from apps.sync.transport import Reply
        data = body or b""
        hdrs = signed_headers(self.peer.shared_key, self.dev.ids[self.me], method, path,
                              b"" if method == "PUT" else data)
        hdrs.update(headers or {})
        meta = {"HTTP_" + k.upper().replace("-", "_"): v for k, v in hdrs.items()}
        self.dev.use(self.remote)
        try:
            resp = Client().generic(method, path, data=data, content_type="application/octet-stream"
                                    if method == "PUT" else "application/json", **meta)
            payload = b"".join(resp.streaming_content) if resp.streaming else resp.content
        finally:
            self.dev.use(self.me)
        return Reply(resp.status_code, payload, dict(resp.items()))

import pytest

from apps.sync import clock

from .helpers import Devices, FakeClock


@pytest.fixture
def clk(monkeypatch):
    c = FakeClock()
    monkeypatch.setattr(clock, "now", c.now)
    return c


@pytest.fixture
def dev(user, clk):
    d = Devices(user)
    d.use("A")
    return d

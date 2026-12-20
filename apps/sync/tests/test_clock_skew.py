from unittest import mock

import pytest

from apps.sync import services
from apps.sync.models import Peer


@pytest.mark.django_db
def test_skew_recorded(user):
    peer = Peer.objects.create(user=user, name="P", base_url="http://x", device_id="11111111-1111-1111-1111-111111111111",  # noqa: E501
                               shared_key="00")
    resp = mock.Mock()
    resp.json.return_value = {"now": __import__("time").time() + 300}
    with mock.patch("apps.sync.services.requests.get", return_value=resp):
        services._measure_skew(peer)
    peer.refresh_from_db()
    assert 295 <= peer.clock_skew_s <= 305

"""Web push: endpoint allowlist (SSRF), minimal payloads, preferences, cleanup and abuse cases."""

import base64
import io
import json
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.messaging.models import Conversation, Message
from apps.notifications.services import notify
from apps.push import sender, vapid
from apps.push.models import PushSubscription
from apps.push.validators import validate_endpoint

pytestmark = pytest.mark.django_db
User = get_user_model()
FCM = "https://fcm.googleapis.com/fcm/send/abc123"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_keys():
    key = ec.generate_private_key(ec.SECP256R1())
    point = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return {"p256dh": b64(point), "auth": b64(b"0123456789abcdef")}


@pytest.fixture(autouse=True)
def vapid_keys(settings):
    private, public = vapid.generate_keys()
    settings.VAPID_PRIVATE_KEY = private
    settings.VAPID_PUBLIC_KEY = public
    settings.VAPID_SUBJECT = "mailto:ops@example.test"
    vapid.reset_cache()
    yield
    vapid.reset_cache()


@pytest.fixture
def alice():
    return User.objects.create_user(username="alice", email="a@example.test", password="x")


@pytest.fixture
def bob():
    return User.objects.create_user(username="bob", email="b@example.test", password="x")


def client(user=None):
    api = APIClient()
    if user:
        api.force_authenticate(user)
    return api


def subscribe(user, endpoint=FCM, keys=None):
    return client(user).post(
        "/api/v1/push/subscriptions/",
        {"endpoint": endpoint, "keys": keys or make_keys()},
        format="json",
    )


@pytest.fixture
def sent(monkeypatch):
    """Capture what would reach the push service; `.outcome` can be set to an exception/status."""
    calls = SimpleNamespace(items=[], outcome=None)

    def fake(subscription_info, data=None, **kwargs):
        calls.items.append({"info": subscription_info, "data": data, **kwargs})
        if calls.outcome is not None:
            raise calls.outcome
        return SimpleNamespace(status_code=201)

    monkeypatch.setattr(sender, "webpush", fake)
    return calls


# ── endpoint allowlist ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",  # not https
        "https://fcm.googleapis.com.evil.com/x",  # suffix trick
        "https://fcm.googleapis.com@evil.com/x",  # userinfo trick
        "https://169.254.169.254/latest/meta-data",
    ],
)
def test_other_endpoints_are_rejected(endpoint):
    with pytest.raises(ValueError):
        validate_endpoint(endpoint)


# ── subscription API ──────────────────────────────────────────────────────────


def test_unsubscribe_removes_only_your_own(alice, bob):
    subscribe(alice)
    api = client(bob)
    api.delete("/api/v1/push/subscriptions/", {"endpoint": FCM}, format="json")
    assert PushSubscription.objects.filter(user=alice).exists()
    client(alice).delete("/api/v1/push/subscriptions/", {"endpoint": FCM}, format="json")
    assert not PushSubscription.objects.exists()


# ── preferences ───────────────────────────────────────────────────────────────


def test_preferences_default_to_everything_on_and_can_be_changed(alice):
    api = client(alice)
    first = api.get("/api/v1/push/preferences/").data
    assert first["enabled"] is True and all(first["types"].values())
    resp = api.put(
        "/api/v1/push/preferences/",
        {"enabled": True, "types": {"messages": False}},
        format="json",
    )
    assert resp.status_code == 200 and resp.data["types"]["messages"] is False
    assert resp.data["types"]["replies"] is True
    assert (
        api.put("/api/v1/push/preferences/", {"types": {"bogus": True}}, format="json").status_code
        == 400
    )


# ── sending ───────────────────────────────────────────────────────────────────


def dm(alice, bob, text="my private text"):
    a, b = sorted((alice, bob), key=lambda u: u.id)
    conv = Conversation.objects.create(participant_a=a, participant_b=b)
    return Message.objects.create(conversation=conv, sender=alice, body=text)


def test_dm_push_is_generic_and_carries_no_message_text(
    alice, bob, sent, django_capture_on_commit_callbacks
):
    subscribe(bob)
    message = dm(alice, bob, "meet me at the secret place")
    with django_capture_on_commit_callbacks(execute=True):
        notify(bob, actor=alice, verb="dm", target=message)
    assert len(sent.items) == 1
    raw = sent.items[0]["data"]
    assert json.loads(raw) == {"type": "dm", "url": "/messages", "tag": "dm"}
    for leak in ("secret", "alice", "meet me"):
        assert leak not in raw
    assert sent.items[0]["vapid_claims"]["sub"] == "mailto:ops@example.test"
    assert sent.items[0]["info"]["endpoint"] == FCM


def test_the_real_request_is_vapid_signed_and_never_follows_redirects(
    alice, bob, monkeypatch, django_capture_on_commit_callbacks
):
    subscribe(bob)
    seen = {}

    def fake_post(self, url, **kwargs):
        seen.update(url=url, kwargs=kwargs, session=type(self))
        return SimpleNamespace(status_code=201, text="", headers={})

    import requests

    monkeypatch.setattr(requests.Session, "post", fake_post)
    with django_capture_on_commit_callbacks(execute=True):
        notify(bob, actor=alice, verb="follow")
    assert seen["url"] == FCM
    assert seen["kwargs"]["headers"]["authorization"].startswith("vapid ")
    assert seen["kwargs"]["timeout"] == sender.SEND_TIMEOUT
    assert seen["session"] is sender.NoRedirectSession

    # The session itself refuses redirects whatever the caller asks for.
    captured = {}

    def fake_request(self, method, url, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(requests.Session, "request", fake_request)
    sender.NoRedirectSession().request("POST", FCM, allow_redirects=True)
    assert captured["allow_redirects"] is False


# ── cleanup on session revocation ─────────────────────────────────────────────


def test_password_change_removes_every_subscription(alice):
    subscribe(alice)
    resp = client(alice).post(
        "/api/v1/users/me/password/",
        {"current_password": "x", "new_password": "BrandNewPass789!"},
        format="json",
    )
    assert resp.status_code == 200, resp.data
    assert not PushSubscription.objects.exists()


# ── operator tooling ──────────────────────────────────────────────────────────


def test_generate_vapid_keys_prints_a_working_pair(settings):
    out = io.StringIO()
    call_command("generate_vapid_keys", stdout=out)
    lines = dict(line.split("=", 1) for line in out.getvalue().splitlines() if "=" in line)
    settings.VAPID_PRIVATE_KEY = lines["VAPID_PRIVATE_KEY"]
    settings.VAPID_PUBLIC_KEY = lines["VAPID_PUBLIC_KEY"]
    vapid.reset_cache()
    assert vapid.push_enabled() is True


# ── subscriptions follow their login session ─────────────────────────────────

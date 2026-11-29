import pytest
from channels.layers import get_channel_layer
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.messaging.models import Conversation, Message
from apps.notifications.models import Notification
from apps.realtime.groups import user_group
from apps.social.models import Block

User = get_user_model()
PW = "Old-Pass-123!"


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password=PW)


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", email="b@x.com", password=PW)


@pytest.fixture
def conv(alice, bob):
    a, b = sorted((alice, bob), key=lambda u: u.id)
    return Conversation.objects.create(participant_a=a, participant_b=b)


@pytest.fixture
def sent(monkeypatch):
    """Record what reaches the channel layer instead of delivering it."""
    calls = []
    layer = get_channel_layer()

    async def record(group, message):
        calls.append((group, message))

    monkeypatch.setattr(layer, "group_send", record)
    return calls


@pytest.fixture
def commit(django_capture_on_commit_callbacks):
    def run():
        return django_capture_on_commit_callbacks(execute=True)

    return run


def as_user(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def ev(user, payload):
    return (user_group(user.pk), {"type": "realtime.event", "event": payload})


def revoked(user):
    return (user_group(user.pk), {"type": "session.revoked"})


# ─── publish helpers ─────────────────────────────────────


# ─── notifications ───────────────────────────────────────


@pytest.mark.django_db
def test_marking_notifications_read_publishes_unread_changed(alice, bob, sent, commit):
    first = Notification.objects.create(recipient=bob, actor=alice, verb="follow")
    Notification.objects.create(recipient=bob, actor=alice, verb="follow")
    api = as_user(bob)
    read = reverse("api_v1:notifications:notification-read", args=[first.pk])
    mark_all = reverse("api_v1:notifications:notification-mark-all-read")
    with commit():
        assert api.post(read).status_code == 200
        assert api.post(read).status_code == 200  # already read: nothing changes
        assert api.post(mark_all).status_code == 200
        assert api.post(mark_all).status_code == 200  # nothing left to mark
    assert sent == [ev(bob, {"type": "unread.changed"})] * 2


# ─── messaging ───────────────────────────────────────────


@pytest.mark.django_db
def test_read_receipt_is_not_sent_across_a_block(alice, bob, conv, sent, commit):
    Message.objects.create(conversation=conv, sender=alice, body="hi")
    Block.objects.create(blocker=bob, blocked=alice)
    url = reverse("api_v1:messaging:conversation-read", args=[conv.pk])
    with commit():
        assert as_user(bob).post(url).status_code == 200
    assert sent == [ev(bob, {"type": "message.read", "conversation_id": conv.pk})]


# ─── session revocation ──────────────────────────────────


def logged_in(user):
    client = APIClient()
    response = client.post(
        reverse("api_v1:auth:auth-login"),
        {"username": user.username, "password": PW},
        format="json",
    )
    assert response.status_code == 200
    return client


@pytest.mark.django_db
def test_logout_revokes_sockets(alice, sent, commit):
    client = logged_in(alice)
    with commit():
        assert client.post(reverse("api_v1:auth:auth-logout")).status_code == 204
    assert sent == [revoked(alice)]
    # Durable too: a socket that missed the event fails its next check.
    assert User.objects.get(pk=alice.pk).realtime_generation == alice.realtime_generation + 1

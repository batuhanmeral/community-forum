import asyncio

import pytest
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.contrib.auth import get_user_model

from apps.realtime.consumers import AUTH_FAILED, SESSION_REVOKED
from apps.realtime.groups import user_group
from apps.realtime.tests.communicator import WebsocketClient
from apps.realtime.tickets import issue_ticket

User = get_user_model()
STREAM = "/ws/v1/stream/"

# The consumer reaches the DB from a worker thread, which needs committed rows.
pytestmark = pytest.mark.django_db(transaction=True)


def run(coro_fn):
    return async_to_sync(coro_fn)()


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="x")


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", email="b@x.com", password="x")


def client():
    from config.asgi import application

    return WebsocketClient(application, STREAM)


async def authed(user):
    ws = client()
    connected, _ = await ws.connect()
    assert connected
    await ws.send_json({"type": "auth", "ticket": issue_ticket(user)})
    assert await ws.receive_json() == {"type": "ready"}
    return ws


async def send_to(user, message):
    await get_channel_layer().group_send(user_group(user.pk), message)


def event(payload):
    return {"type": "realtime.event", "event": payload}


def test_reused_ticket_is_rejected(alice):
    ticket = issue_ticket(alice)

    async def scenario():
        first = client()
        await first.connect()
        await first.send_json({"type": "auth", "ticket": ticket})
        assert await first.receive_json() == {"type": "ready"}
        second = client()
        await second.connect()
        await second.send_json({"type": "auth", "ticket": ticket})
        code = await second.receive_close()
        await first.disconnect()
        return code

    assert run(scenario) == AUTH_FAILED


def test_user_only_receives_own_events(alice, bob):
    async def scenario():
        ws = await authed(alice)
        # Clients cannot pick their groups; unknown requests are ignored.
        await ws.send_json({"type": "subscribe", "group": user_group(bob.pk)})
        await send_to(bob, event({"type": "notification.created"}))
        nothing = await ws.receive_nothing(timeout=0.2)
        await ws.disconnect()
        return nothing

    assert run(scenario) is True


def test_server_revalidates_password_change_without_pings(alice, settings):
    settings.REALTIME_REVALIDATE_INTERVAL = 0.05

    async def scenario():
        ws = await authed(alice)
        # The client never pings: the server's own timer must notice.
        await asyncio.to_thread(change_password, alice.pk)
        return await ws.receive_close(timeout=2)

    assert run(scenario) == SESSION_REVOKED


def test_events_are_not_forwarded_after_deactivation(alice):
    """Checked before every event, not only on the (slow) timer."""

    async def scenario():
        ws = await authed(alice)
        await asyncio.to_thread(lambda: User.objects.filter(pk=alice.pk).update(is_active=False))
        await send_to(alice, event({"type": "notification.created"}))
        return await ws.receive_output(1)

    output = run(scenario)
    assert output["type"] == "websocket.close"
    assert output["code"] == SESSION_REVOKED


def change_password(user_id):
    user = User.objects.get(pk=user_id)
    user.set_password("another-password")
    # Bypass any publish hook: the socket must not depend on the revocation event.
    User.objects.filter(pk=user.pk).update(password=user.password)


def test_ticket_from_before_a_password_change_is_rejected(alice):
    ticket = issue_ticket(alice)
    change_password(alice.pk)

    async def scenario():
        ws = client()
        await ws.connect()
        await ws.send_json({"type": "auth", "ticket": ticket})
        code = await ws.receive_close()
        return code, get_channel_layer().groups.get(user_group(alice.pk), {})

    assert run(scenario) == (AUTH_FAILED, {})

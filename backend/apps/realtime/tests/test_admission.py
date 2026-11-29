import pytest
from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model

from apps.realtime.consumers import TOO_MANY_CONNECTIONS
from apps.realtime.tests.test_consumer import authed, client
from apps.realtime.tickets import issue_ticket

User = get_user_model()

pytestmark = pytest.mark.django_db(transaction=True)


def run(coro_fn):
    return async_to_sync(coro_fn)()


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="x")


async def try_auth(user):
    """Open and authenticate a socket; ("ready", ws) or ("closed", code)."""
    ws = client()
    connected, code = await ws.connect()
    if not connected:
        return "refused", code
    await ws.send_json({"type": "auth", "ticket": issue_ticket(user)})
    output = await ws.receive_output(1)
    if output["type"] == "websocket.close":
        return "closed", output["code"]
    return "ready", ws


# ─── Unauthenticated sockets ─────────────────────────────


# ─── Per-user limit ──────────────────────────────────────


def test_per_user_connection_limit(alice, settings):
    settings.REALTIME_MAX_SOCKETS_PER_USER = 2

    async def scenario():
        one = await authed(alice)
        two = await authed(alice)
        state, code = await try_auth(alice)
        await one.disconnect()  # releases its slot
        state_after, three = await try_auth(alice)
        await two.disconnect()
        await three.disconnect()
        return state, code, state_after

    assert run(scenario) == ("closed", TOO_MANY_CONNECTIONS, "ready")

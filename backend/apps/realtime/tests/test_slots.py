"""Per-user connection slots, against both stores: in-process (no Redis) and Redis.

The Redis variant needs REALTIME_TEST_REDIS_URL (CI provides one); it is skipped without it.
"""

import itertools
import os

import pytest
from asgiref.sync import async_to_sync

from apps.realtime import admission

REDIS_URL = os.environ.get("REALTIME_TEST_REDIS_URL", "")
_user_ids = itertools.count(900_000)


def run(coro_fn):
    return async_to_sync(coro_fn)()


@pytest.fixture(params=["memory", "redis"])
def store(request, settings):
    if request.param == "redis":
        if not REDIS_URL:
            pytest.skip("REALTIME_TEST_REDIS_URL is not set")
        settings.REALTIME_SLOT_REDIS_URL = REDIS_URL
    else:
        settings.REALTIME_SLOT_REDIS_URL = ""
    yield request.param
    if request.param == "redis":
        import redis

        client = redis.Redis.from_url(REDIS_URL)
        keys = list(client.scan_iter(f"{admission.SLOT_PREFIX}*"))
        if keys:
            client.delete(*keys)
        client.close()


@pytest.fixture
def user_id():
    return next(_user_ids)


def test_redis_compare_and_act_is_one_atomic_command(store, user_id, monkeypatch):
    """Release and refresh never read and then write in two round trips."""
    if store != "redis":
        pytest.skip("Redis only")
    calls = []
    real_client = admission._redis_client

    class Spy:
        def __init__(self, client):
            self._client = client

        def __getattr__(self, name):
            calls.append(name)
            return getattr(self._client, name)

    monkeypatch.setattr(admission, "_redis_client", lambda: Spy(real_client()))

    async def scenario():
        key = await admission.acquire_slot(user_id, "owner")
        calls.clear()
        await admission.refresh_slot(key, "owner")
        refresh_calls = list(calls)
        calls.clear()
        await admission.release_slot(key, "owner")
        return refresh_calls, list(calls)

    assert run(scenario) == (["eval"], ["eval"])

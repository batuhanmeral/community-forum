import pytest
from asgiref.sync import async_to_sync

from apps.realtime.tests.communicator import WebsocketClient


# Channels consumers close stale DB connections on connect, so DB access must be allowed.
@pytest.mark.django_db(transaction=True)
def test_asgi_app_rejects_unknown_websocket_origin():
    from config.asgi import application

    async def probe():
        client = WebsocketClient(application, "/ws/v1/stream/", origin="https://evil.example")
        return await client.connect()

    assert async_to_sync(probe)()[0] is False


# Channels consumers close stale DB connections on connect, so DB access must be allowed.
@pytest.mark.django_db(transaction=True)
def test_asgi_app_rejects_websocket_without_origin():
    from config.asgi import application

    async def probe():
        return await WebsocketClient(application, "/ws/v1/stream/", origin=None).connect()

    assert async_to_sync(probe)()[0] is False

import pytest
from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from apps.realtime.tickets import aconsume_ticket, issue_ticket

User = get_user_model()
TICKET = reverse("api_v1:realtime:realtime-ticket")

consume = async_to_sync(aconsume_ticket)


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="x")


def test_ticket_is_stored_hashed(alice):
    ticket = issue_ticket(alice)
    # LocMemCache exposes its keys; the raw ticket must not be one of them (nor a value).
    assert not any(ticket in key for key in cache._cache)
    assert ticket not in [str(v) for v in cache._cache.values()]


def test_ticket_carries_the_access_token_expiry(alice):
    from rest_framework_simplejwt.tokens import AccessToken

    token = AccessToken.for_user(alice)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = client.post(TICKET)
    assert response.status_code == 201
    # The socket may live no longer than the token that bought its ticket.
    assert consume(response.data["ticket"]).expires_at == token["exp"]

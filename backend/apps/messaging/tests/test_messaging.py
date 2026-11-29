import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.messaging.models import Conversation

User = get_user_model()


def msgs_url(pk):
    return reverse("api_v1:messaging:conversation-messages", args=[pk])


def read_url(pk):
    return reverse("api_v1:messaging:conversation-read", args=[pk])


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="x")


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", email="b@x.com", password="x")


@pytest.fixture
def carol(db):
    return User.objects.create_user(username="carol", email="c@x.com", password="x")


@pytest.fixture
def conv(alice, bob):
    a, b = sorted((alice, bob), key=lambda u: u.id)
    return Conversation.objects.create(participant_a=a, participant_b=b)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "method, url",
    [
        pytest.param("get", msgs_url, id="message-list"),
        pytest.param("post", read_url, id="mark-read"),
    ],
)
def test_non_participant_gets_403(api, conv, carol, method, url):
    api.force_authenticate(carol)
    assert getattr(api, method)(url(conv.id)).status_code == 403

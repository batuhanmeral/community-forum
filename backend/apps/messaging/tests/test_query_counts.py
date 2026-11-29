import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.messaging.models import Conversation, Message

User = get_user_model()
CONVERSATIONS = reverse("api_v1:messaging:conversation-list")


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="x")


def _conv(u1, u2):
    a, b = sorted((u1, u2), key=lambda u: u.id)
    return Conversation.objects.create(participant_a=a, participant_b=b)


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def me():
    return _user("me")


@pytest.mark.django_db
def test_ten_conversations_within_four_queries(api, me, django_assert_max_num_queries):
    for i in range(10):
        other = _user(f"other{i}")
        conv = _conv(me, other)
        Message.objects.create(conversation=conv, sender=other, body="hi")
        Message.objects.create(conversation=conv, sender=me, body="yo")
    api.force_authenticate(me)
    with django_assert_max_num_queries(4):
        resp = api.get(CONVERSATIONS)
    assert len(resp.data["results"]) == 10

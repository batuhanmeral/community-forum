import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.social.models import Block, Follow

User = get_user_model()


def block_url(username):
    return reverse("api_v1:social:user-block", args=[username])


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="x")


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", email="b@x.com", password="x")


@pytest.mark.django_db
class TestBlockToggle:
    def test_block_severs_follows_both_ways(self, api, alice, bob):
        Follow.objects.create(follower=alice, followed=bob)
        Follow.objects.create(follower=bob, followed=alice)
        api.force_authenticate(alice)
        api.post(block_url("bob"))
        assert Follow.objects.count() == 0


@pytest.mark.django_db
class TestBlockEnforcement:
    def _start_conversation(self, api, username):
        return api.post(
            reverse("api_v1:messaging:conversation-list"),
            {"username": username},
            format="json",
        )

    def test_block_stops_messages_in_existing_conversation(self, api, alice, bob):
        api.force_authenticate(alice)
        conv_id = self._start_conversation(api, "bob").data["id"]
        Block.objects.create(blocker=alice, blocked=bob)
        api.force_authenticate(bob)
        resp = api.post(
            reverse("api_v1:messaging:conversation-messages", args=[conv_id]),
            {"body": "hi"},
            format="json",
        )
        assert resp.status_code == 403

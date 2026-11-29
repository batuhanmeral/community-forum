import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.posts.models import Post
from apps.votes.models import Vote

User = get_user_model()
VOTE_URL = reverse("api_v1:votes:vote")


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
def community(alice):
    return Community.objects.create(slug="python", name="Python", creator=alice)


@pytest.fixture
def post(alice, community):
    return Post.objects.create(author=alice, community=community, kind="text", title="t")


def _post_payload(target, value):
    return {
        "content_type": target.__class__.__name__.lower(),
        "object_id": target.id,
        "value": value,
    }


@pytest.mark.django_db
class TestVoteEndpoint:
    def test_upvote_creates(self, api, post, bob):
        api.force_authenticate(bob)
        resp = api.post(VOTE_URL, _post_payload(post, 1), format="json")
        assert resp.status_code == 201
        assert resp.data["user_vote"] == 1
        assert Vote.objects.count() == 1

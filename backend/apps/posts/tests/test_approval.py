import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.posts.models import Post

User = get_user_model()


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
def gated_community(alice):
    return Community.objects.create(
        slug="gated", name="Gated", creator=alice, requires_approval=True
    )


def list_url(slug):
    return reverse("api_v1:community-posts:community-posts", args=[slug])


@pytest.mark.django_db
class TestApprovalQueue:
    def test_post_in_gated_community_hidden_from_listing(self, api, bob, gated_community):
        Membership.objects.create(user=bob, community=gated_community)
        api.force_authenticate(bob)
        api.post(list_url("gated"), {"title": "hi", "kind": "text"}, format="json")
        # author hidden from public listing
        assert api.get(list_url("gated")).data["count"] == 0
        assert Post.objects.get().is_approved is False

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.posts.models import Post

User = get_user_model()
SEARCH = reverse("api_v1:search:search")


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def alice(db):
    return User.objects.create_user(
        username="alice", email="a@x.com", password="x", bio="loves python"
    )


@pytest.fixture
def community(alice):
    return Community.objects.create(
        slug="python", name="Python", creator=alice, description="Python language"
    )


@pytest.mark.django_db
class TestSearchUsers:
    def test_user_results_hide_email(self, api, alice):
        resp = api.get(SEARCH, {"q": "alice", "type": "user"})
        assert "email" not in resp.data["results"][0]


@pytest.mark.django_db
class TestSearchLeaks:
    def _ids(self, api, q="pythonic"):
        return [p["id"] for p in api.get(SEARCH, {"q": q, "type": "post"}).data["results"]]

    def test_unapproved_posts_hidden(self, api, alice, community):
        post = Post.objects.create(
            author=alice,
            community=community,
            kind="text",
            title="Pythonic pending",
            is_approved=False,
        )
        assert post.id not in self._ids(api)

    def test_nsfw_hidden_for_anonymous(self, api, alice, community):
        post = Post.objects.create(
            author=alice,
            community=community,
            kind="text",
            title="Pythonic nsfw",
            is_nsfw=True,
        )
        assert post.id not in self._ids(api)
        api.force_authenticate(alice)
        ids = [
            p["id"]
            for p in api.get(SEARCH, {"q": "pythonic", "type": "post", "nsfw": "show"}).data[
                "results"
            ]
        ]
        assert post.id in ids

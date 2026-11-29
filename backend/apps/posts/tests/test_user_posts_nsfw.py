import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.posts.models import Post

User = get_user_model()
USER_POSTS = reverse("api_v1:posts:user-posts", args=["author"])


@pytest.fixture
def author(db):
    return User.objects.create_user(username="author", email="a@x.com", password="x")


@pytest.fixture
def community(author):
    return Community.objects.create(slug="safe", name="Safe", creator=author)


@pytest.fixture
def posts(author, community):
    safe = Post.objects.create(author=author, community=community, title="safe")
    nsfw = Post.objects.create(author=author, community=community, title="nsfw", is_nsfw=True)
    return safe, nsfw


def _ids(resp):
    return {p["id"] for p in resp.data["results"]}


@pytest.mark.django_db
class TestUserPostsNsfw:
    def test_profile_hides_nsfw_posts_from_other_viewers(self, posts):
        safe, _ = posts
        assert _ids(APIClient().get(USER_POSTS)) == {safe.id}

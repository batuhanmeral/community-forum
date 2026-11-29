import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.posts.models import HiddenPost, Post

User = get_user_model()


@pytest.fixture
def cw(db):
    owner = User.objects.create_user(username="owner", email="o@example.com")
    viewer = User.objects.create_user(username="viewer", email="v@example.com")
    author = User.objects.create_user(username="author", email="a@example.com")
    py = Community.objects.create(slug="py", name="Py", creator=author)
    js = Community.objects.create(slug="js", name="Js", creator=author)
    rust = Community.objects.create(slug="rust", name="Rust", creator=author)
    posts = {
        slug: Post.objects.create(author=author, community=c, title=f"{slug} post", body="b")
        for slug, c in (("py", py), ("js", js), ("rust", rust))
    }
    return {
        "owner": owner,
        "viewer": viewer,
        "author": author,
        "py": py,
        "js": js,
        "rust": rust,
        "posts": posts,
    }


def client(user=None):
    api = APIClient()
    if user:
        api.force_authenticate(user)
    return api


def make_feed(user, **extra):
    payload = {"name": "My Feed", "communities": ["py", "js"], **extra}
    return client(user).post("/api/v1/users/me/feeds/", payload, format="json")


def feed_url(owner, slug, tail=""):
    return f"/api/v1/users/{owner.username}/feeds/{slug}/{tail}"


def ids(response):
    return [row["id"] for row in response.data["results"]]


@pytest.mark.django_db
class TestFeedVisibility:
    def test_private_feed_is_404_for_everyone_but_the_owner(self, cw):
        make_feed(cw["owner"])
        for tail in ("", "posts/"):
            url = feed_url(cw["owner"], "my-feed", tail)
            assert client(cw["owner"]).get(url).status_code == 200
            assert client(cw["viewer"]).get(url).status_code == 404
            assert client().get(url).status_code == 404
        # Same answer as a feed that does not exist, so existence cannot be probed.
        missing = client(cw["viewer"]).get(feed_url(cw["owner"], "nope"))
        hidden = client(cw["viewer"]).get(feed_url(cw["owner"], "my-feed"))
        assert missing.status_code == hidden.status_code == 404
        assert missing.data == hidden.data


@pytest.mark.django_db
class TestFeedPosts:
    def test_hidden_nsfw_held_and_deleted_posts_stay_out(self, cw):
        make_feed(cw["owner"], is_public=True)
        url = feed_url(cw["owner"], "my-feed", "posts/")
        HiddenPost.objects.create(user=cw["viewer"], post=cw["posts"]["py"])
        assert ids(client(cw["viewer"]).get(url)) == [cw["posts"]["js"].pk]
        # Hiding is per viewer.
        assert cw["posts"]["py"].pk in ids(client(cw["owner"]).get(url))
        Post.objects.filter(pk=cw["posts"]["js"].pk).update(is_nsfw=True)
        assert ids(client(cw["viewer"]).get(url)) == []
        User.objects.filter(pk=cw["viewer"].pk).update(show_nsfw=True)
        cw["viewer"].refresh_from_db()
        assert ids(client(cw["viewer"]).get(url)) == [cw["posts"]["js"].pk]
        Post.objects.filter(pk=cw["posts"]["js"].pk).update(is_approved=False)
        assert ids(client(cw["viewer"]).get(url)) == []
        Post.objects.filter(pk=cw["posts"]["js"].pk).update(
            is_approved=True, deleted_at=timezone.now()
        )
        assert ids(client(cw["viewer"]).get(url)) == []

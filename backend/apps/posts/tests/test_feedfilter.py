import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.posts.models import Post

User = get_user_model()


@pytest.fixture
def fw(db):
    owner = User.objects.create_user(username="owner", email="o@example.com")
    me = User.objects.create_user(username="me", email="me@example.com")
    other = User.objects.create_user(username="other", email="x@example.com")
    loud = Community.objects.create(slug="loud", name="Loud", creator=owner)
    calm = Community.objects.create(slug="calm", name="Calm", creator=owner)
    Membership.objects.create(user=me, community=loud, role="member")
    loud_post = Post.objects.create(author=owner, community=loud, title="Loud post", body="l")
    calm_post = Post.objects.create(author=owner, community=calm, title="Calm post", body="c")
    return {
        "owner": owner,
        "me": me,
        "other": other,
        "loud": loud,
        "calm": calm,
        "loud_post": loud_post,
        "calm_post": calm_post,
    }


def client(user=None):
    api = APIClient()
    if user:
        api.force_authenticate(user)
    return api


def exclude(user, community):
    return client(user).post(f"/api/v1/communities/{community.slug}/feed-exclusion/")


def ids(response):
    return [row["id"] for row in response.data["results"]]


@pytest.mark.django_db
class TestExcludedCommunitiesLeaveDiscoveryFeeds:
    def test_popular_and_all_drop_excluded_but_home_keeps_joined(self, fw):
        exclude(fw["me"], fw["loud"])
        exclude(fw["me"], fw["calm"])
        api = client(fw["me"])
        assert ids(api.get("/api/v1/feed/?scope=all")) == []
        # Home lists joined communities; excluding one does not touch it.
        assert ids(api.get("/api/v1/feed/")) == [fw["loud_post"].pk]

    def test_trending_posts_and_communities(self, fw):
        exclude(fw["me"], fw["calm"])
        api = client(fw["me"])
        posts = api.get("/api/v1/trending/posts/")
        assert fw["calm_post"].pk not in ids(posts)
        assert fw["loud_post"].pk in ids(posts)
        communities = api.get("/api/v1/trending/communities/")
        slugs = [row["slug"] for row in communities.data["results"]]
        assert "calm" not in slugs and "loud" in slugs
        # force_authenticate sends no Authorization header, so the page cache would be shared.
        cache.clear()
        anon = [
            row["slug"] for row in client().get("/api/v1/trending/communities/").data["results"]
        ]
        assert "calm" in anon

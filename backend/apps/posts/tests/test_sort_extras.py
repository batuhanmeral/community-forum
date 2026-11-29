from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.posts.models import Post
from apps.social.models import Follow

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
def community(alice):
    return Community.objects.create(slug="c", name="C", creator=alice)


FOLLOWING_FEED = reverse("api_v1:feed:feed-following")


@pytest.mark.django_db
class TestTimeWindowAnySort:
    @pytest.mark.parametrize("sort", ["hot"])
    @pytest.mark.parametrize("url", [FOLLOWING_FEED])
    def test_t_day_excludes_older_posts(self, api, alice, bob, community, url, sort):
        Follow.objects.create(follower=bob, followed=alice)
        api.force_authenticate(bob)
        fresh = Post.objects.create(author=alice, community=community, kind="text", title="fresh")
        stale = Post.objects.create(author=alice, community=community, kind="text", title="stale")
        Post.objects.filter(pk=stale.pk).update(created_at=timezone.now() - timedelta(days=3))
        params = {"sort": sort, "t": "day", "scope": "all"}
        ids = [p["id"] for p in api.get(url, params).data["results"]]
        assert fresh.id in ids
        assert stale.id not in ids

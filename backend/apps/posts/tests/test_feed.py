import pytest
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.posts.models import Post
from apps.votes.models import Vote

User = get_user_model()
FEED = reverse("api_v1:feed:feed")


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
def joined_community(bob):
    c = Community.objects.create(slug="py", name="Python", creator=bob)
    return c


@pytest.fixture
def other_community(carol):
    return Community.objects.create(slug="rust", name="Rust", creator=carol)


def _post(author, community, **kwargs):
    return Post.objects.create(
        author=author, community=community, kind="text", title=kwargs.pop("title", "t"), **kwargs
    )


@pytest.mark.django_db
class TestFeed:
    def test_authed_sees_only_joined_communities(
        self, api, alice, bob, carol, joined_community, other_community
    ):
        Membership.objects.create(user=alice, community=joined_community)
        mine = _post(bob, joined_community, title="in-feed")
        _post(carol, other_community, title="not-in-feed")
        api.force_authenticate(alice)
        resp = api.get(FEED)
        assert resp.status_code == 200
        ids = [p["id"] for p in resp.data["results"]]
        assert ids == [mine.id]


@pytest.mark.django_db
class TestFeedContent:
    def test_feed_query_count_is_constant(
        self, api, alice, bob, joined_community, django_assert_max_num_queries
    ):
        Membership.objects.create(user=alice, community=joined_community)
        for i in range(15):
            p = _post(bob, joined_community, title=f"p{i}")
            Vote.objects.create(
                user=bob,
                content_type=ContentType.objects.get_for_model(Post),
                object_id=p.id,
                value=1,
            )
        api.force_authenticate(alice)
        with django_assert_max_num_queries(12):
            resp = api.get(FEED)
        assert len(resp.data["results"]) == 15

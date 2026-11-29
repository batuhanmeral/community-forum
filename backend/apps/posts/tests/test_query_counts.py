import pytest
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.posts.models import Post
from apps.saves.models import SavedItem
from apps.votes.models import Vote

User = get_user_model()

POST_COUNT = 20
VOTERS_PER_POST = 50
SAVERS_PER_POST = 10

FEED = reverse("api_v1:feed:feed")


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def author(db):
    return User.objects.create_user(username="author", email="author@x.com", password="x")


@pytest.fixture
def viewer(db):
    return User.objects.create_user(username="viewer", email="viewer@x.com", password="x")


@pytest.fixture
def community(author, viewer):
    c = Community.objects.create(slug="py", name="Python", creator=author)
    Membership.objects.create(user=viewer, community=c)
    return c


@pytest.fixture
def posts(author, viewer, community):
    posts = [
        Post.objects.create(author=author, community=community, kind="text", title=f"widget {i}")
        for i in range(POST_COUNT)
    ]
    others = User.objects.bulk_create(
        [User(username=f"other{i}", email=f"other{i}@x.com") for i in range(VOTERS_PER_POST)]
    )
    ct = ContentType.objects.get_for_model(Post)
    Vote.objects.bulk_create(
        [
            Vote(user=other, content_type=ct, object_id=post.pk, value=1)
            for post in posts
            for other in others
        ]
    )
    SavedItem.objects.bulk_create(
        [
            SavedItem(user=other, content_type=ct, object_id=post.pk)
            for post in posts
            for other in others[:SAVERS_PER_POST]
        ]
    )
    Vote.objects.create(user=viewer, content_type=ct, object_id=posts[0].pk, value=1)
    Vote.objects.create(user=viewer, content_type=ct, object_id=posts[1].pk, value=-1)
    SavedItem.objects.create(user=viewer, content_type=ct, object_id=posts[2].pk)
    return posts


@pytest.fixture
def viewer_api(api, viewer):
    api.force_authenticate(viewer)
    return api


def test_other_users_votes_and_saves_are_not_the_viewers(viewer_api, posts):
    by_id = {p["id"]: p for p in viewer_api.get(FEED).data["results"]}
    votes = (
        by_id[posts[0].id]["user_vote"],
        by_id[posts[1].id]["user_vote"],
        by_id[posts[3].id]["user_vote"],
    )
    assert votes == (1, -1, None)
    assert by_id[posts[2].id]["is_saved"] is True
    assert by_id[posts[3].id]["is_saved"] is False


@pytest.fixture
def moderator(community):
    mod = User.objects.create_user(username="mod", email="mod@x.com", password="x")
    Membership.objects.create(user=mod, community=community, role="moderator")
    return mod

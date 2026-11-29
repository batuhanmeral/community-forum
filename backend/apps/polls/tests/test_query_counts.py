from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.polls.models import Poll, PollOption, PollVote
from apps.posts.models import Post

User = get_user_model()

FEED = reverse("api_v1:feed:feed")
OPTION_VOTES = [2, 1, 1, 0, 0]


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
def voters(db):
    return [
        User.objects.create_user(username=f"voter{i}", email=f"voter{i}@x.com", password="x")
        for i in range(4)
    ]


@pytest.fixture
def community(author, viewer):
    c = Community.objects.create(slug="py", name="Python", creator=author)
    Membership.objects.create(user=viewer, community=c)
    return c


@pytest.fixture
def make_poll(author, community):
    def _make(title="poll"):
        post = Post.objects.create(author=author, community=community, kind="poll", title=title)
        poll = Poll.objects.create(post=post, closes_at=timezone.now() + timedelta(days=1))
        options = [PollOption.objects.create(poll=poll, text=f"opt{i}", order=i) for i in range(5)]
        return poll, options

    return _make


def cast(poll, options, users, per_option=OPTION_VOTES):
    """Distributes users over options following per_option counts."""
    it = iter(users)
    for option, count in zip(options, per_option, strict=True):
        for _ in range(count):
            PollVote.objects.create(poll=poll, option=option, user=next(it))


def test_feed_with_poll_posts_has_constant_queries(
    api, viewer, make_poll, voters, django_assert_max_num_queries
):
    for i in range(3):
        poll, options = make_poll(f"poll {i}")
        extra = [
            User.objects.create_user(username=f"f{i}_{n}", email=f"f{i}_{n}@x.com", password="x")
            for n in range(6)
        ]
        cast(poll, options, voters + extra, per_option=[4, 3, 2, 1, 0])
    api.force_authenticate(viewer)
    with django_assert_max_num_queries(12):
        resp = api.get(FEED)
    polls = [p["poll"] for p in resp.data["results"] if p["poll"]]
    assert len(polls) == 3 and polls[0]["total_votes"] == 10

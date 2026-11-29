from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.polls.models import Poll, PollOption, PollVote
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
def community(alice):
    return Community.objects.create(slug="py", name="Python", creator=alice)


def poll_vote_url(pk):
    return reverse("api_v1:polls:poll-vote", args=[pk])


@pytest.fixture
def open_poll(alice, community):
    post = Post.objects.create(author=alice, community=community, kind="poll", title="t")
    poll = Poll.objects.create(post=post, closes_at=timezone.now() + timedelta(days=1))
    opt_a = PollOption.objects.create(poll=poll, text="A", order=0)
    opt_b = PollOption.objects.create(poll=poll, text="B", order=1)
    return poll, opt_a, opt_b


@pytest.fixture
def closed_poll(alice, community):
    post = Post.objects.create(author=alice, community=community, kind="poll", title="closed")
    poll = Poll.objects.create(post=post, closes_at=timezone.now() - timedelta(hours=1))
    opt = PollOption.objects.create(poll=poll, text="A", order=0)
    return poll, opt


@pytest.mark.django_db
class TestPollVote:
    def test_vote_can_be_changed(self, api, bob, open_poll):
        poll, opt_a, opt_b = open_poll
        api.force_authenticate(bob)
        api.post(poll_vote_url(poll.id), {"option_id": opt_a.id}, format="json")
        resp = api.post(poll_vote_url(poll.id), {"option_id": opt_b.id}, format="json")
        assert resp.status_code == 200
        assert PollVote.objects.filter(poll=poll, user=bob).count() == 1
        assert PollVote.objects.get(poll=poll, user=bob).option_id == opt_b.id

    def test_option_must_belong_to_poll(self, api, bob, open_poll, closed_poll):
        poll, _, _ = open_poll
        _, stray_opt = closed_poll
        api.force_authenticate(bob)
        resp = api.post(poll_vote_url(poll.id), {"option_id": stray_opt.id}, format="json")
        assert resp.status_code == 400

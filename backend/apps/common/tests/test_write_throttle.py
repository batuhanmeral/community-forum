import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.communities.models import Community
from apps.posts.models import Post

User = get_user_model()


def follow_url(username):
    return reverse("api_v1:social:user-follow", args=[username])


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def tight_write(monkeypatch):
    monkeypatch.setattr(
        ScopedRateThrottle,
        "THROTTLE_RATES",
        {"auth": "100/min", "write": "2/min", "vote": "2/min"},
    )


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="StrongPass123!")


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", email="b@x.com", password="StrongPass123!")


@pytest.fixture
def post(alice):
    community = Community.objects.create(slug="py", name="Py", creator=alice)
    return Post.objects.create(author=alice, community=community, title="t")


@pytest.mark.django_db
class TestWriteThrottle:
    def test_follow_toggling_throttled(self, api, alice, bob, tight_write):
        api.force_authenticate(alice)
        statuses = [
            api.post(follow_url("bob")).status_code,
            api.delete(follow_url("bob")).status_code,
            api.post(follow_url("bob")).status_code,
        ]
        assert statuses[-1] == 429

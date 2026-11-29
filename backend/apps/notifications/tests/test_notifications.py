import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.notifications.models import Notification
from apps.posts.models import Post

User = get_user_model()
LIST = reverse("api_v1:notifications:notification-list")


def read_url(pk):
    return reverse("api_v1:notifications:notification-read", args=[pk])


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


@pytest.fixture
def post(alice, community):
    return Post.objects.create(author=alice, community=community, kind="text", title="t")


@pytest.mark.django_db
class TestInbox:
    def test_returns_only_my_notifications(self, api, alice, bob):
        Notification.objects.create(recipient=alice, actor=bob, verb="follow")
        Notification.objects.create(recipient=bob, actor=alice, verb="follow")
        api.force_authenticate(alice)
        resp = api.get(LIST)
        assert resp.data["count"] == 1
        assert resp.data["results"][0]["recipient"] == alice.id


@pytest.mark.django_db
class TestMarkRead:
    def test_mark_one_cannot_touch_others(self, api, alice, bob):
        n = Notification.objects.create(recipient=bob, actor=alice, verb="follow")
        api.force_authenticate(alice)
        assert api.post(read_url(n.id)).status_code == 404

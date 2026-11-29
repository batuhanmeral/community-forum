import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.notifications.models import Notification
from apps.posts.models import Post

User = get_user_model()


def _user(name, **extra):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="x", **extra)


def comments_url(pk):
    return reverse("api_v1:post-comments:post-comments", args=[pk])


def comment_url(pk):
    return reverse("api_v1:comments:comment-detail", args=[pk])


@pytest.fixture
def alice(db):
    return _user("alice")


@pytest.fixture
def post(alice):
    community = Community.objects.create(slug="py", name="Py", creator=alice)
    return Post.objects.create(author=alice, community=community, title="t")


@pytest.fixture
def api(alice):
    client = APIClient()
    client.force_authenticate(alice)
    return client


def _mentions_for(user):
    return Notification.objects.filter(recipient=user, verb="mention").count()


@pytest.mark.django_db
class TestMentionRules:
    def test_editing_does_not_renotify_existing_mentions(self, api, post):
        bob = _user("bob")
        comment_id = api.post(comments_url(post.id), {"body": "hi @bob"}, format="json").data["id"]
        api.patch(comment_url(comment_id), {"body": "hi @bob, edited"}, format="json")
        assert _mentions_for(bob) == 1

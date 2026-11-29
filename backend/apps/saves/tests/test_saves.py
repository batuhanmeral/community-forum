import pytest
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from rest_framework.test import APIClient

from apps.comments.models import Comment
from apps.communities.models import Community
from apps.posts.models import Post
from apps.saves.models import SavedItem

User = get_user_model()
SAVED = reverse("api_v1:saves:saved-list")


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


@pytest.fixture
def comment(alice, post):
    return Comment.objects.create(post=post, author=alice, body="hi")


def payload(target):
    return {"content_type": target.__class__.__name__.lower(), "object_id": target.id}


@pytest.mark.django_db
class TestSaveToggle:
    def test_save_again_toggles_off(self, api, bob, post):
        api.force_authenticate(bob)
        api.post(SAVED, payload(post), format="json")
        resp = api.post(SAVED, payload(post), format="json")
        assert resp.status_code == 200
        assert resp.data["is_saved"] is False
        assert SavedItem.objects.count() == 0


@pytest.mark.django_db
class TestSaveList:
    def test_lists_only_own(self, api, alice, bob, post, comment):
        SavedItem.objects.create(
            user=alice,
            content_type=ContentType.objects.get_for_model(Post),
            object_id=post.id,
        )
        SavedItem.objects.create(
            user=bob,
            content_type=ContentType.objects.get_for_model(Comment),
            object_id=comment.id,
        )
        api.force_authenticate(alice)
        resp = api.get(SAVED)
        assert resp.data["count"] == 1
        assert resp.data["results"][0]["target_type"] == "post"

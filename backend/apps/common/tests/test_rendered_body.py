import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.comments.models import Comment
from apps.communities.models import Community
from apps.posts.models import Post

User = get_user_model()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="x")


@pytest.fixture
def community(alice):
    return Community.objects.create(slug="py", name="Python", creator=alice)


@pytest.fixture
def post(alice, community):
    return Post.objects.create(
        author=alice, community=community, kind="text", title="t", body="**v1**"
    )


@pytest.fixture
def comment(alice, post):
    return Comment.objects.create(post=post, author=alice, body="**c1**")


@pytest.mark.django_db
class TestReadsUseStoredHtml:
    def test_deleted_comment_never_returns_stored_html(self, api, alice, post, comment):
        Comment.objects.filter(pk=comment.pk).update(deleted_at=timezone.now(), deleted_by=alice)
        resp = api.get(reverse("api_v1:post-comments:post-comments", args=[post.id]))
        assert resp.data["results"][0]["body_html"] == "<p>[deleted]</p>"

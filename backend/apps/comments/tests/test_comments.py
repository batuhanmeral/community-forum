import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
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
    return User.objects.create_user(username="alice", email="a@x.com", password="StrongPass123!")


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", email="b@x.com", password="StrongPass123!")


@pytest.fixture
def carol(db):
    return User.objects.create_user(username="carol", email="c@x.com", password="StrongPass123!")


@pytest.fixture
def community(alice):
    return Community.objects.create(slug="python", name="Python", creator=alice)


@pytest.fixture
def post(alice, community):
    return Post.objects.create(author=alice, community=community, kind="text", title="t")


def list_url(post_id):
    return reverse("api_v1:post-comments:post-comments", args=[post_id])


@pytest.mark.django_db
class TestCommentCRUD:
    def test_authed_creates_top_level_comment(self, api, post, bob):
        api.force_authenticate(bob)
        resp = api.post(list_url(post.id), {"body": "nice"}, format="json")
        assert resp.status_code == 201
        assert resp.data["author"] == bob.id
        assert resp.data["parent"] is None

    def test_parent_must_belong_to_post(self, api, post, bob, alice, community):
        other_post = Post.objects.create(author=alice, community=community, kind="text", title="o")
        foreign_parent = Comment.objects.create(post=other_post, author=alice, body="x")
        api.force_authenticate(bob)
        resp = api.post(
            list_url(post.id), {"body": "x", "parent": foreign_parent.id}, format="json"
        )
        assert resp.status_code == 400

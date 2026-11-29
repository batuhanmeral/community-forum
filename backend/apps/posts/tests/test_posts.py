import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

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
def community(alice):
    return Community.objects.create(slug="python", name="Python", creator=alice)


def list_url(slug):
    return reverse("api_v1:community-posts:community-posts", args=[slug])


def detail_url(pk):
    return reverse("api_v1:posts:post-detail", args=[pk])


def sticky_url(pk):
    return reverse("api_v1:posts:post-sticky", args=[pk])


@pytest.mark.django_db
class TestPostCreate:
    def test_non_member_cannot_create(self, api, community, bob):
        api.force_authenticate(bob)
        resp = api.post(list_url("python"), {"title": "hi", "kind": "text"}, format="json")
        assert resp.status_code == 403


@pytest.mark.django_db
class TestPostDetail:
    def test_non_author_cannot_update(self, api, community, alice, bob):
        post = Post.objects.create(author=alice, community=community, kind="text", title="t")
        api.force_authenticate(bob)
        resp = api.patch(detail_url(post.id), {"body": "y"}, format="json")
        assert resp.status_code == 403


@pytest.mark.django_db
class TestSticky:
    def test_mod_can_sticky_and_unsticky(self, api, community, alice):
        # alice is creator → admin Membership via signal
        post = Post.objects.create(author=alice, community=community, kind="text", title="t")
        api.force_authenticate(alice)
        resp = api.post(sticky_url(post.id))
        assert resp.status_code == 200
        post.refresh_from_db()
        assert post.is_pinned is True
        resp = api.delete(sticky_url(post.id))
        assert resp.status_code == 200
        post.refresh_from_db()
        assert post.is_pinned is False

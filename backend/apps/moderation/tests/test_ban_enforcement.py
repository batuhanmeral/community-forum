import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.posts.models import Post

User = get_user_model()


def comments_url(post_id):
    return reverse("api_v1:post-comments:post-comments", args=[post_id])


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def owner(db):
    return User.objects.create_user(username="owner", email="o@x.com", password="StrongPass123!")


@pytest.fixture
def banned(db):
    return User.objects.create_user(username="banned", email="b@x.com", password="StrongPass123!")


@pytest.fixture
def community(owner, banned):
    c = Community.objects.create(slug="py", name="Py", creator=owner)
    Membership.objects.create(user=banned, community=c, is_banned=True)
    return c


@pytest.fixture
def post(owner, community):
    return Post.objects.create(author=owner, community=community, title="t")


@pytest.mark.django_db
class TestBannedUserActions:
    def test_cannot_comment(self, api, banned, post):
        api.force_authenticate(banned)
        resp = api.post(comments_url(post.id), {"body": "hi"}, format="json")
        assert resp.status_code == 403

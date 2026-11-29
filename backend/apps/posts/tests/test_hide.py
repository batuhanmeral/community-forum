import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.posts.models import Post

User = get_user_model()


@pytest.fixture
def hw(db):
    owner = User.objects.create_user(username="owner", email="o@example.com")
    me = User.objects.create_user(username="me", email="me@example.com")
    other = User.objects.create_user(username="other", email="x@example.com")
    community = Community.objects.create(slug="c1", name="C1", creator=owner)
    Membership.objects.create(user=me, community=community, role="member")
    keep = Post.objects.create(author=owner, community=community, title="Keep", body="k")
    gone = Post.objects.create(author=owner, community=community, title="Gone", body="g")
    return {
        "owner": owner,
        "me": me,
        "other": other,
        "community": community,
        "keep": keep,
        "gone": gone,
    }


def client(user=None):
    api = APIClient()
    if user:
        api.force_authenticate(user)
    return api


def hide(user, post):
    return client(user).post(f"/api/v1/posts/{post.pk}/hide/")


def ids(response):
    return [row["id"] for row in response.data["results"]]


@pytest.mark.django_db
class TestHideEndpoints:
    def test_hidden_list_is_private_and_newest_first(self, hw):
        hide(hw["me"], hw["keep"])
        hide(hw["me"], hw["gone"])
        assert ids(client(hw["me"]).get("/api/v1/users/me/hidden/")) == [
            hw["gone"].pk,
            hw["keep"].pk,
        ]
        assert ids(client(hw["other"]).get("/api/v1/users/me/hidden/")) == []

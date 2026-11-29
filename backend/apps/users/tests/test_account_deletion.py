import json

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.comments.models import Comment
from apps.communities.models import Community, Membership
from apps.notifications.models import Notification
from apps.posts.models import Post
from apps.saves.models import SavedItem
from apps.social.models import Block, Follow
from apps.votes.models import Vote

User = get_user_model()

ME = reverse("api_v1:users:users-me")
EXPORT = reverse("api_v1:users:users-export")
LOGIN = reverse("api_v1:auth:auth-login")
PW = "StrongPass123!x"


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password=PW, bio="hi")


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", email="b@x.com", password=PW)


@pytest.fixture
def world(alice, bob):
    community = Community.objects.create(slug="py", name="Py", creator=alice)
    Membership.objects.get_or_create(user=bob, community=community)
    post = Post.objects.create(author=alice, community=community, title="mine", body="text")
    comment = Comment.objects.create(post=post, author=alice, body="reply")
    Follow.objects.create(follower=alice, followed=bob)
    Follow.objects.create(follower=bob, followed=alice)
    Block.objects.create(blocker=bob, blocked=alice)
    SavedItem.objects.create(user=alice, target=post)
    Vote.objects.create(user=alice, target=post, value=1)
    Notification.objects.create(recipient=alice, actor=bob, verb="follow")
    return {"community": community, "post": post, "comment": comment}


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.mark.django_db
class TestAccountDeletion:
    def test_erases_personal_data_and_keeps_content(self, alice, bob, world):
        alice.country = "TR"
        alice.save(update_fields=["country"])
        resp = _client(alice).delete(ME, {"password": PW}, format="json")
        assert resp.status_code == 204
        alice.refresh_from_db()
        assert alice.username == f"deleted-{alice.pk}"
        assert (alice.email, alice.bio, alice.country, alice.is_active) == ("", "", "", False)
        assert not alice.has_usable_password()
        assert not Follow.objects.filter(follower=alice).exists()
        assert not Follow.objects.filter(followed=alice).exists()
        assert not Block.objects.filter(blocked=alice).exists()
        assert not SavedItem.objects.filter(user=alice).exists()
        assert not Notification.objects.filter(recipient=alice).exists()
        assert not Membership.objects.filter(user=alice).exists()
        assert Post.objects.filter(pk=world["post"].pk).exists()
        assert Comment.objects.filter(pk=world["comment"].pk).exists()
        assert Vote.objects.filter(user=alice).count() == 1

    def test_old_credentials_and_tokens_stop_working(self, alice, world):
        login = APIClient().post(LOGIN, {"username": "alice", "password": PW}, format="json")
        access = login.data["access"]
        _client(alice).delete(ME, {"password": PW}, format="json")
        bearer = APIClient()
        bearer.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        assert bearer.get(ME).status_code == 401
        relogin = APIClient().post(LOGIN, {"username": "alice", "password": PW}, format="json")
        assert relogin.status_code == 401


@pytest.mark.django_db
class TestAccountExport:
    def test_holds_no_one_elses_private_data(self, alice, bob, world):
        data = json.loads(_client(alice).get(EXPORT).content)
        assert "b@x.com" not in json.dumps(data)


@pytest.mark.django_db
def test_stale_profile_update_cannot_restore_an_old_password(alice):
    stale = User.objects.get(pk=alice.pk)
    fresh = User.objects.get(pk=alice.pk)
    fresh.set_password("NewStrongPass456!y")
    fresh.save(update_fields=["password"])
    client = APIClient()
    # The user object authenticated before the password change, as a slow request would hold it.
    client.force_authenticate(stale)
    assert client.patch(ME, {"bio": "later"}, format="json").status_code == 200
    alice.refresh_from_db()
    assert alice.check_password("NewStrongPass456!y")
    assert alice.bio == "later"

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership

User = get_user_model()


def log_url(slug):
    return reverse("api_v1:moderation:community-mod-log", args=[slug])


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
def member(community, bob):
    Membership.objects.create(user=bob, community=community, role=Membership.Role.MEMBER)
    return bob


@pytest.mark.django_db
class TestModLog:
    def test_log_endpoint_mod_only(self, api, community, alice, member):
        api.force_authenticate(member)
        assert api.get(log_url("py")).status_code == 403
        api.force_authenticate(alice)
        resp = api.get(log_url("py"))
        assert resp.status_code == 200

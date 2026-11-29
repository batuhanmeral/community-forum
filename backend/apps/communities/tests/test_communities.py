import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership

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


def detail(slug):
    return reverse("api_v1:communities:community-detail", args=[slug])


def membership_url(slug):
    return reverse("api_v1:communities:community-membership", args=[slug])


@pytest.mark.django_db
class TestCommunityCRUD:
    @pytest.mark.parametrize(
        "role",
        [
            pytest.param(None, id="non-member"),
            pytest.param(Membership.Role.MODERATOR, id="moderator"),
        ],
    )
    def test_non_admin_cannot_update(self, api, community, bob, role):
        if role is not None:
            Membership.objects.create(user=bob, community=community, role=role)
        api.force_authenticate(bob)
        resp = api.patch(detail("python"), {"description": "x"}, format="json")
        assert resp.status_code == 403

    def test_admin_member_cannot_delete(self, api, community, bob):
        Membership.objects.create(user=bob, community=community, role=Membership.Role.ADMIN)
        api.force_authenticate(bob)
        resp = api.delete(detail("python"))
        assert resp.status_code == 403


@pytest.mark.django_db
class TestMembership:
    def test_leave_removes_membership(self, api, community, bob):
        api.force_authenticate(bob)
        api.post(membership_url("python"))
        resp = api.delete(membership_url("python"))
        assert resp.status_code == 204
        assert not Membership.objects.filter(user=bob, community=community).exists()

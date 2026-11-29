import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership

User = get_user_model()


def ban_url(slug, username):
    return reverse("api_v1:moderation:community-mod-ban", args=[slug, username])


def role_url(slug, username):
    return reverse("api_v1:moderation:community-mod-member", args=[slug, username])


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="StrongPass123!")


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def creator(db):
    return _user("creator")


@pytest.fixture
def community(creator):
    return Community.objects.create(slug="py", name="Py", creator=creator)


@pytest.fixture
def staff(community):
    """One admin, two moderators and a member besides the creator."""
    users = {}
    for name, role in (
        ("adm", Membership.Role.ADMIN),
        ("mod", Membership.Role.MODERATOR),
        ("mod2", Membership.Role.MODERATOR),
        ("mem", Membership.Role.MEMBER),
    ):
        users[name] = _user(name)
        Membership.objects.create(user=users[name], community=community, role=role)
    return users


@pytest.mark.django_db
class TestBanHierarchy:
    @pytest.mark.parametrize(
        "actor, target, status",
        [
            pytest.param("mod", "mod2", 403, id="moderator-bans-peer"),
            pytest.param("mod", "mem", 200, id="moderator-bans-member"),
            pytest.param("adm", "mod", 200, id="admin-bans-moderator"),
        ],
    )
    def test_ban_permission_by_rank(self, api, staff, actor, target, status):
        api.force_authenticate(staff[actor])
        assert api.post(ban_url("py", target)).status_code == status


@pytest.mark.django_db
class TestRoleAssignment:
    @pytest.mark.parametrize(
        "actor, target, role, status",
        [
            pytest.param("adm", "mem", "admin", 403, id="admin-promotes-to-admin"),
            pytest.param("creator", "adm", "moderator", 200, id="creator-demotes-admin"),
        ],
    )
    def test_role_change_permission_by_rank(self, api, creator, staff, actor, target, role, status):
        api.force_authenticate(creator if actor == "creator" else staff[actor])
        resp = api.patch(role_url("py", target), {"role": role}, format="json")
        assert resp.status_code == status

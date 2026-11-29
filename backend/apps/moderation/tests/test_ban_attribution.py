from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.moderation.models import ModAction
from apps.moderation.views import CommunityBanView

User = get_user_model()


def ban_url(slug, username):
    return reverse("api_v1:moderation:community-mod-ban", args=[slug, username])


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="x")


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


def _ban(api, actor, username="mem"):
    api.force_authenticate(actor)
    return api.post(ban_url("py", username))


def _unban(api, actor, username="mem"):
    api.force_authenticate(actor)
    return api.delete(ban_url("py", username))


def _membership(community, user):
    return Membership.objects.get(community=community, user=user)


@pytest.mark.django_db
class TestBanAttribution:
    def test_moderator_cannot_lift_an_admin_ban(self, api, community, staff):
        _ban(api, staff["adm"])
        assert _unban(api, staff["mod"]).status_code == 403
        assert _membership(community, staff["mem"]).is_banned is True

    def test_unban_does_not_lift_a_ban_reissued_meanwhile(self, api, community, staff):
        _ban(api, staff["mod"])
        stale = _membership(community, staff["mem"])
        _unban(api, staff["adm"])
        _ban(api, staff["adm"])
        with patch.object(CommunityBanView, "_find_membership", return_value=stale):
            assert _unban(api, staff["mod"]).status_code == 204
        m = _membership(community, staff["mem"])
        assert (m.is_banned, m.banned_by) == (True, staff["adm"])
        assert ModAction.objects.filter(action=ModAction.Action.USER_UNBAN).count() == 1

import pytest
from django.contrib.auth import get_user_model

from apps.communities.models import Community, Membership
from apps.communities.services import (
    is_banned,
    is_moderator,
)

User = get_user_model()


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="StrongPass123!")


def _member(community, name, role=Membership.Role.MEMBER, banned=False):
    user = _user(name)
    Membership.objects.create(user=user, community=community, role=role, is_banned=banned)
    return user


@pytest.fixture
def creator(db):
    return _user("creator")


@pytest.fixture
def community(creator):
    return Community.objects.create(slug="py", name="Py", creator=creator)


@pytest.mark.django_db
class TestIsModerator:
    def test_banned_moderator_loses_powers(self, community):
        banned_mod = _member(community, "bm", Membership.Role.MODERATOR, banned=True)
        assert not is_moderator(banned_mod, community)
        assert is_banned(banned_mod, community)

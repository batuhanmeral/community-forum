import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup():
    users = get_user_model()
    admin = users.objects.create_user(username="owner", email="owner@example.test")
    member = users.objects.create_user(username="member", email="member@example.test")
    community = Community.objects.create(slug="flair", name="Flair", creator=admin)
    Membership.objects.create(user=member, community=community)
    api = APIClient()
    api.force_authenticate(admin)
    return api, admin, member, community


def url(community):
    return f"/api/v1/communities/{community.slug}/user-flairs/"


def test_self_selection_requires_opt_in_and_clears(setup):
    api, admin, member, community = setup
    created = api.post(url(community), {"text": "Helper"})
    assert created.status_code == 201
    endpoint = f"/api/v1/communities/{community.slug}/user-flair/"
    api.force_authenticate(member)
    assert api.patch(endpoint, {"user_flair": created.data["id"]}).status_code == 403
    community.allow_self_user_flair = True
    community.save()
    response = api.patch(endpoint, {"user_flair": created.data["id"]})
    assert response.status_code == 200
    assert (
        Membership.objects.get(user=member, community=community).user_flair_id == created.data["id"]
    )
    assert api.patch(endpoint, {"user_flair": None}, format="json").status_code == 200
    assert Membership.objects.get(user=member, community=community).user_flair_id is None


def test_cross_community_assignment_rejected_and_delete_clears_members(setup):
    from apps.communities.models import UserFlair

    api, admin, member, community = setup
    other = Community.objects.create(slug="other", name="Other", creator=admin)
    foreign = UserFlair.objects.create(community=other, text="Foreign")
    endpoint = f"/api/v1/communities/{community.slug}/user-flair/"
    assert api.patch(endpoint, {"user": member.pk, "user_flair": foreign.pk}).status_code == 400
    flair = UserFlair.objects.create(community=community, text="Local")
    assert api.patch(endpoint, {"user": member.pk, "user_flair": flair.pk}).status_code == 200
    assert api.delete(url(community) + f"{flair.pk}/").status_code == 204
    assert Membership.objects.get(user=member, community=community).user_flair_id is None

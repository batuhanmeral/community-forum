import pytest
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.posts.models import Post
from apps.saves.models import SavedItem

User = get_user_model()
SAVED = reverse("api_v1:saves:saved-list")


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="x")


def _save(user, target):
    SavedItem.objects.create(
        user=user, content_type=ContentType.objects.get_for_model(type(target)), object_id=target.id
    )


@pytest.mark.django_db
def test_saved_post_that_became_pending_stays_hidden_from_saver():
    alice, bob = _user("alice"), _user("bob")
    community = Community.objects.create(slug="py", name="Py", creator=alice)
    post = Post.objects.create(author=alice, community=community, title="t", is_approved=False)
    _save(bob, post)

    client = APIClient()
    client.force_authenticate(bob)
    rows = client.get(SAVED).data["results"]
    assert [row["target"] for row in rows] == [None]

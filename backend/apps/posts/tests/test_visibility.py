import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.posts.models import Post

User = get_user_model()


def post_url(pk):
    return reverse("api_v1:posts:post-detail", args=[pk])


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="StrongPass123!")


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def owner(db):
    return _user("owner")


@pytest.fixture
def author(db):
    return _user("author")


@pytest.fixture
def community(owner):
    return Community.objects.create(slug="py", name="Py", creator=owner)


@pytest.fixture
def pending(author, community):
    return Post.objects.create(author=author, community=community, title="held", is_approved=False)


@pytest.mark.django_db
class TestPendingPosts:
    def test_hidden_from_anonymous_and_strangers(self, api, pending):
        assert api.get(post_url(pending.id)).status_code == 404
        api.force_authenticate(_user("stranger"))
        assert api.get(post_url(pending.id)).status_code == 404


@pytest.mark.django_db
class TestVoteOracle:
    VOTE = reverse("api_v1:votes:vote")

    def _vote(self, api, content_type, object_id):
        return api.post(
            self.VOTE,
            {"content_type": content_type, "object_id": object_id, "value": 1},
            format="json",
        )

    def test_vote_on_held_post_same_as_missing(self, api, pending):
        api.force_authenticate(_user("stranger"))
        hidden = self._vote(api, "post", pending.id)
        missing = self._vote(api, "post", 99999)
        assert hidden.status_code == missing.status_code
        assert hidden.data == missing.data

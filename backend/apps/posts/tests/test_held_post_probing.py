import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.posts.models import Post

User = get_user_model()
MISSING_ID = 999_999
REPORT_URL = reverse("api_v1:moderation:report-create")


def post_url(pk):
    return reverse("api_v1:posts:post-detail", args=[pk])


def comments_url(pk):
    return reverse("api_v1:post-comments:post-comments", args=[pk])


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="x")


@pytest.fixture
def owner(db):
    return _user("owner")


@pytest.fixture
def author(db):
    return _user("author")


@pytest.fixture
def stranger(db):
    return _user("stranger")


@pytest.fixture
def community(owner):
    return Community.objects.create(slug="py", name="Py", creator=owner)


@pytest.fixture
def held(author, community):
    return Post.objects.create(author=author, community=community, title="held", is_approved=False)


@pytest.fixture
def api():
    return APIClient()


@pytest.mark.django_db
class TestHeldPostProbing:
    def test_reporting_a_held_post_looks_like_a_missing_one(self, api, stranger, held):
        api.force_authenticate(stranger)
        held_resp = api.post(
            REPORT_URL, {"content_type": "post", "object_id": held.pk, "reason": "x"}, format="json"
        )
        missing_resp = api.post(
            REPORT_URL, {"content_type": "post", "object_id": 999_999, "reason": "x"}, format="json"
        )
        assert held_resp.status_code == missing_resp.status_code == 400
        assert held_resp.data == missing_resp.data

    def _same_as_missing(self, held_resp, missing_resp):
        assert held_resp.status_code == missing_resp.status_code == 404
        assert held_resp.data == missing_resp.data

    @pytest.mark.parametrize(
        "url",
        [
            pytest.param(post_url, id="post-detail"),
            pytest.param(comments_url, id="comment-list"),
        ],
    )
    def test_anonymous_read_of_held_post_looks_missing(self, api, held, url):
        self._same_as_missing(api.get(url(held.pk)), api.get(url(MISSING_ID)))

    def test_stranger_write_on_held_post_looks_missing(self, api, stranger, held):
        api.force_authenticate(stranger)
        self._same_as_missing(
            api.patch(post_url(held.pk), {"title": "x"}, format="json"),
            api.patch(post_url(MISSING_ID), {"title": "x"}, format="json"),
        )
        self._same_as_missing(api.delete(post_url(held.pk)), api.delete(post_url(MISSING_ID)))

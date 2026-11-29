import pytest
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.moderation.models import Report
from apps.posts.models import Post

User = get_user_model()
REPORT_URL = reverse("api_v1:moderation:report-create")


def queue_url(slug):
    return reverse("api_v1:moderation:community-mod-reports", args=[slug])


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="x")


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def owner(db):
    return _user("owner")


@pytest.fixture
def reporter(db):
    return _user("reporter")


@pytest.fixture
def community(owner):
    return Community.objects.create(slug="py", name="Py", creator=owner)


@pytest.fixture
def post(owner, community):
    return Post.objects.create(author=owner, community=community, title="Reported title")


def _report(reporter, target):
    return Report.objects.create(
        reporter=reporter,
        content_type=ContentType.objects.get_for_model(target.__class__),
        object_id=target.pk,
        reason="spam",
    )


def _rows(api, owner):
    api.force_authenticate(owner)
    return api.get(queue_url("py")).data["results"]


@pytest.mark.django_db
class TestReportQueue:
    def test_moderators_do_not_see_the_reporter(self, api, owner, reporter, post):
        _report(reporter, post)
        row = _rows(api, owner)[0]
        assert "reporter" not in row
        assert "reporter_username" not in row

    def test_reporter_identity_absent_from_create_response(self, api, reporter, post):
        api.force_authenticate(reporter)
        resp = api.post(
            REPORT_URL, {"content_type": "post", "object_id": post.pk, "reason": "x"}, format="json"
        )
        assert resp.status_code == 201
        assert "reporter" not in resp.data

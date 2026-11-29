import io

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.moderation.models import ModAction
from apps.posts.models import Post

User = get_user_model()


def detail(pk):
    return reverse("api_v1:posts:post-detail", args=[pk])


def queue_url(slug):
    return reverse("api_v1:community-posts:community-approval-queue", args=[slug])


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@x.com", password="x")


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def _png() -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, format="PNG")
    return SimpleUploadedFile("a.png", buf.getvalue(), content_type="image/png")


@pytest.fixture
def owner(db):
    return _user("owner")


@pytest.fixture
def author(db):
    return _user("author")


@pytest.fixture
def bob(db):
    return _user("bob")


@pytest.fixture
def gated(owner, author):
    community = Community.objects.create(
        slug="gated", name="Gated", creator=owner, requires_approval=True
    )
    Membership.objects.create(user=author, community=community)
    return community


@pytest.fixture
def approved_post(gated, author):
    return Post.objects.create(
        author=author, community=gated, title="t", body="b", is_approved=True, is_pinned=True
    )


def _queue_ids(owner, slug):
    return [row["id"] for row in _client(owner).get(queue_url(slug)).data["results"]]


@pytest.mark.django_db
class TestReapprovalOnEdit:
    def test_author_body_edit_goes_back_to_queue(self, author, owner, gated, approved_post):
        resp = _client(author).patch(detail(approved_post.id), {"body": "changed"}, format="json")
        approved_post.refresh_from_db()
        assert resp.status_code == 200
        assert approved_post.is_approved is False and approved_post.is_pinned is False
        entry = ModAction.objects.get(action=ModAction.Action.AUTOMOD_HOLD)
        assert entry.detail == "edited after approval" and entry.actor is None
        assert approved_post.id in _queue_ids(owner, "gated")

    def test_image_upload_goes_back_to_queue(self, author, gated):
        post = Post.objects.create(
            author=author, community=gated, title="t", kind=Post.Kind.IMAGE, is_approved=True
        )
        post.image.save("old.png", _png())
        resp = _client(author).patch(detail(post.id), {"image": _png()}, format="multipart")
        post.refresh_from_db()
        assert resp.status_code == 200, resp.data
        assert post.is_approved is False

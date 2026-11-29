from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.moderation.models import ModAction
from apps.notifications.models import Notification
from apps.posts.models import Post
from apps.posts.views import PostApprovalView

User = get_user_model()


def approve_url(pk):
    return reverse("api_v1:posts:post-approve", args=[pk])


def queue_url(slug):
    return reverse("api_v1:community-posts:community-approval-queue", args=[slug])


@pytest.fixture
def owner(db):
    return User.objects.create_user(username="owner", email="o@x.com", password="x")


@pytest.fixture
def author(db):
    return User.objects.create_user(username="author", email="a@x.com", password="x")


@pytest.fixture
def community(owner, author):
    c = Community.objects.create(slug="gated", name="Gated", creator=owner, requires_approval=True)
    Membership.objects.create(user=author, community=c)
    return c


@pytest.fixture
def api(owner):
    client = APIClient()
    client.force_authenticate(owner)
    return client


def _held(author, community):
    return Post.objects.create(author=author, community=community, title="t", is_approved=False)


def _mod_notifications(user):
    return Notification.objects.filter(recipient=user, verb="mod_action").count()


@pytest.mark.django_db
class TestApprovalActions:
    def test_concurrent_approvals_log_and_notify_once(self, api, author, community):
        post = _held(author, community)
        # Each request gets its own copy read before either writes, as two racing mods would.
        snapshots = [Post.objects.get(pk=post.pk), Post.objects.get(pk=post.pk)]
        with patch.object(PostApprovalView, "_get", side_effect=snapshots):
            assert api.post(approve_url(post.pk)).status_code == 200
            assert api.post(approve_url(post.pk)).status_code == 200
        assert ModAction.objects.filter(action=ModAction.Action.POST_APPROVE).count() == 1
        assert _mod_notifications(author) == 1
        assert Post.objects.get(pk=post.pk).is_approved is True

    def test_rejected_post_leaves_the_queue(self, api, author, community):
        post = _held(author, community)
        api.delete(approve_url(post.pk))
        assert api.get(queue_url("gated")).data["count"] == 0

    def test_approve_with_stale_snapshot_conflicts_and_keeps_post_held(
        self, api, author, community
    ):
        post = _held(author, community)
        seen = api.get(queue_url("gated")).data["results"][0]["edited_at"]
        api.force_authenticate(author)
        api.patch(
            reverse("api_v1:posts:post-detail", args=[post.pk]), {"body": "new"}, format="json"
        )
        api.force_authenticate(community.creator)
        resp = api.post(approve_url(post.pk), {"edited_at": seen}, format="json")
        assert resp.status_code == 409
        assert Post.objects.get(pk=post.pk).is_approved is False
        assert ModAction.objects.filter(action=ModAction.Action.POST_APPROVE).count() == 0
        fresh = api.get(queue_url("gated")).data["results"][0]["edited_at"]
        assert (
            api.post(approve_url(post.pk), {"edited_at": fresh}, format="json").status_code == 200
        )

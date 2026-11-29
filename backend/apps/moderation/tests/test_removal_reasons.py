import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.comments.models import Comment
from apps.communities.models import Community, Membership
from apps.moderation.models import RemovalReason
from apps.posts.models import Post

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture
def world():
    users = {
        name: User.objects.create_user(username=name, email=f"{name}@example.test", password="x")
        for name in ("admin", "author", "bystander")
    }
    community = Community.objects.create(slug="rr", name="RR", creator=users["admin"])
    for name in ("author", "bystander"):
        Membership.objects.create(user=users[name], community=community)
    post = Post.objects.create(author=users["author"], community=community, title="Spam post")
    comment = Comment.objects.create(author=users["author"], post=post, body="spam")
    api = APIClient()
    api.force_authenticate(users["admin"])
    return api, users, community, post, comment


def templates(community):
    return f"/api/v1/communities/{community.slug}/mod/removal-reasons/"


def make_reason(community, **kwargs):
    data = {"title": "Spam", "body": "No **spam** please <script>alert(1)</script>"}
    data.update(kwargs)
    return RemovalReason.objects.create(community=community, **data)


def test_reason_from_another_community_is_rejected_without_removing(world):
    api, users, community, post, _ = world
    other = Community.objects.create(slug="other", name="Other", creator=users["admin"])
    foreign = make_reason(other)
    response = api.delete(f"/api/v1/posts/{post.pk}/", {"removal_reason": foreign.pk})
    assert response.status_code == 400
    post.refresh_from_db()
    assert post.deleted_at is None


def test_require_removal_reason_blocks_bare_mod_removal(world):
    api, users, community, post, comment = world
    community.require_removal_reason = True
    community.save()
    reason = make_reason(community)  # the requirement only applies once templates exist
    assert api.delete(f"/api/v1/posts/{post.pk}/").status_code == 400
    assert api.delete(f"/api/v1/comments/{comment.pk}/").status_code == 400
    post.refresh_from_db()
    assert post.deleted_at is None
    assert api.delete(f"/api/v1/posts/{post.pk}/", {"removal_reason": reason.pk}).status_code == 204
    # Authors deleting their own content are not asked for a reason.
    api.force_authenticate(users["author"])
    assert api.delete(f"/api/v1/comments/{comment.pk}/").status_code == 204

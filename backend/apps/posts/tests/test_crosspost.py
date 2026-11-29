import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.posts.models import Post

User = get_user_model()


@pytest.fixture
def world(db):
    owner = User.objects.create_user(username="owner", email="owner@example.com")
    sharer = User.objects.create_user(username="sharer", email="sharer@example.com")
    mod = User.objects.create_user(username="mod", email="mod@example.com")
    src = Community.objects.create(slug="src", name="Source", creator=owner)
    dst = Community.objects.create(slug="dst", name="Dest", creator=owner)
    for community in (src, dst):
        Membership.objects.create(user=sharer, community=community, role="member")
    Membership.objects.create(user=mod, community=dst, role="moderator")
    root = Post.objects.create(
        author=owner, community=src, kind="text", title="Original", body="Hello **world**"
    )
    return {"owner": owner, "sharer": sharer, "mod": mod, "src": src, "dst": dst, "root": root}


def client(user=None):
    api = APIClient()
    if user:
        api.force_authenticate(user)
    return api


def crosspost(user, post, community, **extra):
    return client(user).post(
        f"/api/v1/posts/{post.pk}/crosspost/", {"community": community.slug, **extra}, format="json"
    )


@pytest.mark.django_db
class TestCrosspostPlaceholderAndEdits:
    def test_source_removal_masks_every_copy_without_leaking(self, world):
        w = world
        Post.objects.filter(pk=w["root"].pk).update(url="")
        copy = crosspost(w["sharer"], w["root"], w["dst"]).data["id"]
        Post.objects.filter(pk=w["root"].pk).update(deleted_at=timezone.now())
        for url in (
            f"/api/v1/posts/{copy}/",
            "/api/v1/communities/dst/posts/",
            "/api/v1/feed/?scope=all",
        ):
            payload = client().get(url).data
            row = payload["results"][0] if "results" in payload else payload
            assert row["crosspost_from"]["is_deleted"] is True
            assert row["title"] == "[deleted]"
            assert row["body"] == "[deleted]"
            assert row["body_html"] == "<p>[deleted]</p>"
            assert row["url"] == "" and row["image"] is None
            assert "Original" not in str(row) and "world" not in str(row)


def _unavailable(root, how):
    if how == "deleted":
        Post.objects.filter(pk=root.pk).update(deleted_at=timezone.now())
    else:
        Post.objects.filter(pk=root.pk).update(is_approved=False)


@pytest.mark.django_db
class TestUnavailableRootLeaks:
    @pytest.mark.parametrize("how", ["deleted", "held"])
    def test_search_does_not_match_the_copied_text(self, world, how):
        w = world
        copy = crosspost(w["sharer"], w["root"], w["dst"]).data["id"]
        _unavailable(w["root"], how)
        ids = [r["id"] for r in client().get("/api/v1/search/?q=world&type=post").data["results"]]
        assert copy not in ids


@pytest.mark.django_db
class TestCrosspostRefusals:
    def test_banned_in_the_source_community(self, world):
        w = world
        Membership.objects.filter(user=w["sharer"], community=w["src"]).update(is_banned=True)
        assert crosspost(w["sharer"], w["root"], w["dst"]).status_code == 403
        assert not Post.objects.filter(crosspost_parent=w["root"]).exists()

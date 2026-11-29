import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.posts.models import Post

User = get_user_model()


@pytest.fixture
def sp(db):
    owner = User.objects.create_user(username="owner", email="o@example.com")
    author = User.objects.create_user(username="author", email="a@example.com")
    mod = User.objects.create_user(username="mod", email="m@example.com")
    other = User.objects.create_user(username="other", email="x@example.com")
    community = Community.objects.create(slug="films", name="Films", creator=owner)
    Membership.objects.create(user=author, community=community, role="member")
    Membership.objects.create(user=other, community=community, role="member")
    Membership.objects.create(user=mod, community=community, role="moderator")
    return community, owner, author, mod, other


def client(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


def create(api, community, **extra):
    return api.post(
        f"/api/v1/communities/{community.slug}/posts/",
        {"title": "Ending", "kind": "text", "body": "he dies", **extra},
        format="json",
    )


@pytest.mark.django_db
class TestSpoilerFlag:
    def test_other_member_cannot_toggle_via_patch(self, sp):
        community, _, author, _, other = sp
        post_id = create(client(author), community).data["id"]
        response = client(other).patch(
            f"/api/v1/posts/{post_id}/", {"is_spoiler": True}, format="json"
        )
        assert response.status_code == 403

    def test_moderator_sets_and_clears_spoiler(self, sp):
        community, _, author, mod, other = sp
        post_id = create(client(author), community).data["id"]
        url = f"/api/v1/posts/{post_id}/spoiler/"
        assert client(other).post(url).status_code == 403
        assert client(mod).post(url).data == {"is_spoiler": True}
        assert client(mod).post(url).data == {"is_spoiler": True}
        assert Post.objects.get(pk=post_id).is_spoiler is True
        assert client(mod).delete(url).data == {"is_spoiler": False}
        assert Post.objects.get(pk=post_id).is_spoiler is False


@pytest.mark.django_db
class TestSpoilerOg:
    def test_og_page_hides_title_body_and_image(self, sp):
        community, _, author, _, _ = sp
        post = Post.objects.create(
            author=author,
            community=community,
            title="Secret title",
            body="Secret body",
            is_spoiler=True,
        )
        html = APIClient().get(f"/og/posts/{post.pk}/").content.decode()
        assert "Secret" not in html
        assert "og:image" not in html
        assert "Spoiler post in c/films" in html

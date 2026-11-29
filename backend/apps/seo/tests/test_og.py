import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from apps.communities.models import Community
from apps.posts.models import Post

User = get_user_model()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def alice(db):
    return User.objects.create_user(
        username="alice", email="a@x.com", password="x", bio="hello bio"
    )


@pytest.fixture
def community(alice):
    return Community.objects.create(slug="py", name="Python", creator=alice, description="desc")


@pytest.fixture
def post(alice, community):
    return Post.objects.create(
        author=alice, community=community, kind="text", title="OG <Title>", body="OG body"
    )


@pytest.mark.django_db
class TestOGNsfw:
    def test_nsfw_post_og_hides_title_and_body(self, api, alice, community):
        gif = SimpleUploadedFile("x.gif", b"GIF89a", content_type="image/gif")
        post = Post.objects.create(
            author=alice,
            community=community,
            title="Secret title",
            body="Secret body",
            is_nsfw=True,
            image=gif,
        )
        html = api.get(reverse("og:og-post", args=[post.pk])).content.decode()
        assert "NSFW post in c/py" in html
        assert "This post is marked NSFW." in html
        assert "Secret title" not in html
        assert "Secret body" not in html
        assert "og:image" not in html

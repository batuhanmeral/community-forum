import xml.etree.ElementTree as ET

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.comments.models import Comment
from apps.communities.models import Community
from apps.posts.models import Post
from apps.votes.models import Vote  # noqa: F401  (registers vote signals for score ordering)

User = get_user_model()
NS = {"a": "http://www.w3.org/2005/Atom"}


@pytest.fixture
def aw(db):
    author = User.objects.create_user(username="author", email="a@example.com")
    other = User.objects.create_user(username="other", email="o@example.com")
    community = Community.objects.create(slug="py", name="Py", creator=author, description="d")
    post = Post.objects.create(
        author=author, community=community, title="Hello", body="**bold** text"
    )
    return {"author": author, "other": other, "community": community, "post": post}


def get(url, **headers):
    return APIClient().get(url, **headers)


def parse(response):
    assert response.status_code == 200, response.content
    assert response["Content-Type"].startswith("application/atom+xml")
    return ET.fromstring(response.content)


def entries(root):
    return root.findall("a:entry", NS)


def titles(root):
    return [e.find("a:title", NS).text for e in entries(root)]


@pytest.mark.django_db
class TestCommunityFeed:
    URL = "/api/v1/communities/py/feed.atom"

    def test_xml_special_characters_are_escaped_and_control_chars_dropped(self, aw):
        Post.objects.create(
            author=aw["author"],
            community=aw["community"],
            title='<script>alert("x")</script> & \x08 more',
            body="a < b & c \x0b ]]> end",
        )
        response = get(self.URL)
        root = parse(response)
        assert b"<script>" not in response.content
        assert '<script>alert("x")</script> &  more' in titles(root)

    def test_excludes_nsfw_held_deleted_and_masked_crossposts(self, aw):
        c = aw["community"]
        a = aw["author"]
        Post.objects.create(author=a, community=c, title="nsfw", is_nsfw=True)
        Post.objects.create(author=a, community=c, title="held", is_approved=False)
        Post.objects.create(author=a, community=c, title="gone", deleted_at=timezone.now())
        other = Community.objects.create(slug="src", name="Src", creator=a)
        root = Post.objects.create(author=a, community=other, title="root", body="r")
        Post.objects.create(author=a, community=c, title="copy", crosspost_parent=root)
        assert sorted(titles(parse(get(self.URL)))) == ["Hello", "copy"]
        Post.objects.filter(pk=root.pk).update(deleted_at=timezone.now())
        cache.clear()
        assert titles(parse(get(self.URL))) == ["Hello"]


@pytest.mark.django_db
class TestUserAndCommentFeeds:
    def test_inline_spoiler_in_a_comment_hides_the_body(self, aw):
        Comment.objects.create(post=aw["post"], author=aw["other"], body="ok >!secret!< ok")
        assert b"secret" not in get(f"/api/v1/posts/{aw['post'].pk}/comments.atom").content


@pytest.mark.django_db
class TestDiscoveryLinks:
    def test_og_pages_advertise_the_matching_feed(self, aw):
        api = APIClient()
        community = api.get("/og/c/py/").content.decode()
        assert 'rel="alternate" type="application/atom+xml"' in community
        assert "/api/v1/communities/py/feed.atom" in community
        user = api.get("/og/u/author/").content.decode()
        assert "/api/v1/users/author/posts.atom" in user
        post = api.get(f"/og/posts/{aw['post'].pk}/").content.decode()
        assert f"/api/v1/posts/{aw['post'].pk}/comments.atom" in post

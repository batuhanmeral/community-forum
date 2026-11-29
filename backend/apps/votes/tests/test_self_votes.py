import pytest
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command

from apps.communities.models import Community
from apps.posts.models import Post
from apps.votes.models import Vote

User = get_user_model()


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="StrongPass123!")


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", email="b@x.com", password="StrongPass123!")


@pytest.fixture
def post(alice):
    community = Community.objects.create(slug="py", name="Py", creator=alice)
    return Post.objects.create(author=alice, community=community, title="t")


def _vote(user, target, value=1):
    return Vote.objects.create(
        user=user,
        content_type=ContentType.objects.get_for_model(type(target)),
        object_id=target.id,
        value=value,
    )


@pytest.mark.django_db
class TestSelfVotes:
    def test_recalculate_ignores_self_votes(self, alice, bob, post):
        _vote(alice, post)
        _vote(bob, post)
        User.objects.filter(pk=alice.pk).update(post_karma=99)
        call_command("recalculate_karma")
        alice.refresh_from_db()
        assert alice.post_karma == 1

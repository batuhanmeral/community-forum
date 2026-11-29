"""Q&A state must survive races with edits, deletes and the expiry sweep."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from django.contrib.auth import get_user_model
from django.db.models import Sum

from apps.comments.models import Comment
from apps.posts import qa as qa_service
from apps.users.models import KarmaAdjustment

from .test_qa import accept, bounty, question

User = get_user_model()


def _karma_matches_ledger(user):
    user.refresh_from_db()
    ledger = KarmaAdjustment.objects.filter(user=user).aggregate(s=Sum("amount"))["s"] or 0
    return user.comment_karma == ledger


@pytest.mark.django_db
def test_moderator_cannot_accept_their_own_answer_or_take_the_bounty(qa):
    from apps.communities.models import Membership

    api, owner, _, other, community = qa
    post, _ = question(qa)
    User.objects.filter(pk=owner.pk).update(post_karma=100)
    assert bounty(api, post).status_code == 200
    Membership.objects.create(user=other, community=community, role="moderator")
    own = Comment.objects.create(post=post, author=other, body="Mine.")
    api.force_authenticate(other)
    assert accept(api, post, own).status_code == 400
    post.refresh_from_db()
    assert post.accepted_comment_id is None
    assert post.bounty_status == qa_service.BOUNTY_OPEN
    other.refresh_from_db()
    assert other.comment_karma == 0


def _accepted_with_open_bounty_elsewhere(qa):
    """An accepted answer, plus a second question by the same asker with an open bounty."""
    api, owner, _, _, _ = qa
    User.objects.filter(pk=owner.pk).update(post_karma=200)
    post, comment = question(qa)
    assert accept(api, post, comment).status_code == 200
    held, _ = question(qa)
    assert bounty(api, held).status_code == 200
    return post, comment, held


@pytest.mark.django_db
class TestHardDeletes:
    def test_hard_deleting_the_community(self, qa):
        _, owner, answerer, _, community = qa
        _accepted_with_open_bounty_elsewhere(qa)
        community.delete()
        owner.refresh_from_db()
        assert owner.comment_karma == 0
        assert _karma_matches_ledger(owner)
        assert _karma_matches_ledger(answerer)


def _in_threads(*calls):
    """Run the calls concurrently; any exception is re-raised, never swallowed."""
    from django.db import connection

    def run(call):
        try:
            return call()
        finally:
            connection.close()

    with ThreadPoolExecutor(len(calls)) as pool:
        futures = [pool.submit(run, call) for call in calls]
        return [future.result() for future in futures]


def _slow_lock(monkeypatch):
    """Hold each locked read open a moment so concurrent calls overlap unless the row lock
    serialises them (this is what makes the race tests fail without select_for_update)."""
    import time

    real = qa_service._lock_post

    def slow(post_id):
        post = real(post_id)
        time.sleep(0.2)
        return post

    monkeypatch.setattr(qa_service, "_lock_post", slow)


@pytest.mark.django_db(transaction=True)
def test_concurrent_accepts_of_two_answers_leave_one_grant(qa, monkeypatch):
    _, owner, answerer, other, _ = qa
    post, comment = question(qa)
    second = Comment.objects.create(post=post, author=other, body="Me too.")
    _slow_lock(monkeypatch)
    _in_threads(
        lambda: qa_service.accept_answer(owner, post.pk, comment.pk),
        lambda: qa_service.accept_answer(owner, post.pk, second.pk),
    )
    post.refresh_from_db()
    assert post.accepted_comment_id in (comment.pk, second.pk)
    grants = KarmaAdjustment.objects.filter(reason="answer_accepted", active=True)
    assert list(grants.values_list("comment_id", flat=True)) == [post.accepted_comment_id]
    assert _karma_matches_ledger(answerer) and _karma_matches_ledger(other)
    answerer.refresh_from_db()
    other.refresh_from_db()
    assert answerer.comment_karma + other.comment_karma == 15

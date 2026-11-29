import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db.models import Sum
from django.utils import timezone

from apps.comments.models import Comment
from apps.posts.models import Post

User = get_user_model()


def question(qa):
    api, owner, answerer, other, community = qa
    response = api.post(
        f"/api/v1/communities/{community.slug}/posts/",
        {
            "title": "Why?",
            "kind": "text",
            "is_question": True,
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.data["is_question"] is True
    post = Post.objects.get(pk=response.data["id"])
    comment = Comment.objects.create(post=post, author=answerer, body="Because.")
    return post, comment


def accept(api, post, comment):
    return api.post(f"/api/v1/posts/{post.pk}/accept/", {"comment": comment.pk}, format="json")


def unaccept(api, post):
    return api.delete(f"/api/v1/posts/{post.pk}/accept/")


def bounty(api, post, amount=50):
    return api.post(f"/api/v1/posts/{post.pk}/bounty/", {"amount": amount}, format="json")


@pytest.mark.django_db
class TestQuestions:
    def test_accept_reaccept_net_bonus_and_recalculate(self, qa):
        from apps.users.models import KarmaAdjustment

        api, _, answerer, _, _ = qa
        post, comment = question(qa)
        assert accept(api, post, comment).status_code == 200
        answerer.refresh_from_db()
        assert answerer.comment_karma == 15
        assert unaccept(api, post).status_code == 200
        answerer.refresh_from_db()
        assert answerer.comment_karma == 0
        assert accept(api, post, comment).status_code == 200
        assert accept(api, post, comment).status_code == 200
        assert KarmaAdjustment.objects.filter(user=answerer).aggregate(s=Sum("amount"))["s"] == 15
        call_command("recalculate_karma")
        answerer.refresh_from_db()
        assert answerer.comment_karma == 15
        assert KarmaAdjustment.objects.filter(comment=comment, active=True).count() == 1

    def test_permissions_self_foreign_deleted_and_nonquestion(self, qa):
        api, owner, answerer, other, community = qa
        post, comment = question(qa)
        api.force_authenticate(other)
        assert accept(api, post, comment).status_code == 403
        api.force_authenticate(owner)
        self_answer = Comment.objects.create(post=post, author=owner, body="Self")
        assert accept(api, post, self_answer).status_code == 400
        another = Post.objects.create(author=owner, community=community, title="Elsewhere")
        foreign = Comment.objects.create(post=another, author=answerer, body="Foreign")
        assert accept(api, post, foreign).status_code == 400
        assert accept(api, another, foreign).status_code == 400
        comment.deleted_at = timezone.now()
        comment.save()
        assert accept(api, post, comment).status_code == 400


@pytest.mark.django_db
class TestQaNotificationsAndAccess:
    def test_notifications_for_accept_award_and_refund(self, qa):
        from apps.notifications.models import Notification

        api, owner, answerer, _, _ = qa
        post, comment = question(qa)
        User.objects.filter(pk=owner.pk).update(post_karma=100)
        bounty(api, post)
        accept(api, post, comment)
        verbs = set(Notification.objects.filter(recipient=answerer).values_list("verb", flat=True))
        assert verbs == {"answer_accepted", "bounty_awarded"}
        second, _ = question(qa)
        bounty(api, second)
        Post.objects.filter(pk=second.pk).update(bounty_expires_at=timezone.now())
        call_command("expire_bounties")
        assert Notification.objects.filter(recipient=owner, verb="bounty_refunded").count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_bounties_cannot_overspend(qa):
    from concurrent.futures import ThreadPoolExecutor

    from django.db import connection

    from apps.posts import qa as qa_service

    _, owner, _, _, community = qa
    User.objects.filter(pk=owner.pk).update(post_karma=60)
    posts = [
        Post.objects.create(author=owner, community=community, title=f"Q{i}", is_question=True)
        for i in range(4)
    ]

    def place(post):
        try:
            qa_service.place_bounty(owner, post.pk, 50)
            return True
        except Exception:
            return False
        finally:
            connection.close()

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(place, posts))
    owner.refresh_from_db()
    assert results.count(True) == 1
    assert owner.post_karma + owner.comment_karma == 10

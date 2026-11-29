import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.communities.models import Community, Membership
from apps.modmail.models import ModmailThread
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture
def world():
    names = ("admin", "mod", "user", "other")
    users = {
        n: User.objects.create_user(username=n, email=f"{n}@example.test", password="x")
        for n in names
    }
    community = Community.objects.create(slug="mm", name="MM", creator=users["admin"])
    Membership.objects.create(user=users["mod"], community=community, role="moderator")
    Membership.objects.create(user=users["user"], community=community)
    return users, community


def client(user=None):
    api = APIClient()
    if user:
        api.force_authenticate(user)
    return api


def open_thread(users, community, subject="Help", body="Please help"):
    response = client(users["user"]).post(
        f"/api/v1/communities/{community.slug}/modmail/", {"subject": subject, "body": body}
    )
    assert response.status_code == 201, response.data
    return response.data["id"]


def test_only_participants_and_mods_can_read_a_thread(world):
    users, community = world
    thread_id = open_thread(users, community)
    url = f"/api/v1/modmail/{thread_id}/"
    for name, expected in (("user", 200), ("mod", 200), ("admin", 200), ("other", 404)):
        assert client(users[name]).get(url).status_code == expected
    assert client().get(url).status_code in (401, 403)
    assert client(users["other"]).get(url + "messages/").status_code == 404
    assert client(users["other"]).post(url + "messages/", {"body": "hi"}).status_code == 404


def test_mod_from_another_community_has_no_access(world):
    users, community = world
    thread_id = open_thread(users, community)
    elsewhere = Community.objects.create(slug="else", name="Else", creator=users["other"])
    assert client(users["other"]).get(f"/api/v1/modmail/{thread_id}/").status_code == 404
    assert elsewhere  # other is an admin of another community only


def test_internal_notes_never_reach_the_creator(world):
    users, community = world
    thread_id = open_thread(users, community)
    mod = client(users["mod"])
    url = f"/api/v1/modmail/{thread_id}/messages/"
    assert mod.post(url, {"body": "secret plan", "is_internal": True}).status_code == 201
    assert mod.post(url, {"body": "public reply"}).status_code == 201
    creator_view = client(users["user"]).get(url).data["results"]
    assert [m["body"] for m in creator_view] == ["Please help", "public reply"]
    assert all("is_internal" not in m or m["is_internal"] is False for m in creator_view)
    mod_view = mod.get(url).data["results"]
    assert [m["body"] for m in mod_view] == ["Please help", "secret plan", "public reply"]
    # No notification (and so no leak) for an internal note.
    assert Notification.objects.filter(recipient=users["user"], verb="modmail").count() == 1


def test_creator_does_not_see_which_moderator_replied(world):
    users, community = world
    thread_id = open_thread(users, community)
    client(users["mod"]).post(f"/api/v1/modmail/{thread_id}/messages/", {"body": "hello"})
    reply = client(users["user"]).get(f"/api/v1/modmail/{thread_id}/messages/").data["results"][1]
    assert reply["author_username"] is None and reply["from_moderator"] is True
    mod_reply = (
        client(users["admin"]).get(f"/api/v1/modmail/{thread_id}/messages/").data["results"][1]
    )
    assert mod_reply["author_username"] == "mod"
    detail = client(users["user"]).get(f"/api/v1/modmail/{thread_id}/").data
    assert "assigned_to" not in detail and "assigned_to_username" not in detail


def test_assignment_archive_and_reopen(world):
    users, community = world
    thread_id = open_thread(users, community)
    url = f"/api/v1/modmail/{thread_id}/"
    mod = client(users["mod"])
    assert client(users["user"]).patch(url, {"status": "archived"}).status_code == 403
    assert mod.patch(url, {"assigned_to": users["user"].pk}).status_code == 400  # not a mod
    assert mod.patch(url, {"assigned_to": users["admin"].pk}).status_code == 200
    assert mod.patch(url, {"assigned_to": None}, format="json").status_code == 200
    assert mod.patch(url, {"status": "archived"}).status_code == 200
    assert ModmailThread.objects.get(pk=thread_id).status == "archived"
    # A reply from the creator reopens the thread.
    client(users["user"]).post(url + "messages/", {"body": "one more thing"})
    assert ModmailThread.objects.get(pk=thread_id).status == "open"


def test_lists_inbox_and_mine(world):
    users, community = world
    a = open_thread(users, community, subject="A")
    b = open_thread(users, community, subject="B")
    client(users["mod"]).patch(f"/api/v1/modmail/{b}/", {"status": "archived"})
    inbox = f"/api/v1/communities/{community.slug}/modmail/"
    mod = client(users["mod"])
    assert [t["id"] for t in mod.get(inbox).data["results"]] == [a]
    assert {t["id"] for t in mod.get(inbox + "?status=archived").data["results"]} == {b}
    assert client(users["user"]).get(inbox).status_code == 403
    mine = client(users["user"]).get("/api/v1/modmail/mine/").data["results"]
    assert {t["id"] for t in mine} == {a, b}
    assert client(users["other"]).get("/api/v1/modmail/mine/").data["results"] == []


def test_unread_counts_and_mark_read(world):
    users, community = world
    thread_id = open_thread(users, community)
    counts = lambda u: client(users[u]).get("/api/v1/users/me/unread-counts/").data["modmail"]  # noqa: E731
    assert counts("mod") == 1 and counts("user") == 0
    client(users["mod"]).post(f"/api/v1/modmail/{thread_id}/read/")
    assert counts("mod") == 0
    client(users["mod"]).post(f"/api/v1/modmail/{thread_id}/messages/", {"body": "hi"})
    assert counts("user") == 1 and counts("admin") == 1  # admin never read it
    client(users["user"]).get(f"/api/v1/modmail/{thread_id}/messages/")
    client(users["user"]).post(f"/api/v1/modmail/{thread_id}/read/")
    assert counts("user") == 0


@pytest.mark.django_db(transaction=True)
def test_daily_cap_holds_under_concurrency(world):
    import threading

    from django.db import connection

    from apps.modmail.services import create_thread

    users, community = world
    results = []

    def attempt(i):
        try:
            create_thread(users["user"], community, f"T{i}", "x")
            results.append("ok")
        except Exception as exc:
            results.append(type(exc).__name__)
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt, args=(i,)) for i in range(10)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert ModmailThread.objects.filter(creator=users["user"]).count() == 5
    assert results.count("ok") == 5

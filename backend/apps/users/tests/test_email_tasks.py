import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.db import transaction
from django.test import override_settings
from django.urls import reverse
from django_tasks_db.models import DBTaskResult
from rest_framework.test import APIClient

from config.settings.base import TASKS

User = get_user_model()


@pytest.fixture(autouse=True)
def database_queue():
    with override_settings(TASKS=TASKS):
        yield


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("flow", ["reset"])
def test_email_waits_for_commit_and_worker(task_command, flow, django_capture_on_commit_callbacks):
    api = APIClient()
    user = User.objects.create_user(username="alice", email="old@example.com", password="x")
    with transaction.atomic(), django_capture_on_commit_callbacks(execute=False) as callbacks:
        if flow == "register":
            response = api.post(
                reverse("api_v1:auth:auth-register"),
                {
                    "username": "bob",
                    "email": "bob@example.com",
                    "password": "StrongPass123!",
                },
            )
            expected_email = "bob@example.com"
            expected_status = 201
        elif flow == "reset":
            response = api.post(reverse("api_v1:auth:auth-password-reset"), {"email": user.email})
            expected_email = user.email
            expected_status = 204
        else:
            api.force_authenticate(user)
            if flow == "resend":
                response = api.post(reverse("api_v1:auth:auth-verify-email-resend"))
                expected_email = user.email
                expected_status = 204
            else:
                response = api.patch(
                    reverse("api_v1:users:users-me"),
                    {"email": "new@example.com", "current_password": "x"},
                )
                expected_email = "new@example.com"
                expected_status = 200
        assert response.status_code == expected_status
        assert len(mail.outbox) == 0
        assert DBTaskResult.objects.count() == 0
    assert len(callbacks) == 1
    queued = DBTaskResult.objects.get().task_result
    # Only a numeric ID and non-reversible state digest; never a token/link/body/address.
    assert isinstance(queued.args[0], int)
    assert len(queued.args) == 2
    assert len(queued.args[1]) == 64
    assert queued.kwargs == {}
    task_command("db_worker", batch=True, verbosity=0)
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [expected_email]
    assert ("reset-password?" if flow == "reset" else "verify-email?") in mail.outbox[0].body


@pytest.mark.django_db(transaction=True)
def test_reset_existing_and_unknown_accounts_enqueue_equally(
    task_command,
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    user = User.objects.create_user(username="alice", email="a@example.com", password="x")
    responses, query_shapes = [], []
    for email in [user.email, "unknown@example.com"]:
        before = DBTaskResult.objects.count()
        with CaptureQueriesContext(connection) as queries:
            response = APIClient().post(
                reverse("api_v1:auth:auth-password-reset"), {"email": email}
            )
        assert DBTaskResult.objects.count() == before + 1
        responses.append((response.status_code, response.content))
        query_shapes.append([query["sql"].split()[0] for query in queries])
    assert responses == [(204, b""), (204, b"")]
    assert query_shapes[0] == query_shapes[1]
    task_command("db_worker", batch=True, startup_delay=False, verbosity=0)
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [user.email]

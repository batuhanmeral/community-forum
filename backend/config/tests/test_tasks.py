import pytest
from django.tasks import default_task_backend, task
from django.tasks.base import TaskResultStatus
from django.test import override_settings

from config.settings.base import TASKS


@task()
def add_numbers(left, right):
    return left + right


@pytest.mark.django_db(transaction=True)
@override_settings(TASKS=TASKS)
def test_configured_queue_persists_and_worker_completes_task(
    task_command,
):
    result = add_numbers.enqueue(2, 3)
    saved = default_task_backend.get_result(result.id)
    assert saved.status == TaskResultStatus.READY
    task_command("db_worker", batch=True, verbosity=0)
    saved.refresh()
    assert saved.status == TaskResultStatus.SUCCESSFUL
    assert saved.return_value == 5


@pytest.mark.django_db(transaction=True)
@override_settings(TASKS=TASKS)
def test_recovery_fails_only_stale_running_jobs(
    task_command,
):
    from datetime import timedelta

    from django.utils import timezone
    from django_tasks_db.models import DBTaskResult

    now = timezone.now()
    stale, recent, pending, finished, other_backend = [
        add_numbers.enqueue(2, 3).id for _ in range(5)
    ]
    for result_id, status, age in [
        (stale, TaskResultStatus.RUNNING, 61),
        (recent, TaskResultStatus.RUNNING, 59),
        (pending, TaskResultStatus.READY, 120),
        (finished, TaskResultStatus.SUCCESSFUL, 120),
        (other_backend, TaskResultStatus.RUNNING, 120),
    ]:
        DBTaskResult.objects.filter(pk=result_id).update(
            status=status, started_at=now - timedelta(minutes=age)
        )
    DBTaskResult.objects.filter(pk=other_backend).update(backend_name="other")
    task_command("recover_stale_tasks", older_than_minutes=60)
    recovered = DBTaskResult.objects.get(pk=stale)
    assert recovered.status == TaskResultStatus.FAILED
    assert recovered.finished_at is not None
    assert recovered.task_result.errors[0].exception_class is RuntimeError
    assert "interrupted" in recovered.traceback.lower()
    assert DBTaskResult.objects.get(pk=recent).status == TaskResultStatus.RUNNING
    assert DBTaskResult.objects.get(pk=pending).status == TaskResultStatus.READY
    assert DBTaskResult.objects.get(pk=finished).status == TaskResultStatus.SUCCESSFUL
    assert DBTaskResult.objects.get(pk=other_backend).status == TaskResultStatus.RUNNING

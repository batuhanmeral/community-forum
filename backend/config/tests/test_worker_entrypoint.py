import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "worker-entrypoint.sh"


def test_worker_runs_maintenance_at_startup_and_periodically(tmp_path):
    python = tmp_path / "python"
    python.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALL_LOG"\n')
    python.chmod(0o755)
    sleep = tmp_path / "sleep"
    sleep.write_text(
        '#!/bin/sh\nif [ -f "$SLEEP_MARKER" ]; then exit 1; fi\ntouch "$SLEEP_MARKER"\n'
    )
    sleep.chmod(0o755)
    log = tmp_path / "calls"
    result = subprocess.run(
        ["sh", str(SCRIPT), "python", "manage.py", "db_worker", "--no-reload"],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "CALL_LOG": str(log),
            "SLEEP_MARKER": str(tmp_path / "slept"),
        },
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    calls = log.read_text().splitlines()
    assert calls[:3] == [
        "manage.py recover_stale_tasks",
        "manage.py prune_db_task_results --min-age-days 14 --failed-min-age-days 30",
        "manage.py expire_bounties",
    ]
    assert calls.count("manage.py expire_bounties") == 2
    assert calls.count("manage.py recover_stale_tasks") == 2
    assert (
        calls.count("manage.py prune_db_task_results --min-age-days 14 --failed-min-age-days 30")
        == 2
    )
    assert calls.count("manage.py db_worker --no-reload") == 1

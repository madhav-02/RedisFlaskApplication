import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

import pytest

from app import commands, db, links


def test_one_failed_job_does_not_stop_the_others(app, monkeypatch, capsys):
    def fail():
        raise RuntimeError("Redis went away")

    monkeypatch.setattr(links, "flush_clicks", fail)
    monkeypatch.setattr(links, "delete_expired", lambda: 5)

    commands.run_jobs()

    output = capsys.readouterr()
    assert "Redis went away" in output.err
    assert output.out == "Expired links deleted: 5\n"


@pytest.mark.parametrize("every", ["0", "-1", "soon"])
def test_bad_interval_is_rejected(app, every):
    result = app.test_cli_runner().invoke(args=["worker", "--every", every])

    assert result.exit_code == 2


def wait_until(check):
    for _ in range(100):
        if check():
            return
        time.sleep(0.1)
    pytest.fail("waited 10 seconds")


def test_worker_repeats_both_jobs_until_it_is_stopped(app, redis_client):
    with app.app_context():
        db.save_link("abc", "https://example.com")
        redis_client.set("clicks:abc", 2)
        command = [sys.executable, "-m", "flask", "--app", "app"]
        process = subprocess.Popen(
            [*command, "worker", "--every", "1"],
            env=os.environ,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            wait_until(lambda: db.find_details("abc")["clicks"] == 2)

            expired = datetime.now(timezone.utc) - timedelta(days=31)
            db.save_link("old", "https://example.com", expired)
            redis_client.set("clicks:abc", 3)
            wait_until(lambda: db.find_details("abc")["clicks"] == 5)
            wait_until(lambda: db.find_details("old") is None)

            process.send_signal(signal.SIGTERM)
            output, _ = process.communicate(timeout=5)
        finally:
            process.kill()

    assert process.returncode == 0
    assert output.endswith("Worker stopped.\n")

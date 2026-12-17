import os
import signal
import subprocess
import sys
import threading
import time

import pytest

from app import commands, db, links


def test_flushing_continues_after_a_failure(app, monkeypatch, capsys):
    stop = threading.Event()
    results = iter([RuntimeError("Redis went away"), 5])

    def fake_flush():
        result = next(results)
        if isinstance(result, Exception):
            raise result
        stop.set()
        return result

    monkeypatch.setattr(links, "flush_clicks", fake_flush)

    commands.flush_until_stopped(0.01, stop)

    output = capsys.readouterr()
    assert "Redis went away" in output.err
    assert "Moved 5 clicks" in output.out


@pytest.mark.parametrize("every", ["0", "-1", "soon"])
def test_bad_interval_is_rejected(app, every):
    result = app.test_cli_runner().invoke(args=["flush-clicks", "--every", every])

    assert result.exit_code == 2


def test_command_repeats_until_it_is_asked_to_stop(app, redis_client):
    def wait_for_clicks(expected):
        for _ in range(100):
            if db.find_details("abc")["clicks"] == expected:
                return
            time.sleep(0.1)
        pytest.fail(f"never reached {expected} clicks")

    with app.app_context():
        db.save_link("abc", "https://example.com")
        redis_client.set("clicks:abc", 2)
        command = [sys.executable, "-m", "flask", "--app", "app"]
        process = subprocess.Popen(
            [*command, "flush-clicks", "--every", "1"],
            env=os.environ,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_clicks(2)
            redis_client.set("clicks:abc", 3)
            wait_for_clicks(5)

            process.send_signal(signal.SIGTERM)
            output, _ = process.communicate(timeout=5)
        finally:
            process.kill()

    assert process.returncode == 0
    assert output.endswith("Stopped.\n")

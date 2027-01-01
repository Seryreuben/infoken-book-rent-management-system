import os
import subprocess
import sys
from pathlib import Path

import pytest

MANAGE = Path(__file__).resolve().parents[1] / "src" / "backend" / "manage.py"


@pytest.mark.parametrize("command", ["expire_requests", "run_daily_jobs"])
def test_scheduled_command_runs_in_fresh_process(command, tmp_path):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 'jobs.sqlite3').as_posix()}"}
    for args in (["migrate", "-v0"], [command]):
        result = subprocess.run(
            [sys.executable, str(MANAGE), *args], env=env, capture_output=True, text=True
        )
        assert result.returncode == 0, result.stderr

"""The invented household of the demo films: every pack makes a Taskwarrior that works, with nothing real in it."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "films"))
import household as h  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("task"), reason="needs task")


def make(tmp_path, packs):
    for name in packs:
        for source, _ in h.PACKS[name].get("files", ()):
            if not (h.DEV / source).exists():
                pytest.skip(f"no {source} here")
    env = {"HOME": str(tmp_path), "TASKRC": str(tmp_path / ".taskrc"), "PATH": f"{Path(shutil.which('task')).parent}:/usr/bin:/bin", "LANG": "C.UTF-8"}
    h.household(tmp_path, env, packs)
    return lambda *args: subprocess.run(["task", "rc.verbose=nothing", *args], env=env, text=True, capture_output=True, check=True).stdout


@pytest.mark.parametrize("packs", [[], *([name] for name in h.PACKS), list(h.PACKS)], ids=lambda p: "+".join(p) or "core")
def test_packs(tmp_path, packs):
    task = make(tmp_path, packs)
    assert task("status:pending", "count").strip() == str(len(h.TASKS) + sum(len(h.PACKS[p].get("tasks", ())) for p in packs))
    assert task("_get", "rc.data.location").strip() == f"{tmp_path}/.task"
    assert str(Path.home()) not in (tmp_path / ".taskrc").read_text()
    if "udas" in packs:
        assert task("status:pending", "effort:", "count").strip() == "0"
    if "busy" in packs:
        for tag in "OVERDUE TODAY ACTIVE BLOCKED BLOCKING SCHEDULED UNTIL next".split():
            assert int(task(f"+{tag}", "count")), tag
    if "contexts" in packs and "busy" not in packs:
        assert task("rc.context=music", "status:pending", "count").strip() == "3"
    if "history" in packs:
        assert task("status:completed", "count").strip() == str(len(h.PACKS["history"]["done"]))
    if "aliases" in packs:
        assert "plumber" in task("rc.report.today.columns=description", "rc.report.today.labels=Description", "calls")

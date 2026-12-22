"""A wrapper script that isn't executable is switched off: tw goes on without it."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'


@pytest.fixture
def run(tmp_path):
    """run(type, mode, *args): tw with one wrapper, keyword 'wrapped', and a fake task."""
    def go(kind, mode, *args):
        bin_, scripts, config = (tmp_path / d for d in ('bin', '.task/scripts', '.task/config'))
        for d in (bin_, scripts, config):
            d.mkdir(parents=True, exist_ok=True)
        (bin_ / 'task').write_text(
            '#!/bin/sh\ncase "$*" in *_show*) echo report.next.columns=id;; *) echo "task $*";; esac\n')
        (bin_ / 'task').chmod(0o755)
        script = scripts / 'w.sh'
        script.write_text('#!/bin/sh\necho "wrapper ran" >&2\n[ -t 0 ] || cat\n')
        script.chmod(mode)
        (config / '.tw_wrappers').write_text(f'wrapped|w.sh|a test|{kind}\n')
        (tmp_path / '.taskrc').write_text('')
        env = dict(os.environ, HOME=str(tmp_path), TASKRC=str(tmp_path / '.taskrc'),
                   PATH=f'{bin_}:/usr/bin:/bin')
        return subprocess.run([sys.executable, str(TW), *args], env=env, text=True,
                              stdin=subprocess.DEVNULL, capture_output=True)
    return go


@pytest.mark.parametrize('kind,args', [('pre-exec', ['next']), ('filter', ['rc._forcecolor=on', 'next'])])
def test_switched_off_is_skipped(run, kind, args):
    on = run(kind, 0o755, *args)
    assert 'wrapper ran' in on.stderr
    off = run(kind, 0o644, *args)
    assert off.returncode == 0 and 'next' in off.stdout
    assert 'wrapper ran' not in off.stderr and 'Traceback' not in off.stderr


def test_command_says_it_is_off(run):
    assert 'wrapper ran' in run('command', 0o755, 'wrapped').stderr
    off = run('command', 0o644, 'wrapped')
    assert off.returncode == 1 and 'switched off' in off.stderr and 'Traceback' not in off.stderr

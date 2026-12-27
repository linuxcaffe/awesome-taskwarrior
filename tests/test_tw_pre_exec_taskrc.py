"""A pre-exec wrapper can have task read another rc file, once, for a command that only shows things."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'


@pytest.fixture
def run(tmp_path):
    """run(script body, *args, more): tw with a pre-exec wrapper and a fake task that prints its TASKRC."""
    def go(body, *args, more=''):
        bin_, scripts, config, tmp = (tmp_path / d for d in ('bin', '.task/scripts', '.task/config', 'tmp'))
        for d in (bin_, scripts, config, tmp):
            d.mkdir(parents=True, exist_ok=True)
        (tmp_path / 'other.rc').write_text('')
        (bin_ / 'task').write_text('#!/bin/sh\ncase "$*" in *_show*) printf "report.next.columns=id\\nalias.cal=calendar\\n";;'
                                   ' *) echo "rc=$TASKRC";; esac\n')
        (scripts / 'w.sh').write_text(f'#!/bin/sh\n[ $TW_PRE_EXEC_PHASE = pre ] || exit 0\n{body}\n')
        (scripts / 'second.sh').write_text('#!/bin/sh\necho "second sees $TASKRC" >&2\n')
        (scripts / 'f.sh').write_text('#!/bin/sh\ncat\n')
        for f in (bin_ / 'task', *scripts.iterdir()):
            f.chmod(0o755)
        (config / '.tw_wrappers').write_text(f'one|w.sh|a test|pre-exec\n{more}')
        (tmp_path / '.taskrc').write_text('')
        env = dict(os.environ, HOME=str(tmp_path), TASKRC=str(tmp_path / '.taskrc'), TMPDIR=str(tmp),
                   PATH=f'{bin_}:/usr/bin:/bin')
        r = subprocess.run([sys.executable, str(TW), *args], env=env, text=True,
                           stdin=subprocess.DEVNULL, capture_output=True)
        assert not list(tmp.iterdir()) and 'Traceback' not in r.stderr
        return r
    return go


ASK = '[ -z "$TW_PRE_EXEC_OUT" ] || echo "TASKRC=$HOME/other.rc" > "$TW_PRE_EXEC_OUT"'


@pytest.mark.parametrize('args', [['next'], [], ['+tag', 'next'], ['calendar'], ['cal'], ['ghistory.monthly'], ['summary']])
def test_task_reads_the_file_asked_for(run, args):
    assert run(ASK, *args).stdout.endswith('/other.rc\n')


@pytest.mark.parametrize('args', [['config', 'report.next.sort', 'id-'], ['context', 'define', 'x', 'next'],
                                  ['add', 'next'], ['1', 'modify', 'next'], ['news']])
def test_never_for_a_command_that_may_write(run, args):
    r = run(ASK + '\necho "out=[$TW_PRE_EXEC_OUT]" >&2', *args)
    assert r.stdout.endswith('/.taskrc\n') and 'out=[]' in r.stderr


@pytest.mark.parametrize('body', ['true', 'echo TASKRC=/nowhere/x.rc > "$TW_PRE_EXEC_OUT"', 'echo junk > "$TW_PRE_EXEC_OUT"',
                                  'rm "$TW_PRE_EXEC_OUT"; mktemp "$TW_PRE_EXEC_OUT" >/dev/null 2>&1; : > "$TW_PRE_EXEC_OUT"'])
def test_otherwise_the_usual_one(run, body):
    assert run(body, 'next').stdout.endswith('/.taskrc\n')


def test_with_filters_and_a_second_wrapper(run):
    r = run(ASK, 'rc._forcecolor=on', 'next', more='two|second.sh|a test|pre-exec\nf|f.sh|a test|filter\n')
    assert r.stdout.endswith('/other.rc\n') and 'second sees' in r.stderr and '/other.rc' in r.stderr


def test_a_failing_wrapper_still_stops_task(run):
    r = run(ASK + '\nexit 3', 'next')
    assert r.returncode == 1 and not r.stdout

"""lib/tw_condition_lib.py: filling a task's fields into text (compute_action) and into a shell command
(shell_action), where a value must never be read as code."""
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'lib'))
import tw_condition_lib as lib  # noqa: E402


def day(n):
    return f'{date.today() + timedelta(days=n)}'


TASK = {'description': 'fix roof', 'due': '20260110T050000Z', 'entry': f'{date.today() - timedelta(days=9):%Y%m%d}T120000Z'}


@pytest.mark.parametrize('template, want', [
    ('mod due:<due+1w>', 'mod due:2026-01-17'), ('<due>', '2026-01-10'), ('<due-1d>', '2026-01-09'),
    ('<today+2d>', day(2)), ('<entry.age>', '1w'), ('<description>!', 'fix roof!'), ('{count} left', '3 left'),
    ('<wait> <description+1d>', '<wait> <description+1d>'), ('', ''),
])
def test_compute_action(template, want):
    assert lib.compute_action(template, TASK, count=3) == want


def test_missing_tokens():
    assert lib.missing_tokens('<due> <wait+1d> <project>', dict(TASK, project='a <b> c')) == ['<wait+1d>']


NASTY = ['$(touch HIT)', '`touch HIT`', '; touch HIT #', '" ; touch HIT ; "', "' ; touch HIT ; '", '| touch HIT', '& touch HIT &',
         '\n touch HIT\n', '\\', '*', '$HOME', '${TW_VALUE_1}', '-n', 'a  b', '"', "'", '<due>', '🎯 café']


@pytest.mark.parametrize('nasty', NASTY)
@pytest.mark.parametrize('template', ['<description>', '"<description>"', "'<description>'", '"x"<description>', "it\\'s<description>",
                                      '"say \\"<description>"', '<description><description>'])
def test_shell_action_gives_the_text_as_one_argument_and_runs_none_of_it(tmp_path, template, nasty):
    command, env = lib.shell_action("printf '[%s]' " + template, {'description': nasty})
    r = subprocess.run(command, shell=True, capture_output=True, text=True, cwd=tmp_path, env={**os.environ, **env})
    want = {'"x"<description>': 'x' + nasty, "it\\'s<description>": "it's" + nasty, '"say \\"<description>"': 'say "' + nasty,
            '<description><description>': nasty * 2}.get(template, nasty)
    assert r.stdout == f'[{want}]' and not r.stderr
    assert not (tmp_path / 'HIT').exists()


def test_shell_action_leaves_the_rest_of_the_command_alone():
    command, env = lib.shell_action('echo {count} <due+1d> <nothing> | cat > "$HOME/x"', TASK, count=2)
    assert command == 'echo 2 "${TW_VALUE_1}" <nothing> | cat > "$HOME/x"' and env == {'TW_VALUE_1': '2026-01-11'}

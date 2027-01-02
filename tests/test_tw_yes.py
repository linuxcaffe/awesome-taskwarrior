"""tw 2.36.0: -y answers yes, to tw's questions and task's. A throwaway HOME and a real `task` (the one on PATH, and 2.6.2)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TASKS = [p for p in (shutil.which('task'), '/usr/local/bin/task') if p and os.access(p, os.X_OK)]
TASKS = list(dict.fromkeys(os.path.realpath(p) for p in TASKS))
INSTALLER = '''#!/usr/bin/env bash
if read -r line; then echo "$line" > "$HOME/asked"; fi
touch "$CONFIG_DIR/NAME.txt"; echo NAME >> "$HOME/ran"
echo "NAME|1.0|$CONFIG_DIR/NAME.txt||2027-01-01" >> "$CONFIG_DIR/.tw_manifest"
'''


@pytest.fixture(params=TASKS, ids=lambda p: Path(p).parent.parent.name)
def box(request, tmp_path):
    home, repo, bin_ = tmp_path / 'home', tmp_path / 'repo', tmp_path / 'bin'
    for d in (home / '.task/config', repo / 'registry.d', repo / 'installers', repo / 'recipes', bin_):
        d.mkdir(parents=True)
    shutil.copy(ROOT / 'tw', repo / 'tw')
    (bin_ / 'task').symlink_to(request.param)
    (home / '.taskrc').write_text('data.location=~/.task\nnews.version=9.9.9\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('TASK', 'TW_', 'XDG_'))}
    env.update(HOME=str(home), PATH=f"{bin_}:{env['PATH']}")
    for name in ('one', 'two'):
        (repo / f'registry.d/{name}.meta').write_text(f'name={name}\nversion=1.0\nfiles={name}.txt:config\ntags=x\n')
        (repo / f'installers/{name}.install').write_text(INSTALLER.replace('NAME', name))

    class Box:
        def run(self, *args, typed=''):
            r = subprocess.run([sys.executable, str(repo / 'tw'), *args], env=env, cwd=tmp_path, capture_output=True,
                               text=True, input=typed, timeout=60)
            self.out = r.stdout + r.stderr
            return r.returncode

        def add(self, *args):
            subprocess.run(['task', 'add', *args], env=env, capture_output=True, stdin=subprocess.DEVNULL)

        def tasks(self, *filter_):
            r = subprocess.run(['task', 'rc.verbose=nothing', *filter_, 'export'], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            return json.loads(r.stdout)
    b = Box()
    b.home, b.repo = home, repo
    return b


def test_yes_to_task_for_any_number(box):
    for i in range(5):
        box.add(f't{i}', '+x')
    box.add('mine')
    assert box.run('+x', 'delete') != 0 or len(box.tasks('status:deleted')) < 5         # as always without it
    assert box.run('-y', '+x', 'delete') == 0, box.out
    assert len(box.tasks('status:deleted')) == 5 and len(box.tasks('status:pending')) == 1


@pytest.mark.parametrize('command', [('modify', '+oops'), ('delete',), ('done',)])
def test_no_filter_is_still_asked(box, command):
    for i in range(4):
        box.add(f't{i}')
    box.run('--yes', *command)
    left = box.tasks('status:pending')
    assert len(left) == 4 and not any(t.get('tags') for t in left), box.out


def test_the_other_repeats_are_still_asked(box):
    with open(box.home / '.taskrc', 'a') as f:
        f.write('recurrence.limit=3\n')
    box.add('water', 'due:yesterday', 'recur:daily')
    box.run('rc.verbose=nothing', 'next')
    first = box.tasks('status:pending')
    assert first
    box.run('-y', first[0]['uuid'], 'delete')
    assert len(box.tasks('status:deleted')) <= 1, box.out


def test_what_follows_is_read_as_always(box):
    box.add('one')
    assert box.run('-y', '.', 'done') == 0 and len(box.tasks('status:completed')) == 1, box.out
    assert box.run('add', 'buy', '-y', 'glue') == 0 and box.tasks('status:pending')[0]['description'] == 'buy -y glue'
    assert box.run('-y', '--timing', 'add', 'two') == 0 and box.run('--timing', '-y', '+PENDING', 'done') == 0
    assert not box.tasks('status:pending'), box.out


def test_yes_to_tw_and_nothing_for_an_installer_to_read(box):
    assert box.run('-I', '+x', typed='y\n') == 1 and not (box.home / 'ran').exists()
    assert box.run('-y', '-I', '+x', typed='y\n') == 0, box.out
    assert (box.home / 'ran').read_text().split() == ['one', 'two'] and not (box.home / 'asked').exists()
    assert 'Go ahead? [Y/n]: yes' in box.out


def test_yes_adds_a_recipes_tasks(box):
    (box.repo / 'recipes/r.recipe').write_text('# R\n[a] First\n[b] Second  after: a\n')
    assert box.run('--recipe', 'r') == 0 and not box.tasks()
    for args in (('-y', '--recipe', 'r'), ('--recipe', 'r', '-y')):
        assert box.run(*args) == 0 and len(box.tasks()) == 2, box.out


def test_yes_to_an_update(box):
    box.run('-y', '-I', 'one')
    meta = box.repo / 'registry.d/one.meta'
    meta.write_text(meta.read_text().replace('1.0', '1.1'))
    box.run('-u')
    assert 'No terminal to ask' in box.out
    box.run('-u', '-y')
    assert 'Update all? [Y/n]: yes' in box.out

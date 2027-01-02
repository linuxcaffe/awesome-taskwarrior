"""tw 2.36.0: a look at Taskwarrior before anything is installed. Fake `task`s that only know their version; for the folder
beside 3.x an installer that puts a fake 2.6 there."""
import json
import os
import pty
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TASK = '#!/bin/sh\n[ "$1" != --version ] || echo VERSION\n'
SWITCH = '''#!/usr/bin/env bash
[ "$1" != install ] || [ -e "$HOME/refuse" ] || { printf '#!/bin/sh\\necho 2.6.5\\n' > "$FAKE_TASK"; chmod +x "$FAKE_TASK"; echo '[]' > "$HOME/tasks-from-3.4.1.json"; }
[ ! -e "$HOME/refuse" ]
'''


@pytest.fixture
def box(tmp_path):
    home, repo, bin_ = tmp_path / 'home', tmp_path / 'repo', tmp_path / 'bin'
    for d in (home / '.task/config', repo / 'registry.d', repo / 'installers', repo / 'recipes', bin_):
        d.mkdir(parents=True)
    shutil.copy(ROOT / 'tw', repo / 'tw')
    (home / '.taskrc').write_text('data.location=~/.task\n')
    for tool in ('bash', 'sh', 'env', 'python3', 'touch', 'chmod', 'dirname', 'cp', 'cat', 'git', 'mkdir'):
        (bin_ / tool).symlink_to(shutil.which(tool))
    env = {'HOME': str(home), 'PATH': str(bin_), 'LANG': 'C.UTF-8', 'TERM': 'dumb', 'FAKE_TASK': str(bin_ / 'task')}
    (repo / 'registry.d/one.meta').write_text('name=one\nversion=1.0\nfiles=one.txt:config\nrequires_taskwarrior=2.6.0\n')
    (repo / 'installers/one.install').write_text('echo one >> "$HOME/ran"\n')
    (repo / 'registry.d/taskwarrior.meta').write_text('name=taskwarrior\nversion=2.6.5-1\nfiles=x:script\n')
    (repo / 'installers/taskwarrior.install').write_text(SWITCH)

    class Box:
        def task(self, version):
            (bin_ / 'task').write_text(TASK.replace('VERSION', version))
            (bin_ / 'task').chmod(0o755)

        def run(self, *args, answers=None):
            cmd = [sys.executable, str(repo / 'tw'), *args]
            if answers is None:
                r = subprocess.run(cmd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
                self.out = r.stdout + r.stderr
                return r.returncode
            pid, fd = pty.fork()
            if not pid:
                os.execve(sys.executable, cmd, env)
            out, asked, answers, end = b'', 0, list(answers), time.time() + 60
            while time.time() < end:
                if select.select([fd], [], [], 1)[0]:
                    try:
                        out += os.read(fd, 65536)
                    except OSError:
                        break
                    while answers and out.count(b']: ') > asked:
                        asked += 1
                        os.write(fd, answers.pop(0).encode() + b'\n')
            self.out = out.decode(errors='replace').replace('\r', '')
            assert not answers, self.out
            return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    b = Box()
    b.home, b.repo, b.bin = home, repo, bin_
    b.ran = lambda: (home / 'ran').exists()
    (repo / 'recipes/r.recipe').write_text('# R\n# needs: 2.7: repeats without a hook\napp one\n')
    return b


@pytest.mark.parametrize('version', ['2.6.5', '2.7.0-dev', '2.10.0', 'odd'])
def test_silent_when_it_will_do(box, version):
    box.task(version)
    assert box.run('-I', 'one') == 0 and box.ran() and 'Taskwarrior' not in box.out, box.out


def test_an_older_one_is_told_once(box):
    box.task('2.6.2')
    assert box.run('-I', 'one') == 0 and box.ran() and '2.6.5 is the same with fixes' in box.out
    assert box.run('--recipe', 'r', '-y') == 0 and 'with fixes' not in box.out


@pytest.mark.parametrize('args', [('-I', 'one'), ('-y', '-I', 'one'), ('-I', '+x'), ('--recipe', 'r', '-y'), ('-u',), ('-u', 'one'), ('-y', '-I', 'taskwarrior')])
def test_3x_without_a_terminal_or_with_yes_stops(box, args):
    box.task('3.4.1')
    assert box.run(*args) == 1 and 'This is Taskwarrior 3.4.1' in box.out and not box.ran()
    assert not (box.home / 'tasks-from-3.4.1.json').exists() and '3.4.1' in (box.bin / 'task').read_text()


def test_3x_dry_run_and_lists_go_on(box):
    box.task('3.4.1')
    assert box.run('-I', 'one', '--dry-run') == 0 and 'This is Taskwarrior 3' in box.out
    assert box.run('--recipe') == 0 and 'This is' not in box.out


@pytest.mark.parametrize('answer, code', [('3', 0), ('', 0), ('x', 0)])
def test_3x_stop(box, answer, code):
    box.task('3.4.1')
    assert box.run('-I', 'one', answers=[answer]) == code and 'Nothing installed' in box.out and not box.ran()


def test_3x_switch_then_go_on(box):
    box.task('3.4.1')
    assert box.run('-I', 'one', answers=['1']) == 0 and box.ran() and 'task import ~/tasks-from-3.4.1.json' in box.out, box.out


def test_3x_switch_refused(box):
    box.task('3.4.1')
    (box.home / 'refuse').touch()
    assert box.run('-I', 'one', answers=['1']) == 1 and 'Nothing else installed' in box.out and not box.ran()


def test_none(box):
    assert box.run('-I', 'one') == 0 and box.ran() and "isn't installed: tw -I taskwarrior" in box.out
    assert box.run('-I', 'one', answers=['n']) == 0 and not (box.bin / 'task').exists()
    assert box.run('-I', 'one', answers=['']) == 0 and (box.bin / 'task').exists(), box.out


def test_an_app_that_needs_a_newer_one(box):
    box.task('2.5.3')
    assert box.run('-I', 'one') == 1 and 'needs Taskwarrior 2.6.0 or later, and this is 2.5.3' in box.out and not box.ran()


def test_needs_is_said_to_who_lacks_it(box):
    box.task('2.6.5')
    box.run('--recipe', 'r', '--dry-run')
    assert "Needs Taskwarrior 2.7, and this is 2.6.5, so it won't work here: repeats without a hook" in box.out
    box.task('2.7.0')
    box.run('--recipe', 'r', '--dry-run')
    assert "won't work here" not in box.out


INSTALL_SH = '''#!/usr/bin/env bash
[ -z "$(task --version)" ] || { echo "sees the other task"; exit 1; }
[ ! -e "$OUTER/refuse" ] || exit 1
env | cut -d= -f1 > "$HOME/env"
printf '#!/bin/sh\\n[ "$1" != --version ] || echo 2.6.5\\n' > "$HOME/.local/bin/task"
'''


@pytest.fixture
def beside(box, monkeypatch):
    """try_beside itself, with an installer that says what it was given"""
    import importlib.machinery
    import importlib.util
    (box.bin / 'cut').symlink_to(shutil.which('cut'))
    loader = importlib.machinery.SourceFileLoader('tw_cli_beside', str(ROOT / 'tw'))
    tw = importlib.util.module_from_spec(importlib.util.spec_from_loader('tw_cli_beside', loader))
    loader.exec_module(tw)
    box.task('3.4.1')
    for k in [k for k in os.environ if k.startswith(('TASK', 'TW_', 'XDG_', 'TERMUX'))]:
        monkeypatch.delenv(k)
    for k, v in (('HOME', box.home), ('PATH', box.bin), ('OUTER', box.home), ('TASKRC', box.home / '.taskrc')):
        monkeypatch.setenv(k, str(v))
    paths = tw.PathManager()
    manager = tw.AppManager(paths, normalize=False)

    def stage(name, meta):
        d = box.home.parent / 'stage'
        d.mkdir(exist_ok=True)
        (d / 'install.sh').write_text(INSTALL_SH)
        return d
    monkeypatch.setattr(manager, '_stage_downloads', stage)
    monkeypatch.setattr(manager.registry, 'get_meta', lambda name: tw.MetaFile(text='name=taskwarrior\nversion=2.6.5-1'))
    return manager


def test_beside_3x_is_a_home_of_its_own(box, beside, capfd):
    before = {p: p.read_bytes() for p in box.home.rglob('*') if p.is_file()}
    assert beside.try_beside() is True
    t = box.home / 'tw-try'
    told = (t / 'env').read_text().split()
    assert not [k for k in told if k.startswith(('TASK', 'TW_', 'XDG_')) or k.endswith('_DIR')]
    r = subprocess.run([str(t / 'start'), 'sh', '-c', 'task --version; echo $HOME; echo "[$TASKRC]"'], capture_output=True, text=True)
    assert r.stdout.split() == ['2.6.5', str(t), '[]'], r.stderr
    assert {p: p.read_bytes() for p in before} == before and '3.4.1' in (box.bin / 'task').read_text()
    assert beside.try_beside() is True and "there already" in capfd.readouterr().out


def test_beside_cleans_up_and_leaves_what_isnt_ours(box, beside, capfd):
    (box.home / 'refuse').touch()
    assert beside.try_beside() is False and not (box.home / 'tw-try').exists()
    (box.home / 'tw-try').mkdir()
    (box.home / 'tw-try/mine').write_text('x')
    assert beside.try_beside() is False and (box.home / 'tw-try/mine').read_text() == 'x'


# ── a real 3.x, kept for this (~/.local/share/task3, see its README) ──

PET = Path.home() / '.local/share/task3/bin/task'
TWOS = list(dict.fromkeys(os.path.realpath(p) for p in (shutil.which('task'), '/usr/local/bin/task') if p and os.access(p, os.X_OK)))
needs_pet = pytest.mark.skipif(not PET.exists(), reason='no Taskwarrior 3.x kept here')


@needs_pet
def test_a_real_3x_is_seen(box):
    (box.bin / 'task').symlink_to(PET)
    for tool in ('getent', 'id', 'cut', 'readlink'):
        (box.bin / tool).symlink_to(shutil.which(tool))
    assert box.run('-I', 'one') == 1 and 'This is Taskwarrior 3.' in box.out and not box.ran()
    assert not list((box.home / '.task').glob('*.sqlite3')), 'looking is not touching'


@needs_pet
@pytest.mark.parametrize('two', TWOS, ids=lambda p: Path(p).parent.parent.name)
def test_tasks_from_3x_arrive_whole(tmp_path, two):
    (tmp_path / '.task').mkdir()
    (tmp_path / '.taskrc').write_text('data.location=~/.task\nnews.version=9.9.9\nconfirmation=no\nverbose=nothing\nhooks=off\n'
                                      'uda.size.type=string\nuda.size.label=Size\n')
    env = {'HOME': str(tmp_path), 'PATH': os.environ['PATH'], 'LANG': 'C.UTF-8', 'TERM': 'dumb'}
    run = lambda exe, *a: subprocess.run(['task', *a], executable=exe, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    three = lambda *a: subprocess.run([str(PET), *a], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    three('add', 'plain "quoted" 🎒 [x]', 'project:home.garden', 'priority:H', '+shop', 'due:2037-05-10T14:30', 'size:big')
    three('1', 'annotate', 'note: https://example.org/?a=b')
    three('add', 'waits', 'wait:2037-03-01', 'scheduled:2037-02-20', 'until:2037-12-01')
    three('add', 'blocked', 'depends:1,2'), three('add', 'weekly', 'due:yesterday', 'recur:weekly'), three('next')
    for word in ('finished', 'gone', 'running'):
        three('add', word)
    three('/finished/', 'done'), three('/gone/', 'delete'), three('/running/', 'start')
    saved = tmp_path / 'tasks.json'
    saved.write_text(three('export').stdout)
    (tmp_path / 'two').mkdir()
    assert run(two, f'rc.data.location={tmp_path}/two', 'import', str(saved)).returncode == 0
    back = json.loads(run(two, f'rc.data.location={tmp_path}/two', 'rc.gc=off', 'rc.recurrence=no', 'export').stdout)

    def plain(tasks):
        return {t['uuid']: {k: sorted(v.split(',') if isinstance(v, str) else v) if k in ('tags', 'depends') else v
                            for k, v in t.items() if k not in ('id', 'urgency')} for t in tasks}
    first = plain(json.loads(saved.read_text()))
    assert len(first) >= 9 and plain(back) == first

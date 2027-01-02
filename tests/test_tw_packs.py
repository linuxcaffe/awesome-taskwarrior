"""tw 2.33.0: packs, an app's follow-up steps offered as tasks. A made-up registry and a throwaway HOME; tw runs for real,
in a terminal of its own where it asks, with a real `task` (each one in TASKS_BIN, or the one on PATH)."""
import importlib.machinery
import importlib.util
import json
import os
import pty
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
TW = ROOT / 'tw'
TASKS = [p for p in (shutil.which('task'), '/usr/local/bin/task') if p and os.access(p, os.X_OK)]
TASKS = list(dict.fromkeys(os.path.realpath(p) for p in TASKS))


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


tw = load('tw_cli_packs', TW)
ma = load('make_awesome_packs', ROOT / 'make-awesome.py')
INSTALLER = '''#!/usr/bin/env bash
set -euo pipefail
if [ "$1" = remove ]; then rm -f "$CONFIG_DIR/NAME.txt"; exit 0; fi
[ ! -e "$HOME/break-NAME" ] || exit 1
touch "$CONFIG_DIR/NAME.txt"
echo "NAME|VERSION|$CONFIG_DIR/NAME.txt||2027-01-01" >> "$CONFIG_DIR/.tw_manifest"
'''
PACK = '''# one: after installing
[connect] Connect it due:tomorrow +x "$(touch PWNED)"   done-if: config/connected
    one init ADDRESS
    then: one sync  [[wiki]] 🎒
[rule] Write a rule
[link] each-station: Link it on {station}
    on {station}: one --link
'''


@pytest.fixture(params=TASKS, ids=lambda p: Path(p).parent.parent.name)
def box(request, tmp_path):
    home, repo, bin_ = tmp_path / 'home', tmp_path / 'repo', tmp_path / 'bin'
    config = home / '.task' / 'config'
    for d in (config, home / '.task/hooks', home / '.task/.stations', repo / 'registry.d', repo / 'installers', bin_):
        d.mkdir(parents=True)
    shutil.copy(TW, repo / 'tw')
    (bin_ / 'task').symlink_to(request.param)
    (home / '.taskrc').write_text('data.location=~/.task\nnews.version=9.9.9\ncontext.other.read=+other\ncontext=other\n'
                                  'gittw.device=laptop\n')
    for name in ('laptop', 'phone'):
        (home / '.task/.stations' / name).write_text('')
    hook = home / '.task/hooks/on-add_mark.sh'                 # a hook that would be seen
    hook.write_text('#!/bin/sh\ntouch "$HOME/hook-ran"\ncat\n')
    hook.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(('TASK', 'TW_', 'XDG_'))}
    env.update(HOME=str(home), PATH=f"{bin_}:{env['PATH']}")

    def app(name, pack=None, version='1.0'):
        (repo / f'registry.d/{name}.meta').write_text(f'name={name}\nversion={version}\nfiles={name}.txt:config\n'
                                                      f'base_url={(repo / "files").as_uri()}\n')
        (repo / 'files').mkdir(exist_ok=True)
        (repo / f'files/{name}.txt').write_text('')
        (repo / f'installers/{name}.install').write_text(INSTALLER.replace('NAME', name).replace('VERSION', version))
        if pack:
            (repo / f'registry.d/{name}.pack').write_text(pack)

    def run(*args, answers=None):
        """answers: typed at a terminal; None: there is none"""
        cmd = [sys.executable, str(repo / 'tw'), *args]
        if answers is None:
            r = subprocess.run(cmd, env=env, cwd=tmp_path, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
            b.out = r.stdout + r.stderr
            return r.returncode
        master, slave = pty.openpty()
        p = subprocess.Popen(cmd, env=env, cwd=tmp_path, stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        os.close(slave)
        os.write(master, answers.encode())
        b.out = p.communicate(timeout=60)[0].decode()
        os.close(master)
        return p.returncode

    def task(*args, **kw):
        return subprocess.run(['task', 'rc.hooks=off', 'rc.context=', 'rc.verbose=nothing', 'rc.confirmation=no', 'rc.bulk=0', *args],
                              env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout

    def tasks(status=None):
        return {t['description']: t for t in json.loads(task('rc.json.array=on', 'export')) if status in (None, t['status'])}
    b = SimpleNamespace(home=home, repo=repo, config=config, app=app, run=run, task=task, tasks=tasks, tmp=tmp_path)
    app('one', PACK)
    app('plain')
    return b


ALL = ['Connect it due:tomorrow +x "$(touch PWNED)"', 'Write a rule', 'Link it on phone']


def test_enter_adds_them_as_they_are_written(box):
    assert box.run('-I', 'one', answers='\n') == 0, box.out
    assert 'a pack of 3 tasks' in box.out and 'Link it on laptop' not in box.out
    found = box.tasks('pending')
    assert sorted(found) == sorted(ALL), box.out
    t = found[ALL[0]]
    assert (t['project'], t['tags']) == ('tw.setup.one', ['pack']) and not {'due', 'priority'} & set(t)
    assert [a['description'] for a in t['annotations']] == ['one init ADDRESS', 'then: one sync  [[wiki]] 🎒']
    assert found[ALL[2]]['annotations'][0]['description'] == 'on phone: one --link'
    assert not (box.home / 'hook-ran').exists() and not list(box.tmp.rglob('PWNED'))
    assert 'task rc.context= project:tw.setup.one' in box.out           # a context is on: say how to see past it


def test_an_app_without_a_pack_says_nothing(box):
    assert box.run('-I', 'plain', answers='') == 0 and 'comes with' not in box.out and not (box.config / '.tw_packs').exists()


def test_no_terminal_adds_nothing_and_says_how(box):
    assert box.run('-I', 'one') == 0 and 'tw --packs one' in box.out and not box.tasks()
    assert box.run('-I', 'one', answers='\n') == 0 and len(box.tasks()) == 3       # so it is offered again


def test_choose_shows_the_notes_and_asks_for_each(box):
    assert box.run('-I', 'one', answers='choose\nn\n\nn\n') == 0
    assert 'one init ADDRESS' in box.out and list(box.tasks()) == ['Write a rule']


def test_no_is_remembered_until_asked_for(box):
    assert box.run('-I', 'one', answers='n\n') == 0 and not box.tasks()
    assert box.run('-I', 'one', answers='') == 0 and 'comes with a pack' not in box.out
    assert box.run('--packs', 'one', answers='\n') == 0 and sorted(box.tasks()) == sorted(ALL), box.out


@pytest.mark.parametrize('how', ['done', 'delete'])
def test_finished_and_deleted_ones_stay_so(box, how):
    assert box.run('-I', 'one', answers='\n') == 0
    box.task('Write', how)
    before = box.task('rc.json.array=on', 'export')
    (box.config / '.tw_packs').unlink()                                 # even when the list is lost
    for args in (('-I', 'one'), ('--packs', 'one')):
        assert box.run(*args, answers='\n') == 0 and 'comes with' not in box.out, box.out
    assert json.loads(box.task('rc.json.array=on', 'export')) == json.loads(before)


def test_what_you_changed_stays(box):
    box.run('-I', 'one', answers='\n')
    box.task('Write', 'modify', 'project:mine', 'Write two rules')
    assert box.run('--packs', 'one', answers='\n') == 0
    assert 'Write two rules' in box.tasks() and len(box.tasks()) == 3


def test_a_step_done_already_is_not_offered(box):
    (box.config / 'connected').write_text('')
    assert box.run('-I', 'one', answers='\n') == 0 and sorted(box.tasks()) == sorted(ALL[1:])
    assert box.run('--packs') == 0 and '(done already)' in box.out


def test_a_new_station_asks_for_its_own(box):
    box.run('-I', 'one', answers='\n')
    assert box.run('--packs', 'one') == 0 and 'Link it on laptop  (done already)' in box.out      # the installer did it
    rc = box.home / '.taskrc'
    rc.write_text(rc.read_text().replace('gittw.device=laptop', 'gittw.device=tablet'))
    assert box.run('--packs', 'one', answers='\n') == 0
    assert 'Link it on tablet' in box.tasks() and len(box.tasks()) == 4


def test_an_update_offers_only_what_is_new(box):
    box.run('-I', 'one', answers='n\n')
    box.app('one', PACK + '[more] One thing more\n', version='1.1')
    box.app('plain', version='1.0')
    meta = box.repo / 'registry.d/one.meta'
    meta.write_text(meta.read_text().replace('version=1.0', 'version=1.1'))
    assert box.run('-u', answers='y\n\n') == 0, box.out
    assert 'a pack of 1 task:' in box.out and list(box.tasks()) == ['One thing more'], box.out


def test_a_recipe_asks_once_and_needs_a_terminal_or_yes(box):
    box.app('two', '[go] Start two\n')
    (box.repo / 'recipes').mkdir()
    (box.repo / 'recipes/r.recipe').write_text('app one\napp two\n')
    assert box.run('--recipe', 'r') == 1 and not box.tasks()
    assert box.run('--recipe', 'r', answers='\n\n') == 0
    assert box.out.count('Add them') == 1 and len(box.tasks()) == 4 and 'project:tw.setup' in box.out


def test_yes_adds_them(box):
    box.app('two', '[go] Start two\n')
    (box.repo / 'recipes').mkdir()
    (box.repo / 'recipes/r.recipe').write_text('app one\napp two\n')
    assert box.run('--recipe', 'r', '--yes') == 0 and len(box.tasks()) == 4, box.out


def test_removing_offers_to_delete_the_unfinished(box):
    box.run('-I', 'one', answers='\n')
    box.task('Write', 'done')
    box.task('add', 'mine', 'project:tw.setup.one', '+pack')
    assert box.run('-r', 'one') == 0 and 'Still open' in box.out and len(box.tasks('pending')) == 3
    box.run('-I', 'one', answers='\n')
    assert box.run('-r', 'one', answers='\n') == 0 and len(box.tasks('pending')) == 3     # Enter is no here
    box.run('-I', 'one', answers='\n')
    assert box.run('-r', 'one', answers='y\n') == 0, box.out
    assert list(box.tasks('pending')) == ['mine'] and list(box.tasks('completed')) == ['Write a rule'], box.out


def test_a_failed_install_offers_nothing(box):
    (box.home / 'break-one').write_text('')
    assert box.run('-I', 'one', answers='\n') == 1 and 'comes with' not in box.out and not box.tasks()


def test_when_task_cannot_say_nothing_is_added(box):
    bad = box.tmp / 'bin/task'
    bad.unlink()
    bad.write_text('#!/bin/sh\necho "[]"\nexit 2\n')
    bad.chmod(0o755)
    assert box.run('-I', 'one', answers='\n') == 0 and "didn't answer" in box.out and 'Add them' not in box.out


def test_the_list_and_dry_runs(box):
    assert box.run('--packs') == 0 and 'None of your apps' in box.out
    assert box.run('-I', 'one', '--dry-run') == 0 and 'Would offer its pack' in box.out
    assert box.run('--packs', 'one', answers='\n') == 0 and 'Not installed' in box.out and not box.tasks()
    box.run('-I', 'one', answers='\n')
    box.task('Write', 'done')
    assert box.run('--packs') == 0 and 'Write a rule  (completed)' in box.out and '(task ' in box.out
    assert box.run('--packs', '--dry-run', 'one') == 0 and 'one init ADDRESS' in box.out
    assert box.run('--packs', 'plain') == 0 and 'no pack' in box.out
    assert box.run('--packs', 'nope') == 1


@pytest.mark.parametrize('text, says', [
    ('    a note\n', 'before the first step'), ('[A b] x\n', 'line 1'), ('[a]\n', 'line 1'), ('just words\n', 'line 1'),
    ('[a] x\n[a] y\n', 'a second [a]'), ('[a] on {station}\n', 'each-station'), ('[a] x\n  on {station}\n', 'each-station')])
def test_a_bad_pack_is_said_and_refused(tmp_path, text, says):
    with pytest.raises(ValueError, match='p.pack') as e:
        tw.Pack(text, 'p')
    assert says in str(e.value)
    (tmp_path / 'p.pack').write_text(text)
    assert says in ma.pack_trouble(tmp_path, 'p')


def test_control_codes_are_taken_out():
    t, = tw.Pack('[a] red \x1b[31m and \u202ehidden\n\tnote\x07\n', 'p').tasks(['x'])
    assert (t.description, t.notes) == ('red [31m and hidden', ('note',))


def test_the_uuids_never_change():
    assert tw.pack_uuid('gittw', 'connect', '') == '8e927d84-48f3-5ff7-84d1-330c66d0bb8e'


def test_packs_travel_with_the_index(tmp_path, monkeypatch):
    app, reg = tmp_path / 'app', tmp_path / 'reg'
    for d in (app, reg / 'registry.d'):
        d.mkdir(parents=True)
    (app / 'a.pack').write_text('[x] Do it\n')
    assert ma.pack_trouble(app, 'a') == '' and 'a.pack' in ma.pack_trouble(app, 'b')
    assert ma.copy_pack(app, 'a', reg) == ['registry.d/a.pack'] and ma.copy_pack(app, 'a', reg) == []
    text = ma.registry_index_text(reg)
    monkeypatch.setattr(tw, '_fetch', lambda url, **kw: text.encode() if url.endswith('index.json') else None)
    registry = tw.RegistryManager(SimpleNamespace(is_dev_mode=False, source=None))
    assert registry.get_pack('a').steps[0][2] == 'Do it' and registry.get_pack('b') is None
    (app / 'a.pack').unlink()
    assert ma.copy_pack(app, 'a', reg) == ['registry.d/a.pack'] and 'packs' not in json.loads(ma.registry_index_text(reg))

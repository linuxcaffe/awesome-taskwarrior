"""tw 2.32.0: `tw --recipe NAME`, a text file of apps and settings. A made-up registry and a throwaway HOME;
tw runs for real from a copy beside that registry, and a real `task` reads the settings."""
import importlib.machinery
import importlib.util
import json
import os
import pty
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TW = ROOT / 'tw'


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


tw = load('tw_cli_recipe', TW)
INSTALLER = '''#!/usr/bin/env bash
set -euo pipefail
[ ! -e "$HOME/break-NAME" ] || exit 1
echo NAME >> "$HOME/ran"
echo "alias.who=NAME" > "$CONFIG_DIR/NAME.rc"
INC="$CONFIG_DIR/included.rc"; [ -f "$INC" ] || INC="$TASKRC"
echo "include ~/.task/config/NAME.rc" >> "$INC"
echo "NAME|1.0|$CONFIG_DIR/NAME.rc||2027-01-01" >> "$CONFIG_DIR/.tw_manifest"
'''


@pytest.fixture
def box(tmp_path):
    home, repo = tmp_path / 'home', tmp_path / 'repo'
    for d in (home / '.task' / 'config', repo / 'registry.d', repo / 'installers', repo / 'recipes'):
        d.mkdir(parents=True)
    shutil.copy(TW, repo / 'tw')
    (home / '.taskrc').write_text('data.location=~/.task\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('TASK', 'TW_', 'XDG_'))}
    env['HOME'] = str(home)

    class Box:
        pass
    b = Box()
    b.home, b.repo, b.config, b.env = home, repo, home / '.task' / 'config', env
    b.rc = b.config / 'recipes.rc'

    def app(name, extra=''):
        (repo / 'registry.d' / f'{name}.meta').write_text(f'name={name}\nversion=1.0\nfiles={name}.rc:config\n{extra}')
        (repo / 'installers' / f'{name}.install').write_text(INSTALLER.replace('NAME', name))

    def recipe(name, text):
        (repo / 'recipes' / f'{name}.recipe').write_text(text)

    def run(*args):
        r = subprocess.run([sys.executable, str(repo / 'tw'), *args], env=env, cwd=tmp_path, capture_output=True,
                           text=True, stdin=subprocess.DEVNULL, timeout=60)
        b.out = r.stdout + r.stderr
        return r.returncode

    def get(key):
        return subprocess.run(['task', 'rc.hooks=off', '_get', f'rc.{key}'], env=env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL).stdout.strip()

    b.app, b.recipe, b.run, b.get = app, recipe, run, get
    b.ran = lambda: (home / 'ran').read_text().split() if (home / 'ran').exists() else []
    for name in ('one', 'two', 'zed'):
        app(name)
    recipe('base', '# What everyone needs\napp one\nalias.a=base\nalias.b=base\n')
    recipe('more', '\n# More of it\nuse base\napp two   # why not\napp one\n\nalias.b=more\n')
    return b


def test_apps_and_settings_used_recipe_first(box):
    assert box.run('--recipe', 'more', '--yes') == 0, box.out
    assert box.ran() == ['one', 'two']
    assert (box.get('alias.a'), box.get('alias.b')) == ('base', 'more')
    assert 'installed 2 of 2' in box.out


def test_it_wins_over_the_apps_and_yours_win_over_it(box):
    box.recipe('r', 'app zed\nalias.who=recipe\nalias.mine=recipe\n')
    with open(box.home / '.taskrc', 'a') as f:
        f.write('alias.mine=me\n')
    before = (box.home / '.taskrc').read_text()
    assert box.run('--recipe', 'r', '--yes') == 0, box.out
    assert box.get('alias.who') == 'recipe'
    assert box.get('alias.mine') == 'me'
    assert (box.home / '.taskrc').read_text().endswith(before)
    includes = [l for l in (box.config / 'apps.rc').read_text().splitlines() if l.startswith('include')]
    assert includes[-1].endswith('/recipes.rc') and len(includes) == 2
    assert box.run('--includes') == 0 and 'zed.rc recipes.rc' in box.out
    # and an app installed later doesn't get behind it
    assert box.run('-I', 'two') == 0
    assert box.get('alias.who') == 'recipe'


def test_again_is_nothing_to_do(box):
    assert box.run('--recipe', 'more', '--yes') == 0
    files = {f: f.read_bytes() for f in (box.rc, box.home / '.taskrc', box.config / 'apps.rc')}
    assert box.run('--recipe', 'more', '--yes') == 0 and 'Nothing to do' in box.out
    assert box.ran() == ['one', 'two'] and files == {f: f.read_bytes() for f in files}


def test_a_changed_recipe_replaces_its_own_part(box):
    box.recipe('other', 'alias.o=other\n')
    assert box.run('--recipe', 'base', '--yes') == 0 and box.run('--recipe', 'other', '--yes') == 0
    box.recipe('base', 'app one\nalias.a=new\n')
    assert box.run('--recipe', 'base', '--yes') == 0
    assert (box.get('alias.a'), box.get('alias.b'), box.get('alias.o')) == ('new', '', 'other')


def test_one_that_fails_doesnt_stop_the_rest_and_again_does_whats_left(box):
    (box.home / 'break-one').touch()
    assert box.run('--recipe', 'more', '--yes') == 1
    assert 'installed 1 of 2; failed: one' in box.out and box.ran() == ['two'] and box.get('alias.b') == 'more'
    (box.home / 'break-one').unlink()
    assert box.run('--recipe', 'more', '--yes') == 0 and box.ran() == ['two', 'one']


def test_dry_run_and_no_terminal_change_nothing(box):
    assert box.run('--recipe', 'more', '--dry-run') == 0
    assert 'To install:' in box.out and 'one, two' in box.out and 'alias.b=more' in box.out
    assert box.run('--recipe', 'more') == 1 and '--yes goes ahead' in box.out
    assert not box.ran() and not box.rc.exists() and not (box.config / 'apps.rc').exists()


@pytest.mark.parametrize('answer, ran', [(b'\n', ['one', 'two']), (b'n\n', [])])
def test_it_asks(box, answer, ran):
    master, slave = pty.openpty()
    p = subprocess.Popen([sys.executable, str(box.repo / 'tw'), '--recipe', 'more'], env=box.env, stdin=slave,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    os.close(slave)
    os.write(master, answer)
    out = p.communicate(timeout=60)[0].decode()
    os.close(master)
    assert p.returncode == 0 and 'Go ahead?' in out and box.ran() == ran


@pytest.mark.parametrize('text, says', [
    ('app nope\napp one\n', 'Not in the registry: nope'),
    ('use nope\n', 'No recipe nope'),
    ('use bad\n', 'use each other: bad -> bad'),
    ('app one\nrm -rf /\n', 'bad, line 2'),
    ('app one two\n', 'bad, line 1'),
    ('use ./other.recipe\n', "can't use a file"),
])
def test_a_bad_recipe_installs_nothing(box, text, says):
    box.recipe('bad', text)
    assert box.run('--recipe', 'bad', '--yes') == 1
    assert says in box.out and not box.ran() and not box.rc.exists()


def test_a_missing_include_never_stops_task(box):
    box.recipe('t', 'alias.t=1\ninclude nope.theme\n')
    assert box.run('--recipe', 'base', '--yes') == 0
    was = box.rc.read_text()
    assert box.run('--recipe', 't', '--yes') == 1 and "can't read the recipe's settings" in box.out
    assert box.rc.read_text() == was and box.get('alias.a') == 'base'


def test_one_of_your_own_and_what_it_uses(box, tmp_path):
    (tmp_path / 'sub').mkdir()
    (tmp_path / 'mine.recipe').write_text('# Mine\nuse base\nuse sub/part.recipe\n')
    (tmp_path / 'sub' / 'part.recipe').write_text('use ./deep.recipe\napp zed\n')
    (tmp_path / 'sub' / 'deep.recipe').write_text('alias.deep=1\n')
    assert box.run('--recipe', './mine.recipe', '--yes') == 0, box.out
    assert box.ran() == ['one', 'zed'] and box.get('alias.deep') == '1'


def test_not_for_this_station(box):
    box.app('desk', 'platforms=mobile\n')
    box.recipe('d', 'app desk\napp one\n')
    (box.home / '.taskrc').write_text('data.location=~/.task\ntw.platforms=desktop\n')
    assert box.run('--recipe', 'd', '--yes') == 0
    assert 'Not for this station' in box.out and box.ran() == ['one']


def test_settings_wait_when_the_includes_arent_in_order(box):
    """An older setup, apps' includes among its own: tw --includes moves those, and asks. Not in passing."""
    assert box.run('-I', 'one') == 0
    (box.config / 'apps.rc').unlink()
    (box.home / '.taskrc').write_text('data.location=~/.task\ninclude ~/.task/config/one.rc\n')
    was = (box.home / '.taskrc').read_text()
    box.recipe('s', 'alias.s=1\n')
    assert box.run('--recipe', 's', '--yes') == 0
    assert "aren't read until then" in box.out and (box.home / '.taskrc').read_text() == was


def test_list_and_mistakes(box):
    assert box.run('--recipe') == 0
    assert 'base' in box.out and 'What everyone needs  (1 app)' in box.out and 'More of it  (2 apps)' in box.out
    assert box.run('--recipe', 'base', 'more', '--dry-run') == 1 and 'one recipe at a time' in box.out
    assert box.run('--yes') == 1 and 'goes with --recipe' in box.out


def test_recipes_come_with_the_index(tmp_path, monkeypatch):
    ma = load('make_awesome_recipe', ROOT / 'make-awesome.py')
    for d in ('registry.d', 'recipes'):
        (tmp_path / d).mkdir()
    (tmp_path / 'registry.d' / 'a.meta').write_text('name=a\n')
    assert 'recipes' not in json.loads(ma.registry_index_text(tmp_path))
    (tmp_path / 'recipes' / 'r.recipe').write_text('app a\n')
    text = ma.registry_index_text(tmp_path)
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr(tw, '_fetch', lambda *a, **k: text.encode())
    paths = tw.PathManager()
    paths.is_dev_mode = False
    assert tw.RegistryManager(paths).list_recipes() == {'r': 'app a\n'}


def test_a_theme_beside_a_task_built_from_source_is_there(tmp_path, monkeypatch):
    """tw -r commented its include out: only /usr/share/taskwarrior was looked in."""
    rc = tmp_path / 'share/doc/task/rc'
    rc.mkdir(parents=True)
    (rc / 'x-256.theme').touch()
    (tmp_path / 'bin').mkdir()
    (tmp_path / 'bin' / 'task').write_text('#!/bin/sh\n')
    (tmp_path / 'bin' / 'task').chmod(0o755)
    monkeypatch.setenv('PATH', str(tmp_path / 'bin'))
    assert tw._include_target('x-256.theme', tmp_path / 'taskrc') == rc / 'x-256.theme'
    assert tw._include_target('y-256.theme', tmp_path / 'taskrc') is None


# ── by tag, and the registry's own recipes (2.34.0) ──

def test_install_by_tag(box):
    box.app('one', 'tags=focus, hook\n'), box.app('two', 'tags=focus\n'), box.app('zed', 'tags=hook\n')
    for args in (('-I', '+focus', '--dry-run'), ('-I', '--dry-run', '+focus'), ('-I', '+focus', '-zed', '--dry-run')):
        assert box.run(*args) == 0 and 'one, two' in box.out and not box.ran(), box.out
    assert box.run('-I', '+focus') == 1 and '--yes goes ahead' in box.out and not box.ran()
    assert box.run('-I', '+focus', '-hook', '--yes') == 0 and box.ran() == ['two'], box.out
    assert box.run('-I', '--yes', '+focus') == 0 and box.ran() == ['two', 'one'] and 'installed 1 of 1' in box.out
    assert box.run('-I', '+focus', '--yes') == 0 and 'Nothing to do' in box.out and not box.rc.exists()


def test_install_by_tag_asks(box):
    box.app('one', 'tags=focus\n')
    master, slave = pty.openpty()
    p = subprocess.Popen([sys.executable, str(box.repo / 'tw'), '-I', '+focus'], env=box.env, stdin=slave,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    os.close(slave)
    os.write(master, b'n\n')
    out = p.communicate(timeout=60)[0].decode()
    os.close(master)
    assert p.returncode == 0 and 'Go ahead?' in out and not box.ran()


@pytest.mark.parametrize('args, says', [(('+nope',), 'No app'), (('+focus', 'one'), 'one app at a time'), (('one', 'two'), 'one app at a time'),
                                        (('+focus', '--nope'), 'not a tag')])
def test_install_by_tag_refuses(box, args, says):
    box.app('one', 'tags=focus\n')
    assert box.run('-I', *args) == 1 and says in box.out and not box.ran(), box.out


def test_an_update_by_tag_can_be_a_dry_run(box):
    box.app('one', 'tags=focus\n')
    box.run('-I', 'one')
    meta = box.repo / 'registry.d/one.meta'
    meta.write_text(meta.read_text().replace('version=1.0', 'version=1.1'))
    assert box.run('-u', '+focus', '--dry-run') == 0 and 'one: v1.0 -> v1.1' in box.out and 'No terminal' not in box.out


def test_also_names_apps_and_installs_none(box):
    box.recipe('r', '# R\n# also: two, zed\napp one\n')
    box.run('-I', 'two')
    assert box.run('--recipe', 'r', '--yes') == 0 and 'Also worth a look:' in box.out and box.ran() == ['two', 'one']
    assert 'zed (tw -i APP)' in box.out and 'two, zed' not in box.out


def real():
    return tw.RegistryManager(type('P', (), {'is_dev_mode': True, 'source': None, 'local_registry': ROOT / 'registry.d'}))


def test_the_registrys_recipes_can_be_read_and_know_every_app():
    registry = real()
    apps, named = set(registry.list_apps()), set()
    for name in registry.list_recipes():
        r = tw.Recipe(name, registry)
        assert r.description and (r.apps or r.tasks) and set(r.apps + r.also) <= apps, name
        if name != 'everything':
            named |= {*r.apps, *r.also}
    assert named == apps, 'in no recipe, and not in an `# also:` line'
    assert set(tw.Recipe('everything', registry).apps) == apps


def test_their_settings_work(box):
    (box.home / 'all.rc').write_text('\n'.join(l for n in real().list_recipes() for ls in tw.Recipe(n, real()).sections.values() for l in ls))
    (box.home / '.taskrc').write_text('data.location=~/.task\nnews.version=9.9.9\nconfirmation=no\ninclude ~/all.rc\n')
    task = lambda *a: subprocess.run(['task', 'rc.verbose=nothing', *a], env=box.env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    task('add', 'milk', 'in', 'the', 'fridge'), task('add', 'project:home', 'sorted'), task('add', 'project:home', '+inbox', 'again'), task('log', 'finished')
    r = task('inbox')
    assert r.returncode == 0 and 'milk in the fridge' in r.stdout and 'again' in r.stdout \
        and 'sorted' not in r.stdout and 'finished' not in r.stdout, r.stdout + r.stderr

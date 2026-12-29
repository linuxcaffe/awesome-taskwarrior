"""tw 2.29.0: the last file read wins, so the apps' configs come first, from apps.rc, which only tw writes. Before, apps
and user shared included.rc and each update shuffled it: 20 orders from April to December 2026, and share.rc won over
the user's reports.rc unseen. Throwaway HOME, a real `task`; the installer does to the rc what the generated ones do."""
import importlib.machinery
import importlib.util
import itertools
import os
import shutil
import subprocess
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'
loader = importlib.machinery.SourceFileLoader('tw_cli_apps', str(TW))
spec = importlib.util.spec_from_loader('tw_cli_apps', loader)
tw = importlib.util.module_from_spec(spec)
loader.exec_module(tw)

# As make-awesome.py writes them: remove deletes the config and its line, install writes them
INSTALLER = r'''
set -e
[ "$FAIL" = "$1" ] && exit 1
RC="$CONFIG_DIR/NAME.rc"; INC="$CONFIG_DIR/included.rc"; [ -f "$INC" ] || INC="$TASKRC"
if [ "$1" = remove ]; then
    [ -n "$KEEP" ] || rm -f "$RC"
    sed -i -E "\%^[[:space:]]*#?[[:space:]]*include[[:space:]].*/NAME\.rc([[:space:]]|$)%d" "$INC"
    if [ -n "$CHECK" ]; then task rc.hooks=off _get rc.data.location; fi     # task still starts, right here
else
    [ -f "$RC" ] || echo "from.NAME=stock" > "$RC"
    grep -q "/NAME\.rc" "$INC" || echo "include ~/.task/config/NAME.rc" >> "$INC"
    echo "NAME|$VERSION|$RC||2026-12-29" >> "$CONFIG_DIR/.tw_manifest"
fi
'''


def inc(*names):
    return ''.join(f"{'#' if n[0] == '#' else ''}include ~/.task/config/{n.lstrip('#')}.rc\n" for n in names)


@pytest.fixture
def box(tmp_path, monkeypatch):
    for k, v in {'HOME': str(tmp_path), 'VERSION': '2.0'}.items():
        monkeypatch.setenv(k, v)
    for k in ('TASKRC', 'TASKDATA', 'XDG_STATE_HOME', 'FAIL', 'KEEP', 'CHECK'):
        monkeypatch.delenv(k, raising=False)
    cfg = tmp_path / '.task' / 'config'
    cfg.mkdir(parents=True)
    (tmp_path / '.taskrc').write_text('data.location=~/.task\nwho=taskrc\ninclude ~/.task/config/included.rc\n'
                                      'include ~/.task/local.rc\n')
    (cfg / 'included.rc').write_text('')
    (tmp_path / '.task' / 'local.rc').write_text('')

    class Box:
        home, taskrc, included, apps = tmp_path, tmp_path / '.taskrc', cfg / 'included.rc', cfg / 'apps.rc'
        config = cfg

        def __init__(self):
            self.am = tw.AppManager(tw.PathManager())
            self.am.registry.get_meta = lambda name: {'version': '3.0'}
            self.am.registry.get_installer = lambda name: self.stage(name, 'old')
            self.am._stage_downloads = lambda name, meta: self.stage(name, 'new').parent
            self.am._station_notes = lambda *a: None
            self.am.paths.is_dev_mode = False

        def stage(self, name, which):
            folder = tmp_path / f'{which}-{name}'
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir()
            (folder / f'{name}.install').write_text(INSTALLER.replace('NAME', name))
            return folder / f'{name}.install'

        def has(self, name, text='', version='1.0'):
            """An app installed earlier, its include wherever the test puts it."""
            (cfg / f'{name}.rc').write_text(text or f'from.{name}=mine\n')
            self.am.manifest.add(name, version, str(cfg / f'{name}.rc'))

        def lines(self):
            return ''.join(l for l in self.apps.read_text().splitlines(keepends=True) if 'include ' in l
                           and not l.startswith('# '))

        def get(self, key):
            r = subprocess.run(['task', 'rc.hooks=off', '_get', f'rc.{key}'], capture_output=True, text=True)
            assert r.returncode == 0, r.stdout + r.stderr
            return r.stdout.strip()

        def move(self, monkeypatch, answer='y'):
            monkeypatch.setattr(tw.sys.stdin, 'isatty', lambda: True, raising=False)
            monkeypatch.setattr('builtins.input', lambda *a: answer)
            return self.am.show_includes()
    return Box()


def test_a_newcomers_first_apps(box):
    for name in ('zed', 'abc', 'mid'):
        assert box.am.install(name)
    assert box.lines() == inc('abc', 'mid', 'zed')
    assert box.taskrc.read_text().splitlines()[1] == 'include ~/.task/config/apps.rc'
    assert box.included.read_text() == ''
    assert box.get('from.zed') == 'stock'


def test_without_an_included_rc(box):
    box.included.unlink()
    box.taskrc.write_text('data.location=~/.task\nfrom.abc=yours')         # no newline at the end
    assert box.am.install('abc')
    assert box.taskrc.read_text().endswith('data.location=~/.task\nfrom.abc=yours\n')
    assert box.get('from.abc') == 'yours'


def test_whatever_the_history_the_file_is_the_same(box):
    seen = set()
    for order in itertools.permutations(('a', 'b', 'c')):
        for name in order:
            assert box.am.install(name)
        assert box.am.update('b')
        seen.add((box.taskrc.read_text(), box.included.read_text(), box.apps.read_text()))
        for name in order[::-1]:
            assert box.am.remove(name)
        assert box.lines() == ''
    assert len(seen) == 1


def test_an_update_leaves_off_what_is_off(box):
    for name in ('a', 'b'):
        box.am.install(name)
    box.apps.write_text(box.apps.read_text().replace('include ~/.task/config/a', '#include ~/.task/config/a'))
    before = box.apps.read_text()
    assert box.am.update('a') and box.am.update('b')
    assert box.apps.read_text() == before and '#include ~/.task/config/a.rc' in before


def test_a_scrambled_file_is_put_right_by_the_next_change(box):
    for name in ('a', 'b', 'c'):
        box.am.install(name)
    good = box.apps.read_text()
    box.apps.write_text('<<<<<<<\n' + inc('c', 'a') + '=======\n')           # a merge gone wrong
    box.included.write_text(inc('b'))                                      # and an installer run by hand
    assert box.am.update('c')
    assert box.apps.read_text() == good and box.included.read_text() == ''


def test_task_starts_at_every_moment_of_a_removal(box, monkeypatch):
    monkeypatch.setenv('CHECK', '1')
    for name in ('a', 'b'):
        box.am.install(name)
    assert box.am.remove('a')                                             # the installer itself runs task
    assert box.lines() == inc('b')


def test_an_installer_that_keeps_the_config(box, monkeypatch):
    box.am.install('a')
    monkeypatch.setenv('KEEP', '1')
    assert box.am.remove('a')
    assert box.lines() == inc('a') and box.get('from.a') == 'stock'


@pytest.mark.parametrize('step', ['remove', 'install'])
def test_a_failed_update_changes_nothing(box, monkeypatch, step):
    for name in ('a', 'b'):
        box.am.install(name)
    box.am.manifest = tw.Manifest(box.am.paths.manifest_file)
    before = [f.read_text() for f in (box.taskrc, box.included, box.apps)]
    monkeypatch.setenv('FAIL', step)
    assert not box.am.update('a')
    assert [f.read_text() for f in (box.taskrc, box.included, box.apps)] == before
    assert box.get('from.a') == 'stock'


def old_setup(box, *order):
    for name in ('need', 'share'):
        box.has(name, f'from.{name}=app\nwho={name}\nboth={name}\n' if name == 'need' else '')
    (box.config / 'urgency.rc').write_text('both=yours\n')
    box.included.write_text(inc(*order))


def test_the_move_keeps_every_setting(box, monkeypatch, capsys):
    old_setup(box, 'share', 'need', 'urgency')
    box.taskrc.write_text(box.taskrc.read_text().replace('who=taskrc\n', ''))
    assert box.move(monkeypatch, answer='')
    out = capsys.readouterr().out
    assert 'Every setting keeps its value' in out and 'In order. The files as they were' in out
    assert box.lines() == inc('need', 'share') and box.included.read_text() == inc('urgency')
    assert (box.get('both'), box.get('who')) == ('yours', 'need')
    backup = next((box.home / '.local/state/tw').iterdir())
    assert (backup / 'included.rc').read_text() == inc('share', 'need', 'urgency')
    assert box.am.show_includes() and '[OK] In order' in capsys.readouterr().out


def test_the_move_says_what_changes_and_no_is_the_default(box, monkeypatch, capsys):
    old_setup(box, 'urgency', 'need', 'share')
    before = box.included.read_text(), box.taskrc.read_text()
    assert box.move(monkeypatch, answer='')
    out = capsys.readouterr().out
    assert '2 setting(s)' in out and 'now   need\n         then  yours' in out and 'then  taskrc' in out
    assert (box.included.read_text(), box.taskrc.read_text()) == before and not box.apps.exists()
    assert box.move(monkeypatch, answer='y') and (box.get('both'), box.get('who')) == ('yours', 'taskrc')


def test_an_install_never_moves_an_old_setup_in_passing(box, capsys):
    old_setup(box, 'need', 'share')
    assert box.am.install('new')
    assert box.included.read_text() == inc('need', 'share', 'new') and not box.apps.exists()
    assert 'tw --includes' in capsys.readouterr().out


def test_without_a_terminal_or_with_dry_run_it_only_shows(box, monkeypatch, capsys):
    old_setup(box, 'need')
    monkeypatch.setattr(tw.sys.stdin, 'isatty', lambda: False, raising=False)
    box.am.show_includes()
    monkeypatch.setattr(tw.sys.stdin, 'isatty', lambda: True, raising=False)
    box.am.show_includes(dry_run=True)
    assert not box.apps.exists()


def test_a_config_task_cannot_read_is_not_touched(box, monkeypatch, capsys):
    old_setup(box, 'need')
    box.included.write_text(inc('need', 'gone'))
    assert not box.move(monkeypatch)
    assert 'nothing changed' in capsys.readouterr().out and not box.apps.exists()


def test_yours_stay_yours(box, monkeypatch):
    """A file no app installed, and urgency.rc whatever the manifest says."""
    old_setup(box, 'need')
    box.has('tw-tweak', 'x=1\n')
    box.am.manifest.add('tw-tweak', '1', str(box.config / 'urgency.rc'))
    (box.config / 'own.rc').write_text('own=1\n')
    text = '# note\n' + inc('own', 'urgency')
    box.included.write_text(inc('need') + text)
    assert box.move(monkeypatch)
    assert box.lines() == inc('need') and box.included.read_text() == text


def test_an_update_never_ends_up_after_yours(box):
    """2.29.0 did, with a `# Yours` line above the user's files: installers append below it."""
    for name in ('a', 'b'):
        box.am.install(name)
    (box.config / 'urgency.rc').write_text('from.a=yours\n')
    text = '# Yours: read last\n' + inc('urgency')
    box.included.write_text(text)
    assert box.am.update('a') and box.am.install('c')
    assert box.included.read_text() == text and box.lines() == inc('a', 'b', 'c')
    assert box.get('from.a') == 'yours'


def test_a_linked_taskrc_stays_a_link(box):
    real = box.home / '.task' / '.taskrc'
    real.write_text(box.taskrc.read_text())
    box.taskrc.unlink()
    box.taskrc.symlink_to(real)
    assert box.am.install('a')
    assert box.taskrc.is_symlink() and 'apps.rc' in real.read_text()


def test_an_app_without_a_config_leaves_the_files_alone(box):
    before = box.taskrc.read_text()
    box.am._order_includes(box.am._rc_order())
    assert box.taskrc.read_text() == before and not box.apps.exists()


def test_the_flag(box):
    r = subprocess.run([os.sys.executable, str(TW), '--includes', '--dry-run'], capture_output=True, text=True)
    assert r.returncode == 0 and 'In order' in r.stdout, r.stdout + r.stderr

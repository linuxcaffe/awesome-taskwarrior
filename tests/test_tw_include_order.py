"""tw 2.28.0: the last include wins, and tw -u moved an app's to the end, after the user's own files: share.rc
came after reports.rc, need.rc after urgency.rc (20 orders in one included.rc, April to December 2026).
Throwaway HOME only; the installers here are small ones that do to the rc what the generated ones do."""
import importlib.machinery
import importlib.util
import itertools
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'
loader = importlib.machinery.SourceFileLoader('tw_cli_order', str(TW))
spec = importlib.util.spec_from_loader('tw_cli_order', loader)
tw = importlib.util.module_from_spec(spec)
loader.exec_module(tw)

# As make-awesome.py writes them: remove deletes the line, install appends it (or uncomments one)
INSTALLER = r'''
RC="$CONFIG_DIR/included.rc"; [ -f "$RC" ] || RC="$TASKRC"
if [ "$1" = remove ]; then
    sed -i -E "\%^[[:space:]]*#?[[:space:]]*include[[:space:]].*/NAME\.rc([[:space:]]|$)%d" "$RC"
elif grep -qE "^#[[:space:]]*include.*/NAME\.rc" "$RC"; then
    sed -i -E "s|^#[[:space:]]*(include.*/NAME\.rc).*|\1|" "$RC"
elif ! grep -q "/NAME.rc" "$RC"; then
    echo "include ~/.task/config/NAME.rc" >> "$RC"
fi
[ -z "$FAIL" ]
'''


def inc(*names):
    return ''.join(f'include ~/.task/config/{n}.rc\n' for n in names)


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('TASKRC', raising=False)
    cfg = tmp_path / '.task' / 'config'
    cfg.mkdir(parents=True)
    for n in ('a', 'b', 'c', 'x', 'urgency', 'reports'):
        (cfg / f'{n}.rc').write_text('')
    (tmp_path / '.taskrc').write_text('data.location=~/.task\ninclude ~/.task/config/included.rc\n')

    class Box:
        am = tw.AppManager(tw.PathManager())
        rc = cfg / 'included.rc'
        home = tmp_path

        def run(self, *steps, name='x'):
            script = tmp_path / 'x.install'
            script.write_text(INSTALLER.replace('NAME', name))
            return [self.am._run_installer(script, s) for s in steps]

        def update(self, name='x'):
            with tw._keeping_include_order(self.am.paths, updating=True):
                return self.run('remove', 'install', name=name)
    return Box()


@pytest.mark.parametrize('order', list(itertools.permutations(('a', 'x', 'urgency'))))
def test_an_update_leaves_the_order_alone(box, order):
    text = '# mine\n' + inc(*order) + '\ntw.update_station = here\n'
    box.rc.write_text(text)
    box.update()
    assert box.rc.read_text() == text


def test_many_updates_later(box):
    text = inc('a', 'b', 'c') + '\n# Last: your own\n' + inc('urgency')
    box.rc.write_text(text)
    for name in ('c', 'a', 'b', 'a', 'c'):
        box.update(name)
    assert box.rc.read_text() == text


def test_off_stays_off_in_an_update_and_an_install_turns_it_on_in_place(box):
    text = inc('a') + '#include ~/.task/config/x.rc   # off\n' + inc('b')
    box.rc.write_text(text)
    box.update()
    assert box.rc.read_text() == text
    box.run('install')
    assert box.rc.read_text() == inc('a', 'x', 'b')


def test_a_new_one_goes_above_yours(box):
    box.rc.write_text(inc('a') + '\n# Last: your own\n' + inc('urgency', 'reports'))
    box.run('install')
    assert box.rc.read_text() == inc('a', 'x') + '\n# Last: your own\n' + inc('urgency', 'reports')


def test_a_yours_line_decides(box):
    box.rc.write_text(inc('a', 'urgency') + '\n# Yours, read last\n' + inc('b'))
    box.run('install')
    assert box.rc.read_text() == inc('a', 'urgency', 'x') + '\n# Yours, read last\n' + inc('b')


def test_nothing_of_yours_then_the_end(box):
    box.rc.write_text(inc('a'))
    box.run('install')
    assert box.rc.read_text() == inc('a', 'x')


def test_in_taskrc_above_local_rc(box):
    taskrc = box.home / '.taskrc'
    taskrc.write_text('data.location=~/.task\ncolor=on\ninclude ~/.task/local.rc')       # no newline at the end
    box.run('install')
    assert taskrc.read_text() == 'data.location=~/.task\ncolor=on\n' + inc('x') + 'include ~/.task/local.rc\n'


def test_a_linked_taskrc_stays_a_link(box):
    real, link = box.home / '.task' / '.taskrc', box.home / '.taskrc'
    real.write_text('include ~/.task/local.rc\n')
    link.unlink()
    link.symlink_to(real)
    box.run('install')
    assert link.is_symlink() and real.read_text() == inc('x') + 'include ~/.task/local.rc\n'


def test_remove_takes_only_its_own(box):
    box.rc.write_text(inc('a', 'x') + '# note\n' + inc('b'))
    box.run('remove')
    assert box.rc.read_text() == inc('a') + '# note\n' + inc('b')


def test_a_failed_update_leaves_the_order(box, monkeypatch):
    text = inc('x', 'a', 'urgency')
    box.rc.write_text(text)
    monkeypatch.setenv('FAIL', '1')
    assert box.update() == [False, False]
    assert box.rc.read_text() == text


def test_the_real_update_goes_through_it(box, monkeypatch):
    """tw -u itself, with a stage as _stage_downloads leaves it."""
    text = inc('x', 'a') + '\n' + inc('urgency')
    box.rc.write_text(text)
    stage = box.home / 'stage'
    stage.mkdir()
    (stage / 'x.install').write_text(INSTALLER.replace('NAME', 'x'))
    am = box.am
    am.manifest.add('x', '1.0', str(box.home / '.task/config/x.rc'))
    monkeypatch.setattr(am.registry, 'get_meta', lambda name: {'version': '2.0'})
    monkeypatch.setattr(am.registry, 'get_installer', lambda name: _copy(stage / 'x.install', box.home / 'old'))
    monkeypatch.setattr(am, '_stage_downloads', lambda name, meta: stage)
    monkeypatch.setattr(am, '_station_notes', lambda *a: None)
    assert am.update('x') is True
    assert box.rc.read_text() == text


def _copy(src, folder):
    folder.mkdir()
    (folder / src.name).write_text(src.read_text())
    return folder / src.name

"""tw 2.27.0: a station with a local.rc keeps its cmx set and filters in config/cmx.rc, not in the
.taskrc gittw shares between stations. Throwaway folders; the real `task` only reads them."""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'
loader = importlib.machinery.SourceFileLoader('tw_cli_cmx_station', str(TW))
spec = importlib.util.spec_from_loader('tw_cli_cmx_station', loader)
tw = importlib.util.module_from_spec(spec)
loader.exec_module(tw)

SHARED = ('data.location={home}/.task\ncontext.work.read=+work\ncontext.home.read=+home\n{extra}'
          '\n# This device only\ninclude ~/.task/local.rc\n{after}')


def make(tmp_path, monkeypatch, extra='', after='', local='tw.ui=vit\n', ignore='local.rc\n'):
    home = tmp_path / 'home'
    (home / '.task').mkdir(parents=True)
    (home / '.task/.taskrc').write_text(SHARED.format(home=home, extra=extra, after=after))
    (home / '.task/local.rc').write_text(local)
    if ignore is not None:
        (home / '.task/.gitignore').write_text(ignore)
    (home / '.taskrc').symlink_to('.task/.taskrc')
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.delenv('TASKRC', raising=False)
    monkeypatch.setattr(tw, 'CMX_STALE_MARKER', home / '.task/config/.cmx_stale')
    return home / '.task'


def keys(path):
    return dict(l.split('=', 1) for l in path.read_text().splitlines() if '=' in l and l[0] != '#')


def task(*args):
    return subprocess.run(['task', 'rc.hooks=off', 'rc.confirmation=no', 'rc.verbose=nothing', *args],
                          capture_output=True, text=True).stdout.split()


needs_task = pytest.mark.skipif(not shutil.which('task'), reason='needs task')


def test_the_set_goes_to_the_station_file(tmp_path, monkeypatch):
    t = make(tmp_path, monkeypatch)
    tw.Cmx().activate(['work', 'home'], silent=True)
    shared, own = (t / '.taskrc').read_text(), keys(t / 'config/cmx.rc')
    assert own['cmx.contexts'] == 'work,home'
    assert own['context.cmx.read'] == own['context.cmx:work,home.read'] == '( +work ) and ( +home )'
    assert 'context.cmx' not in shared and 'cmx.contexts' not in shared
    assert 'context=cmx:work,home\n' in shared, 'task context none must still find it there'
    assert (t / 'local.rc').read_text().endswith('include ~/.task/config/cmx.rc\n')
    assert (t / 'local.rc').read_text().startswith('tw.ui=vit\n')
    assert (t / '.gitignore').read_text().splitlines().count('config/cmx.rc') == 1
    assert (t.parent / '.taskrc').is_symlink()


@needs_task
def test_task_filters_by_the_set_and_can_clear_it(tmp_path, monkeypatch):
    make(tmp_path, monkeypatch, 'report.x.columns=description\nreport.x.labels=D\nreport.x.filter=status:pending\n')
    for words in (['both', '+work', '+home'], ['one', '+work'], ['none']):
        task('add', *words)
    tw.Cmx().activate(['work', 'home'], silent=True)
    assert task('x') == ['both']
    task('context', 'none')
    assert sorted(task('x')) == ['both', 'none', 'one']


def test_a_new_time_block_leaves_the_shared_file_alone(tmp_path, monkeypatch):
    t = make(tmp_path, monkeypatch)
    (t / 'local.rc').write_text('context.tod.read=-eve\n')
    tw.Cmx().activate(['work', 'tod'], silent=True)
    before = (t / '.taskrc').stat()
    (t / 'local.rc').write_text((t / 'local.rc').read_text().replace('-eve', '-morn'))
    tw.CMX_STALE_MARKER.touch()
    tw.Cmx().rebuild_if_stale()
    after = (t / '.taskrc').stat()
    assert keys(t / 'config/cmx.rc')['context.cmx.read'] == '( +work ) and ( -morn )'
    assert (before.st_ino, before.st_mtime_ns) == (after.st_ino, after.st_mtime_ns)


@pytest.mark.parametrize('after', ['', 'context.cmx.write=\ncontext=work\n'])
def test_keys_in_a_shared_file_move_once(tmp_path, monkeypatch, after):
    t = make(tmp_path, monkeypatch, 'cmx.contexts=work,home\ncontext.cmx.read=( +work ) and ( +home )\n', after)
    tw.Cmx().settle()
    shared = (t / '.taskrc').read_text()
    assert 'cmx' not in shared and 'context.work.read=+work\n' in shared
    assert ('context=work\n' in shared) == bool(after)
    own = keys(t / 'config/cmx.rc')
    assert own['cmx.contexts'] == 'work,home' and own['context.cmx.read'] == '( +work ) and ( +home )'
    files = [t / n for n in ('.taskrc', 'local.rc', '.gitignore', 'config/cmx.rc')]
    was = [(f.stat().st_ino, f.read_text()) for f in files]
    tw.Cmx().settle()
    assert [(f.stat().st_ino, f.read_text()) for f in files] == was


def test_a_paused_set_comes_back(tmp_path, monkeypatch):
    t = make(tmp_path, monkeypatch)
    tw.Cmx().activate(['work', 'home'], silent=True)
    tw.Cmx().pause()
    own = keys(t / 'config/cmx.rc')
    assert own['cmx.contexts'] == 'work,home' and own['context.cmx.read'] == ''
    assert 'context.cmx:work,home.read' not in own
    assert tw.Cmx().restore() == 0
    assert keys(t / 'config/cmx.rc')['context.cmx.read'] == '( +work ) and ( +home )'


def test_a_set_chosen_on_another_station_gets_its_filter_here(tmp_path, monkeypatch):
    t = make(tmp_path, monkeypatch, 'context=cmx:work,home\n')
    tw.Cmx().settle()
    own = keys(t / 'config/cmx.rc')
    assert own['context.cmx:work,home.read'] == '( +work ) and ( +home )' and own['cmx.contexts'] == 'work,home'


def test_a_set_with_a_context_this_station_lacks_says_so(tmp_path, monkeypatch, capsys):
    t = make(tmp_path, monkeypatch, 'context=cmx:geo,work\n')
    before = (t / '.taskrc').read_text()
    tw.Cmx().settle()
    assert "'geo'" in capsys.readouterr().err and (t / '.taskrc').read_text() == before


def test_another_stations_set_wins_over_the_one_kept_here(tmp_path, monkeypatch):
    t = make(tmp_path, monkeypatch, 'context.old.read=+old\n')
    tw.Cmx().activate(['work', 'old'], silent=True)
    rc = t / '.taskrc'
    rc.write_text(rc.read_text().replace('context=cmx:work,old', 'context=cmx:work,home'))
    tw.Cmx().settle()
    own = keys(t / 'config/cmx.rc')
    assert own['cmx.contexts'] == 'work,home' and 'context.cmx:work,old.read' not in own


def test_no_local_rc_works_as_before(tmp_path, monkeypatch):
    rc = tmp_path / 'rc'
    rc.write_text('context.work.read=+work\ncontext.home.read=+home\n')
    monkeypatch.setenv('TASKRC', str(rc))
    tw.Cmx().settle()
    tw.Cmx().activate(['work', 'home'], silent=True)
    assert keys(rc)['cmx.contexts'] == 'work,home' and sorted(os.listdir(tmp_path)) == ['rc']


def test_no_gitignore_is_made(tmp_path, monkeypatch):
    t = make(tmp_path, monkeypatch, ignore=None)
    tw.Cmx().activate(['work', 'home'], silent=True)
    assert not (t / '.gitignore').exists()


def test_local_rc_without_a_last_newline(tmp_path, monkeypatch):
    t = make(tmp_path, monkeypatch, local='tw.ui=vit')
    tw.Cmx().activate(['work', 'home'], silent=True)
    tw.Cmx().activate(['home', 'work'], silent=True)
    lines = (t / 'local.rc').read_text().splitlines()
    assert lines[0] == 'tw.ui=vit' and lines.count('include ~/.task/config/cmx.rc') == 1

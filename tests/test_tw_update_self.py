"""tw 2.25.0: `tw -u tw` updates tw itself (djp 2026-12-25; before, it printed install.sh's curl line),
and plain `tw -u` lists tw with the apps.

A copy of tw in a throwaway ~/.task/scripts, downloads faked, no network.
"""
import importlib.machinery
import importlib.util
import os
import re
import shutil
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'


def at_version(v):
    return re.sub(rb'^VERSION = "[^"]+"', b'VERSION = "%s"' % v.encode(), TW.read_bytes(), flags=re.M)


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('TASKRC', raising=False)
    monkeypatch.delenv('TW_TASK_DIR', raising=False)
    scripts = tmp_path / '.task' / 'scripts'
    scripts.mkdir(parents=True)
    (tmp_path / '.taskrc').write_text('')
    own = scripts / 'tw'
    own.write_bytes(at_version('5.0.0'))
    own.chmod(0o755)

    class World:
        target, web, asked, answer, tty = own, {'tw': at_version('5.1.0'), 'README.md': b'new readme'}, 0, '', True

        def run(self, *args):
            loader = importlib.machinery.SourceFileLoader('tw_cli_self', str(own))
            spec = importlib.util.spec_from_loader('tw_cli_self', loader)
            tw = importlib.util.module_from_spec(spec)
            loader.exec_module(tw)

            def ask(prompt=''):
                self.asked += 1
                return self.answer
            monkeypatch.setattr(tw, '_fetch', lambda url, **k: self.web.get(url.rsplit('/', 1)[1]))
            monkeypatch.setattr(tw.RegistryManager, 'list_apps', lambda s: ['x'])
            monkeypatch.setattr(tw.RegistryManager, 'get_metas', lambda s, names, **k: {})
            monkeypatch.setattr('sys.stdin.isatty', lambda: self.tty)
            monkeypatch.setattr('builtins.input', ask)
            monkeypatch.setattr('sys.argv', ['tw', *args])
            return tw.main()

        def version(self):
            return re.search(rb'^VERSION = "([^"]+)"', own.read_bytes(), re.M).group(1).decode()
    monkeypatch.setattr('sys.dont_write_bytecode', True)
    return World()


@pytest.mark.parametrize('args', [('-u', 'tw'), ('-u', 'awesome-taskwarrior'), ('-u',)])
def test_a_newer_tw_is_swapped_in_after_asking_once(world, args, capsys):
    assert world.run(*args) == 0
    assert (world.version(), world.asked) == ('5.1.0', 1)
    assert os.access(world.target, os.X_OK)
    assert (world.target.parents[1] / 'docs' / 'tw_README.md').read_bytes() == b'new readme'
    assert [f.name for f in world.target.parent.iterdir()] == ['tw']         # no download left behind
    assert 'v5.0.0 -> v5.1.0' in capsys.readouterr().out


@pytest.mark.parametrize('web, says', [('5.0.0', 'up to date'), ('4.9.0', 'newer than')])
def test_same_or_older_is_left_alone(world, web, says, capsys):
    world.web['tw'] = at_version(web)
    assert world.run('-u', 'tw') == 0
    assert (world.version(), world.asked) == ('5.0.0', 0) and says in capsys.readouterr().out


def test_no_or_no_terminal_changes_nothing(world):
    world.answer = 'n'
    assert world.run('-u', 'tw') == 0 and world.version() == '5.0.0'
    world.tty = False
    assert world.run('-u', 'tw') == 0 and world.version() == '5.0.0' and world.asked == 1


def test_dry_run_only_says(world, capsys):
    assert world.run('-u', 'tw', '--dry-run') == 0
    assert (world.version(), world.asked) == ('5.0.0', 0)
    out = capsys.readouterr().out
    assert '5.0.0' in out and '5.1.0' in out


@pytest.mark.parametrize('broken', [b'VERSION = "5.1.0"\nraise SystemExit(3)\n', b'VERSION = "5.1.0"\ndef (', b'<html>', None])
def test_a_download_that_does_not_run_is_not_installed(world, broken):
    world.web['tw'] = broken
    assert world.run('-u', 'tw') == 1
    assert world.version() == '5.0.0' and [f.name for f in world.target.parent.iterdir()] == ['tw']


def test_another_station_updates_only_when_told(world):
    (world.target.parents[2] / '.taskrc').write_text('tw.update_station=yoga\ngittw.device=s5\n')
    world.answer = 'n'
    assert world.run('-u', 'tw') == 1 and world.version() == '5.0.0'


def test_a_link_to_a_checkout_is_left_alone(world, tmp_path, capsys):
    real = tmp_path / 'repo-tw'
    shutil.move(world.target, real)
    world.target.symlink_to(real)
    assert world.run('-u', 'tw') == 1
    assert world.target.is_symlink() and world.version() == '5.0.0' and 'git' in capsys.readouterr().out


def test_a_tag_leaves_tw_out(world):
    assert world.run('-u', '+hook') == 0 and world.version() == '5.0.0'

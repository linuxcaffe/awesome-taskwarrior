"""make-awesome 4.20.0: the registry follows the app, never leads (fleet anti-drift plan, guard A.1/A.5).

2026-12-08, vit 1.4.11: --push recalculated vit.meta's checksums, and the commit sat silent for ~2 min
(vit's pre-commit hook, under capture_output). The user pressed Ctrl-C, ran --push again and answered
`n` to "Commit and push these files?" to skip the slow commit. make-awesome said "Skipping project
commit", then pushed the registry with the new checksums: the registry promised files GitHub didn't
have until vit.meta was committed and pushed by hand.

Now the registry is pushed only when the branch that installs are fetched from (base_url's, on the
repo= remote) has the app's HEAD and no tracked file is uncommitted. Anything else stops the run, and
says the registry is unchanged. Throwaway repos and registry only (HOME and SCRIPT_DIR monkeypatched).
"""
import hashlib
import importlib.machinery
import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
_ld = importlib.machinery.SourceFileLoader('make_awesome_registry_follows', str(ROOT / 'make-awesome.py'))
_sp = importlib.util.spec_from_loader('make_awesome_registry_follows', _ld)
ma = importlib.util.module_from_spec(_sp)
_ld.exec_module(ma)


def git(*args, cwd=None):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


ONE = sha('one\n')


def init(d, remote, branch='main'):
    git('init', '-q', '--bare', '-b', branch, str(remote))
    for cmd in (['init', '-q', '-b', branch], ['config', 'user.email', 't@t'], ['config', 'user.name', 't'],
                ['add', '-A'], ['commit', '-qm', 'one'], ['remote', 'add', 'origin', str(remote)],
                ['push', '-q', '-u', 'origin', branch]):
        git(*cmd, cwd=d)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """HOME/dev/demo (the app, base_url branch `rel`, repo= its bare remote) and HOME/dev/awesome-taskwarrior."""
    home = tmp_path / 'home'
    app, reg = home / 'dev' / 'demo', home / 'dev' / 'awesome-taskwarrior'
    app_remote, reg_remote = tmp_path / 'app.git', tmp_path / 'reg.git'
    app.mkdir(parents=True)
    (app / 'demo.py').write_text('one\n')
    (app / 'demo.install').write_text('#!/bin/bash\n')
    (app / 'demo.meta').write_text(
        f'name=demo\nversion=1.1\nrepo={app_remote}\n'
        f'base_url=https://raw.githubusercontent.com/x/demo/rel\n'
        f'files=demo.py:script\nchecksums={ONE}\n')
    init(app, app_remote, branch='rel')
    for sub in ('registry.d', 'installers'):
        (reg / sub).mkdir(parents=True)
    (reg / 'README.md').write_text('readme\n')
    (reg / 'registry.d' / 'demo.meta').write_text('name=demo\nversion=1.0\n')
    init(reg, reg_remote)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setattr(ma, 'SCRIPT_DIR', reg)
    monkeypatch.setenv('FLEET_REGISTRY_DIR', str(reg / 'registry.d'))   # the pre-push guard's registry
    monkeypatch.setattr(ma, '_verify_published', lambda path: True)   # no network (4.21.0's check)
    monkeypatch.chdir(app)
    return SimpleNamespace(app=app, reg=reg, app_remote=app_remote, reg_remote=reg_remote)


def remote_head(remote, branch='main'):
    return git('rev-parse', branch, cwd=remote)


def answer(monkeypatch, text):
    monkeypatch.setattr('builtins.input', lambda prompt='': text)


# --- the 2026-12-08 half-release ---------------------------------------------------------------

def test_answering_n_stops_the_run_and_leaves_the_registry_alone(world, monkeypatch, capsys):
    (world.app / 'demo.py').write_text('two\n')                  # checksums go stale: .meta dirty
    reg_before = remote_head(world.reg_remote)
    answer(monkeypatch, 'n')
    assert ma.cmd_push(SimpleNamespace(dry_run=False), 'rel 1.1') == 1
    assert remote_head(world.reg_remote) == reg_before
    out = ''.join(capsys.readouterr())
    assert 'registry is unchanged' in out
    assert 'Push complete' not in out


def test_n_on_push_project_repo_is_not_success(world, monkeypatch):
    (world.app / 'demo.py').write_text('two\n')
    answer(monkeypatch, 'n')
    assert ma.push_project_repo('msg') is False


# --- what "landed" means ------------------------------------------------------------------------

def test_a_pushed_clean_app_has_landed(world):
    assert ma._app_landed(world.app) is None


def test_a_commit_not_on_the_base_url_branch_has_not_landed(world):
    (world.app / 'demo.py').write_text('two\n')
    git('commit', '-qam', 'two', cwd=world.app)                  # committed, never pushed
    reason = ma._app_landed(world.app)
    assert reason and 'rel' in reason


def test_pushed_to_another_branch_has_not_landed(world):
    """Installs fetch base_url's branch: an upstream on a feature branch doesn't count."""
    git('checkout', '-qb', 'feature', cwd=world.app)
    (world.app / 'demo.py').write_text('two\n')
    git('commit', '-qam', 'two', cwd=world.app)
    git('push', '-q', '-u', 'origin', 'feature', cwd=world.app)
    reason = ma._app_landed(world.app)
    assert reason and 'rel' in reason


def test_uncommitted_tracked_changes_have_not_landed(world):
    (world.app / 'demo.meta').write_text((world.app / 'demo.meta').read_text() + 'tags=x\n')
    reason = ma._app_landed(world.app)
    assert reason and 'demo.meta' in reason


def test_an_untracked_stray_file_does_not_block(world):
    (world.app / 'notes.txt').write_text('scratch\n')
    assert ma._app_landed(world.app) is None


def test_an_unreachable_remote_has_not_landed(world, tmp_path):
    meta = world.app / 'demo.meta'
    meta.write_text(meta.read_text().replace(str(world.app_remote), str(tmp_path / 'nowhere.git')))
    git('commit', '-qam', 'repo moved', cwd=world.app)
    reason = ma._app_landed(world.app)
    assert reason and 'nowhere.git' in reason


def test_without_repo_or_base_url_the_upstream_is_the_judge(world):
    meta = world.app / 'demo.meta'
    meta.write_text('name=demo\nversion=1.1\nfiles=demo.py:script\nchecksums=x\n')
    git('commit', '-qam', 'bare meta', cwd=world.app)
    assert ma._app_landed(world.app) is not None                 # committed, not pushed
    git('push', '-q', cwd=world.app)
    assert ma._app_landed(world.app) is None


def test_no_upstream_is_not_success(world, monkeypatch):
    git('branch', '--unset-upstream', cwd=world.app)
    assert ma.push_project_repo('msg') is False


# --- cmd_push end to end ------------------------------------------------------------------------

def test_a_full_push_lands_the_app_then_the_registry(world, monkeypatch):
    (world.app / 'demo.py').write_text('two\n')
    answer(monkeypatch, 'y')
    assert ma.cmd_push(SimpleNamespace(dry_run=False), 'rel 1.1') == 0
    assert remote_head(world.app_remote, 'rel') == git('rev-parse', 'HEAD', cwd=world.app)
    assert sha('two\n') in (world.reg / 'registry.d' / 'demo.meta').read_text()
    assert remote_head(world.reg_remote) == git('rev-parse', 'HEAD', cwd=world.reg)


def test_a_push_that_does_not_reach_the_base_url_branch_stops_before_the_registry(world, monkeypatch, capsys):
    """Pushed fine, but to `feature`: tw -I still fetches `rel`, so the registry must wait."""
    git('checkout', '-qb', 'feature', cwd=world.app)
    git('push', '-q', '-u', 'origin', 'feature', cwd=world.app)
    (world.app / 'demo.py').write_text('two\n')
    reg_before = remote_head(world.reg_remote)
    answer(monkeypatch, 'y')
    assert ma.cmd_push(SimpleNamespace(dry_run=False), 'rel 1.1') == 1
    assert remote_head(world.reg_remote) == reg_before
    assert 'registry is unchanged' in ''.join(capsys.readouterr())


# --- fleet push (A.5) ---------------------------------------------------------------------------

def test_fleet_push_leaves_out_an_app_that_has_not_landed(world, monkeypatch, capsys):
    """A clean repo with an unpushed commit and a stale registry copy used to be synced (SYNC)."""
    meta = world.app / 'demo.meta'
    meta.write_text(meta.read_text().replace('version=1.1', 'version=1.2'))
    git('commit', '-qam', '1.2', cwd=world.app)                  # not pushed
    reg_before = remote_head(world.reg_remote)
    apps = [{'name': 'demo', 'path': world.app, 'skip': False}]
    assert ma.cmd_fleet_push(apps, 'sweep') == 1
    assert remote_head(world.reg_remote) == reg_before
    assert 'version=1.0' in (world.reg / 'registry.d' / 'demo.meta').read_text()
    out = ''.join(capsys.readouterr())
    assert 'demo' in out and 'not landed' in out

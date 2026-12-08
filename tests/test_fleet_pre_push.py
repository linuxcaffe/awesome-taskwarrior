"""lib/fleet-pre-push and make-awesome 4.22.0's install of it (anti-drift plan, guard B).

A push to the branch tw -I installs from must not change a code file the registry lists: tw checks
those against the registry's checksums, so every fresh install would fail until the registry caught
up. A publish (make-awesome --push, MAKE_AWESOME_PUBLISH) only has to match its own .meta, since the
registry follows it. :doc entries never block. Real `git push`es in throwaway repos; the hook reads
a throwaway registry (FLEET_REGISTRY_DIR).
"""
import hashlib
import importlib.machinery
import importlib.util
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / 'lib' / 'fleet-pre-push'
_ld = importlib.machinery.SourceFileLoader('make_awesome_pre_push', str(ROOT / 'make-awesome.py'))
_sp = importlib.util.spec_from_loader('make_awesome_pre_push', _ld)
ma = importlib.util.module_from_spec(_sp)
_ld.exec_module(ma)


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def git(*args, cwd, env=None, check=True):
    r = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True,
                       env={**os.environ, **(env or {})})
    if check and r.returncode != 0:
        raise AssertionError(r.stderr)
    return r


def meta(code, doc, branch='main'):
    return (f'name=demo\nversion=1.0\nrepo=x\nbase_url=https://raw.githubusercontent.com/x/demo/{branch}\n'
            f'files=demo.py:script,README.md:doc\nchecksums={sha(code)},{sha(doc)}\n')


@pytest.fixture
def repo(tmp_path, monkeypatch):
    app, remote, reg = tmp_path / 'demo', tmp_path / 'demo.git', tmp_path / 'registry.d'
    app.mkdir(), reg.mkdir()
    (app / 'demo.py').write_text('one\n')
    (app / 'README.md').write_text('readme\n')
    (app / 'demo.meta').write_text(meta('one\n', 'readme\n'))
    (reg / 'demo.meta').write_text(meta('one\n', 'readme\n'))
    git('init', '-q', '--bare', '-b', 'main', str(remote), cwd=tmp_path)
    for cmd in (['init', '-q', '-b', 'main'], ['config', 'user.email', 't@t'], ['config', 'user.name', 't'],
                ['add', '-A'], ['commit', '-qm', 'one'], ['remote', 'add', 'origin', str(remote)],
                ['push', '-q', '-u', 'origin', 'main']):
        git(*cmd, cwd=app)
    monkeypatch.setenv('FLEET_REGISTRY_DIR', str(reg))
    monkeypatch.delenv('MAKE_AWESOME_PUBLISH', raising=False)
    assert ma.install_fleet_hook(app) == 'installed'
    return SimpleNamespace(app=app, remote=remote, reg=reg)


def commit(app, **files):
    for name, text in files.items():
        (app / name.replace('_', '.')).write_text(text)
    git('commit', '-qam', 'change', cwd=app)


def remote_head(r, branch='main'):
    return git('rev-parse', branch, cwd=r.remote).stdout.strip()


# --- the hook -----------------------------------------------------------------------------------

def test_a_code_change_pushed_by_hand_is_refused(repo):
    commit(repo.app, demo_py='two\n')
    before = remote_head(repo)
    r = git('push', '-q', cwd=repo.app, check=False)
    assert r.returncode != 0
    assert 'demo.py (script)' in r.stderr and 'make-awesome.py --push' in r.stderr and '--no-verify' in r.stderr
    assert remote_head(repo) == before


def test_a_doc_change_passes(repo):
    commit(repo.app, README_md='readme, typo fixed\n')
    assert git('push', '-q', cwd=repo.app, check=False).returncode == 0


def test_a_hand_recalculated_meta_is_still_refused(repo):
    """The pushed .meta matching isn't enough: tw -I checks the registry's checksums."""
    m = repo.app / 'demo.meta'
    commit(repo.app, demo_py='two\n', demo_meta=meta('two\n', 'readme\n'))
    assert git('push', '-q', cwd=repo.app, check=False).returncode != 0


def test_a_publish_matching_its_own_meta_passes(repo):
    commit(repo.app, demo_py='two\n', demo_meta=meta('two\n', 'readme\n'))
    r = git('push', '-q', cwd=repo.app, env={'MAKE_AWESOME_PUBLISH': '1'}, check=False)
    assert r.returncode == 0, r.stderr


def test_a_publish_with_a_stale_meta_is_refused(repo):
    commit(repo.app, demo_py='two\n')
    r = git('push', '-q', cwd=repo.app, env={'MAKE_AWESOME_PUBLISH': '1'}, check=False)
    assert r.returncode != 0 and 'demo.meta in this commit' in r.stderr


def test_another_branch_passes(repo):
    git('checkout', '-qb', 'wip', cwd=repo.app)
    commit(repo.app, demo_py='two\n')
    assert git('push', '-q', '-u', 'origin', 'wip', cwd=repo.app, check=False).returncode == 0


def test_the_base_url_branch_is_the_registrys(repo):
    """vit installs from 1.3: a push to main is free, a push to 1.3 is checked."""
    (repo.reg / 'demo.meta').write_text(meta('one\n', 'readme\n', branch='1.3'))
    commit(repo.app, demo_py='two\n')
    assert git('push', '-q', cwd=repo.app, check=False).returncode == 0
    assert git('push', '-q', 'origin', 'HEAD:refs/heads/1.3', cwd=repo.app, check=False).returncode != 0


def test_an_app_the_registry_does_not_know_passes(repo):
    (repo.reg / 'demo.meta').unlink()
    commit(repo.app, demo_py='two\n')
    assert git('push', '-q', cwd=repo.app, check=False).returncode == 0


def test_a_deleted_code_file_is_refused(repo):
    git('rm', '-q', 'demo.py', cwd=repo.app)
    git('commit', '-qm', 'gone', cwd=repo.app)
    r = git('push', '-q', cwd=repo.app, check=False)
    assert r.returncode != 0 and 'missing' in r.stderr


def test_tags_and_branch_deletions_pass(repo):
    git('push', '-q', 'origin', 'main:refs/heads/old', cwd=repo.app)
    commit(repo.app, demo_py='two\n')
    git('tag', 'v2', cwd=repo.app)
    assert git('push', '-q', 'origin', 'v2', cwd=repo.app, check=False).returncode == 0
    assert git('push', '-q', 'origin', ':old', cwd=repo.app, check=False).returncode == 0


def test_no_verify_overrides(repo):
    commit(repo.app, demo_py='two\n')
    assert git('push', '-q', '--no-verify', cwd=repo.app, check=False).returncode == 0


# --- installing it ------------------------------------------------------------------------------

def hooks_dir(app):
    return app / '.git' / 'hooks'


def test_install_is_a_link_to_the_fleet_script_and_idempotent(repo):
    link = hooks_dir(repo.app) / 'pre-push'
    assert link.is_symlink() and link.resolve() == HOOK.resolve()
    assert ma.install_fleet_hook(repo.app) == 'present'


def test_an_existing_pre_push_is_chained_and_runs_first(tmp_path, repo):
    (hooks_dir(repo.app) / 'pre-push').unlink()
    own = hooks_dir(repo.app) / 'pre-push'
    own.write_text('#!/bin/bash\necho "OWN-HOOK $1" >&2\ncat >/dev/null\nexit ${OWN_FAIL:-0}\n')
    own.chmod(0o755)
    assert ma.install_fleet_hook(repo.app) == 'chained'
    assert (hooks_dir(repo.app) / 'pre-push.local').read_text().startswith('#!/bin/bash\necho "OWN-HOOK')
    commit(repo.app, README_md='doc\n')
    r = git('push', cwd=repo.app, check=False)
    assert r.returncode == 0 and 'OWN-HOOK origin' in r.stderr
    commit(repo.app, README_md='doc 2\n')
    r = git('push', cwd=repo.app, env={'OWN_FAIL': '1'}, check=False)
    assert r.returncode != 0 and 'OWN-HOOK' in r.stderr          # theirs failed: refused


def test_both_a_pre_push_and_a_pre_push_local_is_left_alone(repo):
    (hooks_dir(repo.app) / 'pre-push').unlink()
    for name in ('pre-push', 'pre-push.local'):
        (hooks_dir(repo.app) / name).write_text('#!/bin/bash\n')
    assert ma.install_fleet_hook(repo.app) == 'conflict'
    assert not (hooks_dir(repo.app) / 'pre-push').is_symlink()


def test_a_worktree_shares_the_hook(repo, tmp_path):
    wt = tmp_path / 'wt'
    git('worktree', 'add', '-q', str(wt), '-b', 'side', cwd=repo.app)
    assert ma.install_fleet_hook(wt) == 'present'


def test_not_a_repo(tmp_path):
    assert ma.install_fleet_hook(tmp_path) == 'not-a-repo'


def test_fleet_hooks_sweeps_every_app(repo, tmp_path, capsys):
    (hooks_dir(repo.app) / 'pre-push').unlink()
    apps = [{'name': 'demo', 'path': repo.app, 'skip': False},
            {'name': 'gone', 'path': tmp_path / 'nowhere', 'skip': False}]
    assert ma.cmd_fleet_hooks(apps, dry_run=True) == 0
    assert not (hooks_dir(repo.app) / 'pre-push').exists()       # a dry run links nothing
    assert ma.cmd_fleet_hooks(apps) == 0
    assert (hooks_dir(repo.app) / 'pre-push').is_symlink()
    out = ''.join(capsys.readouterr())
    assert 'demo' in out and 'installed' in out and 'gone' in out

"""make-awesome 4.26.0: before a publish changes anything, it looks for commits GitHub has and we don't.

2026-12-28, timelog 2.2.3: a contributor's PR was merged on GitHub, then make-awesome ran in a clone that
hadn't pulled it. It bumped the version and committed; only the push failed, leaving diverged branches.
Now it fetches first, offers `git pull --rebase` on a clean tree, and stops before any stage otherwise.

Throwaway repos only (HOME moved); the registry push and raw GitHub are stubbed.
"""
import hashlib
import importlib.machinery
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_ld = importlib.machinery.SourceFileLoader('make_awesome_behind', str(ROOT / 'make-awesome.py'))
_sp = importlib.util.spec_from_loader('make_awesome_behind', _ld)
ma = importlib.util.module_from_spec(_sp)
_ld.exec_module(ma)

META = 'name={name}\nversion=2.2.2\nfiles=on-add_demo.py:hook\nchecksums={sum}\n'


def git(*args, cwd):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def commit(repo, name, text, message):
    (repo / name).write_text(text)
    git('add', '-A', cwd=repo)
    git('commit', '-qm', message, cwd=repo)


def make_app(tmp_path, name='demo'):
    """An app clone level with its bare remote, and a second clone standing in for GitHub's merge button."""
    remote, d, other = tmp_path / f'{name}.git', tmp_path / name, tmp_path / f'{name}-other'
    git('init', '-q', '--bare', '-b', 'main', str(remote), cwd=tmp_path)
    d.mkdir()
    git('init', '-q', '-b', 'main', cwd=d)
    git('remote', 'add', 'origin', str(remote), cwd=d)
    for k, v in (('user.email', 't@t'), ('user.name', 't')):
        git('config', k, v, cwd=d)
    (d / f'{name}.meta').write_text(META.format(name=name, sum=hashlib.sha256(b'one\n').hexdigest()))
    commit(d, 'on-add_demo.py', 'one\n', 'one')
    git('push', '-q', '-u', 'origin', 'main', cwd=d)
    git('clone', '-q', str(remote), str(other), cwd=tmp_path)
    for k, v in (('user.email', 'o@o'), ('user.name', 'o')):
        git('config', k, v, cwd=other)
    return d, remote, other


def merge_on_github(other, name='on-add_demo.py', text='fixed\n'):
    commit(other, name, text, 'Merge pull request #10 from someone/fix')
    git('push', '-q', cwd=other)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr(ma, 'IS_FLEET_MODE', False)
    monkeypatch.setattr(ma, 'push_registry', lambda name: True)
    monkeypatch.setattr(ma, '_verify_published', lambda path: True)
    monkeypatch.setattr(ma, 'install_fleet_hook', lambda path, dry_run=False: 'present')
    d, remote, other = make_app(tmp_path)
    monkeypatch.chdir(d)
    return d, remote, other


def answer(monkeypatch, *replies):
    """Reply to the prompts in order; an extra prompt fails the test. Returns the prompts seen."""
    asked, left = [], list(replies)

    def fake(prompt=''):
        asked.append(prompt)
        assert left, f'unexpected prompt: {prompt}'
        return left.pop(0)
    monkeypatch.setattr('builtins.input', fake)
    return asked


def run(monkeypatch, *argv):
    monkeypatch.setattr(sys, 'argv', ['make-awesome.py', *argv])
    return ma.main()


def head(repo, ref='HEAD'):
    return git('rev-parse', ref, cwd=repo)


def test_a_merged_pr_is_pulled_in_before_the_push(app, monkeypatch, capsys):
    """2026-12-28 replayed: a local release commit, and a PR merged on GitHub meanwhile."""
    d, remote, other = app
    commit(d, 'demo.install', 'VERSION=2.2.3\n', 'v2.2.3')
    merge_on_github(other)
    asked = answer(monkeypatch, 'y', 'y')               # pull them in; commit the new checksums
    assert run(monkeypatch, '--push', 'msg') == 0
    assert 'Pull' in asked[0]
    assert 'Merge pull request #10' in capsys.readouterr().out
    assert (d / 'on-add_demo.py').read_text() == 'fixed\n'
    assert hashlib.sha256(b'fixed\n').hexdigest() in (d / 'demo.meta').read_text()
    assert head(remote, 'main') == head(d)
    assert git('rev-list', '--merges', '--count', 'HEAD', cwd=d) == '0'


def test_the_pipeline_pulls_before_its_first_stage(app, monkeypatch):
    d, _, other = app
    merge_on_github(other)
    answer(monkeypatch, '')                             # Enter = yes
    seen = []

    def first_stage(args):
        seen.append((d / 'on-add_demo.py').read_text())
        raise SystemExit(0)
    monkeypatch.setattr(ma, 'cmd_gitignore', first_stage)
    with pytest.raises(SystemExit):
        run(monkeypatch, 'msg')
    assert seen == ['fixed\n']


@pytest.mark.parametrize('argv', [('msg',), ('--meta', '--push', 'msg')])
def test_saying_no_stops_before_any_stage(app, monkeypatch, argv):
    d, remote, other = app
    merge_on_github(other)
    answer(monkeypatch, 'n')
    ran = []
    monkeypatch.setattr(ma, 'cmd_gitignore', lambda a: ran.append('gitignore') or 0)
    monkeypatch.setattr(ma, 'cmd_meta', lambda a: (ran.append('meta') or 0, None))
    before = head(d), head(remote, 'main')
    assert run(monkeypatch, *argv) == 1
    assert ran == [] and (head(d), head(remote, 'main')) == before


def test_no_terminal_to_answer_stops(app, monkeypatch):
    d, _, other = app
    merge_on_github(other)
    before = head(d)

    def eof(prompt=''):
        raise EOFError
    monkeypatch.setattr('builtins.input', eof)
    assert run(monkeypatch, '--push', 'msg') == 1
    assert head(d) == before


def test_uncommitted_edits_stop_it_untouched(app, monkeypatch, capsys):
    d, _, other = app
    merge_on_github(other)
    (d / 'on-add_demo.py').write_text('my edit\n')
    before = head(d), (d / 'demo.meta').read_text()
    answer(monkeypatch)                                 # no prompt at all
    assert run(monkeypatch, '--push', 'msg') == 1
    assert (d / 'on-add_demo.py').read_text() == 'my edit\n'
    assert (head(d), (d / 'demo.meta').read_text()) == before
    assert git('stash', 'list', cwd=d) == ''
    said = capsys.readouterr()
    assert 'git pull --rebase --autostash' in said.out + said.err


def test_a_conflict_puts_the_repo_back_and_stops(app, monkeypatch, capsys):
    d, remote, other = app
    commit(d, 'on-add_demo.py', 'mine\n', 'mine')
    merge_on_github(other)
    before = head(d), head(other)
    answer(monkeypatch, 'y')
    assert run(monkeypatch, '--push', 'msg') == 1
    assert (head(d), head(remote, 'main')) == before
    assert git('status', '--porcelain', cwd=d) == ''
    assert git('symbolic-ref', '--short', 'HEAD', cwd=d) == 'main'
    said = capsys.readouterr()
    assert 'on-add_demo.py' in said.out + said.err


def test_an_untracked_file_in_the_way_is_kept(app, monkeypatch):
    d, _, other = app
    merge_on_github(other, 'notes.txt', 'theirs\n')
    (d / 'notes.txt').write_text('mine\n')
    before = head(d)
    answer(monkeypatch, 'y')
    assert run(monkeypatch, '--push', 'msg') == 1
    assert (d / 'notes.txt').read_text() == 'mine\n' and head(d) == before


def test_offline_warns_and_goes_on(app, monkeypatch, capsys):
    d, remote, _ = app
    remote.rename(remote.with_name('gone.git'))
    answer(monkeypatch)
    assert ma.pull_first() is True
    assert 'WARN' in capsys.readouterr().out


@pytest.mark.parametrize('ahead', [False, True])
def test_nothing_new_on_github_asks_nothing(app, monkeypatch, capsys, ahead):
    d, _, _ = app
    if ahead:
        commit(d, 'x', 'x\n', 'x')
    answer(monkeypatch)
    assert ma.pull_first() is True
    assert "don't have" not in capsys.readouterr().out


def test_no_upstream_is_left_to_the_push_to_report(app, monkeypatch):
    d, _, _ = app
    git('branch', '--unset-upstream', cwd=d)
    answer(monkeypatch)
    assert ma.pull_first() is True


def test_dry_run_reports_and_pulls_nothing(app, monkeypatch, capsys):
    d, _, other = app
    merge_on_github(other)
    before = head(d)
    answer(monkeypatch)
    assert run(monkeypatch, '--push', 'msg', '--dry-run') == 0
    assert head(d) == before
    assert 'Merge pull request #10' in capsys.readouterr().out


def test_stages_without_a_push_do_not_look(app, monkeypatch):
    _, _, other = app
    merge_on_github(other)
    answer(monkeypatch)
    monkeypatch.setattr(ma, 'cmd_gitignore', lambda a: 0)
    assert run(monkeypatch, '--gitignore') == 0


@pytest.mark.parametrize('dry_run', [False, True])
def test_the_fleet_push_skips_a_repo_that_is_behind_and_names_it(tmp_path, monkeypatch, capsys, dry_run):
    monkeypatch.setenv('HOME', str(tmp_path))
    synced = []
    monkeypatch.setattr(ma, 'SCRIPT_DIR', tmp_path)
    monkeypatch.setattr(ma, '_sync_fleet_registry', lambda apps, names, m: synced.extend(names))
    monkeypatch.setattr(ma, '_verify_published', lambda path: True)
    monkeypatch.setattr(ma, 'install_fleet_hook', lambda path, dry_run=False: 'present')
    late, late_remote, other = make_app(tmp_path, 'late')
    good, good_remote, _ = make_app(tmp_path, 'good')
    merge_on_github(other)
    for d in (late, good):
        (d / 'README.md').write_text('edit\n')
    before = head(late), head(late_remote, 'main'), (late / 'late.meta').read_text()
    apps = [{'name': d.name, 'path': d, 'skip': False} for d in (late, good)]
    assert ma.cmd_fleet_push(apps, 'msg', dry_run=dry_run) == (0 if dry_run else 1)
    assert (head(late), head(late_remote, 'main'), (late / 'late.meta').read_text()) == before
    assert synced == ([] if dry_run else ['good'])
    if not dry_run:
        assert head(good) == head(good_remote, 'main')
    said = capsys.readouterr()
    assert 'late: BEHIND' in said.out + said.err


def test_the_fleet_sync_of_a_clean_repo_skips_one_that_is_behind(tmp_path, monkeypatch):
    """A clean repo with a stale registry copy is synced; behind, its old .meta must not go out."""
    synced = []
    monkeypatch.setattr(ma, 'SCRIPT_DIR', tmp_path)
    monkeypatch.setattr(ma, '_registry_stale', lambda path: ['registry.d/late.meta'])
    monkeypatch.setattr(ma, '_sync_fleet_registry', lambda apps, names, m: synced.extend(names))
    monkeypatch.setattr(ma, '_verify_published', lambda path: True)
    late, _, other = make_app(tmp_path, 'late')
    merge_on_github(other)
    assert ma.cmd_fleet_push([{'name': 'late', 'path': late, 'skip': False}], 'msg') == 1
    assert synced == []

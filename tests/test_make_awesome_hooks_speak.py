"""make-awesome 4.21.0: hooks speak, it checks what it published, and --dry-run shows drift (anti-drift A.2-A.4).

2026-12-08, vit 1.4.11: `git commit` ran under capture_output, so vit's ~2 min pre-commit hook
(fresh-build check, 71 tmux tests) put nothing on screen and --push looked hung; the user pressed
Ctrl-C. Now the app's commit and push pass the hooks' output through, after a line saying so.

After the registry push, every files= entry is fetched from raw GitHub at the pushed commit's SHA
(no branch cache) and compared with the .meta's checksums: a code entry that doesn't match ends the
run red; a :doc is a note (tw never checks doc checksums). --dry-run lists what the registry would
get: code and doc entries changed since its checksums, and the version.

Throwaway repos and registry only (HOME and SCRIPT_DIR monkeypatched); raw GitHub is stubbed.
"""
import hashlib
import importlib.machinery
import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
_ld = importlib.machinery.SourceFileLoader('make_awesome_hooks_speak', str(ROOT / 'make-awesome.py'))
_sp = importlib.util.spec_from_loader('make_awesome_hooks_speak', _ld)
ma = importlib.util.module_from_spec(_sp)
_ld.exec_module(ma)


def git(*args, cwd=None):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def init(d, remote, branch='main'):
    git('init', '-q', '--bare', '-b', branch, str(remote))
    for cmd in (['init', '-q', '-b', branch], ['config', 'user.email', 't@t'], ['config', 'user.name', 't'],
                ['add', '-A'], ['commit', '-qm', 'one'], ['remote', 'add', 'origin', str(remote)],
                ['push', '-q', '-u', 'origin', branch]):
        git(*cmd, cwd=d)


BASE = 'https://raw.githubusercontent.com/x/demo/main'


def meta_text(version, script, readme):
    return (f'name=demo\nversion={version}\nrepo={{remote}}\nbase_url={BASE}\n'
            f'files=demo.py:script,README.md:doc\nchecksums={sha(script)},{sha(readme)}\n')


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    app, reg = home / 'dev' / 'demo', home / 'dev' / 'awesome-taskwarrior'
    app_remote, reg_remote = tmp_path / 'app.git', tmp_path / 'reg.git'
    app.mkdir(parents=True)
    (app / 'demo.py').write_text('one\n')
    (app / 'README.md').write_text('readme\n')
    (app / 'demo.install').write_text('#!/bin/bash\n')
    (app / 'demo.meta').write_text(meta_text('1.0', 'one\n', 'readme\n').replace('{remote}', str(app_remote)))
    init(app, app_remote)
    for sub in ('registry.d', 'installers'):
        (reg / sub).mkdir(parents=True)
    (reg / 'README.md').write_text('readme\n')
    (reg / 'registry.d' / 'demo.meta').write_text((app / 'demo.meta').read_text())
    (reg / 'installers' / 'demo.install').write_text('#!/bin/bash\n')
    init(reg, reg_remote)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setattr(ma, 'SCRIPT_DIR', reg)
    monkeypatch.setenv('FLEET_REGISTRY_DIR', str(reg / 'registry.d'))   # the pre-push guard's registry
    monkeypatch.chdir(app)

    fetched = []

    def fake_fetch(url):
        """raw GitHub at a SHA: the app remote's file at that commit (or what a test planted)."""
        fetched.append(url)
        assert url.startswith('https://raw.githubusercontent.com/x/demo/'), url
        ref, name = url[len('https://raw.githubusercontent.com/x/demo/'):].split('/', 1)
        if (ref, name) in planted:
            return planted[(ref, name)]
        r = subprocess.run(['git', 'show', f'{ref}:{name}'], cwd=app_remote, capture_output=True)
        return r.stdout if r.returncode == 0 else None

    planted = {}
    monkeypatch.setattr(ma, '_fetch_url', fake_fetch)
    monkeypatch.setattr(ma, '_RAW_RETRY_WAIT', 0)
    return SimpleNamespace(app=app, reg=reg, app_remote=app_remote, reg_remote=reg_remote,
                           fetched=fetched, planted=planted)


def answer(monkeypatch, text):
    monkeypatch.setattr('builtins.input', lambda prompt='': text)


def hook(repo, name, body):
    h = repo / '.git' / 'hooks' / name
    h.write_text('#!/bin/bash\n' + body + '\n')
    h.chmod(0o755)


def everything(capfd):
    return ''.join(capfd.readouterr())


# --- A.2 hooks speak ----------------------------------------------------------------------------

def test_the_pre_commit_hooks_output_is_shown_with_a_line_before_it(world, monkeypatch, capfd):
    hook(world.app, 'pre-commit', 'echo "HOOK-RUNS-TESTS"; echo "HOOK-ERR" >&2')
    (world.app / 'demo.py').write_text('two\n')
    answer(monkeypatch, 'y')
    assert ma.push_project_repo('msg') is True
    out = everything(capfd)
    assert 'HOOK-RUNS-TESTS' in out and 'HOOK-ERR' in out
    assert 'pre-commit hook' in out and out.index('pre-commit hook') < out.index('HOOK-RUNS-TESTS')


def test_a_failing_pre_commit_hook_shows_why_and_stops(world, monkeypatch, capfd):
    hook(world.app, 'pre-commit', 'echo "3 TESTS FAILED" >&2; exit 1')
    (world.app / 'demo.py').write_text('two\n')
    answer(monkeypatch, 'y')
    before = git('rev-parse', 'main', cwd=world.reg_remote)
    assert ma.cmd_push(SimpleNamespace(dry_run=False), 'msg') == 1
    out = everything(capfd)
    assert '3 TESTS FAILED' in out and 'registry is unchanged' in out
    assert git('rev-parse', 'main', cwd=world.reg_remote) == before


def test_the_pre_push_hooks_output_is_shown(world, monkeypatch, capfd):
    hook(world.app, 'pre-push', 'echo "PRE-PUSH-SAYS"')
    (world.app / 'demo.py').write_text('two\n')
    answer(monkeypatch, 'y')
    assert ma.push_project_repo('msg') is True
    assert 'PRE-PUSH-SAYS' in everything(capfd)


# --- A.3 it checks what it published ------------------------------------------------------------

def test_a_publish_checks_every_file_at_the_pushed_sha(world, monkeypatch, capfd):
    (world.app / 'demo.py').write_text('two\n')
    answer(monkeypatch, 'y')
    assert ma.cmd_push(SimpleNamespace(dry_run=False), 'msg') == 0
    head = git('rev-parse', 'HEAD', cwd=world.app)
    assert f'{BASE[:-len("main")]}{head}/demo.py' in world.fetched
    assert f'{BASE[:-len("main")]}{head}/README.md' in world.fetched
    out = everything(capfd)
    assert 'Push complete' in out and '5 min' in out


def test_a_code_file_github_serves_differently_fails_the_run(world, monkeypatch, capfd):
    (world.app / 'demo.py').write_text('two\n')
    answer(monkeypatch, 'y')
    real = ma._fetch_url

    def tampered(url):
        return b'something else\n' if url.endswith('/demo.py') else real(url)
    monkeypatch.setattr(ma, '_fetch_url', tampered)
    assert ma.cmd_push(SimpleNamespace(dry_run=False), 'msg') == 1
    out = everything(capfd)
    assert 'demo.py' in out and 'Push complete' not in out


def test_a_doc_that_differs_is_only_a_note(world, monkeypatch, capfd):
    (world.app / 'demo.py').write_text('two\n')
    answer(monkeypatch, 'y')
    real = ma._fetch_url
    monkeypatch.setattr(ma, '_fetch_url', lambda url: b'crlf\r\n' if url.endswith('/README.md') else real(url))
    assert ma.cmd_push(SimpleNamespace(dry_run=False), 'msg') == 0
    out = everything(capfd)
    assert 'README.md' in out and 'Push complete' in out


def test_a_file_github_does_not_serve_fails_the_run(world, monkeypatch, capfd):
    (world.app / 'demo.py').write_text('two\n')
    answer(monkeypatch, 'y')
    real = ma._fetch_url
    monkeypatch.setattr(ma, '_fetch_url', lambda url: None if url.endswith('/demo.py') else real(url))
    assert ma.cmd_push(SimpleNamespace(dry_run=False), 'msg') == 1
    assert 'demo.py' in everything(capfd)


# --- A.4 --dry-run shows drift up front ---------------------------------------------------------

def test_dry_run_names_code_and_doc_changes_and_the_version(world, capfd):
    (world.app / 'demo.py').write_text('two\n')
    (world.app / 'README.md').write_text('readme 2\n')
    assert ma.cmd_push(SimpleNamespace(dry_run=True), 'msg') == 0
    out = everything(capfd)
    assert 'demo.py' in out and 'code' in out
    assert 'README.md' in out and 'doc' in out
    assert 'version 1.0' in out and 'unchanged' in out


def test_dry_run_with_nothing_drifted_says_so(world, capfd):
    assert ma.cmd_push(SimpleNamespace(dry_run=True), 'msg') == 0
    assert 'match the registry' in everything(capfd)


def test_dry_run_shows_a_version_bump(world, capfd):
    m = world.app / 'demo.meta'
    m.write_text(m.read_text().replace('version=1.0', 'version=1.1'))
    assert ma.cmd_push(SimpleNamespace(dry_run=True), 'msg') == 0
    assert '1.0 -> 1.1' in everything(capfd)


# --- fleet push ---------------------------------------------------------------------------------

def test_fleet_push_checks_what_it_published(world, monkeypatch, capfd):
    (world.app / 'demo.py').write_text('two\n')
    real = ma._fetch_url
    monkeypatch.setattr(ma, '_fetch_url', lambda url: b'stale\n' if url.endswith('/demo.py') else real(url))
    apps = [{'name': 'demo', 'path': world.app, 'skip': False}]
    assert ma.cmd_fleet_push(apps, 'sweep') == 1
    out = everything(capfd)
    assert 'demo' in out and 'demo.py' in out

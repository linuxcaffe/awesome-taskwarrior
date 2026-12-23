"""tw 2.23.2: an installer that edits $TASKRC with sed -i leaves a linked ~/.taskrc a link.

gittw shares ~/.task/.taskrc and links ~/.taskrc to it. sed -i on a link puts a plain copy in its
place, and from then on this station and the shared file drift apart (yoga, 2026-11-11).
"""
import importlib.machinery
import importlib.util
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


def linked(tmp_path):
    task = tmp_path / '.task'
    (task / 'config').mkdir(parents=True)
    (task / '.taskrc').write_text('include ~/.task/config/x.rc\ncolor=on\n')
    (tmp_path / '.taskrc').symlink_to('.task/.taskrc')
    return tmp_path / '.taskrc', task / '.taskrc'


def test_tw_hands_installers_the_real_file(tmp_path, monkeypatch):
    link, shared = linked(tmp_path)
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('TASKRC', raising=False)
    script = tmp_path / 'x.install'
    script.write_text('sed -i.bak "/x.rc/d" "$TASKRC"\n')
    tw = load('tw_cli_link', ROOT / 'tw')
    assert tw.AppManager(tw.PathManager())._run_installer(script, 'remove')
    assert link.is_symlink() and shared.read_text() == 'color=on\n'


def test_a_generated_installer_on_its_own_does_too(tmp_path, monkeypatch):
    link, shared = linked(tmp_path)
    monkeypatch.chdir(tmp_path)
    ma = load('make_awesome_link', ROOT / 'make-awesome.py')
    info = ma.ProjectInfo()
    info.name, info.repo, info.files = 'x', 'me/x', [('x.rc', 'config')]
    assert ma.generate_installer(info)
    (tmp_path / '.task/config/.tw_manifest').write_text(f'x|1.0.0|{tmp_path}/.task/config/x.rc||t\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith('TW_') and k != 'TASKRC'}
    r = subprocess.run(['bash', 'x.install', 'remove'], env=dict(env, HOME=str(tmp_path)),
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert link.is_symlink() and shared.read_text() == 'color=on\n'

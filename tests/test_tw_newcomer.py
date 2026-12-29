"""tw 2.29.2: what a newcomer is told without Taskwarrior, and on taking recurrence-overhaul out on 2.6.2
(notes: nb tw:docs/tw-newcomer-test.md)."""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def other_version(folder, version):
    """The real `task`, but for the version it gives."""
    folder.mkdir(exist_ok=True)
    t = folder / 'task'
    t.write_text(f'#!/bin/sh\n[ "$1" = --version ] && {{ echo {version}; exit; }}\nexec "{shutil.which("task")}" "$@"\n')
    t.chmod(0o755)


def tw(tmp_path, *args, path=None):
    env = {'HOME': str(tmp_path), 'PATH': path or f'{tmp_path}/bin:{os.environ["PATH"]}'}
    return subprocess.run([sys.executable, str(REPO / 'tw'), *args], env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=30)


def test_without_task_it_names_the_command(tmp_path):
    (tmp_path / 'empty').mkdir()
    r = tw(tmp_path, 'list', path=str(tmp_path / 'empty'))
    assert r.returncode == 127 and 'tw -I taskwarrior' in r.stderr


@pytest.mark.parametrize('version, count, app, told', [
    ('2.6.2', 3, 'recurrence-overhaul', True), ('2.6.3', 1, 'recurrence-overhaul', True),
    ('2.6.2', 0, 'recurrence-overhaul', False), ('2.6.4', 3, 'recurrence-overhaul', False),
    ('2.7.0-dev', 3, 'recurrence-overhaul', False), ('2.6.2', 3, 'other', False)])
def test_removing_recurrence_overhaul(tmp_path, version, count, app, told):
    other_version(tmp_path / 'bin', version)
    cfg = tmp_path / '.task' / 'config'
    cfg.mkdir(parents=True)
    (tmp_path / '.taskrc').write_text(f'data.location={tmp_path}/.task\n')
    task = '[description:"%s" entry:"1798571871" status:"recurring" due:"1798606800" uuid:"5835125c-b0c6-4d9d-82a4-09488766300%d"%s]\n'
    (tmp_path / '.task/pending.data').write_text(task % ('its own', 9, ' recur:"weekly"')
                                                 + ''.join(task % ('ferns', n, ' rtype:"periodic"') for n in range(count)))
    (cfg / 'x.rc').write_text('')
    (cfg / '.tw_manifest').write_text(f'{app}|1.0|{cfg}/x.rc||2026-12-29\n')
    loader = importlib.machinery.SourceFileLoader('tw_newcomer', str(REPO / 'tw'))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader('tw_newcomer', loader))
    loader.exec_module(mod)
    old = dict(os.environ)
    for k in ('TASKRC', 'TASKDATA'):
        os.environ.pop(k, None)
    os.environ.update(HOME=str(tmp_path), PATH=f'{tmp_path}/bin:{old["PATH"]}')
    try:
        note = mod._stray_copies_note(app)
    finally:
        os.environ.clear()
        os.environ.update(old)
    assert bool(note) == told
    if told:
        assert f'{count} recurring' in note and 'recurrence=no' in note and 'tw -I taskwarrior' in note

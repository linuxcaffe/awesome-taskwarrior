"""install.sh for a stranger: nothing of ours in the environment (it stopped at an unset MANPATH, 2026-12-29)."""
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def test_a_bare_environment_gets_to_the_end(tmp_path):
    bin_ = tmp_path / 'bin'
    bin_.mkdir()
    curl = bin_ / 'curl'            # serves this repo's files
    curl.write_text(f'#!/bin/sh\ncp "{REPO}/${{2##*/}}" "$4"\n')
    curl.chmod(0o755)
    home = tmp_path / 'home'
    home.mkdir()
    env = {'HOME': str(home), 'PATH': f'{bin_}:/usr/bin:/bin', 'SHELL': '/bin/bash'}
    r = subprocess.run(['setsid', 'bash', str(REPO / 'install.sh')], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'Done. Next:' in r.stdout and 'unbound' not in r.stderr
    assert (home / '.task/scripts/tw').exists()
    rc = (home / '.bashrc').read_text()
    assert '.task/scripts' in rc and '.task/docs/man' in rc


def test_without_taskwarrior_it_names_the_command(tmp_path):
    bin_ = tmp_path / 'bin'
    bin_.mkdir()
    for name, text in {'curl': f'cp "{REPO}/${{2##*/}}" "$4"', 'task': 'exit 127'}.items():
        (bin_ / name).write_text(f'#!/bin/sh\n{text}\n')
        (bin_ / name).chmod(0o755)
    home = tmp_path / 'home'
    home.mkdir()
    env = {'HOME': str(home), 'PATH': f'{bin_}:/usr/bin:/bin', 'SHELL': '/bin/bash'}
    r = subprocess.run(['setsid', 'bash', str(REPO / 'install.sh')], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'tw -I taskwarrior' in r.stdout.split('Done. Next:')[1] and 'github.com/linuxcaffe/taskwarrior-2.6' not in r.stdout

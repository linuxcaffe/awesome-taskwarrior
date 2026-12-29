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

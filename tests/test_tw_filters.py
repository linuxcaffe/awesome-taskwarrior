"""tw 2.23.0: filter wrappers see a report as task writes it, only where someone looks at it.

Runs tw itself with a throwaway HOME and a fake `task`; a PTY stands in for the terminal.
"""
import fcntl
import json
import os
import pty
import struct
import subprocess
import sys
import termios
from pathlib import Path

import pytest

TW = str(Path(__file__).resolve().parent.parent / 'tw')

TASK = r'''#!/usr/bin/env python3
import json, os, sys
if '_show' in sys.argv:
    print('report.next.columns=id\nreport.list.columns=id\ndefault.command=next'); sys.exit()
print(json.dumps({'args': sys.argv[1:], 'tty': sys.stdout.isatty(),
                  'cols': os.get_terminal_size(1).columns if sys.stdout.isatty() else None}))
sys.stdout.flush()
print('note', file=sys.stderr)
sys.exit(3)
'''
FILTER = r'''#!/usr/bin/env python3
import os, sys
for line in sys.stdin:
    sys.stdout.write(f"%s<{os.environ['TW_REPORT']}>{line}")
'''


@pytest.fixture
def env(tmp_path):
    b = tmp_path / 'bin'
    b.mkdir()
    for name, body in (('task', TASK), ('f1', FILTER % 'one'), ('f2', FILTER % 'two')):
        (b / name).write_text(body)
        (b / name).chmod(0o755)
    cfg = tmp_path / '.task' / 'config'
    cfg.mkdir(parents=True)
    (cfg / '.tw_wrappers').write_text('a|f1|x|filter\n')
    (tmp_path / '.taskrc').write_text('')
    e = {k: v for k, v in os.environ.items() if not k.startswith(('TW_', 'TASK'))}
    e.update(HOME=str(tmp_path), PATH=f'{b}:/usr/bin:/bin', TERM='xterm')
    return e


def wrappers(env, text):
    (Path(env['HOME']) / '.task/config/.tw_wrappers').write_text(text)


def piped(env, *args):
    return subprocess.run([sys.executable, TW, *args], env=env, stdin=subprocess.DEVNULL, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)


def terminal(env, *args, cols=97, stderr=None):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 30, cols, 0, 0))
    p = subprocess.Popen([sys.executable, TW, *args], env=env, stdin=slave, stdout=slave,
                         stderr=stderr or slave)
    os.close(slave)
    out = b''
    while True:
        try:
            chunk = os.read(master, 65536)
        except OSError:
            break
        if not chunk:
            break
        out += chunk
    os.close(master)
    return p.wait(timeout=20), out.decode()


def test_terminal_report_is_tasks_own(env):
    rc, out = terminal(env, 'next')
    first, second = out.splitlines()[:2]
    assert first.startswith('one<next>')
    seen = json.loads(first[len('one<next>'):])
    assert seen == {'args': ['next'], 'tty': True, 'cols': 97}     # no overrides, the terminal's width
    assert second == 'one<next>note'                               # stderr in order, same terminal
    assert out.count('\r\n') == out.count('\n') and '\r\r' not in out
    assert rc == 3                                                 # task's exit code


def test_stderr_elsewhere_stays_elsewhere(env, tmp_path):
    with open(tmp_path / 'err', 'w') as err:
        _, out = terminal(env, 'next', stderr=err)
    assert 'note' not in out and (tmp_path / 'err').read_text() == 'note\n'


def test_default_report_name_and_chain(env):
    wrappers(env, 'a|f1|x|filter\nb|f2|x|filter\n')
    _, out = terminal(env)
    assert out.startswith('two<next>one<next>{')


def test_plain_pipe_is_untouched(env):
    r = piped(env, 'next')
    assert r.stdout.startswith('{') and r.returncode == 3


def test_pipe_asking_for_color_is_filtered(env):                   # vit
    r = piped(env, 'list', 'rc._forcecolor=on')
    assert r.stdout.startswith('one<list>{') and r.stderr == 'note\n' and r.returncode == 3
    assert json.loads(r.stdout[len('one<list>'):])['tty'] is False
    assert piped(env, 'list', 'rc._forcecolor=off').stdout.startswith('{')
    assert piped(env, 'list', '--', 'rc._forcecolor=on').stdout.startswith('{')


def test_missing_filter_is_skipped(env):
    wrappers(env, 'a|gone|x|filter\nb|f2|x|filter\n')
    r = piped(env, 'next', 'rc._forcecolor=on')
    assert r.stdout.startswith('two<next>{') and "'gone' not found" in r.stderr
    wrappers(env, 'a|gone|x|filter\n')
    r = piped(env, 'next', 'rc._forcecolor=on')
    assert r.stdout.startswith('{') and r.returncode == 3


def test_reader_that_leaves_early(env):
    big = TASK.replace("print('note'", "print('x' * 3000000)\nprint('note'")
    (Path(env['HOME']) / 'bin/task').write_text(big)
    r = subprocess.run(f'{sys.executable} {TW} next rc._forcecolor=on 2>err | head -c 10', shell=True, env=env,
                       cwd=env['HOME'], stdout=subprocess.PIPE, timeout=20)
    assert len(r.stdout) == 10

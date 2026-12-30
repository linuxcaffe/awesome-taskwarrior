"""tw 2.30.0: Taskwarrior 2.7's pager.info and pager.report. tw -p is the other way round from what
task does by itself; a report through filter wrappers is paged after the last one.

Throwaway HOME, fake `task`, `less` and pager scripts, a pseudo-terminal, no network.
"""
import os
import pty
import sys
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'


def script(path, body):
    path.write_text('#!/bin/sh\n' + body)
    path.chmod(0o755)


@pytest.fixture
def station(tmp_path):
    """run(*args, version, settings, filters) -> tw's output on a terminal"""
    home, bin_dir = tmp_path / 'home', tmp_path / 'bin'
    (home / '.task' / 'config').mkdir(parents=True)
    (home / '.task' / 'scripts').mkdir()
    (home / '.taskrc').write_text('')
    bin_dir.mkdir()
    script(bin_dir / 'less', "sed 's/^/LESS:/'\n")
    script(bin_dir / 'mypager', "sed 's/^/MINE:/'\n")
    script(bin_dir / 'myfilter', "sed 's/^/F:/'\n")

    def run(*args, version='2.7.0-dev', settings='', filters=False):
        show = 'report.list.columns=id\ndefault.command=list\n' + settings
        script(bin_dir / 'task', f'''case "$*" in
*--version*) echo "{version}";;
*_show*) printf '%s' '{show}';;
*) echo "ran $*";;
esac
''')
        if filters:
            (home / '.task' / 'config' / '.tw_wrappers').write_text('f|myfilter|a filter|filter\n')
        env = {'HOME': str(home), 'PATH': f'{bin_dir}:/usr/bin:/bin', 'TERM': 'xterm', 'LANG': 'C.UTF-8'}
        pid, fd = pty.fork()
        if pid == 0:
            try:
                os.execve(sys.executable, [sys.executable, str(TW), *args], env)
            finally:
                os._exit(99)
        out = b''
        while True:
            try:
                data = os.read(fd, 65536)
            except OSError:
                break
            if not data:
                break
            out += data
        os.close(fd)
        assert os.waitpid(pid, 0)[1] == 0, out
        return out.decode()
    return run


def test_p_pages_info_by_default(station):
    assert 'LESS:ran 42 info' in station('-p', '42', 'info')


@pytest.mark.parametrize('args', [('42', 'info'), ('42',), ('42', 'inf')])
def test_p_switches_tasks_own_pager_off(station, args):
    out = station('-p', *args, settings='pager.info=mypager\n')
    assert 'LESS:' not in out
    assert 'ran rc.pager.info= rc.pager.report= ' + ' '.join(args) in out


def test_pager_info_says_nothing_of_reports(station):
    assert 'LESS:ran list' in station('-p', 'list', settings='pager.info=mypager\n')


def test_p_still_pages_on_26(station):
    assert 'LESS:ran 42 info' in station('-p', '42', 'info', version='2.6.5', settings='pager.info=mypager\n')


def test_report_is_paged_after_the_filters(station):
    assert 'MINE:F:ran list' in station('list', settings='pager.report=mypager\n', filters=True)


def test_filters_without_a_pager(station):
    for kw in ({}, {'settings': 'pager.report=mypager\n', 'version': '2.6.5'}):
        out = station('list', filters=True, **kw)
        assert 'F:ran list' in out and 'MINE:' not in out


def test_p_with_filters_and_pager_report(station):
    out = station('-p', 'list', settings='pager.report=mypager\n', filters=True)
    assert 'F:ran' in out and 'MINE:' not in out and 'LESS:' not in out

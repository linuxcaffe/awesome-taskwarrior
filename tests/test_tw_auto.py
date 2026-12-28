"""lib/tw_auto.py, the one place for "fill an attribute of a new task from rules" (CONVENTIONS section 13),
and make-awesome --libs, which keeps the copies in hooks current (4.27.0)."""
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'lib'))
import tw_auto  # noqa: E402

_ld = importlib.machinery.SourceFileLoader('make_awesome_libs', str(ROOT / 'make-awesome.py'))
_sp = importlib.util.spec_from_loader('make_awesome_libs', _ld)
ma = importlib.util.module_from_spec(_sp)
_ld.exec_module(ma)

AUTO = dict(attr='priority', rules='priority.*.auto', files=['need.rc', 'local.rc'])


@pytest.mark.parametrize('term, task, want', [
    ('project:home', {'project': 'home'}, True),
    ('proj:home', {'project': 'home.garden'}, True),
    ('pro:home', {'project': 'homework'}, False),
    ('proj:home', {}, False),
    ('proj.is:home', {'project': 'home'}, True),
    ('project.is:home', {'project': 'home.garden'}, False),
    ('proj.has:gard', {'project': 'home.garden'}, True),
    ('project.has:x', {}, False),
    ('+meds', {'tags': ['a', 'meds']}, True),
    ('+meds', {'tags': ['medsx']}, False),
    ('+meds', {}, False),
    ('desc.has:HOSpital', {'description': 'call the Hospital'}, True),
    ('description.has:at 10:30', {'description': 'be there at 10:30'}, True),
    ('desc:x', {'description': 'x'}, None),
    ('project.not:x', {'project': 'x'}, None),
    ('project:', {'project': ''}, None),
    ('+', {'tags': ['']}, None),
    ('due:today', {'due': 'x'}, None),
    ('word', {'description': 'word'}, None),
])
def test_terms(term, task, want):
    assert tw_auto.auto_term(term, task) is want


def test_rules_are_read_as_taskwarrior_reads_a_config(tmp_path):
    (tmp_path / 'need.rc').write_text(
        'priority.2.auto = +b , proj:x  # why\n#priority.5.auto=+no\npriority.1.auto=+a\n'
        'priority.auto=+no\npriority.a.b.auto=+no\nxpriority.3.auto=+no\npriority.3.autos=+no\npriority.9.auto=\n')
    assert tw_auto.auto_rules(AUTO, tmp_path) == [('2', ['+b', 'proj:x']), ('1', ['+a']), ('9', [])]
    assert tw_auto.auto_rules(dict(AUTO, values='12'), tmp_path) == [('1', ['+a']), ('2', ['+b', 'proj:x'])]
    (tmp_path / 'local.rc').write_text('priority.2.auto =\n')          # a later file wins, value by value
    assert tw_auto.auto_rules(AUTO, tmp_path)[0] == ('2', [])
    assert tw_auto.auto_rules(AUTO, tmp_path / 'nowhere') == []


def test_dotted_values_only_when_asked(tmp_path):
    (tmp_path / 'auto.rc').write_text('area.finance.taxes.auto = proj:acct.tax\narea.auto.auto = proj:car\n')
    auto = dict(attr='area', rules='area.*.auto', files=['auto.rc'])
    assert tw_auto.auto_rules(auto, tmp_path) == [('auto', ['proj:car'])]
    assert tw_auto.auto_rules(dict(auto, dotted=True), tmp_path)[0] == ('finance.taxes', ['proj:acct.tax'])


def test_first_match_wins_and_a_set_value_stays():
    rules = [('1', ['+a', 'proj:x']), ('2', ['+a'])]
    assert tw_auto.auto_assign(AUTO, rules, {'tags': ['a']}) == ('1', '+a')
    assert tw_auto.auto_assign(AUTO, rules, {'tags': ['a'], 'priority': '5'}) is None
    assert tw_auto.auto_assign(AUTO, rules, {}) is None
    assert tw_auto.auto_assign(dict(AUTO, default='4'), rules, {}) == ('4', None)
    assert tw_auto.auto_assign(dict(AUTO, default='4'), rules, {'priority': '5'}) is None


def test_the_lib_loads_only_os():
    """Every hook with a copy pays for its imports on every add."""
    r = subprocess.run([sys.executable, '-I', '-S', '-c',
                        'import os, sys; b = set(sys.modules); exec(open(sys.argv[1]).read()); print(set(sys.modules) - b)',
                        str(ROOT / 'lib' / 'tw_auto.py')], capture_output=True, text=True)
    assert r.stdout == 'set()\n', r.stderr


@pytest.mark.parametrize('lib', ['tw_auto.py', 'tw_condition_lib.py'])
def test_envar_would_leave_a_copy_alone(lib):
    """make-awesome's envar stage patches ~/.task paths: one in the lib would make every copy differ."""
    assert '.task' not in ma.lib_body(lib)


# ── the copies ───────────────────────────────────────────────────────────────

HOOK = '#!/usr/bin/env python3\nimport sys\n# >>> tw_auto.py >>>{note}\n{old}# <<< tw_auto.py <<<\nprint(auto_term("+a", {{"tags": ["a"]}}))\n'


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def libs(dry_run=False):
    return ma.cmd_libs(type('A', (), {'dry_run': dry_run}))


@pytest.mark.parametrize('note, old', [('', ''), (' an older note', 'def auto_term():\n    return "old"\n')])
def test_libs_refreshes_a_copy_in_place(app, note, old):
    f = app / 'on-add_x.py'
    f.write_text(HOOK.format(note=note, old=old))
    f.chmod(0o755)
    before = f.read_text()
    assert libs(dry_run=True) == 0 and f.read_text() == before
    assert libs() == 0
    text = f.read_text()
    assert ma.lib_body('tw_auto.py') in text and '"old"' not in text and 'Edit it here only' not in text
    assert text.startswith('#!/usr/bin/env python3\nimport sys\n') and os.access(f, os.X_OK)
    assert subprocess.run([sys.executable, str(f)], capture_output=True, text=True).stdout == 'True\n'
    assert ma.stale_libs(app) == [] and libs() == 0 and f.read_text() == text


@pytest.mark.parametrize('text', ['# >>> tw_auto.py >>>\nx = 1\n', '# <<< tw_auto.py <<<\n',
                                  '# >>> no_such.py >>>\n# <<< no_such.py <<<\n',
                                  '# >>> tw_auto.py >>>\n# >>> tw_auto.py >>>\n# <<< tw_auto.py <<<\n'])
def test_a_broken_block_stops_and_changes_nothing(app, text):
    f = app / 'hook.py'
    f.write_text(text)
    assert libs() == 1 and f.read_text() == text


def test_files_without_a_copy_are_left_alone(app):
    (app / 'hook.py').write_text('print(1)\n')
    (app / 'hook.py.orig').write_text(HOOK.format(note='', old=''))
    (app / 'binary').write_bytes(b'\xff\xfe\x00')
    assert ma.stale_libs(app) == [] and libs() == 0


def test_the_pipeline_refreshes_before_it_tests(app, monkeypatch):
    ran = []
    for name in ('gitignore', 'libs', 'debug', 'testing', 'timing', 'envar', 'stdhelp', 'install', 'push'):
        monkeypatch.setattr(ma, f'cmd_{name}', lambda *a, _n=name, **k: ran.append(_n) or 0)
    monkeypatch.setattr(ma, 'cmd_meta', lambda *a, **k: (0, None))
    assert ma.cmd_pipeline('msg', type('A', (), {'dry_run': True, 'skip_tests': False})) == 0
    assert ran.index('libs') < ran.index('testing') < ran.index('push')
    monkeypatch.setattr(ma, 'cmd_libs', lambda *a: 1)
    ran.clear()
    assert ma.cmd_pipeline('msg', type('A', (), {'dry_run': True, 'skip_tests': False})) == 1
    assert 'push' not in ran

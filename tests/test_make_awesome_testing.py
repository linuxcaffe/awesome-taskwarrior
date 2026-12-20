"""make-awesome 4.23.0: --testing looks in test/ and tests/, and runs pytest suites as well as scripts.

2026-12-19: gittw's 71 tests (tests/test_*.py) were reported as "No test files found in test/"."""
import importlib.machinery
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
_ld = importlib.machinery.SourceFileLoader('make_awesome_testing', str(ROOT / 'make-awesome.py'))
_sp = importlib.util.spec_from_loader('make_awesome_testing', _ld)
ma = importlib.util.module_from_spec(_sp)
_ld.exec_module(ma)

GOOD, BAD = 'def test_a():\n    assert True\n', 'def test_a():\n    assert False\n'


@pytest.fixture
def testing(tmp_path, monkeypatch, capfd):
    monkeypatch.chdir(tmp_path)

    def run(**files):
        for rel, text in files.items():
            f = tmp_path / rel
            f.parent.mkdir(exist_ok=True)
            f.write_text(text)
        rc = ma.cmd_testing(SimpleNamespace(dry_run=False))
        out, err = capfd.readouterr()
        return rc, out + err
    return run


@pytest.mark.parametrize('folder', ['test', 'tests'])
def test_pytest_files_run_in_either_folder(testing, folder):
    rc, out = testing(**{f'{folder}/test_x.py': GOOD})
    assert rc == 0 and '1 passed' in out and 'Testing: 1/1 passed' in out


@pytest.mark.parametrize('folder', ['test', 'tests'])
def test_scripts_run_in_either_folder(testing, folder):
    rc, out = testing(**{f'{folder}/test-x.py': 'print("ran py")', f'{folder}/test-y.sh': 'echo ran sh'})
    assert rc == 0 and 'ran py' in out and 'ran sh' in out and 'Testing: 2/2 passed' in out


def test_a_failing_pytest_suite_fails_the_stage_and_shows_why(testing):
    rc, out = testing(**{'tests/test_x.py': BAD, 'test/test-y.sh': 'true'})
    assert rc == 1 and 'assert False' in out and '1/2 FAILED' in out


def test_both_folders_are_run(testing):
    rc, out = testing(**{'tests/test_x.py': GOOD, 'test/test_y.py': GOOD})
    assert rc == 0 and '2 passed' in out


def test_no_tests_only_warns(testing):
    rc, out = testing(**{'tests/helper.py': ''})
    assert rc == 0 and 'No test files found in test/ or tests/' in out


def test_a_suite_with_nothing_to_collect_is_not_called_passed(testing):
    rc, out = testing(**{'tests/test_x.py': 'x = 1\n'})
    assert rc == 0 and 'nothing was run' in out and 'passed' not in out


def test_without_pytest_it_says_the_tests_were_not_run(testing, monkeypatch):
    monkeypatch.setattr(ma.importlib.util, 'find_spec', lambda name: None)
    rc, out = testing(**{'tests/test_x.py': BAD})
    assert rc == 0 and 'NOT run' in out and 'nothing was run' in out

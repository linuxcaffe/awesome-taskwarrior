"""tw 2.24.0: `tw -u` without a name updates every installed app the registry has a newer version of
(djp 2026-12-25, with seven hooks released at once). And `tw -u APP --dry-run` changes nothing.

Throwaway HOME only; update() itself is replaced, so no installer runs.
"""
import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'
loader = importlib.machinery.SourceFileLoader('tw_cli_all', str(TW))
spec = importlib.util.spec_from_loader('tw_cli_all', loader)
tw = importlib.util.module_from_spec(spec)
loader.exec_module(tw)

REGISTRY = {'alpha': ('1.10.0', 'hook'), 'beta': ('2.0', 'script'), 'gamma': ('3.0', 'hook'),
            'old': ('0.9', 'hook'), 'absent': ('5.0', 'hook')}
INSTALLED = {'alpha': '1.9.0', 'beta': '1.0', 'gamma': '3.0', 'old': '1.0', 'retired': '0.1'}


class Meta(dict):
    def get_tags(self):
        return [self['tags']]


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    cfg = tmp_path / '.task' / 'config'
    cfg.mkdir(parents=True)
    (cfg / '.tw_manifest').write_text(''.join(
        f'{a}|{v}|~/.task/hooks/{a}||2026-10-01T00:00:00Z\n' for a, v in INSTALLED.items()))
    metas = {a: Meta(version=v, tags=t) for a, (v, t) in REGISTRY.items()}
    monkeypatch.setattr(tw.RegistryManager, 'list_apps', lambda self: sorted(metas))
    monkeypatch.setattr(tw.RegistryManager, 'get_metas', lambda self, names, **k: {n: metas[n] for n in names})
    monkeypatch.setattr(tw.RegistryManager, 'get_meta', lambda self, name: metas.get(name))
    monkeypatch.setattr(tw, '_fetch', lambda *a, **k: None)      # tw itself: tests/test_tw_update_self.py
    done = []
    monkeypatch.setattr(tw.AppManager, 'update', lambda self, app: done.append(app) or app != world.fails)
    world.fails = None

    def run(*args, answer='', tty=True):
        def ask(prompt=''):
            run.asked += 1
            return answer
        run.asked = 0
        done.clear()
        monkeypatch.setattr('sys.stdin.isatty', lambda: tty)
        monkeypatch.setattr('builtins.input', ask)
        monkeypatch.setattr('sys.argv', ['tw', *args])
        return tw.main(), list(done)
    return run


@pytest.mark.parametrize('flag', ['-u', '--update'])
def test_updates_only_what_is_newer_and_asks_once(world, capsys, flag):
    assert world(flag) == (0, ['alpha', 'beta'])       # 1.10 is newer than 1.9
    assert world.asked == 1
    out = capsys.readouterr().out
    assert 'alpha: v1.9.0 -> v1.10.0' in out and 'Updated 2 of 2' in out
    assert "old: v1.0 is newer than the registry's v0.9; left alone" in out


def test_no_changes_nothing(world):
    assert world('-u', answer='n') == (0, [])


def test_dry_run_lists_without_asking(world, capsys):
    assert world('-u', '--dry-run') == (0, [])
    assert world.asked == 0 and 'beta: v1.0 -> v2.0' in capsys.readouterr().out


def test_without_a_terminal_nothing_changes(world):
    assert world('-u', tty=False) == (0, [])
    assert world.asked == 0


def test_a_tag_narrows_it(world):
    assert world('-u', '+hook') == (0, ['alpha'])
    assert world('-u', '-hook') == (0, ['beta'])


def test_a_failure_does_not_stop_the_rest(world, capsys):
    world_fn = globals()['world']
    world_fn.fails = 'alpha'
    assert world('-u') == (1, ['alpha', 'beta'])
    assert 'Updated 1 of 2; failed: alpha' in capsys.readouterr().out


def test_an_unreadable_registry_is_an_error(world, monkeypatch, capsys):
    monkeypatch.setattr(tw.RegistryManager, 'list_apps', lambda self: [])
    assert world('-u') == (1, [])
    assert "Couldn't read the registry" in capsys.readouterr().out


def test_a_name_still_updates_that_app_alone(world):
    assert world('-u', 'gamma') == (0, ['gamma'])
    assert world.asked == 0


@pytest.mark.parametrize('args', [('-u', 'beta', '--dry-run'), ('--dry-run', '-u', 'beta'), ('-u', '--dry-run', 'beta')])
def test_dry_run_with_a_name_changes_nothing(world, capsys, args):
    assert world(*args) == (0, [])
    assert 'installed v1.0, registry v2.0' in capsys.readouterr().out

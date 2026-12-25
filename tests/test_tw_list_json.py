"""tw 2.25.0: `tw -l --json`, everything `tw -l` and `tw -i` know in one call, for tw-web's Apps menu.

Throwaway HOME, a registry in memory, no network.
"""
import importlib.machinery
import importlib.util
import json
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'
loader = importlib.machinery.SourceFileLoader('tw_cli_json', str(TW))
spec = importlib.util.spec_from_loader('tw_cli_json', loader)
tw = importlib.util.module_from_spec(spec)
loader.exec_module(tw)

META = '''name={0}
version={1}
type={2}
description=What {0} does, "quoted"
repo=https://github.com/x/{0}
files={0}.py:hook,README.md:doc
tags=one, {2}
'''
REGISTRY = {'alpha': META.format('alpha', '1.10.0', 'hook'), 'beta': META.format('beta', '2.0', 'script'),
            'gone': META.format('gone', '1.0', 'hook'), 'newer': META.format('newer', '0.9', 'hook'),
            'absent': META.format('absent', '5.0', 'wrapper') + 'platforms=mobile\n'}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('TASKRC', raising=False)
    task = tmp_path / '.task'
    for d in ('config', 'hooks', 'scripts', 'docs'):
        (task / d).mkdir(parents=True)
    (tmp_path / '.taskrc').write_text(
        f'data.location={task}\ngittw.device=yoga\ntw.platforms=desktop\ntw.update_station=yoga\n')
    lines = [('alpha', '1.9.0', 'hooks/alpha.py'), ('beta', '2.0', 'scripts/beta.py'),
             ('beta', '2.0', 'docs/beta-long-name_README.md'), ('gone', '1.0', 'hooks/gone.py'),
             ('newer', '1.0', 'hooks/newer.py'), ('retired', '0.1', 'hooks/retired.py')]
    (task / 'config' / '.tw_manifest').write_text(''.join(
        f'{a}|{v}|{tmp_path}/.task/{f}||2026-10-01T00:00:00Z\n' for a, v, f in lines))
    for a, _, f in lines:
        if a != 'gone':
            (task / f).write_text('x')
    (task / 'docs' / 'alpha_README.md').write_text('# alpha')
    monkeypatch.setattr(tw.RegistryManager, '_remote_index', lambda self: dict(REGISTRY))
    init = tw.PathManager.__init__

    def not_dev(self, *a, **k):
        init(self, *a, **k)
        self.is_dev_mode, self.registry_dir = False, None
    monkeypatch.setattr(tw.PathManager, '__init__', not_dev)
    return tmp_path


def listing(monkeypatch, capsys, *args):
    monkeypatch.setattr('sys.argv', ['tw', '-l', *args])
    assert tw.main() == 0
    return json.loads(capsys.readouterr().out)      # nothing but the JSON on stdout


def test_everything_in_one_call(home, monkeypatch, capsys):
    d = listing(monkeypatch, capsys, '--json')
    assert (d['format'], d['tw'], d['registry']) == (1, tw.VERSION, True)
    assert (d['station'], d['platform'], d['update_station']) == ('yoga', 'desktop', 'yoga')
    apps = {a['name']: a for a in d['apps']}
    assert [a['name'] for a in d['apps']] == ['absent', 'alpha', 'beta', 'gone', 'newer', 'retired']
    assert {n: a['status'] for n, a in apps.items()} == {
        'absent': 'available', 'alpha': 'update', 'beta': 'installed', 'gone': 'not-here',
        'newer': 'installed', 'retired': 'unlisted'}      # an older registry version is no update
    a = apps['alpha']
    assert (a['installed'], a['version'], a['type']) == ('1.9.0', '1.10.0', 'hook')
    assert a['description'] == 'What alpha does, "quoted"'
    assert (a['repo'], a['tags']) == ('https://github.com/x/alpha', ['one', 'hook'])
    assert a['files'] == [['alpha.py', 'hook'], ['README.md', 'doc']]
    assert apps['absent']['installed'] is None and 'mobile only' in apps['absent']['notes']
    assert apps['gone']['notes'] == ['1 file(s) not on this station']


def test_readme_is_the_apps_own_doc(home, monkeypatch, capsys):
    apps = {a['name']: a for a in listing(monkeypatch, capsys, '--json')['apps']}
    assert apps['alpha']['readme'] == '~/.task/docs/alpha_README.md'
    assert apps['beta']['readme'] == '~/.task/docs/beta-long-name_README.md'    # from the manifest
    assert apps['absent']['readme'] is None


def test_tags_filter_it_as_they_do_the_list(home, monkeypatch, capsys):
    for args in (['--json', '+script'], ['+script', '--json']):
        assert [a['name'] for a in listing(monkeypatch, capsys, *args)['apps']] == ['beta']


def test_offline_lists_what_is_installed_and_says_so(home, monkeypatch, capsys):
    monkeypatch.setattr(tw.RegistryManager, '_remote_index', lambda self: {})
    monkeypatch.setattr(tw, '_fetch', lambda *a, **k: None)
    d = listing(monkeypatch, capsys, '--json')
    assert d['registry'] is False
    assert {a['name']: a['status'] for a in d['apps']} == {
        'alpha': 'installed', 'beta': 'installed', 'gone': 'not-here', 'newer': 'installed',
        'retired': 'installed'}       # without the registry nobody knows it's retired


def test_it_writes_nothing(home, monkeypatch, capsys):
    manifest = home / '.task' / 'config' / '.tw_manifest'
    before = manifest.read_text()                   # absolute paths: tw -l would rewrite them
    listing(monkeypatch, capsys, '--json')
    assert manifest.read_text() == before


def test_the_plain_list_is_as_before(home, monkeypatch, capsys):
    monkeypatch.setattr('sys.argv', ['tw', '-l'])
    assert tw.main() == 0
    assert '[tw] [↑] alpha (v1.9.0→1.10.0) [one, hook]' in capsys.readouterr().out

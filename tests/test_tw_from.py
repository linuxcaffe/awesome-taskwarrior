"""tw 2.31.0: `tw --from FOLDER -I APP` takes the apps from a folder of git clones, not GitHub.

A made-up fleet in a throwaway HOME; tw and the installers run for real. Nothing may reach the network:
a fake curl stands where the real one is and records any address that isn't a file.
"""
import hashlib
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

TW = Path(__file__).resolve().parent.parent / 'tw'
loader = importlib.machinery.SourceFileLoader('tw_cli_from', str(TW))
spec = importlib.util.spec_from_loader('tw_cli_from', loader)
tw = importlib.util.module_from_spec(spec)
loader.exec_module(tw)

RAW = 'https://raw.githubusercontent.com/linuxcaffe'
CURLS = '''#!/usr/bin/env bash
set -euo pipefail
BASE_URL="%s"
S="$SCRIPTS_DIR"; M="$CONFIG_DIR/.tw_manifest"
if [ "$1" = remove ]; then rm -f "$S/%s"; exit 0; fi
curl -fsSL "$BASE_URL/%s" -o "$S/%s"
echo "%s|%s|$S/%s||2027-01-01T00:00:00Z" >> "$M"
'''
BESIDE = '''#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp "$HERE/beside.sh" "$SCRIPTS_DIR/beside.sh"
echo "beside|1.0|$SCRIPTS_DIR/beside.sh||2027-01-01T00:00:00Z" >> "$CONFIG_DIR/.tw_manifest"
'''
CLONES = '''#!/usr/bin/env bash
set -euo pipefail
git clone -q "https://github.com/linuxcaffe/web.git" "$HOME/web"
echo "web|1.0|$HOME/web/web.py||2027-01-01T00:00:00Z" >> "$CONFIG_DIR/.tw_manifest"
'''


def git(folder, *args):
    subprocess.run(['git', '-C', str(folder), '-c', 'user.name=t', '-c', 'user.email=t@example.com', *args],
                   check=True, capture_output=True)


@pytest.fixture
def fleet(tmp_path, monkeypatch):
    home, dev, tools = tmp_path / 'home', tmp_path / 'my dev', tmp_path / 'tools'     # a space: /media/me/USB KEY
    for d in (home / '.task' / 'config', dev, tools):
        d.mkdir(parents=True)
    (home / '.taskrc').write_text(f'data.location={home}/.task\n')
    (home / '.gitconfig').write_text('[init]\n\tdefaultBranch = main\n')
    log = tmp_path / 'network'
    (tools / 'curl').write_text(f'''#!/usr/bin/env python3
import shutil, sys, urllib.parse, urllib.request
url = next(a for a in sys.argv[1:] if '://' in a)
if not url.startswith('file://'):
    open({str(log)!r}, 'a').write(url + '\\n'); sys.exit(6)
src = urllib.request.url2pathname(urllib.parse.urlsplit(url).path)
shutil.copyfile(src, sys.argv[sys.argv.index('-o') + 1])
''')
    (tools / 'curl').chmod(0o755)
    env = {'HOME': str(home), 'PATH': f"{tools}:{os.environ['PATH']}", 'LANG': 'C.UTF-8',
           'http_proxy': 'http://127.0.0.1:9', 'https_proxy': 'http://127.0.0.1:9'}
    registry = dev / 'awesome-taskwarrior'

    class F:
        pass
    f = F()
    f.home, f.dev, f.registry, f.env, f.log = home, dev, registry, env, log
    f.scripts = home / '.task' / 'scripts'

    def clone(folder, remote):
        d = dev / folder
        d.mkdir(exist_ok=True)
        git(d, 'init', '-q')
        git(d, 'remote', 'add', 'origin', remote)
        return d

    def app(name, folder, repo, files, installer, version='1.0', remote=None):
        d = clone(folder, remote or f'https://github.com/linuxcaffe/{repo}.git')
        for n, text in files.items():
            (d / n).write_text(text)
        meta = (f'name={name}\nversion={version}\ntags=script\nbase_url={RAW}/{repo}/main\n'
                f"files={','.join(n + ':script' for n in files)}\n"
                f"checksums={','.join(hashlib.sha256(t.encode()).hexdigest() for t in files.values())}\n")
        (registry / 'registry.d' / f'{name}.meta').write_text(meta)
        (registry / 'installers' / f'{name}.install').write_text(installer)
        git(d, 'add', '.')
        git(d, 'commit', '-qm', 'x')
        return d

    def run(*args):
        r = subprocess.run([sys.executable, str(TW), *args], env=env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=60, cwd=tmp_path)
        f.out = r.stdout + r.stderr
        return r.returncode

    clone('awesome-taskwarrior', 'git@github.com:linuxcaffe/awesome-taskwarrior.git')
    (registry / 'registry.d').mkdir()
    (registry / 'installers').mkdir()
    f.clone, f.app, f.run = clone, app, run
    # its folder isn't named like its repo, as with tw-ann-hook
    f.hi = app('hi', 'tw-hi-folder', 'hi-repo', {'hi.sh': 'echo hi\n'},
               CURLS % (f'{RAW}/hi-repo/main', *['hi.sh'] * 3, 'hi', '1.0', 'hi.sh'))
    yield f
    assert not log.exists(), f'went to the network: {log.read_text()}'


def test_an_installer_that_downloads(fleet):
    assert fleet.run('--from', str(fleet.dev), '-I', 'hi') == 0, fleet.out
    assert (fleet.scripts / 'hi.sh').read_text() == 'echo hi\n'
    assert 'staged and verified' in fleet.out and 'not GitHub' in fleet.out and 'DEV MODE' not in fleet.out


def test_an_installer_with_its_files_beside_it(fleet):
    fleet.app('beside', 'beside', 'beside', {'beside.sh': 'x\n'}, BESIDE)
    assert fleet.run('--from', str(fleet.dev), '-I', 'beside') == 0, fleet.out
    assert (fleet.scripts / 'beside.sh').read_text() == 'x\n'


def test_working_files_are_named_not_refused(fleet):
    (fleet.hi / 'hi.sh').write_text('echo edited\n')
    assert fleet.run('--from', str(fleet.dev), '-I', 'hi') == 0, fleet.out
    assert (fleet.scripts / 'hi.sh').read_text() == 'echo edited\n'
    assert 'Not as published (your edits?): hi.sh' in fleet.out and 'verified' not in fleet.out


def test_a_git_clone_gets_what_is_committed_and_says_so(fleet):
    web = fleet.app('web', 'web', 'web', {'web.py': 'one\n'}, CLONES)
    (web / 'web.py').write_text('two\n')
    assert fleet.run('--from', str(fleet.dev), '-I', 'web') == 0, fleet.out
    assert (fleet.home / 'web' / 'web.py').read_text() == 'one\n'
    assert "haven't committed" in fleet.out
    config = (fleet.home / 'web' / '.git' / 'config').read_text()
    assert 'https://github.com/linuxcaffe/web.git' in config and 'file:' not in config    # updates come from GitHub


def test_a_repo_the_folder_lacks_is_an_error(fleet):
    web = fleet.app('web', 'web', 'web', {'web.py': 'one\n'}, CLONES.replace('/web.git', '/other.git'))
    assert fleet.run('--from', str(fleet.dev), '-I', 'web') == 1
    assert not (fleet.home / 'web').exists()
    shutil.rmtree(web)
    assert fleet.run('--from', str(fleet.dev), '-I', 'web') == 1
    assert 'No clone of linuxcaffe/web in' in fleet.out


def test_a_file_the_folder_lacks_is_an_error(fleet):
    (fleet.hi / 'hi.sh').unlink()
    assert fleet.run('--from', str(fleet.dev), '-I', 'hi') == 1
    assert 'Not in' in fleet.out and 'hi.sh' in fleet.out and not (fleet.scripts / 'hi.sh').exists()


@pytest.mark.parametrize('url', [f'{RAW}/hi-repo/main/gone', f'{RAW}/elsewhere/main/x',
                                 'https://github.com/linuxcaffe/hi-repo/releases/download/1/program'])
def test_an_installer_never_gets_the_fleet_from_github(fleet, url):
    (fleet.registry / 'installers' / 'hi.install').write_text(f'curl -fsSL "{url}" -o "$SCRIPTS_DIR/got"\n')
    assert fleet.run('--from', str(fleet.dev), '-I', 'hi') == 1
    assert f'Not in {fleet.dev}: {url}' in fleet.out


def test_the_apps_own_meta_and_installer_come_first(fleet):
    """An unreleased version: the registry's copies are the last release's."""
    meta = (fleet.registry / 'registry.d' / 'hi.meta').read_text()
    inst = (fleet.registry / 'installers' / 'hi.install').read_text()
    assert fleet.run('--from', str(fleet.dev), '-I', 'hi') == 0
    (fleet.hi / 'hi.sh').write_text('echo 1.1\n')
    (fleet.hi / 'hi.meta').write_text(meta.replace('version=1.0', 'version=1.1'))
    (fleet.hi / 'hi.install').write_text(inst.replace('|1.0|', '|1.1|'))
    assert fleet.run('-u', '--from', str(fleet.dev), '--dry-run') == 0
    assert 'hi: v1.0 -> v1.1' in fleet.out
    assert fleet.run('--from', str(fleet.dev), '-u', 'hi') == 0, fleet.out
    assert (fleet.scripts / 'hi.sh').read_text() == 'echo 1.1\n'
    assert 'hi|1.1|' in (fleet.home / '.task/config/.tw_manifest').read_text()


def test_dry_run_changes_nothing(fleet):
    assert fleet.run('--from', str(fleet.dev), '-I', 'hi', '--dry-run') == 0
    assert 'DRY RUN' in fleet.out and not list(fleet.scripts.iterdir())


def test_errors(fleet, tmp_path):
    assert fleet.run('--from', str(tmp_path / 'nope'), '-l') == 1 and 'No such folder' in fleet.out
    assert fleet.run('--from', str(fleet.home), '-l') == 1 and 'No clone of linuxcaffe/awesome' in fleet.out
    assert fleet.run('--from', str(fleet.dev)) == 1 and 'goes with -I' in fleet.out


@pytest.mark.parametrize('remote', ['https://github.com/linuxcaffe/x', 'https://github.com/linuxcaffe/x.git',
                                    'git@github.com:linuxcaffe/x.git', 'https://codeberg.org/LinuxCaffe/x.git',
                                    'ssh://git@github.com/linuxcaffe/x.git'])
def test_a_clone_is_known_by_its_remote(fleet, remote):
    d = fleet.clone('any-name', remote)
    assert tw.LocalSource(fleet.dev).clones['linuxcaffe/x'] == d


def test_two_clones_of_one_repo_the_one_named_like_it(fleet):
    fleet.clone('a-copy', 'https://github.com/linuxcaffe/x.git')
    d = fleet.clone('x', 'https://github.com/linuxcaffe/x.git')
    fleet.clone('x-old', 'https://github.com/linuxcaffe/x.git')
    assert tw.LocalSource(fleet.dev).clones['linuxcaffe/x'] == d


def test_tw_itself_runs_from_a_checkout_or_not(fleet, monkeypatch):
    """--from sets dev mode; tw -u tw must still see an installed tw as one it may replace."""
    monkeypatch.setenv('HOME', str(fleet.home))
    paths = tw.PathManager()
    paths.is_dev_mode = False
    paths.use_source(tw.LocalSource(fleet.dev))
    assert paths.is_dev_mode and not tw.AppManager(paths)._is_checkout(TW)


def test_python_packages_from_wheels(fleet, tmp_path):
    source = tw.LocalSource(fleet.dev)
    assert 'PIP_NO_INDEX' not in source.env(fleet.env)
    wheels = fleet.dev / 'wheels'
    wheels.mkdir()
    with zipfile.ZipFile(wheels / 'twfake-1.0-py3-none-any.whl', 'w') as z:
        z.writestr('twfake.py', 'x = 1\n')
        z.writestr('twfake-1.0.dist-info/METADATA', 'Metadata-Version: 2.1\nName: twfake\nVersion: 1.0\n')
        z.writestr('twfake-1.0.dist-info/WHEEL', 'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        z.writestr('twfake-1.0.dist-info/RECORD', '')
    env = source.env(fleet.env)
    r = subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--target', str(tmp_path / 'site'), 'twfake==1.0'],
                       env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / 'site' / 'twfake.py').is_file()


@pytest.mark.parametrize('argv, parsed', [
    (['--from', 'D', '-I', 'a'], ['--from', 'D', '-I', 'a']),
    (['-I', 'a', '--from', 'D'], ['-I', 'a', '--from', 'D']),
    (['-I', '--from', 'D', 'a'], ['--from', 'D', '-I', 'a']),
    (['-u', '--from', 'D'], ['--from', 'D', '-u']),
    (['-u', '--from', 'D', '--dry-run', 'a'], ['--from', 'D', '--dry-run', '-u', 'a']),
    (['-u', '--from=D', 'a'], ['--from=D', '-u', 'a']),
])
def test_from_keeps_its_folder(argv, parsed):
    assert tw._split_tw_args(argv) == (parsed, [])


def test_completion_offers_folders():
    assert 'compgen -d -- ${cur}' in tw.generate_bash_completion()
    assert '_files -/' in tw.generate_zsh_completion()
    assert '__fish_complete_directories' in tw.generate_fish_completion()
    subprocess.run(['bash', '-n'], input=tw.generate_bash_completion(), text=True, check=True)

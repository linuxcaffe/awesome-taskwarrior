#!/usr/bin/env python3
"""Put a finished film or still in its app's repo, and in the catalog.

    films/publish.py OUT.webp tw-tweak films/tw-tweak-urgency.py 'alt text: the whole story in a sentence'
    films/publish.py --stale        the ones whose app has a newer version than the one filmed

Copies OUT to ~/dev/REPO/images/ under the recipe's name, writes its line in catalog.md, and prints the line for the
README. It commits nothing. The version is the one in the app's own .meta, or else the registry's."""
import re, shutil, sys
from datetime import date
from pathlib import Path

FILMS = Path(__file__).resolve().parent
DEV, CATALOG = FILMS.parents[1], FILMS / 'catalog.md'
HEAD = '''# Catalog

Every film and still in an app's README. Written by publish.py; `films/publish.py --stale` lists what to film again.

| Picture | Recipe | App version | Date | Alt text |
|---|---|---|---|---|
'''


def versions():
    """{repo: version} from the registry."""
    found = {}
    for meta in (FILMS.parent / 'registry.d').glob('*.meta'):
        fields = dict(re.findall(r'^(repo|version)=(.*)$', meta.read_text(), re.M))
        if len(fields) == 2:
            found[fields['repo'].rstrip('/').split('/')[-1]] = fields['version']
    return found


def app_version(repo):
    for meta in (DEV / repo).glob('*.meta'):
        found = re.search(r'^version=(.*)$', meta.read_text(), re.M)
        if found:
            return found[1]
    return versions()[repo]


def rows():
    """{picture: [recipe, version, date, alt]}"""
    lines = CATALOG.read_text().splitlines() if CATALOG.exists() else []
    cells = [[c.strip() for c in line.strip('|').split('|')] for line in lines if line.startswith('| ') and not line.startswith('| Picture')]
    return {c[0]: c[1:] for c in cells}


def main(args):
    if args == ['--stale']:
        now = versions()
        for picture, (recipe, version, day, _) in rows().items():
            newest = now.get(picture.split('/')[0], version)
            if newest != version:
                print(f'{picture}: filmed {day} at {version}, now {newest}   {recipe}')
        return
    if len(args) != 4:
        raise SystemExit(__doc__)
    out, repo, recipe, alt = Path(args[0]), args[1], Path(args[2]).name, args[3]
    if not (DEV / repo).is_dir() or not (FILMS / recipe).is_file() or \
            not (repo in versions() or list((DEV / repo).glob('*.meta'))):        # a new app isn't in the registry yet
        raise SystemExit(f'publish: needs {DEV / repo}, {FILMS / recipe} and a .meta for {repo}')
    if set('|\n') & set(alt):
        raise SystemExit('publish: no | or line break in the alt text')
    name = Path(recipe).stem + out.suffix
    (DEV / repo / 'images').mkdir(exist_ok=True)
    shutil.copy(out, DEV / repo / 'images' / name)
    table = rows()
    table[f'{repo}/images/{name}'] = [recipe, app_version(repo), date.today().isoformat(), alt]
    CATALOG.write_text(HEAD + ''.join(f'| {" | ".join([p, *c])} |\n' for p, c in sorted(table.items())))
    print(f'![{alt}](images/{name})')


if __name__ == '__main__':
    main(sys.argv[1:])

"""tw 2.39.0: UUIDs in the notes of recipes and packs, `# once`, and the UUIDs on our pages."""
import json
import re
from datetime import date, timedelta

import pytest
from test_tw_recipe_tasks import ROOT, box, tw  # noqa: F401

SONG = """# Song
# once: you learn it once
[words] Learn the words
    Did it? task {this} done. Then: task {tune} start
[tune] Learn the tune   after: words
    First task {words}, and how it all works: task {about}. Not a name: {not one} {}
"""


def notes(t):
    return [a['description'] for a in t['annotations']]


def test_the_commands_in_the_notes_work(box):   # noqa: F811
    box.recipe('song', SONG)
    assert box.run('--recipe', 'song', answers=['']) == 0, box.out
    all_ = json.loads(box.task('export').stdout)
    how, words, tune = (next(t for t in all_ if w in t['description']) for w in ('How', 'words', 'tune'))
    assert notes(words) == [f"Did it? task {words['uuid'][:8]} done. Then: task {tune['uuid'][:8]} start"]
    assert notes(tune) == [f"First task {words['uuid'][:8]}, and how it all works: task {how['uuid'][:8]}. Not a name: {{not one}} {{}}"]
    for t in (how, words):
        command = re.search(r'task ([0-9a-f]{8}) done', ' '.join(notes(t)))
        assert command and box.task(command[1], 'done').returncode == 0
    assert set(box.tasks()) == {'Learn'} and len(json.loads(box.task('status:pending', 'export').stdout)) == 1


def test_once_is_the_same_every_year_and_a_yearly_one_is_not(box):  # noqa: F811
    box.recipe('song', SONG)
    r = tw.Recipe(str(box.tmp / 'repo/recipes/song.recipe'), None)
    assert {t.uuid('2027') for t in r.tasks} == {t.uuid('2031.2') for t in r.tasks} and all(t.once for t in r.tasks)
    g = tw.Recipe(str(box.tmp / 'repo/recipes/garden.recipe'), None)
    assert not {t.uuid('2027') for t in g.tasks} & {t.uuid('2028') for t in g.tasks}
    assert box.run('--recipe', 'song', '--dry-run') == 0 and all(t.uuid('')[:8] in box.out for t in r.tasks)


def test_starting_afresh(box):  # noqa: F811
    box.recipe('song', SONG)
    box.run('--recipe', 'song', answers=[''])
    first = {t['uuid'] for t in box.tasks().values()}
    box.task('/words/', 'annotate', 'mine'), box.task('/words/', 'done')
    assert box.run('--recipe', 'song', answers=[]) == 0 and 'You have 3 of its 3' in box.out      # some still open: nothing to do
    box.task('status:pending', 'done'), box.task('next')
    assert box.run('--recipe', 'song', answers=['']) == 0 and not box.tasks()                       # Enter: no
    assert box.run('--recipe', 'song', answers=['y', '']) == 0, box.out
    now = json.loads(box.task('export').stdout)
    assert len(now) == 3 and {t['status'] for t in now} == {'pending'} and first <= {t['uuid'] for t in now}
    assert not any('end' in t or 'mine' in notes(t) for t in now) and box.task('+BLOCKED', 'count').stdout.strip() == '1'


def test_once_inside_a_yearly_one(box):     # noqa: F811
    box.recipe('song', SONG)
    box.recipe('both', '# Both\nuse song\n[sing] Sing it\n')
    assert box.run('--recipe', 'both', answers=['']) == 0 and len(json.loads(box.task('export').stdout)) == 4, box.out
    box.task('status:pending', 'done')
    assert box.run('--recipe', 'both', answers=['']) == 0, box.out                                    # a new set, without the song
    assert set(box.tasks()) == {'How', 'Sing'} and len(json.loads(box.task('export').stdout)) == 6


@pytest.mark.parametrize('bad', ['[a] A\n    task {b} done', '[this] A', '[a] A\n    {aa}'])
def test_a_wrong_name_is_refused(box, bad):     # noqa: F811
    box.recipe('bad', f'# Bad\n{bad}\n')
    assert box.run('--recipe', 'bad', '--dry-run') == 1 and '[X]' in box.out


def test_in_packs():
    pack = tw.Pack('# x\n[a] One\n    task {this} done, then {b}\n[b] each-station: Two on {station}\n    On {station}: task {this} done\n', 'app')
    one, here, there = pack.tasks(['here', 'there'])
    assert here.notes == (f'On here: task {here.uuid[:8]} done',) and there.notes == (f'On there: task {there.uuid[:8]} done',)
    assert one.notes[0].startswith(f'task {one.uuid[:8]} done, then ')
    with pytest.raises(ValueError, match='there is no'):
        tw.Pack('[a] One\n    task {c} done\n', 'app')


def known():
    """Every UUID a page may print: the apps' steps, and the recipes that are `once`"""
    found = {t.uuid[:8] for p in (ROOT / 'registry.d').glob('*.pack') for t in tw.Pack(p.read_text(), p.stem).tasks([]) }
    class Registry:
        @staticmethod
        def list_recipes():
            return {p.stem: p.read_text() for p in (ROOT / 'recipes').glob('*.recipe')}
    for name in Registry.list_recipes():
        found |= {t.uuid('')[:8] for t in tw.Recipe(name, Registry).tasks if t.once}
    return found


@pytest.mark.parametrize('page', ['README.md', 'CONVENTIONS.md', 'recipes/README.md'])
def test_the_uuids_on_our_pages_exist(page):
    used = set(re.findall(r'\btask (?:add .*?:)?([0-9a-f]{8})\b', (ROOT / page).read_text()))
    assert used <= known(), f'no such step: {used - known()}'


def test_the_page_can_be_typed_as_it_stands(box):   # noqa: F811
    box.recipe('sample', (ROOT / 'recipes/sample.recipe').read_text())
    lines = re.search(r'## Try it.*?```bash\n(.*?)```', (ROOT / 'recipes/README.md').read_text(), re.S)[1].splitlines()
    box.task('add', 'my own')
    assert lines[0] == 'tw --recipe sample' and box.run('--recipe', 'sample', answers=['']) == 0
    for line in lines[1:]:
        words = line.split(' #')[0].split()
        assert words[0] == 'task' and box.task(*words[1:]).returncode == 0, line
        if 'Wash' in line:
            due = box.tasks()['Wash']['due']
            assert due[:8] == f'{date.today() + timedelta(days=22):%Y%m%d}'
    assert set(box.tasks()) == {'my', 'Wash'}


def test_tutor(box):    # noqa: F811
    """One lesson at a time, and each one's own command finishes it"""
    text = (ROOT / 'recipes/tutor.recipe').read_text()
    box.recipe('tutor', ''.join(l for l in text.splitlines(True) if not l.startswith('app ')))
    assert box.run('--recipe', 'tutor', answers=['', '']) == 0, box.out
    now = lambda: json.loads(box.task('project:learn.task', '+tutor', 'status:pending', '-BLOCKED', 'export').stdout)
    n = 0
    while now():
        (t,), n = now(), n + 1
        own = re.search(r'task ([0-9a-f]{8}) done', ' '.join(notes(t)))
        assert not own or own[1] == t['uuid'][:8]
        assert box.task(t['uuid'][:8], 'done').returncode == 0
    assert n == 4 and box.task('+tutor', '+WAITING', 'modify', 'wait:').returncode == 0
    while now():
        t, = now()
        assert box.task(t['uuid'][:8], 'done').returncode == 0
        n += 1
    assert n == len(tw.Recipe(str(box.tmp / 'repo/recipes/tutor.recipe'), None).tasks)

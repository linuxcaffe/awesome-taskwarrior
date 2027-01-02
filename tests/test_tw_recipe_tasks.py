"""tw 2.35.0: tasks in recipes. A made-up registry and a throwaway HOME; tw runs for real, in a terminal of its own, with a
real `task` (each one in TASKS: the one on PATH, and 2.6.2)."""
import importlib.machinery
import importlib.util
import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TW = ROOT / 'tw'
TASKS = [p for p in (shutil.which('task'), '/usr/local/bin/task') if p and os.access(p, os.X_OK)]
TASKS = list(dict.fromkeys(os.path.realpath(p) for p in TASKS))
loader = importlib.machinery.SourceFileLoader('tw_cli_recipe_tasks', str(TW))
tw = importlib.util.module_from_spec(importlib.util.spec_from_loader('tw_cli_recipe_tasks', loader))
loader.exec_module(tw)

TODAY = date.today()
FROST = TODAY + timedelta(days=100)
GARDEN = '''# A garden
ask frost: When is your last frost?
[beds] Measure the beds
    Draw them  [[too]] 🎒
    # of beds: count them
[seeds] Order "seeds" $(touch PWNED)   due: frost - 10wk   after: beds
[in] Sow indoors   due: frost - 42d  wait: frost - 8wk  after: seeds  tags: warm, @home  priority: H
[out] Plant out   due: frost + 1wk   after: in   project: yard
'''


@pytest.fixture(params=TASKS, ids=lambda p: Path(p).parent.parent.name)
def box(request, tmp_path):
    home, repo, bin_ = tmp_path / 'home', tmp_path / 'repo', tmp_path / 'bin'
    for d in (home / '.task/config', home / '.task/hooks', repo / 'registry.d', repo / 'installers', repo / 'recipes', bin_):
        d.mkdir(parents=True)
    shutil.copy(TW, repo / 'tw')
    (bin_ / 'task').symlink_to(request.param)
    (home / '.taskrc').write_text('data.location=~/.task\nnews.version=9.9.9\ncontext.other.read=+other\ncontext=other\n')
    hook = home / '.task/hooks/on-add_mark.sh'                 # a hook that would be seen
    hook.write_text('#!/bin/sh\nread t; touch "$HOME/hooked"; echo "$t"\n')
    hook.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(('TASK', 'TW_', 'XDG_'))}
    env.update(HOME=str(home), PATH=f"{bin_}:{env['PATH']}", TZ='America/Toronto')

    class Box:
        out = ''

        def recipe(self, name, text):
            (repo / 'recipes' / f'{name}.recipe').write_text(text)

        def run(self, *args, answers=None):
            """answers: typed in a terminal, each when tw asks. None: no terminal"""
            cmd = [sys.executable, str(repo / 'tw'), *args]
            if answers is None:
                r = subprocess.run(cmd, env=env, cwd=tmp_path, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
                self.out = r.stdout + r.stderr
                return r.returncode
            pid, fd = pty.fork()
            if not pid:
                os.chdir(tmp_path)
                os.execve(sys.executable, cmd, env)
            out, asked, answers, end = b'', 0, list(answers), time.time() + 60
            while time.time() < end:
                if not select.select([fd], [], [], 1)[0]:
                    continue
                try:
                    data = os.read(fd, 65536)
                except OSError:
                    break
                out += data
                while answers and out.count(b']: ') + out.count(b'the tasks): ') + out.count(b'another date): ') > asked:
                    asked += 1
                    os.write(fd, answers.pop(0).encode() + b'\n')
            self.out = out.decode(errors='replace').replace('\r', '')
            code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
            assert not answers, f'not asked for {answers}: {self.out}'
            return code

        def task(self, *args):
            return subprocess.run(['task', 'rc.hooks=off', 'rc.context=', 'rc.confirmation=no', 'rc.verbose=nothing', 'rc.bulk=0', *args],
                                  env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)

        def tasks(self):
            """{first word: task}, the open ones"""
            return {t['description'].split()[0]: t for t in json.loads(self.task('status:pending', 'or', 'status:waiting', 'export').stdout)}
    b = Box()
    b.home, b.tmp = home, tmp_path
    b.recipe('garden', GARDEN)
    return b


def local_day(stamp):
    """The date in Toronto; it must be midnight there"""
    from zoneinfo import ZoneInfo
    t = datetime.strptime(stamp, '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc).astimezone(ZoneInfo('America/Toronto'))
    assert (t.hour, t.minute) == (0, 0), stamp
    return t.date()


def test_a_whole_garden(box):
    assert box.run('--recipe', 'garden', answers=[str(FROST), '']) == 0, box.out
    t = box.tasks()
    assert set(t) == {'How', 'Measure', 'Order', 'Sow', 'Plant'}
    assert t['Measure']['tags'] == ['pack', 'garden'] or set(t['Measure']['tags']) == {'pack', 'garden'}
    assert 'due' not in t['Measure'] and t['Measure']['project'] == 'garden' and t['Plant']['project'] == 'yard'
    assert [a['description'] for a in t['Measure']['annotations']] == ['Draw them  [[too]] 🎒', '# of beds: count them']
    assert t['Order']['description'] == 'Order "seeds" $(touch PWNED)'
    for word, days in (('Order', -70), ('Sow', -42), ('Plant', 7)):         # whole days, whatever the clocks do in between
        assert local_day(t[word]['due']) == FROST + timedelta(days=days)
    assert local_day(t['Sow']['wait']) == FROST - timedelta(days=56) and t['Sow']['priority'] == 'H'
    assert set(t['Sow']['tags']) == {'pack', 'garden', 'warm', '@home'}
    deps = lambda w: t[w]['depends'] if isinstance(t[w]['depends'], list) else t[w]['depends'].split(',')
    assert deps('Order') == [t['Measure']['uuid']] and deps('Plant') == [t['Sow']['uuid']]
    assert box.task('count', '+BLOCKED').stdout.strip() == '3'
    assert not (box.home / 'hooked').exists() and not list(box.tmp.rglob('PWNED'))
    assert f'{FROST - timedelta(days=70)}' in box.out and 'rc.context= +pack +garden delete' in box.out


def test_never_twice_and_never_back(box):
    box.run('--recipe', 'garden', answers=[str(FROST), ''])
    box.task('/Measure/', 'done'), box.task('/Order/', 'delete'), box.task('/Sow/', 'modify', 'mine')
    assert box.run('--recipe', 'garden', answers=[str(FROST)]) == 0 and 'You have 5 of its 5' in box.out
    t = box.tasks()
    assert set(t) == {'How', 'mine', 'Plant'}, t
    # all closed: a new set, beside the old one
    [box.task(f'/{w}/', 'done') for w in ('mine', 'Plant', 'How')]
    assert box.run('--recipe', 'garden', answers=[str(FROST), '']) == 0 and len(box.tasks()) == 5, box.out
    assert len(json.loads(box.task('export').stdout)) == 10
    # another year is another set too
    later = FROST.replace(day=1, year=FROST.year + 1)
    assert box.run('--recipe', 'garden', answers=[str(later), '']) == 0
    assert len(json.loads(box.task('export').stdout)) == 15


def test_choose_links_past_the_one_left_out(box):
    assert box.run('--recipe', 'garden', answers=[str(FROST), 'c', 'y', 'y', 'n', 'y', 'n']) == 0, box.out
    t = box.tasks()
    assert set(t) == {'How', 'Measure', 'Sow'} and t['Measure']['uuid'] in str(t['Sow']['depends'])
    assert box.run('--recipe', 'garden', answers=[str(FROST), '']) == 0 and 'You have 3 of its 5' in box.out
    assert set(box.tasks()) == {'How', 'Measure', 'Order', 'Sow', 'Plant'}


def test_a_date_gone_by_is_said_and_left_off(box):
    soon = TODAY + timedelta(days=20)
    assert box.run('--recipe', 'garden', answers=[str(soon), '']) == 0
    t = box.tasks()
    assert 'due' not in t['Order'] and 'due' not in t['Sow'] and 'wait' not in t['Sow'] and 'due' in t['Plant']
    assert box.out.count('gone by: added without a date') == 2


@pytest.mark.parametrize('answers, says', [
    (['whenever', ''], "no date: whenever"), ([str(TODAY - timedelta(days=60)), ''], 'gone by. The next one?'),
    (['0001-01-01', ''], 'too far off|gone by'), (['9999-12-31', ''], 'too far off'), ([''], 'No tasks added'), ([str(FROST), 'n'], 'No tasks added')])
def test_other_answers_add_nothing(box, answers, says):
    import re
    assert box.run('--recipe', 'garden', answers=answers) == 0 and re.search(says, box.out), box.out
    assert not box.tasks()


def test_without_a_terminal_none_and_dry_run_shows_them(box):
    assert box.run('--recipe', 'garden') == 0 and 'No terminal to ask, so none added' in box.out
    assert box.run('-y', '--recipe', 'garden') == 0 and 'has no yes, so none added' in box.out
    assert box.run('--recipe', 'garden', '--dry-run') == 0 and 'Order "seeds"' in box.out and '(frost - 10wk)' in box.out
    assert box.run('--recipe') == 0 and 'garden         A garden  (5 tasks)' in box.out
    assert not box.tasks()


def test_days_without_a_year():
    day = lambda text, today=date(2027, 1, 2): tw.AppManager._day_from(text, today)
    for text in ('2027-05-10', '05-10', 'May 10', '10 may', 'May 10, 2027'[:6]):
        assert day(text) == date(2027, 5, 10), text
    assert day('May 10', date(2027, 6, 1)) == date(2028, 5, 10) and day('02-29') == date(2028, 2, 29)
    assert day('soon') is day('') is day('13-40') is None


def test_use_brings_tasks_and_one_question_serves_all(box):
    box.recipe('yard', '# Yard\nuse garden\nask frost: Again?\n[shed] Paint the shed  due: frost\n')
    assert box.run('--recipe', 'yard', answers=[str(FROST), '']) == 0, box.out
    assert len(box.tasks()) == 6 and all('yard' in t['tags'] for t in box.tasks().values()) and 'Again?' not in box.out


@pytest.mark.parametrize('line', ['[x]', '[X y] z', '[a] b  due: tomorrow', '[a] b  due: frost', '[a] b  after: c', '[a] b  priority: 9', '[a] b  tags: 1x',
                                  '[a] b  project: a b', '[a] b  recur: weekly', '[a] b  done-if: x', '[a] b  due: today  due: today',
                                  '[a] b\n[a] c', '[a] due: today', '[about] Mine', 'ask today: When?', 'ask frost:', 'ask a: A?\nask b: B?'])
def test_lines_that_are_refused(box, line):
    box.recipe('bad', f'# Bad\n{line}\n')
    assert box.run('--recipe', 'bad', '--dry-run') == 1 and '[X]' in box.out, box.out


def test_a_file_of_your_own_and_hidden_text(box):
    (box.tmp / 'my-list.recipe').write_text('# Mine\n[a] Look\x1b[31m here\u202e\n    a\tnote\n')
    assert box.run('--recipe', './my-list.recipe', answers=['']) == 0, box.out
    t = box.tasks()['Look\x1b[31m'.replace('\x1b', '')]
    assert t['description'] == 'Look[31m here' and 'my_list' in t['tags'] and t['project'] == 'my-list'


@pytest.mark.parametrize('name', ['garden', 'sample'])
def test_the_registrys_own(box, name):
    text = (ROOT / 'recipes' / f'{name}.recipe').read_text()
    box.recipe(name, ''.join(l for l in text.splitlines(True) if not l.startswith('app ')))     # no apps in this registry
    box.task('add', 'my own task')
    answers = [str(FROST), ''] if name == 'garden' else ['']
    assert box.run('--recipe', name, answers=[''] + answers if name == 'garden' else answers) == 0, box.out
    assert len(json.loads(box.task('+pack', 'export').stdout)) > 12
    if name == 'garden':
        r = box.task('garden')
        assert r.returncode == 0 and 'Measure' in r.stdout and 'Mulch' not in r.stdout, r.stdout + r.stderr
    assert box.task(f'+{name}', 'delete').returncode == 0                   # the one command that takes it away
    assert set(box.tasks()) == {'my'}


def page():
    return (ROOT / 'recipes/README.md').read_text()


def test_the_page_has_every_recipe_on_the_menu():
    import re
    on_it = set(re.findall(r'^\| \[`([\w-]+)`\]\(\1\.recipe\)', page(), re.M))
    assert on_it == {p.stem for p in (ROOT / 'recipes').glob('*.recipe')}


def test_the_pages_example_works(box):
    example = page().split('called `move.recipe`:\n\n```\n')[1].split('```')[0]
    (box.tmp / 'move.recipe').write_text(example)
    assert box.run('--recipe', './move.recipe', '--dry-run') == 0 and '(move - 4wk)' in box.out
    assert box.run('--recipe', './move.recipe', answers=[str(FROST), '']) == 0, box.out
    t = box.tasks()
    assert set(t) == {'How', 'Collect', 'Pack', 'Change', 'Hand'} and local_day(t['Hand']['due']) == FROST + timedelta(days=1)
    assert t['Collect']['annotations'] and t['Change']['priority'] == 'H' and 'shop' in t['Collect']['tags']
    assert box.task('+pack', '+move', 'delete').returncode == 0 and not box.tasks()


def test_the_first_task_says_how_they_work(box):
    """And what it says is true: the commands in it do that"""
    box.recipe('my-week', '# Week\nreport.my-week.filter=project:learn.task status:pending -BLOCKED\nreport.my-week.columns=id,description\n'
                          '[one] First  after: about  project: learn.task\n[two] Second  after: one  project: learn.task\n')
    box.task('add', 'my own')
    assert box.run('--recipe', 'my-week', answers=['', '']) == 0, box.out
    how = box.tasks()['How']
    notes = [a['description'] for a in how['annotations']]
    assert how['description'] == 'How the my-week tasks work' and how['project'] == 'learn.task' and 'tw --recipe my-week.' in notes[0]
    assert 'task +my_week list' in notes[1] and notes[1].endswith('task my-week') and 'task +pack +my_week delete' in notes[2]
    now = lambda: box.task('my-week').stdout
    assert 'How' in now() and 'First' not in now()          # the others wait for it
    assert box.task('/How/', 'done').returncode == 0 and 'First' in now() and 'Second' not in now()
    assert 'my own' not in box.task('+my_week', 'list').stdout and 'Second' in box.task('+my_week', 'list').stdout
    assert box.task('+pack', '+my_week', 'delete').returncode == 0 and set(box.tasks()) == {'my'}


def test_the_one_who_leaves_it_out_can_still_start(box):
    box.recipe('w', '# W\n[one] First  after: about\n[two] Second  after: one\n')
    assert box.run('--recipe', 'w', answers=['c', 'n', 'y', 'y']) == 0, box.out
    assert set(box.tasks()) == {'First', 'Second'} and 'depends' not in box.tasks()['First']
    box.recipe('v', '# V\nuse w\n')                       # taken in by another recipe: its first task serves all
    assert box.run('--recipe', 'v', answers=['']) == 0 and box.tasks()['How']['description'] == 'How the v tasks work', box.out


def test_an_agenda_date_for_those_who_have_one(box):
    """edate is agenda-edate's: the earlier of scheduled and due, else wait"""
    box.recipe('e', '# E\n[a] Alpha  due: today + 9d  scheduled: today + 3d\n[b] Beta  wait: today + 4d\n[c] Gamma\n')
    assert box.run('--recipe', 'e', answers=['']) == 0 and not any('edate' in t for t in box.tasks().values())
    box.task('status.any:', 'delete')
    (box.home / '.taskrc').open('a').write('uda.edate.type=date\n')
    box.recipe('f', (box.tmp / 'repo/recipes/e.recipe').read_text())
    assert box.run('--recipe', 'f', answers=['']) == 0, box.out
    t = box.tasks()
    assert local_day(t['Alpha']['edate']) == TODAY + timedelta(days=3) and local_day(t['Beta']['edate']) == TODAY + timedelta(days=4)
    assert 'edate' not in t['Gamma']


NEXT = '# Week\n# next: move, e\n[a] Alpha\n[b] Beta  after: a\n[c] Gamma  project: learn.task\n'


def test_the_last_task_waits_for_all_the_others(box):
    """Also when one in between is deleted, or left out. The first one, about how they work, doesn't hold it up"""
    box.recipe('e', '# Something else\n[x] X\n')
    box.recipe('my-week', NEXT)
    assert box.run('--recipe', 'my-week', answers=['']) == 0, box.out
    t = box.tasks()
    end = t["You've"]
    assert sorted(end['depends']) == sorted(t[n]['uuid'] for n in ('Alpha', 'Beta', 'Gamma'))
    assert end['description'] == "You've done all the my-week tasks: what's next?" and end['project'] == 'learn.task'
    text = '\n'.join(a['description'] for a in end['annotations'])
    assert 'tw --recipe e (Something else)' in text and 'tw --recipe move' in text and '/issues' in text and '+pack +my_week delete' in text
    free = lambda: "You've" in box.task('+my_week', '-BLOCKED', 'rc.report.list.filter=status:pending', 'list').stdout
    box.task('/Beta/', 'delete'), box.task('/Gamma/', 'done')
    assert not free()                                           # Alpha is still there
    box.task('/Alpha/', 'done')
    assert free()
    assert f"task {end['uuid'][:8]} done" in text and box.task(end['uuid'][:8], 'done').returncode == 0


def test_only_with_a_line_for_it_and_only_the_outer_ones(box):
    box.recipe('e', '# E\n[x] X\n')
    box.recipe('n', NEXT)
    box.recipe('both', '# Both\nuse ./n.recipe\n[y] Y\n')
    steps = lambda name: [t.step for t in tw.Recipe(str(box.tmp / f'repo/recipes/{name}.recipe'), None).tasks]
    assert steps('e') == ['about', 'x'] and steps('n')[-1] == 'end' and 'end' not in steps('both')
    box.recipe('bad', '# Bad\n[end] The end\n')
    assert box.run('--recipe', 'bad', '--dry-run') == 1 and 'tw writes itself' in box.out
    own = tw.Recipe(str(box.tmp / 'repo/recipes/n.recipe'), None).tasks[-1]
    assert not any('/issues' in n for n in own.notes)           # a recipe of somebody's own: not ours to hear about


def test_our_recipes_suggest_recipes_that_are_there():
    folder = Path(tw.__file__).resolve().parent / 'recipes'
    for f in folder.glob('*.recipe'):
        for line in re.findall(r'^# next:(.*)', f.read_text(), re.M):
            assert line.split() and all((folder / f'{n}.recipe').is_file() for n in re.split(r'[\s,]+', line.strip())), f.name

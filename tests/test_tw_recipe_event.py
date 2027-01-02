"""tw 2.37.0: a recipe's question that is an event of tw-events. Runs the tw-events next door, hooks and all."""
import json
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from test_tw_recipe_tasks import FROST, GARDEN, ROOT, box, tw  # noqa: F401

EVENTS = ROOT.parent / 'tw-events'
YEARLY = '--03-01' if f'{FROST:%m-%d}' == '02-29' else f'--{FROST:%m-%d}'
pytestmark = pytest.mark.skipif(not (EVENTS / 'named-dates.rc').is_file() or YEARLY == '--03-01', reason='no tw-events 0.5.0 next door')


@pytest.fixture
def garden(box):    # noqa: F811
    task = box.home / '.task'
    (task / 'scripts').mkdir()
    shutil.copy(EVENTS / 'events.py', task / 'scripts/events')
    shutil.copy(EVENTS / 'named-dates.rc', task / 'config')
    for hook in ('on-add_event.py', 'on-modify_event.py'):
        shutil.copy(EVENTS / hook, task / 'hooks')
    (box.home / '.taskrc').open('a').write('include ~/.task/config/named-dates.rc\n')
    box.recipe('garden', GARDEN.replace('last frost?', 'last frost?   event: Last frost'))
    box.mine = task / 'config/my-events.txt'
    return box


def days(box):      # noqa: F811
    from test_tw_recipe_tasks import local_day
    return {k: local_day(t['due']) for k, t in box.tasks().items() if 'due' in t}


def test_the_answer_is_an_event_and_the_tasks_hang_on_it(garden):
    assert garden.run('--recipe', 'garden', answers=[str(FROST), '']) == 0, garden.out
    assert f'{YEARLY}  Last frost\n' in garden.mine.read_text()
    t = garden.tasks()
    assert [t[k].get('event') for k in ('Measure', 'Order', 'Sow', 'Plant')] == [None, 'last_frost-10w', 'last_frost-6w', 'last_frost+1w']
    assert days(garden)['Plant'] == FROST + timedelta(days=7)
    # a late one: run again, all tasks are there; the other date is for this year, and they move on a yes
    late = FROST + timedelta(days=9)
    assert garden.run('--recipe', 'garden', answers=[str(late), '']) in (0, 1) and 'Moved 3' in garden.out, garden.out
    assert days(garden)['Plant'] == late + timedelta(days=7) and f'{late}  Last frost' in garden.mine.read_text()
    assert f'{YEARLY}  Last frost\n' in garden.mine.read_text()


def test_enter_takes_the_date_it_knows(garden):
    garden.mine.write_text(f'{YEARLY}  Last frost\n')
    assert garden.run('--recipe', 'garden', answers=['', '']) == 0 and f'Enter: {FROST}' in garden.out, garden.out
    assert days(garden)['Plant'] == FROST + timedelta(days=7) and garden.mine.read_text() == f'{YEARLY}  Last frost\n'


def test_no_is_no(garden):
    assert garden.run('--recipe', 'garden', answers=[str(FROST), 'n']) == 0 and not garden.mine.exists() and not garden.tasks()


def test_without_tw_events_it_is_a_question(garden):
    rc = garden.home / '.taskrc'
    rc.write_text(rc.read_text().replace('include ~/.task/config/named-dates.rc\n', ''))
    assert garden.run('--recipe', 'garden', answers=[str(FROST), '']) == 0 and 'event:' not in garden.out
    assert len(garden.tasks()) == 4 and not any('event' in t for t in garden.tasks().values()) and not garden.mine.exists()


def test_a_wrong_event_says_so(garden):
    for bad in ('When?  event: a+1w', 'When?  event: 3rd'):
        garden.recipe('bad', f'# Bad\nask frost: {bad}\n[a] A  due: frost\n')
        assert garden.run('--recipe', 'bad') != 0 and 'plain words' in garden.out, garden.out


def test_tw_events_that_the_recipe_itself_installs(garden):
    """Its settings weren't there yet when tw started"""
    rc, repo = garden.home / '.taskrc', garden.tmp / 'repo'
    rc.write_text(rc.read_text().replace('include ~/.task/config/named-dates.rc\n', ''))
    (repo / 'registry.d/fake-events.meta').write_text('name=fake-events\nversion=1\ntype=config\ndescription=x\nfiles=\n')
    (repo / 'installers/fake-events.install').write_text('#!/bin/sh\necho "include ~/.task/config/named-dates.rc" >> "$HOME/.taskrc"\n'
                                                         'echo "fake-events|1|$HOME/.task/config/named-dates.rc||now" >> "$HOME/.task/config/.tw_manifest"\n')
    garden.recipe('garden', GARDEN.replace('last frost?', 'last frost?   event: Last frost') + 'app fake-events\n')
    assert garden.run('--recipe', 'garden', answers=['', str(FROST), '']) == 0, garden.out
    assert garden.tasks()['Plant'].get('event') == 'last_frost+1w', garden.out

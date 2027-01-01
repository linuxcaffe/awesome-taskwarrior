"""The invented household every film shows: a small core that never changes, and packs to add to it.

    Film(..., packs=['contexts', 'udas'])

The core is frozen, because the published films show it. New data goes in a pack: add to PACKS whenever a film
needs something that isn't here, so the next film has it. Nothing real, and nothing read from ~/.task."""
import json, re, shutil, subprocess, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEV = Path(__file__).resolve().parents[2]
DATES = ('start', 'scheduled', 'wait', 'until')
THEMES = Path(__file__).resolve().parent / 'themes'      # frozen, like the core

# ── the core ──────────────────────────────────────────────────────────────────
# description, project, tags, due in days, at hour
TASKS = [('Winter tyres on, all four', 'car', 'car errand', 1, 10),
         ('Call the plumber about the kitchen tap', 'home.kitchen', 'home call', 1, 15),
         ('Return the library books', 'errands', 'errand', 2, 17),
         ('Order tomato and basil seeds', 'garden', 'garden', 3, 12),
         ('New strings for the guitar', 'music', 'music errand', 4, 12),
         ('Oil change', 'car', 'car', 6, 9),
         ('Bleed the radiators', 'home', 'home', 8, 12),
         ('Book the band room for Friday', 'music', 'music call', 9, 18),
         ('Turn the compost', 'garden', 'garden', 12, 12),
         ('Fix the squeaky back door', 'home', 'home', 15, 12),
         ('Learn the bridge of "Blackbird"', 'music', 'music', None, 0)]
PLUMBER = ((8, 'Drips once a minute; bucket under the sink'), (6, 'Rosa next door recommends Ondrej, 555-0142'),
           (4, 'He is back on Monday'), (2, 'Ask about the boiler valve too'))
TASKRC = '''data.location=~/.task
hooks=off
confirmation=no
news.version=2.7.0
verbose=affected,blank,label
pager.info=less -FRX
tag.home.indicator=🏠
tag.car.indicator=🚗
tag.garden.indicator=🌱
tag.call.indicator=📞
tag.errand.indicator=🛒
tag.music.indicator=🎸
include ~/.task/config/themes.rc
include ~/.task/config/reports.rc
'''
THEMES_RC = 'include ~/.task/themes/{theme}.theme\n'
REPORTS_RC = '''report.today.description=What is on
report.today.columns=id,start.active,tags.indicator,description.count,project,due.nice
report.today.labels=ID,A,Tags,Description,Project,Due
report.today.sort=due+,urgency-
report.today.filter=status:pending
'''

# ── the packs ─────────────────────────────────────────────────────────────────
# rc:    a config file of its own, ~/.task/config/<pack>.rc, included from .taskrc
# set:   attributes for tasks by description: the core's, or another pack's if it's there
# tasks: more pending ones: description, project, tags, due in days, at hour, and any other attributes; a number of days
#        for a date, a description for depends
# done:  (description, project, tags, days ago): finished tasks
# files: (path under ~/dev, folder in ~/.task, or a file there): copies of fleet files, hooks and scripts executable,
#        listed in tw's manifest under the app of the repo's .meta
PACKS = {
    # A task in every condition a theme has a color for. Today's are due at 23:00, so that they're due whenever we film.
    'busy': dict(tasks=[('Pay the electricity bill', 'home', 'home', -3, 12, dict(priority='H')),
                        ('Pick up the dry cleaning', 'errands', 'errand', -1, 17, {}),
                        ('Bake bread for the neighbours', 'home.kitchen', 'home', 0, 23, dict(start=-0.02)),
                        ('Practise the set list', 'music', 'music next', 0, 23, dict(priority='M')),
                        ('Clear out the garage', 'home', 'home', 5, 12, {}),
                        ('Build the workbench', 'home', 'home', 5, 18, dict(depends='Clear out the garage')),
                        ('Prune the apple tree', 'garden', 'garden', 20, 12, dict(scheduled=-1)),
                        ('Sell the old amplifier', 'music', 'music', None, 0, dict(until=10, priority='L'))]),
    'urgency': dict(rc="# Taskwarrior urgency coefficients, written by tw-tweak's Urgency tab (tw urgency).\n"),
    'contexts': dict(rc='''context.home.read=project:home or project:garden
context.home.write=project:home
context.music.read=+music
context.music.write=project:music +music
context.out.read=+errand or +car
context.phone.read=+call
'''),
    'udas': dict(rc='''uda.effort.type=string
uda.effort.label=Effort
uda.effort.values=S,M,L
urgency.uda.effort.S.coefficient=2
color.uda.effort.L=yellow
uda.cost.type=numeric
uda.cost.label=Cost
uda.where.type=string
uda.where.label=Where
''', set={'Winter tyres on, all four': dict(effort='L', cost=80, where='garage'),
          'Return the library books': dict(effort='S', where='library'),
          'Order tomato and basil seeds': dict(effort='S', cost=12),
          'New strings for the guitar': dict(effort='S', cost=15, where='music shop'),
          'Oil change': dict(effort='M', cost=60, where='garage'),
          'Fix the squeaky back door': dict(effort='M'), 'Call the plumber about the kitchen tap': dict(effort='S'),
          'Bleed the radiators': dict(effort='M'), 'Book the band room for Friday': dict(effort='S'),
          'Turn the compost': dict(effort='M'), 'Learn the bridge of "Blackbird"': dict(effort='L'),
          'Pay the electricity bill': dict(effort='S'), 'Pick up the dry cleaning': dict(effort='S', where='High Street'),
          'Bake bread for the neighbours': dict(effort='M'), 'Practise the set list': dict(effort='M'),
          'Clear out the garage': dict(effort='L', where='garage'), 'Build the workbench': dict(effort='L', where='garage'),
          'Prune the apple tree': dict(effort='M'), 'Sell the old amplifier': dict(effort='M')}),
    'aliases': dict(rc='''alias.bought=done
alias.calls=+call today
alias.shop=+errand today
alias.later=modify due:1week
alias.week=due.before:7days today
'''),
    'history': dict(done=[('Clean the gutters', 'home', 'home', 3), ('Pay the phone bill', 'home', 'home', 5),
                          ('Restring the bass', 'music', 'music', 8), ('Pick up the parcel', 'errands', 'errand', 9),
                          ('Plant the garlic', 'garden', 'garden', 15), ('New wiper blades', 'car', 'car errand', 19),
                          ('Call the dentist', 'errands', 'call', 24), ('Rake the leaves', 'garden', 'garden', 31),
                          ('Descale the kettle', 'home.kitchen', 'home', 37), ('Record the demo', 'music', 'music', 46),
                          ('Sharpen the knives', 'home.kitchen', 'home', 58), ('Renew the car insurance', 'car', 'car', 71)]),
    # Installed, not run: the core says hooks=off. A film of hooks at work passes taskrc='hooks=on\n'.
    'hooks': dict(files=[('tw-wikitags-hook/on-add_aa-wikitags.py', 'hooks'), ('tw-wikitags-hook/moji', 'scripts'),
                         ('tw-wikitags-hook/wikitags.rc', 'config'), ('tw-stop-started-hook/on-modify_stop-started.sh', 'hooks'),
                         ('tw-time-defaults/on-add_time-defaults.py', 'hooks'), ('tw-time-defaults/on-modify_time-defaults.py', 'hooks'),
                         ('tw-time-defaults/time-defaults.rc', 'config'), ('tw-subtask-hook/on-exit_subtask.py', 'hooks'),
                         ('tw-subtask-hook/on-modify_subtask.py', 'hooks'), ('tw-subtask-hook/subtask.rc', 'config'),
                         ('tw-wikitags-hook/README.md', 'docs/wikitags_README.md'), ('tw-time-defaults/README.md', 'docs/time-defaults_README.md'),
                         ('tw-subtask-hook/README.md', 'docs/subtask_README.md')]),
}


def household(home, env, packs=(), taskrc='', theme='dark-256'):
    """Make it in home: ~/.taskrc, and ~/.task with its tasks, a report, themes, and packs."""
    unknown = set(packs) - set(PACKS)
    if unknown:
        raise SystemExit(f"films: no pack {', '.join(sorted(unknown))}; there are: {', '.join(PACKS)}")
    packs = {name: PACKS[name] for name in packs}
    task = home / '.task'
    for folder in ('config', 'themes', 'hooks', 'scripts', 'docs'):
        (task / folder).mkdir(parents=True)
    for f in THEMES.glob('*.theme'):
        shutil.copy(f, task / 'themes')
    (task / 'config/themes.rc').write_text(THEMES_RC.format(home=home, theme=theme))
    (task / 'config/reports.rc').write_text(REPORTS_RC)
    rc, changes, done = TASKRC.format(home=home), {}, []
    for name, pack in packs.items():
        if 'rc' in pack:
            (task / f'config/{name}.rc').write_text(pack['rc'])
            rc += f'include ~/.task/config/{name}.rc\n'
        for source, folder in pack.get('files', ()):
            copy = Path(shutil.copy(DEV / source, task / folder))
            copy.chmod(0o755 if folder in ('hooks', 'scripts') else 0o644)
            meta = dict(re.findall(r'^(name|version)=(.*)$', next((DEV / source).parent.glob('*.meta')).read_text(), re.M))
            with open(task / 'config/.tw_manifest', 'a') as manifest:
                manifest.write(f"{meta['name']}|{meta['version']}|~/.task/{copy.relative_to(task)}||\n")
            if folder == 'config' and "don't include it" not in copy.read_text():      # wikitags.rc says so
                rc += f'include ~/.task/{copy.relative_to(task)}\n'
        for description, attributes in pack.get('set', {}).items():
            changes.setdefault(description, {}).update(attributes)
        done += pack.get('done', ())
    (home / '.taskrc').write_text(rc + taskrc.format(home=home))

    utc = lambda t: t.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    now = datetime.now().astimezone()
    rows = []
    for i, (description, project, tags, days, hour) in enumerate(TASKS):
        t = dict(description=description, project=project, tags=tags.split(), status='pending', entry=utc(now - timedelta(days=9 + i)))
        if days:
            t['due'] = utc(now.replace(hour=hour, minute=0, second=0) + timedelta(days=days))
        if i == 1:
            t['annotations'] = [dict(entry=utc(now - timedelta(days=d)), description=s) for d, s in PLUMBER]
        rows.append({**t, **changes.pop(description, {})})
    ids = {}
    for name, pack in packs.items():
        for i, (description, project, tags, days, hour, more) in enumerate(pack.get('tasks', ())):
            ids[description] = str(uuid.uuid5(uuid.NAMESPACE_URL, description))
            t = dict(uuid=ids[description], description=description, project=project, tags=tags.split(), status='pending',
                     entry=utc(now - timedelta(days=5 + i)))
            if days is not None:
                t['due'] = utc(now.replace(hour=hour, minute=0, second=0) + timedelta(days=days))
            for key, value in more.items():
                t[key] = [ids[value]] if key == 'depends' else utc(now + timedelta(days=value)) if key in DATES else value
            rows.append({**t, **changes.pop(description, {})})
    changes = set(changes) - {t[0] for p in PACKS.values() for t in p.get('tasks', ())}     # of a pack not asked for
    if changes:
        raise SystemExit(f"films: a pack sets attributes of tasks that aren't there: {', '.join(changes)}")
    rows += [dict(description=d, project=p, tags=tags.split(), status='completed', entry=utc(now - timedelta(days=ago + 6)),
                  end=utc(now - timedelta(days=ago))) for d, p, tags, ago in done]
    run = lambda *args, **kw: subprocess.run(['task', 'rc.hooks=off', *args], env=env, text=True, capture_output=True, check=True, **kw)
    run('import', '-', input=json.dumps(rows))
    for change in ('priority:H', 'priority:M', 'project:home', 'project:home.kitchen', 'priority:H'):   # a history, for info
        run('2', 'modify', change)

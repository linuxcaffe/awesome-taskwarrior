#!/usr/bin/env python3
"""tw-tweak's Urgency tab: say what counts, and watch your most urgent task change.   films/tw-tweak-urgency.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

with Film('tw-tweak', 'tw-tweak urgency factors', sys.argv[1], cols=120, rows=21, packs=['urgency'], start=4,
          bin={'tw-tweak': Path.home() / 'dev/tw-tweak/tw-tweak'}) as f:
    def to(name, key='j'):
        for _ in range(20):
            if f'.{name}.coefficient=' in f.screen().split('\n')[1]:
                return
            f.hold(key, 1, 130, say)
        raise SystemExit(f'{name}: not found with {key}')

    def turn(key, times, ms=110):
        f.hold(key, times, ms, say, '→' if key == 'Right' else '←')
        f.wait(1.3)                                     # the task panel follows a pause
        f.shot(700, '→' if key == 'Right' else '←', say)

    f.shot(2600, '', 'what makes a task urgent, and how much')
    f.press('Tab', 500, 'change any of it', wait=.5)
    say = 'due dates, a bit less'
    to('due'); turn('Left', 4)
    say = 'what you have started, more'
    to('active'); turn('Right', 7)
    say = 'old tasks, more'
    to('age'); turn('Right', 4)
    say = "what you can't do yet, much less"
    to('blocked'); turn('Left', 5)

    f.press('Tab', 300, 'now your own tags', wait=.4)
    f.hold('j', 2, 300, 'now your own tags', row=None)
    f.press('Tab', 1300, 'now your own tags', wait=.5)
    for name, level in (('errand', 12), ('home', 4), ('music', 14), ('call', 6), ('car', 8), ('garden', 10)):
        say = f'{name}: {level}'
        to(name); turn('Right', level, 70)
    if 'strings for the guitar' not in f.screen():
        raise SystemExit('the guitar is not the most urgent task: look at the levels again')
    f.shot(3500, '', 'and the guitar comes before the plumber')

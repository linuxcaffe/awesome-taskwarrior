#!/usr/bin/env python3
"""tw-tweak's Hooks tab: from a hook to its settings, in your own editor.   films/tw-tweak-hooks.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

DEV = Path.home() / 'dev'

with Film('tw-tweak', '''EDITOR='vim "+syntax off"' tw-tweak hooks''', sys.argv[1], cols=112, rows=26, packs=['hooks'], taskrc='hooks=on\n', start=4,
          bin={'tw-tweak': DEV / 'tw-tweak/tw-tweak', 'tw': DEV / 'awesome-taskwarrior/tw'}) as f:
    # no syntax colors: vim takes 09:00 for a bad octal number, and paints it red
    f.shot(3000, '', 'every hook, script and include you have')
    f.hold('j', 2, 500, 'down to one in the way', row=None)
    if 'stop-started.sh' not in f.screen().split('\n')[1]:
        raise SystemExit('not on stop-started: count the j again')
    f.press('Space', 1700, 'switch it off', wait=.8)
    f.press('Space', 1300, 'and on again', wait=.8)
    f.hold('k', 1, 700, "what's this one?", row=None)
    f.press('Enter', 2600, 'its app, all on one page', wait=3)
    f.hold('k', 1, 1500, 'the readme', row=None)
    f.hold('j', 2, 450, 'the code', row=None)
    f.hold('j', 1, 2400, 'and its settings', row=None)
    f.press('e', 4500, 'in your $EDITOR, whichever that is', wait=1.5)
    if 'time-defaults.due       = 21:00' not in f.screen() or '~/.task/config/time-defaults.rc" ' not in f.screen():
        raise SystemExit('the editor did not open time-defaults.rc')

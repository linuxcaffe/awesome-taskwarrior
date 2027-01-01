#!/usr/bin/env python3
"""tw-tweak's Reports tab: make your report answer "what's quick?".   films/tw-tweak-reports.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

with Film('tw-tweak', 'tw-tweak reports today', sys.argv[1], cols=120, rows=34, packs=['busy', 'udas'], start=4,
          bin={'tw-tweak': Path.home() / 'dev/tw-tweak/tw-tweak'}) as f:
    def cycle(until, say, ms):
        """The next format, and the next, until this one."""
        for _ in range(12):
            f.press('Right', ms, say, '→', wait=1.2)
            if until in f.screen():
                return
        raise SystemExit(f'no {until}: have the formats changed?')

    f.shot(3000, '', "what's on, but which of it is quick?")
    f.hold('j', 4, 150, 'to the project column', row=None)
    f.press('a', 700, 'add a column after it', wait=.5)
    f.type('effort', 'add a column after it', 'a')
    f.press('Enter', 2300, 'how much work each one is', wait=1.5)
    for ms in (500, 500, 1900):                         # over project, description and tags
        f.press('K', ms, 'move it to the front', wait=1.3)
    f.hold('j', 1, 300, 'tags have styles too', row=None)
    cycle('tags.indicator', 'words, a count, or symbols', 1000)
    f.shot(700, '→', 'words, a count, or symbols')
    f.hold('j', 3, 150, 'and dates have plenty', row=None)
    cycle('due.relative', 'and dates have plenty', 650)
    f.shot(1900, '→', 'how long you have')
    f.press('Tab', 800, 'now the filter', wait=.5)
    f.press('Enter', 700, 'now the filter', wait=.5)
    f.type(' effort:S', 'only the small ones', 'Enter')
    f.wait(1.5)
    f.shot(1500, 'Enter', 'only the small ones')
    f.press('Enter', 1200, 'only the small ones', wait=1.5)
    f.press('w', 3500, 'the quick jobs, whenever you ask', wait=1.5)
    if 'library' not in f.screen() or 'Oil change' in f.screen():
        raise SystemExit('the filter did not leave the small ones')

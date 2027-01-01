#!/usr/bin/env python3
"""tw-tweak's Urgency tab: music matters more now, and the guitar overtakes the plumber.   films/tw-tweak-urgency.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

with Film('tw-tweak', 'tw-tweak urgency tags', sys.argv[1], cols=114, rows=20, packs=['urgency'], start=4,
          bin={'tw-tweak': Path.home() / 'dev/tw-tweak/tw-tweak'}) as f:
    f.off('j', 'j', 'j', wait=.5)                       # to music
    f.shot(3000, '', 'the plumber is your most urgent task')
    f.press('Right', 1500, 'music counts for more', '→', wait=1.5)
    for _ in range(7):
        f.press('Right', 350, 'and more', '→', wait=1.5)
    f.press('Right', 3500, 'now the guitar comes first', '→', wait=1.5)
    if 'guitar' not in f.screen():
        raise SystemExit('the guitar is not the most urgent task: count the → again')

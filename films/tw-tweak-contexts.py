#!/usr/bin/env python3
"""tw-tweak's Contexts tab: at home with ten minutes to spare, and only what fits.   films/tw-tweak-contexts.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

DEV = Path.home() / 'dev'

with Film('tw-tweak', 'tw-tweak contexts; clear; task today', sys.argv[1], cols=116, rows=28, packs=['busy', 'udas', 'contexts'], start=4,
          bin={'tw-tweak': DEV / 'tw-tweak/tw-tweak', 'tw': DEV / 'awesome-taskwarrior/tw'}) as f:
    f.shot(3000, '', 'where are you? see what fits')
    for say in ('with your guitar', 'out and about', 'on the phone'):
        f.press('j', 1400, say, wait=1.5)
    f.press('n', 900, 'a new one: ten minutes', wait=.5)
    f.type('quick', 'a new one: ten minutes', 'n')
    f.press('Enter', 600, 'what it shows', wait=.5)
    f.type('effort:S', 'what it shows', 'Enter')
    f.until('Pay the electricity')
    f.shot(1900, 'Enter', 'only the small jobs')
    f.press('Enter', 700, 'only the small jobs', wait=1.5)
    f.press('w', 1100, 'keep it', wait=3)
    f.off('Space')
    f.until('● quick')
    f.shot(1700, 'Space', 'ten minutes to spare: on')
    for _ in range(5):
        if '─ home ─' in f.screen():
            break
        f.press('k', 300, 'and at home', wait=1)
    f.off('Space')
    f.until('quick + home')
    f.shot(2400, 'Space', 'and at home: both on')
    f.press('q', 4000, 'three jobs fit, here and now', wait=2)
    if '3 tasks' not in f.screen():
        raise SystemExit('not three: ' + f.screen())

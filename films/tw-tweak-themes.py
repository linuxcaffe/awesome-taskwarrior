#!/usr/bin/env python3
"""tw-tweak's Themes tab: fix the theme you have, or find a better one.   films/tw-tweak-themes.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

with Film('tw-tweak', 'tw-tweak themes today; clear; task today', sys.argv[1], cols=142, rows=34, packs=['busy'], start=4,
          bin={'tw-tweak': Path.home() / 'dev/tw-tweak/tw-tweak'}) as f:
    f.shot(3000, '', "the workbench is blocked, and hard to read")
    f.press('Tab', 900, 'its colors, the first match wins', wait=.5)
    f.hold('Down', 11, 90, 'down to blocked', '↓', row=None)
    f.press('K', 900, 'blocked, up over due', wait=1.5)
    f.press('K', 2600, 'and now you can read it', wait=1.5)
    f.hold('Down', 3, 150, 'the same for blocking', '↓', row=None)
    f.press('K', 500, 'the same for blocking', wait=1.5)
    f.press('K', 2000, 'the same for blocking', wait=1.5)
    f.press('w', 1600, 'keep that', wait=1)
    f.press('Tab', 700, 'or wear something else', wait=.5)
    f.press('G', 500, 'or wear something else', wait=1.5)
    for _ in range(20):
        if 'itten-blue-dark preview' in f.screen():
            break
        f.off('k', wait=1.2)
        if not any(f'│ {dull} ' in f.screen() for dull in ('no-color', 'dark-gray-256', 'dark-16')):     # each frame is 90 KB
            f.shot(300, 'k', 'or wear something else')
    else:
        raise SystemExit('no itten-blue-dark: has films/themes/ changed?')
    f.shot(2600, 'k', 'that one')
    f.press('Enter', 1300, 'wear it', wait=1.2)
    f.press('q', 3500, 'every report has it now', wait=1.5)

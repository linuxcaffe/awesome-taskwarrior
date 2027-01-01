#!/usr/bin/env python3
"""tw-tweak's Themes tab: try a look on your own tasks, and keep it.   films/tw-tweak-themes.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

with Film('tw-tweak', 'tw-tweak themes today; clear; task today', sys.argv[1], cols=96, rows=22,
          bin={'tw-tweak': Path.home() / 'dev/tw-tweak/tw-tweak'}) as f:
    f.off('l')                                          # the colors panel has no room here
    f.shot(2800, '', 'your tasks, in the theme you have')
    f.press('j', 2000, 'try another on', wait=1.2)
    f.press('j', 1500, 'and another', wait=1.2)
    f.press('j', 2300, 'that one', wait=1.2)            # itten-blue-dark, the last of films/themes/
    if 'itten-blue-dark preview' not in f.screen():
        raise SystemExit('not on itten-blue-dark: has films/themes/ changed?')
    f.press('Enter', 1500, 'keep it', wait=1.2)
    f.press('q', 3500, 'every report wears it now', wait=1.5)

#!/usr/bin/env python3
"""vit's film: a key for everything you do to a task.   films/vit.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

with Film('vit', 'vit today', sys.argv[1], bin={'vit': Path.home() / 'dev/vit/vit'}) as f:
    f.shot(2600, '', 'your own report, and a key for everything')
    f.press('j', 900, 'down', wait=.4)
    f.press('Enter', 3200, 'its info, from the top', wait=1.5)
    f.press('Space', 2000, 'and on through its history')
    f.press('q', 1300, 'back, on the same task', wait=1.2)
    f.press('j', 350, 'down', wait=.4)
    f.press('Space', 800, 'mark one', wait=.4)
    f.press('Space', 1200, 'and the next', wait=.4)
    f.press('d', 1900, 'done with both? it asks first')
    f.press('y', 1700, 'done, both of them', wait=1.8)
    f.press('f', 600, 'filter it', wait=.5)
    f.type('+music', 'filter it', 'f')
    f.off('Enter')
    f.until('3/9 tasks')
    f.shot(3200, 'Enter', 'only the music')

#!/usr/bin/env python3
"""tw-tweak's Aliases tab: two letters for a question you often ask.   films/tw-tweak-aliases.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

with Film('tw-tweak', "tw-tweak aliases; clear; PS1='$ ' exec sh", sys.argv[1], cols=112, rows=30, packs=['busy', 'udas', 'aliases'], start=4,
          bin={'tw-tweak': Path.home() / 'dev/tw-tweak/tw-tweak'}) as f:
    f.off('j')                                          # past burndown, which has no room for its graph
    f.shot(3000, '', 'one word, and what it stands for')
    for _ in range(8):
        f.off('j')
        if '─ shop ─' in f.screen():
            break
    f.wait(1)
    f.shot(1700, 'j', "shop: while you're out")
    f.press('j', 1500, "week: what's due", wait=1.5)
    f.press('n', 900, 'one of your own', wait=.5)
    f.type('qq', 'one of your own', 'n')
    f.press('Enter', 600, 'the quick jobs', wait=.5)
    f.type('effort:S today', 'you see it as you type', 'Enter')
    f.wait(1.5)
    f.shot(2200, 'Enter', 'you see it as you type')
    f.press('Enter', 900, 'in this file', wait=1)
    f.press('Enter', 2200, 'and there it is', wait=1.5)
    f.press('q', 600, 'from now on', wait=1)
    f.type('task qq', 'from now on', 'q')
    f.press('Enter', 4000, 'two letters, and your answer', wait=1.5)
    if '7 tasks' not in f.screen():
        raise SystemExit('not the seven quick ones: ' + f.screen())

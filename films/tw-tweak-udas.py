#!/usr/bin/env python3
"""tw-tweak's UDAs tab: what Taskwarrior doesn't ask, you can: who's helping?   films/tw-tweak-udas.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

with Film('tw-tweak', '''EDITOR='vim "+syntax off"' tw-tweak udas''', sys.argv[1], cols=112, rows=28, packs=['busy', 'udas'], start=4,
          bin={'tw-tweak': Path.home() / 'dev/tw-tweak/tw-tweak'}) as f:
    f.shot(2600, '', 'fields of your own: a cost')
    f.press('j', 2400, 'effort: small, medium, large', wait=1)
    f.press('n', 1200, 'a new one: who can help?', wait=.5)
    f.type('who', 'a new one: who can help?', 'n')
    f.press('Enter', 500, 'plain text', wait=.5)
    f.type('string', 'plain text', 'Enter')
    f.press('Enter', 1100, 'with this heading', wait=.5)
    f.press('Enter', 600, 'these people', wait=.5)
    f.type('Ondrej,Rosa', 'these people', 'Enter')
    f.wait(.5)
    f.shot(700, 'Enter', 'these people')
    f.press('Enter', 1000, 'in this file', wait=.7)
    f.press('Enter', 2800, 'and there it is', wait=1.5)
    f.press('Enter', 700, 'all it can have', wait=.7)
    f.hold('j', 4, 200, 'even a symbol', row=None)
    f.wait(.5)
    f.shot(1300, 'j', 'even a symbol')
    f.press('E', 4500, 'fill it in, in your $EDITOR', wait=1.5)
    if 'uda.who.indicator=' not in f.screen():
        raise SystemExit('the editor is not at the new line: ' + f.screen())

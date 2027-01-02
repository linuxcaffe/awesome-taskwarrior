#!/usr/bin/env python3
"""tw-vim's film: change what's under the cursor, and take it back.   films/tw-vim.py OUT.webp"""
import sys
from pathlib import Path

from camera import Film

# What a vimrc would say, since the made-up home has none: quiet colors
VIMINIT = ('set nocompatible encoding=utf-8 background=dark laststatus=2 viminfo= | filetype plugin on | syntax on'
           ' | hi CursorLine cterm=none ctermbg=236 | hi StatusLine cterm=none ctermfg=252 ctermbg=238 | hi Search cterm=none ctermfg=222 ctermbg=238')

with Film('tw-vim', f"export VIMINIT='{VIMINIT}'; tw-vim today", sys.argv[1], bin={'tw-vim': Path.home() / 'dev/tw-vim/tw-vim'}) as f:
    f.shot(2800, '', 'your own report, in vim')
    f.press('j', 400, 'down, and across by column', wait=.4)
    f.press('j', 400, 'down, and across by column', wait=.4)
    for _ in range(4):
        f.press('Tab', 450, 'down, and across by column', wait=.4)
    f.press('m', 1500, 'change what is under the cursor', wait=.8)
    f.off('C-u')
    f.type('eom', 'any date Taskwarrior knows', 'm')
    f.press('Enter', 3000, 'the end of the month', wait=1.5)
    f.press('u', 3200, 'undo shows what it takes back', wait=1.2)
    f.press('y', 2000, 'as it was', wait=1.5)
    f.press('f', 600, 'filter it', wait=.5)
    f.type('+music', 'filter it', 'f')
    f.off('Enter')
    f.until('3/11 tasks')
    f.shot(3200, 'Enter', 'only the music: 3 of 11')

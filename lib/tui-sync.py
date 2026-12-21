#!/usr/bin/env python3
"""Copy lib/tw_tui.py into the fleet's curses apps, between its two marker lines.

  tui-sync.py FILE...           update the block in each FILE
  tui-sync.py --check FILE...   change nothing; exit 1 if a block is out of date

A new app starts with the two marker lines alone:
  # >>> tw_tui.py >>>
  # <<< tw_tui.py <<<
"""
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent / 'tw_tui.py'
START = '# >>> tw_tui.py >>>\n'
END = '# <<< tw_tui.py <<<\n'


def synced(text, lib):
    """text with lib as its block; ValueError unless there is exactly one block."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError('needs one pair of tw_tui.py markers')
    before, rest = text.split(START)
    return before + START + lib + END + rest.split(END)[1]


def main(args):
    check = '--check' in args
    files = [Path(a) for a in args if a != '--check']
    if not files:
        print(__doc__.strip())
        return 2
    lib, status = LIB.read_text(), 0
    for path in files:
        text = path.read_text()
        try:
            new = synced(text, lib)
        except ValueError as e:
            print(f'{path}: {e}', file=sys.stderr)
            status = 1
            continue
        if new == text:
            print(f'{path}: up to date')
        elif check:
            print(f'{path}: out of date, run {Path(__file__).name} {path}', file=sys.stderr)
            status = 1
        else:
            path.write_text(new)
            print(f'{path}: updated')
    return status


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

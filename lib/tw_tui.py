# tw_tui: the terminal UI the fleet's curses apps share (theme-select, urgency-tweaker).
#
# Kept in awesome-taskwarrior/lib/tw_tui.py and copied into each app between markers by
# lib/tui-sync.py, so an app stays one file. Edit it there, never in an app.

import curses
import fcntl
import locale
import os
import pty
import re
import select
import struct
import subprocess
import sys
import termios
from pathlib import Path

# Static curses color pairs (re-initialised when the UI flips light/dark)
CP_BASE      = 1    # panel text
CP_DIM       = 2    # secondary text
CP_LINE      = 3    # panel borders
CP_TITLE     = 4    # panel titles
CP_TITLE_ON  = 5    # title of the focused panel
CP_HEADER    = 6    # header band
CP_HDR_DIM   = 7    # header band, secondary
CP_HDR_HL    = 8    # header band, highlighted token
CP_HDR_WARN  = 9    # header band, unsaved changes
CP_SELECTED  = 10   # cursor row
CP_ACTIVE    = 11   # applied theme
CP_WARN      = 12   # warnings in panels
CP_STATUS    = 13   # status bar
CP_GRABBED   = 14   # a precedence group just moved

# ANSI-rendered color pairs are allocated dynamically from here
_ANSI_BASE  = 20
_ansi_pairs = {}      # (fg, bg) → pair_number
_ansi_next  = [_ANSI_BASE]

_ANSI_RE = re.compile(r'\x1b\[([0-9;]*)m')
_OSC_RE  = re.compile(r'\x1b\].*?(?:\x1b\\|\x07)', re.DOTALL)   # title bars etc.


# ── Colors: the UI follows the selected theme, light or dark ───────────────────

# 256-color palettes. 'term' (a theme whose name says neither) keeps the
# terminal's own foreground and background.
_PALETTES_256 = {
    'dark':  dict(fg=252, bg=16,  dim=245, line=240, title=110, hdr_fg=254, hdr_bg=236,
                  hl_fg=16, hl_bg=110, warn=214, sel_fg=16, sel_bg=110, act=114,
                  st_fg=16, st_bg=108, grab_fg=16, grab_bg=220),
    'light': dict(fg=235, bg=231, dim=242, line=249, title=25,  hdr_fg=235, hdr_bg=254,
                  hl_fg=231, hl_bg=25, warn=166, sel_fg=231, sel_bg=25, act=28,
                  st_fg=235, st_bg=151, grab_fg=16, grab_bg=220),
    'term':  dict(fg=-1, bg=-1, dim=245, line=243, title=110, hdr_fg=254, hdr_bg=238,
                  hl_fg=16, hl_bg=110, warn=214, sel_fg=16, sel_bg=110, act=114,
                  st_fg=16, st_bg=108, grab_fg=16, grab_bg=220),
}
_PALETTES_8 = {
    'dark':  dict(fg=7, bg=0, dim=7, line=7, title=6, hdr_fg=7, hdr_bg=4, hl_fg=0, hl_bg=6,
                  warn=3, sel_fg=0, sel_bg=6, act=2, st_fg=0, st_bg=2, grab_fg=0, grab_bg=3),
    'light': dict(fg=0, bg=7, dim=0, line=0, title=4, hdr_fg=7, hdr_bg=4, hl_fg=0, hl_bg=6,
                  warn=1, sel_fg=7, sel_bg=4, act=2, st_fg=0, st_bg=2, grab_fg=0, grab_bg=3),
    'term':  dict(fg=-1, bg=-1, dim=-1, line=-1, title=6, hdr_fg=7, hdr_bg=4, hl_fg=0, hl_bg=6,
                  warn=3, sel_fg=0, sel_bg=6, act=2, st_fg=0, st_bg=2, grab_fg=0, grab_bg=3),
}
UI = dict(_PALETTES_256['term'], mode='term')


def ui_mode_for(theme_path):
    """'light' or 'dark' as the theme's name says, else 'term' (the terminal's own colors)."""
    stem = theme_path.stem.lower() if theme_path else ''
    if 'light' in stem:
        return 'light'
    if 'dark' in stem:
        return 'dark'
    return 'term'


def init_colors(mode='term'):
    """(Re)initialise the static pairs for mode; ANSI pairs resolve against UI as they're made."""
    if not getattr(init_colors, 'started', False):
        curses.start_color()
        curses.use_default_colors()
        init_colors.started = True
    palettes = _PALETTES_256 if curses.COLORS >= 256 else _PALETTES_8
    UI.clear()
    UI.update(palettes[mode], mode=mode)
    p = UI
    for pair, fg, bg in (
        (CP_BASE,     p['fg'],      p['bg']),
        (CP_DIM,      p['dim'],     p['bg']),
        (CP_LINE,     p['line'],    p['bg']),
        (CP_TITLE,    p['title'],   p['bg']),
        (CP_TITLE_ON, p['sel_fg'],  p['sel_bg']),
        (CP_HEADER,   p['hdr_fg'],  p['hdr_bg']),
        (CP_HDR_DIM,  p['dim'],     p['hdr_bg']),
        (CP_HDR_HL,   p['hl_fg'],   p['hl_bg']),
        (CP_HDR_WARN, p['warn'],    p['hdr_bg']),
        (CP_SELECTED, p['sel_fg'],  p['sel_bg']),
        (CP_ACTIVE,   p['act'],     p['bg']),
        (CP_WARN,     p['warn'],    p['bg']),
        (CP_STATUS,   p['st_fg'],   p['st_bg']),
        (CP_GRABBED,  p['grab_fg'], p['grab_bg']),
    ):
        try:
            curses.init_pair(pair, fg, bg)
        except curses.error:
            pass


def _ansi_pair(fg, bg):
    """Pair for an ANSI fg/bg; 'default' (-1) means the UI's own fg/bg, so light themes read right."""
    if fg == -1:
        fg = UI['fg']
    if bg == -1:
        bg = UI['bg']
    if (fg, bg) == (UI['fg'], UI['bg']):
        return CP_BASE
    key = (fg, bg)
    if key not in _ansi_pairs:
        n = _ansi_next[0]
        if n >= min(curses.COLOR_PAIRS, 256):
            return CP_BASE
        try:
            curses.init_pair(n, fg, bg)
        except curses.error:
            return CP_BASE
        _ansi_next[0] += 1
        _ansi_pairs[key] = n
    return _ansi_pairs[key]


def reset_ansi_pairs():
    """Start the dynamic pairs over. Call before a frame that redraws every cell: a pair
    number above 255 can't be expressed in a curses attribute (color_pair(300) is pair 44),
    so the pool is small and gets reused frame by frame."""
    _ansi_pairs.clear()
    _ansi_next[0] = _ANSI_BASE


def ui_sgr():
    """The SGR sequence for the UI's own fg/bg, as raw ANSI ('' in 'term' mode)."""
    parts = ['0']
    for val, base8, ext in ((UI['fg'], 30, 38), (UI['bg'], 40, 48)):
        if val == -1:
            continue
        parts.append(f'{base8 + val}' if val < 8 else f'{ext};5;{val}')
    return '\x1b[' + ';'.join(parts) + 'm'


_RAW_TOKEN = re.compile(r'\x1b\[[0-9;]*m|.', re.DOTALL)

def raw_line(line, width):
    """An ANSI line clipped/padded to width visible columns, resets mapped to the UI colors."""
    base = ui_sgr()
    out, n = [base], 0
    for tok in _RAW_TOKEN.findall(line):
        if tok.startswith('\x1b['):
            out.append(base if tok in ('\x1b[0m', '\x1b[m') else tok)
        elif n < width:
            out.append(tok)
            n += 1
    out.append(base + ' ' * (width - n) + '\x1b[0m')
    return ''.join(out)


def write_raw(y, x, text):
    """Write raw ANSI at screen (y, x), behind curses' back; the cursor is saved and restored.
    For what curses can't draw (256 different backgrounds at once); the caller repaints after."""
    sys.stdout.write(f'\x1b7\x1b[{y + 1};{x + 1}H{text}\x1b8')
    sys.stdout.flush()


# ── ANSI → curses ──────────────────────────────────────────────────────────────

def _parse_segments(text):
    """Split ANSI-coded text into [(str, fg, bg, curses_attrs)] segments."""
    fg, bg, attrs = -1, -1, 0
    segments = []
    pos = 0
    A_ITALIC = getattr(curses, 'A_ITALIC', 0)

    for m in _ANSI_RE.finditer(text):
        s, e = m.span()
        if s > pos:
            segments.append((text[pos:s], fg, bg, attrs))
        pos = e
        raw = m.group(1)
        codes = [int(x) for x in raw.split(';') if x] if raw else [0]
        i = 0
        while i < len(codes):
            c = codes[i]
            if   c == 0:                                            fg, bg, attrs = -1, -1, 0
            elif c == 1:                                            attrs |= curses.A_BOLD
            elif c == 2:                                            attrs |= curses.A_DIM
            elif c == 3:                                            attrs |= A_ITALIC
            elif c == 4:                                            attrs |= curses.A_UNDERLINE
            elif c == 7:                                            attrs |= curses.A_REVERSE
            elif 30 <= c <= 37:                                     fg = c - 30
            elif c == 39:                                           fg = -1
            elif 40 <= c <= 47:                                     bg = c - 40
            elif c == 49:                                           bg = -1
            elif 90 <= c <= 97:                                     fg = (c - 90) + 8
            elif 100 <= c <= 107:                                   bg = (c - 100) + 8
            elif c == 38 and i + 2 < len(codes) and codes[i+1] == 5:
                fg = codes[i + 2]; i += 2
            elif c == 48 and i + 2 < len(codes) and codes[i+1] == 5:
                bg = codes[i + 2]; i += 2
            i += 1

    if pos < len(text):
        segments.append((text[pos:], fg, bg, attrs))
    return segments


def addstr_ansi(win, y, x, text, max_w):
    """Write ANSI-colored text to a curses window, clipped to max_w columns."""
    col   = x
    limit = x + max_w
    for chunk, fg, bg, attrs in _parse_segments(text):
        if col >= limit:
            break
        chunk = chunk[:limit - col]
        if not chunk:
            continue
        pair = _ansi_pair(fg, bg)
        try:
            win.addstr(y, col, chunk, attrs | curses.color_pair(pair))
        except curses.error:
            pass
        col += len(chunk)


# ── Running task in a pty ──────────────────────────────────────────────────────

def _run_in_pty(cmd, env, cols, rows):
    """Run cmd in a pseudo-tty sized (cols × rows), return decoded output."""
    master_fd, slave_fd = pty.openpty()
    winsize = struct.pack('HHHH', rows, cols, 0, 0)
    fcntl.ioctl(slave_fd, termios.TIOCSWINSZ, winsize)

    proc = subprocess.Popen(
        cmd, env=env,
        stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
        close_fds=True,
    )
    os.close(slave_fd)

    buf = b''
    while True:
        try:
            r, _, _ = select.select([master_fd], [], [], 0.2)
            if r:
                buf += os.read(master_fd, 4096)
            elif proc.poll() is not None:
                # Drain any remaining bytes
                try:
                    while True:
                        r2, _, _ = select.select([master_fd], [], [], 0.05)
                        if r2:
                            buf += os.read(master_fd, 4096)
                        else:
                            break
                except OSError:
                    pass
                break
        except OSError:
            break

    try:
        os.close(master_fd)
    except OSError:
        pass
    proc.wait()
    return buf.decode('utf-8', errors='replace')


def _clean_pty(text):
    """Strip OSC sequences (title bars) and carriage returns left by pty."""
    text = _OSC_RE.sub('', text)
    return text.replace('\r\n', '\n').replace('\r', '')


# ── Small drawing helpers ──────────────────────────────────────────────────────

def put(win, y, x, text, attr=None, max_w=None):
    """addstr that never raises, clipped to max_w; default attr = panel text."""
    if attr is None:
        attr = curses.color_pair(CP_BASE)
    if max_w is not None:
        text = text[:max(0, max_w)]
    if not text:
        return
    try:
        win.addstr(y, x, text, attr)
    except curses.error:
        pass


def put_segments(win, y, x, segments, max_w):
    """Write [(text, attr)] left to right, clipped to max_w columns."""
    col = x
    for text, attr in segments:
        room = x + max_w - col
        if room <= 0:
            break
        put(win, y, col, text, attr, room)
        col += min(len(text), room)
    return col


def wrap_segments(segments, width, indent=0):
    """Lay [(text, attr)] out over lines of width, breaking only between segments;
    continuation lines start indent columns in."""
    lines, cur, used = [], [], 0
    for text, attr in segments:
        if used + len(text) > width and cur:
            lines.append(cur)
            cur, used = [(' ' * indent, attr)], indent
            text = text.lstrip()
        cur.append((text, attr))
        used += len(text)
    if cur:
        lines.append(cur)
    return lines


# ── Line editor (readline keys) ────────────────────────────────────────────────

def line_edit(scr, y, prompt, initial='', complete=None, seps=' ', on_idle=None, idle_ms=350):
    """Edit one line at row y; return the text, or None on Esc.

    Keys as in readline: ←→ Ctrl-B/F, Home/End Ctrl-A/E, Backspace, Del Ctrl-D, Ctrl-K (kill to
    end), Ctrl-U (kill to start), Ctrl-W (kill word), Ctrl-Y (yank). Tab completes the word at the
    cursor (words end at any of seps) from complete(prefix) -> [candidates]; Tab again cycles.
    on_idle(text) runs when typing pauses for idle_ms and the text has changed, e.g. to redraw
    a preview; the line is drawn again on top afterwards.
    """
    buf, pos, kill = initial, len(initial), ''
    cycle = None             # (start, matches, index) while Tab is cycling
    last_idle = initial
    curses.curs_set(1)
    if on_idle:
        scr.timeout(idle_ms)
    try:
        while True:
            h, w = scr.getmaxyx()
            avail = max(1, w - 1 - len(prompt))
            off = max(0, pos - avail + 1)
            text = prompt + buf[off:off + avail]
            put(scr, y, 0, text.ljust(w - 1), curses.color_pair(CP_STATUS) | curses.A_BOLD, w - 1)
            if cycle and len(cycle[1]) > 1:
                opts = '  '.join(('[' + m + ']') if i == cycle[2] else m
                                 for i, m in enumerate(cycle[1]))
                put(scr, y - 1, 0, (' ' + opts).ljust(w - 1), curses.color_pair(CP_HEADER), w - 1)
            try:
                scr.move(y, len(prompt) + pos - off)
            except curses.error:
                pass
            scr.refresh()

            key = scr.getch()
            if key == -1:                                   # typing paused
                if on_idle and buf != last_idle:
                    last_idle = buf
                    on_idle(buf)
                continue
            if key != 9:
                cycle = None
            if key == 27:
                return None
            elif key in (10, 13):
                return buf
            elif key in (curses.KEY_LEFT, 2):
                pos = max(0, pos - 1)
            elif key in (curses.KEY_RIGHT, 6):
                pos = min(len(buf), pos + 1)
            elif key in (curses.KEY_HOME, 1):
                pos = 0
            elif key in (curses.KEY_END, 5):
                pos = len(buf)
            elif key in (curses.KEY_BACKSPACE, 127, 8):
                if pos:
                    buf, pos = buf[:pos - 1] + buf[pos:], pos - 1
            elif key in (curses.KEY_DC, 4):
                buf = buf[:pos] + buf[pos + 1:]
            elif key == 11:                                 # Ctrl-K
                kill, buf = buf[pos:], buf[:pos]
            elif key == 21:                                 # Ctrl-U
                kill, buf, pos = buf[:pos], buf[pos:], 0
            elif key == 23:                                 # Ctrl-W
                start = pos
                while start and buf[start - 1] in seps:
                    start -= 1
                while start and buf[start - 1] not in seps:
                    start -= 1
                kill, buf, pos = buf[start:pos], buf[:start] + buf[pos:], start
            elif key == 25:                                 # Ctrl-Y
                buf, pos = buf[:pos] + kill + buf[pos:], pos + len(kill)
            elif key == 9 and complete:                     # Tab
                if cycle:
                    start, matches, i = cycle
                    i = (i + 1) % len(matches)
                    cycle = (start, matches, i)
                    end = pos
                    buf = buf[:start] + matches[i] + buf[end:]
                    pos = start + len(matches[i])
                    continue
                start = pos
                while start and buf[start - 1] not in seps:
                    start -= 1
                prefix = buf[start:pos]
                matches = complete(prefix)
                if not matches:
                    curses.beep()
                    continue
                common = os.path.commonprefix(matches)
                if len(matches) == 1 or len(common) > len(prefix):
                    buf, pos = buf[:start] + common + buf[pos:], start + len(common)
                    if len(matches) > 1:
                        cycle = (start, matches, -1)
                else:
                    cycle = (start, matches, 0)
                    buf, pos = buf[:start] + matches[0] + buf[pos:], start + len(matches[0])
            elif 32 <= key < 127:
                buf, pos = buf[:pos] + chr(key) + buf[pos:], pos + 1
    finally:
        curses.curs_set(0)
        scr.timeout(-1)


# ── Frame: header band, panel titles, status bar ───────────────────────────────

def draw_header(scr, lines):
    """The header band: one [(text, attr)] list per row, from row 0."""
    w = scr.getmaxyx()[1]
    for y, segs in enumerate(lines):
        put(scr, y, 0, ' ' * w, curses.color_pair(CP_HEADER))
        put_segments(scr, y, 0, segs, w - 1)


def draw_frame(scr, top, panels):
    """The title row at top and the lines between panels, down to the status bar.
    panels: [(x, title, focused)], left to right."""
    h, w = scr.getmaxyx()
    line = curses.color_pair(CP_LINE)
    put(scr, top, 0, '─' * (w - 1), line)
    for x, _, _ in panels[1:]:
        put(scr, top, x - 1, '┬', line)
        for y in range(top + 1, h - 1):
            put(scr, y, x - 1, '│', line)
    for x, title, focused in panels:
        attr = curses.color_pair(CP_TITLE_ON if focused else CP_TITLE) | curses.A_BOLD
        put(scr, top, x + 1, f' {title} ', attr)


def draw_status(scr, text, attr=None):
    h, w = scr.getmaxyx()
    put(scr, h - 1, 0, text[:w - 1].ljust(w - 1),
        curses.color_pair(CP_STATUS) if attr is None else attr)


def ask_key(scr, text):
    """Show text on the status row, highlighted, and return the key pressed."""
    draw_status(scr, text, curses.color_pair(CP_GRABBED) | curses.A_BOLD)
    scr.refresh()
    return scr.getch()


def scroll_to(cursor, scroll, height):
    """The scroll offset that keeps cursor within height rows."""
    if cursor < scroll:
        return cursor
    if cursor >= scroll + height:
        return cursor - height + 1
    return scroll


def run_curses(func, *args):
    """curses.wrapper with the locale set, Esc acting at once, and a quiet Ctrl-C."""
    locale.setlocale(locale.LC_ALL, '')
    os.environ.setdefault('ESCDELAY', '25')     # not after curses' 1 s wait
    try:
        curses.wrapper(func, *args)
    except KeyboardInterrupt:
        pass

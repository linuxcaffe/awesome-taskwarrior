"""The camera for our demo films (README.md): a real terminal session in tmux, on the same invented household
every time (household.py), drawn by headless Chromium over one lower third, and joined into an animated WebP by Pillow.

    with Film('vit', 'vit today', OUT, bin={'vit': PATH}) as f:
        f.shot(2600, 'vit', 'your own report, and a key for everything')
        f.press('j', 900, 'down')

Film(..., close_up=(40, 3, 38, 9)) films only that part (column, row, columns, rows), larger, in a frame of its shape. One shot only, and OUT.png,
is a still.

Nothing here reads or writes ~/.task: HOME, TASKRC and PATH are the film's own."""
import html, io, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from unicodedata import combining, east_asian_width

from PIL import Image
from playwright.sync_api import sync_playwright

from household import household

# ── the picture ───────────────────────────────────────────────────────────────
INK, PAPER, GOLD = '#c9ccd1', '#16181c', '#e0b85c'
PALETTE = [PAPER, '#cc6666', '#8fbf6a', '#e0b85c', '#7aa6da', '#b294bb', '#70c0b1', '#c5c8c6',
           '#666666', '#ff7777', '#b5e08a', '#ffd97a', '#9cc4f5', '#d3b3e0', '#92e0d2', '#ffffff']
HELMET = ('M21.75,27.1V43.5c-3.37-.87-8.12-4.58-11-7.63,1.91-4.75,2.72-8.76,1.83-15.54-5.79-21.11,28.77-21.11,23,0-.88,6.77-.08,'
          '10.79,1.77,15.54-2.86,3.05-7.64,6.76-11,7.63l0-16.4,6.82-5,.18-2.74L24,21.13l-9.18-1.79L15,22.08Z')     # tw-web's spinner
LINE = 1.45     # em
BIG = 2         # the lower third, at most: it's the star, and has to read when the picture is shrunk to a README's column
ZOOM = 1.7      # a close-up film's, at most
WIDEST = 78     # columns of a close-up film's frame, at most


def color(n):
    if n < 16:
        return PALETTE[n]
    if n > 231:
        return 'rgb({0},{0},{0})'.format(8 + (n - 232) * 10)
    n, level = n - 16, (0, 95, 135, 175, 215, 255)
    return f'rgb({level[n // 36]},{level[n // 6 % 6]},{level[n % 6]})'


def cells(ansi, rows):
    """tmux's capture as HTML, every character in its own cell, so that emoji can't push a column aside."""
    out, plain = [], dict(fg=None, bg=None, bold=False, dim=False, ul=False, inv=False)
    now = dict(plain)
    for y, line in enumerate(ansi.split('\n')[:rows]):
        x = 0
        for m in re.finditer(r'\x1b\[([\d;]*)m|\x1b[()].|[\x0e\x0f]|([^\x1b])', line):
            if m[1] is not None:
                codes = [int(v or 0) for v in m[1].split(';')]
                while codes:
                    c = codes.pop(0)
                    if c == 0: now = dict(plain)
                    elif c in (1, 2, 4, 7): now[{1: 'bold', 2: 'dim', 4: 'ul', 7: 'inv'}[c]] = True
                    elif c == 22: now['bold'] = now['dim'] = False
                    elif c in (24, 27): now[{24: 'ul', 27: 'inv'}[c]] = False
                    elif c in (39, 49): now['fg' if c == 39 else 'bg'] = None
                    elif 30 <= c < 38: now['fg'] = color(c - 30)
                    elif 90 <= c < 98: now['fg'] = color(c - 82)
                    elif 40 <= c < 48: now['bg'] = '#2b5689' if c == 44 else color(c - 40)
                    elif 100 <= c < 108: now['bg'] = color(c - 92)
                    elif c in (38, 48) and codes:
                        kind = codes.pop(0)
                        if kind == 5: value = color(codes.pop(0))
                        else: value, codes = 'rgb({},{},{})'.format(*codes[:3]), codes[3:]
                        if c == 48 and value == 'rgb(0,0,0)': value = PAPER      # an app that paints black looks patched
                        now['fg' if c == 38 else 'bg'] = value
            elif m[2] and not combining(m[2]) and m[2] != '\ufe0f':
                wide = 2 if east_asian_width(m[2]) in 'WF' else 1
                fg, bg = now['fg'] or INK, now['bg']
                if now['inv']: fg, bg = bg or PAPER, fg
                if m[2] != ' ' or bg or now['ul']:
                    out.append(f'<b style="left:{x}ch;top:{y * LINE:.2f}em;width:{wide}ch;color:{fg};'
                               + (f'background:{bg};box-shadow:1px 0 {bg};' if bg else '') + ('font-weight:700;' if now['bold'] else '')
                               + ('opacity:.6;' if now['dim'] else '') + ('text-decoration:underline;' if now['ul'] else '')
                               + f'">{html.escape(m[2])}</b>')
                x += wide
    return ''.join(out)


def page(name, cols, rows, logo):
    """The set: the terminal, and under it the lower third: a small, grey mark in the corner, then the key in gold and
    what it does. The key is always in the same place, whatever the app is called."""
    mark = f'<img src="{logo}">' if logo else f'<svg viewBox="8 2 32 44"><path d="{HELMET}"/></svg>'
    return f'''<style>
      body {{ margin: 0; background: {PAPER}; display: inline-block }}
      #t {{ position: relative; margin: 14px 16px 12px; font: 15px/{LINE} "DejaVu Sans Mono", "Noto Color Emoji"; width: {cols}ch; height: {rows * LINE}em }}
      #t.near {{ overflow: hidden }}
      #g {{ position: absolute; inset: 0 }}
      #t b {{ position: absolute; font-weight: 400; height: {LINE}em; white-space: pre }}
      #third {{ width: 0; min-width: 100%; height: calc(50px * var(--big)); background: #22262d; border-top: 1px solid #3a4049; display: flex; align-items: center; font-family: "DejaVu Sans" }}
      #who {{ flex: none; width: calc(106px * var(--big)); box-sizing: border-box; padding-left: 16px; display: flex; align-items: center; gap: calc(5px * var(--big)); color: #858c97; font-size: calc(12px * var(--big)) }}
      #who svg {{ height: calc(20px * var(--big)); fill: none; stroke: #858c97; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round }}
      #who img {{ height: calc(20px * var(--big)) }}
      #say {{ flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; display: flex; align-items: center; gap: calc(10px * var(--big)); font-size: calc(16px * var(--big)); color: #fff }}
      kbd {{ font: 700 calc(16px * var(--big)) "DejaVu Sans Mono"; color: {PAPER}; background: {GOLD}; border-radius: calc(5px * var(--big)); padding: calc(3px * var(--big)) calc(9px * var(--big)) }}
    </style><div id=t><div id=g></div></div><div id=third><div id=who>{mark}<span>{html.escape(name)}</span></div><div id=say></div></div>'''


class Film:
    def __init__(self, name, command, out, bin=None, cols=78, rows=19, logo=None, start=2.5, packs=(), taskrc='', theme='dark-256',
                 close_up=None):
        self.out, self.cols, self.rows, self.frames = str(out), cols, rows, []
        self.frame = (cols, rows)
        if close_up:
            zoom = min(ZOOM, WIDEST / close_up[2])
            self.frame = (close_up[2] * zoom, close_up[3] * zoom)
        self.tmp = Path(tempfile.mkdtemp(prefix='film-'))
        home, bin_dir = self.tmp / 'home', self.tmp / 'bin'
        bin_dir.mkdir(); home.mkdir()
        for program, path in {'task': shutil.which('task'), **(bin or {})}.items():
            if os.access(path, os.X_OK):
                (bin_dir / program).symlink_to(path)
            else:                           # tw, in our repo
                Path(shutil.copy(path, bin_dir / program)).chmod(0o755)
        self.env = {'HOME': str(home), 'TASKRC': str(home / '.taskrc'), 'PATH': f'{bin_dir}:/usr/bin:/bin', 'TERM': 'screen-256color',
                    'LANG': 'C.UTF-8', 'XDG_RUNTIME_DIR': str(self.tmp)}
        try:
            household(home, self.env, packs, taskrc, theme)
            self.play = sync_playwright().start()
            self.browser = self.play.chromium.launch()
            self.view = self.browser.new_page(viewport={'width': 1600, 'height': 1200})
            self.view.set_content(page(name, *self.frame, logo))
            box = self.view.evaluate('(b => [Math.ceil(b.width), Math.ceil(b.height)])(document.body.getBoundingClientRect())')
            big = min(BIG, box[0] / 520)        # less in a narrow film, which GitHub shrinks less
            self.view.evaluate('b => document.body.style.setProperty("--big", b)', big)
            box[1] = self.view.evaluate('Math.ceil(document.body.getBoundingClientRect().height)')
            self.view.set_viewport_size({'width': box[0], 'height': box[1]})
            if close_up:
                self.frame_part(*close_up)
            self.tmux('-f', '/dev/null', 'new-session', '-d', '-s', 'f', '-x', str(cols), '-y', str(rows), f'export TERM=screen-256color; {command}; sleep 60')      # tmux itself says 8 colors
            self.tmux('set', '-g', 'status', 'off')
            self.tmux('resize-window', '-t', 'f', '-x', str(cols), '-y', str(rows))
            time.sleep(start)
        except BaseException:
            self.__exit__(True)
            raise

    def tmux(self, *args):
        return subprocess.run(['tmux', '-L', f'film-{os.getpid()}', *args], env=self.env, capture_output=True, text=True).stdout

    def screen(self):
        return self.tmux('capture-pane', '-p', '-t', 'f')

    wait = staticmethod(time.sleep)

    def until(self, text, seconds=15):
        """Wait for this to be on the screen: surer than a guess at how long the app takes."""
        for _ in range(seconds * 10):
            if text in self.screen():
                time.sleep(.3)
                return
            time.sleep(.1)
        raise SystemExit(f'never saw {text!r}:\n{self.screen()}')

    def frame_part(self, x, y, cols, rows):
        """Show only this part of the terminal, in cells, as large as the frame allows."""
        if x < 0 or y < 0 or x + cols > self.cols or y + rows > self.rows:
            raise ValueError(f'close-up {x},{y} {cols}x{rows} is outside the terminal, {self.cols}x{self.rows}')
        scale = self.frame[0] / cols
        self.view.evaluate("""([size, width, height, left, top, clip]) => {
            document.getElementById('t').className = 'near'
            Object.assign(document.getElementById('g').style, {fontSize: size, width, height, left, top, clipPath: clip}) }""",
            [f'{15 * scale}px', f'{self.cols}ch', f'{self.rows * LINE}em', f'{-x}ch', f'{-y * LINE}em',
             f'inset({y * LINE}em calc(100% - {x + cols}ch) calc(100% - {(y + rows) * LINE}em) {x}ch)'])

    def shot(self, ms, key='', say=''):
        """Hold what the terminal shows now for ms, with this in the lower third."""
        cap = f'<kbd>{html.escape(key)}</kbd>' if key else ''
        self.view.evaluate('([t, s]) => { document.getElementById("g").innerHTML = t; document.getElementById("say").innerHTML = s }',
                           [cells(self.tmux('capture-pane', '-e', '-p', '-N', '-t', 'f'), self.rows), f'{cap}<span>{html.escape(say)}</span>'])
        if self.view.evaluate('(s => s.scrollWidth > s.clientWidth)(document.getElementById("say"))'):
            raise SystemExit(f'too long for the lower third: {key} {say}')
        self.frames.append((Image.open(io.BytesIO(self.view.screenshot())).convert('RGB'), ms))

    def press(self, key, ms, say, label=None, wait=0.7):
        """A key (tmux's name for it), then what it did."""
        self.tmux('send-keys', '-t', 'f', key)
        time.sleep(wait)
        self.shot(ms, label or key, say)

    def hold(self, key, times, ms, say, label=None, row=1):
        """A key held down: a frame as soon as each press shows in this row of the screen (or anywhere, even only in
        color, if None)."""
        look = lambda: self.tmux('capture-pane', '-e', '-p', '-t', 'f') if row is None else self.screen().split('\n')[row]
        for _ in range(times):
            before = look()
            self.tmux('send-keys', '-t', 'f', key)
            for _ in range(100):
                time.sleep(.03)
                if look() != before:
                    break
            else:
                raise SystemExit(f'{key}: nothing changed in row {row}: {before}')
            self.shot(ms, label or key, say)

    def off(self, *keys, wait=0.7):
        """Keys pressed off camera: on the way to something, and not part of the story."""
        for key in keys:
            self.tmux('send-keys', '-t', 'f', key)
            time.sleep(wait)

    def type(self, text, say, label):
        for letter in text:
            self.tmux('send-keys', '-t', 'f', '-l', letter)
            time.sleep(.12)
            self.shot(130, label, say)

    def __enter__(self):
        return self

    def __exit__(self, failed, *_):
        self.tmux('kill-server')
        if hasattr(self, 'browser'):
            self.browser.close()
            self.play.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)
        if failed or not self.frames:
            return
        first, *rest = [f[0] for f in self.frames]
        if self.out.endswith('.png'):
            if rest:
                raise SystemExit(f'{self.out}: a still is one shot, and this has {len(self.frames)}')
            first.save(self.out, optimize=True)
            print(f'{self.out}: a still, {first.width}x{first.height}, {os.path.getsize(self.out) // 1024} KB')
            return
        first.save(self.out, save_all=True, append_images=rest, duration=[f[1] for f in self.frames], loop=0, lossless=True, quality=80, method=4)
        w, h = first.width * 2 // 3, first.height * 2 // 3
        sheet = Image.new('RGB', (w * 3 + 20, (h + 10) * -(-len(self.frames) // 3)), '#888')
        for i, (im, _) in enumerate(self.frames):
            sheet.paste(im.resize((w, h), Image.LANCZOS), (i % 3 * (w + 10), i // 3 * (h + 10)))
        sheet.save(f'{self.out}.sheet.png')
        print(f'{self.out}: {len(self.frames)} frames, {first.width}x{first.height}, {sum(f[1] for f in self.frames) / 1000:.1f} s, '
              f'{os.path.getsize(self.out) // 1024} KB; look at {self.out}.sheet.png')

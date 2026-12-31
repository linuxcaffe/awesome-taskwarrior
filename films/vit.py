#!/usr/bin/env python3
"""vit's film, for its README: a real session in tmux, on made-up tasks, never real ones (films/README.md).
films/vit.py OUT.webp   also writes OUT.webp.sheet.png, to look at before publishing   (tmux for the terminal, headless Chromium to draw it, Pillow to join the frames)"""
import html, io, json, os, re, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

OUT, COLS, ROWS = sys.argv[1], 78, 19
T = Path(tempfile.mkdtemp(prefix='film-')); (T/'bin').mkdir(); (T/'data').mkdir(); (T/'home').mkdir()
for n, src in (('task', shutil.which('task')), ('vit', Path.home()/'dev/vit/vit')): (T/'bin'/n).symlink_to(src)
(T/'taskrc').write_text(f'''data.location={T}/data
hooks=off
confirmation=no
news.version=2.7.0
verbose=affected,blank,label
dateformat=a d b H:N
pager.info=less -FRX
include {Path.home()}/.local/share/doc/task/rc/dark-256.theme
color.alternate=
tag.home.indicator=🏠
tag.car.indicator=🚗
tag.garden.indicator=🌱
tag.call.indicator=📞
tag.errand.indicator=🛒
tag.music.indicator=🎸
report.today.description=What is on
report.today.columns=id,start.active,tags.indicator,description.count,project,due.nice
report.today.labels=ID,A,Tags,Description,Project,Due
report.today.sort=due+,urgency-
report.today.filter=status:pending
''')
ENV = {'HOME': str(T/'home'), 'TASKRC': str(T/'taskrc'), 'PATH': f'{T}/bin:/usr/bin:/bin', 'TERM': 'screen-256color', 'LANG': 'C.UTF-8',
       'XDG_RUNTIME_DIR': str(T), 'PS1': '$ '}
now = datetime.now(timezone.utc)
z = lambda **k: (now + timedelta(**k)).strftime('%Y%m%dT%H%M%SZ')
day = lambda n, h: (datetime.now().astimezone().replace(hour=h, minute=0, second=0) + timedelta(days=n)).astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
ROWSET = [('Winter tyres on, all four', 'car', ['car', 'errand'], 1, 10), ('Call the plumber about the kitchen tap', 'home.kitchen', ['home', 'call'], 1, 15),
  ('Return the library books', 'errands', ['errand'], 2, 17), ('Order tomato and basil seeds', 'garden', ['garden'], 3, 12),
  ('New strings for the guitar', 'music', ['music', 'errand'], 4, 12), ('Oil change', 'car', ['car'], 6, 9),
  ('Bleed the radiators', 'home', ['home'], 8, 12), ('Book the band room for Friday', 'music', ['music', 'call'], 9, 18),
  ('Turn the compost', 'garden', ['garden'], 12, 12), ('Fix the squeaky back door', 'home', ['home'], 15, 12),
  ('Learn the bridge of "Blackbird"', 'music', ['music'], None, 0)]
tasks = []
for i, (d, p, tags, n, h) in enumerate(ROWSET):
    t = dict(description=d, project=p, tags=tags, entry=z(days=-9 - i), status='pending')
    if n: t['due'] = day(n, h)
    if i == 1: t['annotations'] = [dict(entry=z(days=-a), description=s) for a, s in
        ((8, 'Drips once a minute; bucket under the sink'), (6, 'Rosa next door recommends Ondrej, 555-0142'),
         (4, 'He is back on Monday'), (2, 'Ask about the boiler valve too'))]
    tasks.append(t)
run = lambda *a, **k: subprocess.run(a, env=ENV, check=True, capture_output=True, text=True, **k)
run('task', 'import', '-', input=json.dumps(tasks))
for m in ('priority:H', 'priority:M', 'project:home', 'project:home.kitchen', 'priority:H'):      # some history, for a long info
    subprocess.run(['task', '2', 'modify', m], env=ENV, capture_output=True)

mux = lambda *a: subprocess.run(['tmux', '-L', 'film', *a], env=ENV, capture_output=True, text=True).stdout
PAL = ['#1d1f21','#cc6666','#8fbf6a','#e0b85c','#7aa6da','#b294bb','#70c0b1','#c5c8c6','#666','#ff7777','#b5e08a','#ffd97a','#9cc4f5','#d3b3e0','#92e0d2','#fff']
def color(n):
    if n < 16: return PAL[n]
    if n > 231: v = 8 + (n - 232) * 10; return f'rgb({v},{v},{v})'
    n -= 16; l = [0, 95, 135, 175, 215, 255]; return f'rgb({l[n//36]},{l[n//6%6]},{l[n%6]})'
from unicodedata import east_asian_width as w
def draw(ansi):
    out = []; fg = bg = None; bold = inv = ul = False
    for y, line in enumerate(ansi.split('\n')[:ROWS]):
        x = 0
        for m in re.finditer(r'\x1b\[([\d;]*)m|\x1b.|([^\x1b])', line):
            if m[1] is not None:
                c = [int(v or 0) for v in m[1].split(';')]
                while c:
                    k = c.pop(0)
                    if k == 0: fg = bg = None; bold = inv = ul = False
                    elif k == 1: bold = True
                    elif k == 4: ul = True
                    elif k == 24: ul = False
                    elif k == 7: inv = True
                    elif k == 27: inv = False
                    elif 30 <= k < 38: fg = color(k - 30)
                    elif 40 <= k < 48: bg = '#2b5689' if k == 44 else color(k - 40)
                    elif 90 <= k < 98: fg = color(k - 82)
                    elif 100 <= k < 108: bg = color(k - 92)
                    elif k == 39: fg = None
                    elif k == 49: bg = None
                    elif k in (38, 48) and c and c[0] == 5: v = color(c[1]); c = c[2:]; (fg, bg) = (v, bg) if k == 38 else (fg, v)
            elif m[2]:
                n = 2 if w(m[2]) in 'WF' else 1
                f, b = (bg or '#16181c', fg or '#c9ccd1') if inv else (fg or '#c9ccd1', bg)
                if m[2] != ' ' or b or ul:
                    out.append(f'<b style="left:{x}ch;top:{y*1.45:.2f}em;width:{n}ch;color:{f};{f"background:{b};box-shadow:1px 0 {b};" if b else ""}{"font-weight:700;" if bold else ""}{"text-decoration:underline;" if ul else ""}">{html.escape(m[2])}</b>')
                x += n
    return ''.join(out)
PAGE = f'''<style>body{{margin:0;background:#16181c}}#t{{position:relative;margin:14px 16px 10px;font:15px/1.45 "DejaVu Sans Mono","Noto Color Emoji";width:{COLS}ch;height:{ROWS*1.45}em}}
b{{position:absolute;font-weight:400;height:1.45em;white-space:pre;overflow:visible}}
#k{{font:15px "DejaVu Sans";color:#aeb4bd;background:#22262d;padding:0 16px;height:44px;display:flex;align-items:center;gap:12px}}
kbd{{font:700 15px "DejaVu Sans Mono";color:#16181c;background:#e0b85c;border-radius:5px;padding:4px 10px}}</style><div id=t></div><div id=k></div>'''

frames = []
with sync_playwright() as p:
    br = p.chromium.launch(); pg = br.new_page(viewport={'width': 760, 'height': 490}); pg.set_content(PAGE)
    wd = pg.evaluate('document.getElementById("t").offsetWidth+32'); ht = pg.evaluate('document.body.scrollHeight')
    pg.set_viewport_size({'width': wd, 'height': ht})
    def shot(ms, key='', say=''):
        pg.evaluate('([t,k])=>{document.getElementById("t").innerHTML=t;document.getElementById("k").innerHTML=k}',
                    [draw(mux('capture-pane', '-e', '-p', '-t', 'f')), (f'<kbd>{html.escape(key)}</kbd>' if key else '') + f'<span>{html.escape(say)}</span>'])
        frames.append((Image.open(io.BytesIO(pg.screenshot())).convert('RGB'), ms))
    def press(key, ms, say, label=None, wait=0.7):
        mux('send-keys', '-t', 'f', key); time.sleep(wait); shot(ms, label or key, say)
    def typed(text, say, label):
        for i, ch in enumerate(text): mux('send-keys', '-t', 'f', '-l', ch); time.sleep(.12); shot(130, label, say)
    try:
        mux('new-session', '-d', '-s', 'f', '-x', str(COLS), '-y', str(ROWS), 'vit today; sleep 60'); mux('set', '-g', 'status', 'off'); mux('resize-window', '-t', 'f', '-x', str(COLS), '-y', str(ROWS))
        time.sleep(2.5); shot(2600, 'vit', 'your own report, and a key for everything')
        press('j', 900, 'down', wait=.4)
        press('Enter', 3200, 'its info, from the top', wait=1.5)
        press('Space', 2000, 'and on through its history')
        press('q', 1300, 'back, on the same task', wait=1.2)
        press('j', 350, 'down', wait=.4)
        press('Space', 800, 'mark one', wait=.4)
        press('Space', 1200, 'and the next', wait=.4)
        press('d', 1900, 'done, both of them')
        press('y', 1700, 'yes', wait=1.8)
        mux('send-keys', '-t', 'f', 'f'); time.sleep(.5); shot(600, 'f', 'filter it')
        typed('+music', 'filter it', 'f')
        press('Enter', 3200, 'only the music', wait=1.8)
    finally:
        mux('kill-server'); br.close(); shutil.rmtree(T)
ims = [f[0] for f in frames]
ims[0].save(OUT, save_all=True, append_images=ims[1:], duration=[f[1] for f in frames], loop=0, lossless=True, quality=80, method=4)
n = len(ims); sheet = Image.new('RGB', (ims[0].width * 3, ims[0].height * 4))
for j, i in enumerate([0, 2, 3, 4, 6, 7, 8, 9, 10, 13, n - 2, n - 1]): sheet.paste(ims[i], (j % 3 * ims[0].width, j // 3 * ims[0].height))
sheet.save(OUT + '.sheet.png'); print(n, 'frames', ims[0].size, os.path.getsize(OUT) // 1024, 'KB', sum(f[1] for f in frames) / 1000, 's')

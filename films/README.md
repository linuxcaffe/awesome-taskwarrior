# Demo films

How we film an app for its README or help page. A direction, not a law: break any of it for a better film.
`vit.py` made vit's, and is the one to copy for the next.

**The Editor has the last word.** If a shot doesn't support the story, it's out, however good it looks or long it took.
We all work for the Editor.

**One film, one promise.** Say it in a sentence first: "read a task, finish two, find the music, and never leave the
keyboard". Whatever doesn't serve that sentence is another film.

## The story

1. **Open on the thing itself**, already full of life. No title, no logo, no empty screen, no typing the command to start it.
2. **The best moment within 5 seconds.** Many people won't see the sixth.
3. **Three or four beats**, each one key and one visible result: look, act, find.
4. **Cause, then effect.** The key shows as its result does, and nothing else moves.
5. **End on a result, and hold it.** The loop starts again from there.

## The kinds

| | What it is | Lower third |
|---|---|---|
| **Film** | a real session, one promise, as above | the key in the pill, what it does |
| **Close-up** | a film of one part of the screen, larger: `Film(..., close_up=(column, row, columns, rows))`. To isolate one switch or element of the UI. A mini-film of its own, never cut into a wide one | the same |
| **Still** | one shot, `OUT.png`, for what doesn't need to move | the key, or only the words |
| **Slideshow** (to be made) | stills from several apps, about 2.5 s each, 8 to 10 of them; awesome-taskwarrior's, which has no screen of its own | the app's own logo in the corner, or else the helmet, and no name; **the app's name in the pill**, then its registry description up to the first `:` `;` `,` or `(`, or a short line of its own if that's over 50 characters |

A page with several moving pictures is restless: animate what has to move, and use stills for the rest.

## The numbers

| | Aim for | Because |
|---|---|---|
| Length | 20 to 25 s in a README, 45 s for a tour with player controls | a loop can't be paused or wound back |
| A beat that shows something new | 2 to 3.5 s | time to find it, then read it |
| A step on the way (`j`, one more mark) | 0.4 to 1.2 s | it's felt, not read |
| Typing | about 0.13 s a letter | quick, but clearly a person |
| First and last frame | 2.5 to 3.5 s | getting your bearings; letting it land |
| Terminal | about 78 x 19 | still readable when GitHub shrinks it to a column |
| Size | under 300 KB; about 1 MB for a big one, as a guideline | someone is on a phone's data |

## Words on the screen (supers)

- **They are the star.** GitHub shrinks the picture, and often only the words can still be read: twice the size of the
  terminal's text, white. Read alone, in order, they tell the story. The camera refuses one that doesn't fit.
- One bar under the picture, never over it: **the key** in a yellow cap, then **what it does** in six words or fewer.
- Say what the viewer gets, not what the program does: "its info, from the top", not "opens the pager".
- Lower case, no full stop, no exclamation mark. The picture does the shouting.
- It must make sense without them, and they must make sense without sound.

## Shape

- **Terminal: about 3:2**, whatever 78 x 19 comes to. Crop to the content; empty rows are wasted size.
- **Browser: 16:10** for a desktop. **Phone: its own tall shape**, filmed as a phone, never a desktop squeezed.
- Don't put a phone and a desktop in one film. Make two.

## The same every time, and different every time

- **The same:** the household (the plumber, the guitar strings, the tomato seeds), the key bar, dark background, font, pace.
  People should know one of ours before they read a word.
- **Different:** the promise, the beats, and the one thing in colour that the eye goes to.

## Picture and sound

- **Terminal: animated WebP, lossless.** Text stays sharp, and a frame is only kept when something changed, so 20 s is
  170 KB. No smooth scrolling and no fades: they cost size and say nothing.
- **Browser, with dragging and scrolling: MP4** (H.264), as a GitHub attachment. It has controls.
- **No sound.** Most people have it off, and a README can't play it. If one ever needs a voice, it's a talk, not a demo.
- **Alt text tells the whole story in a sentence,** for those who can't see it or have moving pictures off.

## The set

| File | |
|---|---|
| `camera.py` | the terminal, the drawing, the lower third. `f.off('j', 'j')` presses keys off camera |
| `household.py` | the invented tasks. The core is frozen, since published films show it; **everything else is a pack** (`packs=['contexts', 'udas']`) |
| `themes/` | the color themes, frozen too; `dark-256` is our look |
| `<app>.py`, `<app>-<part>.py` | a recipe per picture: `films/tw-tweak-urgency.py OUT.webp` |
| `publish.py`, `catalog.md` | copies a finished picture to its app's `images/`, and keeps the list of them; `--stale` says what to film again |

**To change one scene,** edit its lines in the recipe and film it again. It's one live session, so the whole film is shot
again, in about a minute.

**The slideshow, when it's made,** is a recipe too: a list of app, published picture, which moment of it, and a caption. It
keeps no pictures of its own, so a better picture of one app means running it again, and `--stale` says when.

**Every film leaves something behind.** Data or settings it needed and didn't find go in a pack, not in the recipe, so the
next one has them. `tests/test_films.py` tries every pack.

The browser films have a household of their own, in tw-web's `.tools/demo-shots.sh`.

## Before it's published

- **Invented tasks only,** in a throwaway folder, with a closed `PATH`, so it films the build you meant. (Take one of
  vit's film showed the old, installed vit.)
- **A real session.** Never a drawn or edited screen. If it looks clumsy, fix the app, not the film.
- **Look at the contact sheet,** every frame. Then watch it at the size GitHub shows it.
- **Film it again when the app changes.** That's why it's a script.

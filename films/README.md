# Demo films

How we film an app for its README or help page. A direction, not a law: break any of it for a better film.
`vit.py` made vit's, and is the one to copy for the next.

**One film, one promise.** Say it in a sentence first: "read a task, finish two, find the music, and never leave the
keyboard". Whatever doesn't serve that sentence is another film.

## The story

1. **Open on the thing itself**, already full of life. No title, no logo, no empty screen, no typing the command to start it.
2. **The best moment within 5 seconds.** Many people won't see the sixth.
3. **Three or four beats**, each one key and one visible result: look, act, find.
4. **Cause, then effect.** The key shows as its result does, and nothing else moves.
5. **End on a result, and hold it.** The loop starts again from there.

## The numbers

| | Aim for | Because |
|---|---|---|
| Length | 15 to 25 s in a README, 45 s for a tour with player controls | a loop can't be paused or wound back |
| A beat that shows something new | 2 to 3.5 s | time to find it, then read it |
| A step on the way (`j`, one more mark) | 0.4 to 1.2 s | it's felt, not read |
| Typing | about 0.13 s a letter | quick, but clearly a person |
| First and last frame | 2.5 to 3.5 s | getting your bearings; letting it land |
| Terminal | about 78 x 19 | still readable when GitHub shrinks it to a column |
| Size | under 300 KB, 1 MB at most | someone is on a phone's data |

## Words on the screen (supers)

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

## Before it's published

- **Invented tasks only,** in a throwaway folder, with a closed `PATH`, so it films the build you meant. (Take one of
  vit's film showed the old, installed vit.)
- **A real session.** Never a drawn or edited screen. If it looks clumsy, fix the app, not the film.
- **Look at the contact sheet,** every frame. Then watch it at the size GitHub shows it.
- **Film it again when the app changes.** That's why it's a script.

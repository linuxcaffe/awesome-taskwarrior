# Fleet conventions

How the awesome-taskwarrior fleet fits together: the contract between Taskwarrior **clients** (tw-web,
tw-gtk, anything that runs `task` without a terminal) and **hooks**, plus the shared rules for
environment, configuration, packaging and tests.

Taskwarrior **2.6.2** is the spec. Nothing here applies to 3.x.

This file is the reference. Hook and client READMEs link here rather than restating it, and tw-web's
`tests/test_contract.py` checks tw-web's side against the examples below.

*Written 2026-10-13. Change it in the same commit as any code that changes the contract.*

---

## 1. Client → hook: the environment

A client that runs `task` **without a terminal** sets these on every call. Hooks read them; they never
set them.

| Variable | Value | Meaning |
|---|---|---|
| `TW_NOINTERACT` | `1` | **No terminal.** The one gate: a hook must not prompt, open `/dev/tty`, or launch an interactive program. |
| `TW_CLIENT` | `web`, `gtk`, `vit`, … | Which client is calling. Informational: for wording or client-specific extras, never to decide whether to prompt. (One extra: tw's `tw.ui=vit` mode stands aside under `TW_CLIENT=vit`, so a `tw` started from inside vit never opens a second vit. That's which program shows a report, not whether to prompt.) |
| `TW_WEB` | `1` | Legacy alias of `TW_NOINTERACT`, set by tw-web only. Hooks written before `TW_NOINTERACT` check it. New hooks check `TW_NOINTERACT`. |
| `TW_SPOOL_DIR` | a directory | Where a hook may leave a deferred command (see §3). Private to the client (mode 0700); never assume a path. |
| `TW_PREFLIGHT_CMD` | `12 done` | The command as the user would type it after `task`. Used in signals so the client can offer to run it in a terminal. |
| `TW_PREFLIGHT_VERB` | `modify` | Bulk-operation check: the command's verb. |
| `TW_PREFLIGHT_FILTER` | `project:home` | Bulk-operation check: the filter, space-separated. |
| `TW_PREFLIGHT_CONFIRMED` | `1` | The user has already confirmed this bulk operation; don't block it again. |
| `TW_PREFLIGHT_THRESHOLD` | `3` | Optional: task count at which a bulk-operation guard blocks. (Its one implementation, nointeract-preflight, was retired 2026-10-26.) |

**A client that gives a command a real terminal clears `TW_NOINTERACT`, `TW_WEB`, `TW_SPOOL_DIR` and
every `TW_PREFLIGHT_*`**, so hooks prompt as they would in a shell. (tw-web's terminal console does this;
it keeps `TW_CLIENT`.)

Gate on `TW_NOINTERACT`:

```python
if os.environ.get('TW_NOINTERACT'):
    ...  # non-interactive path
```

```bash
[ -n "$TW_NOINTERACT" ] && ...  # non-interactive path
```

## 2. Hook → client: signals on stderr

When a hook can't do its job without a terminal, it **aborts** (exits non-zero) and writes **one line of
JSON on stderr**. The client looks for a line that starts with `{` and has the right `type`, and ignores
everything else on stderr.

### `tw_needs_pty`: "run this in a terminal"

```json
{"type": "tw_needs_pty", "cmd": "12 done"}
```

- `cmd` is `TW_PREFLIGHT_CMD` if the client set it, else empty (the client then uses the command it ran).
- `reason` (optional, recommended): one line saying what needs the terminal, starting with the hook's
  name: `"deps-mgmt: deleting 'Plan' asks about its dependents"`. It's text for the user and changes
  nothing else: the client shows it in its question (vit 1.4.3: "<reason>. Run it in the terminal?",
  cut to fit; tw-web: the console's title, before the command), and words its own question from `cmd`
  without one.
- The name is `tw_needs_pty`. An older draft of nointeract-preflight's README called it `tw_needs_terminal`;
  no client recognises that name.
- Exit 1. The change is not made; the client offers to run `task <cmd>` in a terminal, where the hook runs
  normally.
- **New hooks use this signal.**

```python
if os.environ.get('TW_NOINTERACT'):
    print(json.dumps({'type': 'tw_needs_pty',
                      'cmd': os.environ.get('TW_PREFLIGHT_CMD', ''),
                      'reason': 'myhook: what needs the terminal'}), file=sys.stderr)
    sys.exit(1)
```

### `tw_preflight`: "bulk operation, confirm first"

```json
{"type": "tw_preflight", "count": 7, "verb": "modify", "filter": "project:home", "cmd": "project:home modify +x", "threshold": 3}
```

Reserved: **no hook emits it since 2026-10-26**, when its one emitter, the nointeract-preflight on-launch
hook, was retired (no client ever used it). It meant a mutating command would touch `count` tasks or
more (`threshold`). The client asks the user, then re-runs the same command with
`TW_PREFLIGHT_CONFIRMED=1`. No client does this today: tw-web runs bulk commands in its terminal
console, where `TW_NOINTERACT` is cleared and Taskwarrior asks for confirmation itself (2026-10-15).

### `TW_INTERACTIVE_REQUIRED`: legacy marker

The plain string `TW_INTERACTIVE_REQUIRED` anywhere on stderr of a failed command means the same as
`tw_needs_pty`, without a `cmd`. Clients keep recognising it, and treat it exactly like `tw_needs_pty`
(tw-web opens its console with the command it ran); **hooks don't emit it any more** (none does today).

## 3. Spool: defer a command, let the change through

For a hook that wants to run something interactive *after* the change (hledger-add, an editor) without
blocking it:

1. If `TW_SPOOL_DIR` is set, write the shell command, one line, to `$TW_SPOOL_DIR/<unique>.cmd`
   (for example a UUID).
   Optionally, beside it, `$TW_SPOOL_DIR/<unique>.reason`: one line saying what the command is for,
   worded like `tw_needs_pty`'s `reason` (`annn: write a closing note for 'Plan'`). Write the
   `.reason` first, then the `.cmd`.
2. Print the task JSON and exit 0 as usual: the change goes through.
3. After the command, the client reads and deletes every `*.cmd` file and offers each command
   ("Run in terminal"). It runs the line as a **shell** command (`$SHELL -c`), not as `task` arguments.
   A client that knows `.reason` files deletes each with its `.cmd`, asks with the reason, and shows the
   command when it runs it (vit 1.4.3; tw-web: the reason titles its offer, the command under it, `28394be`); without a reason it
   shows the command in the question. A client that doesn't know them leaves them behind: harmless, one
   line each.

Quote arguments with `shlex.quote`. Optionally annotate the task ("queued: run hledger add") so the
deferred action leaves a trail.

## 4. Questions from a hook (yes/no in the client): not settled

tw-web can show a yes/no question from a hook and return the answer (files `<id>.prompt` /
`<id>.answer`, delivered to the browser over SSE). **It doesn't work end to end today; don't build on
it.**

- tw-web reads prompts from its private runtime folder (`$XDG_RUNTIME_DIR/tw-web/prompts/`), but tells
  hooks no path, and the helper `~/.task/scripts/tw-web-prompt.py` still writes to `/tmp/tw-web-prompts/`.
- The helper's file name has a hyphen, so `from tw_web_prompt import …` (deps-mgmt) has never imported.

To be designed with hook interaction, together with hooks in test fixtures. Until then a hook that needs
an answer uses `tw_needs_pty`, or skips the question under `TW_NOINTERACT` with a safe default.

## 5. Rules for hooks

- **Never block without a terminal.** Under `TW_NOINTERACT`: signal (§2), spool (§3), or take a safe
  default. A hook that waits on input hangs the client until its timeout (tw-web: 15 s).
- **An interactive program needs `/dev/tty`.** Even in a terminal, Taskwarrior gives a hook pipes for
  stdin and stdout: an editor started with them runs blind. Open `/dev/tty` (Python: `'r+b'`,
  unbuffered; text mode fails) and hand it to the program, as hledger-add and annn do. No `/dev/tty`
  (a client's captured call, cron): take the non-interactive path.
- **No writes from on-add or on-modify.** A nested `task modify`/`delete` from inside them runs, and
  is lost: the outer command saves its own copy of the data over it (2.6.2, verified 2026-10-31,
  deps-mgmt). Leave the change in a file and apply it from on-exit (recurrence's
  `recurrence_propagate.json`), or put it in the task JSON you print.
- **An empty new task means undo of an add.** `task undo` runs on-modify too. After an add (or a log), the
  second line is `{}`: print the **first** line, do nothing else, exit 0. Printing `{}` or nothing makes
  Taskwarrior refuse the undo (2.6.2 to 2.6.4, verified 2026-12-23, agenda-edate). From 2.6.5 and 2.7 on,
  on-modify isn't called there at all.
- **Fail open.** An unexpected error in an optional feature must not stop the user's command: catch it,
  print the task JSON, exit 0.
- **on-exit hooks run for reads too,** with empty stdin. Clients run reads with `rc.hooks=off`, but
  terminal users don't. Know which kind of on-exit hook yours is:
  - **Acts on the tasks this command changed:** read stdin before anything heavy and exit 0 when it's
    empty.
  - **Reconciles state:** keep running on empty stdin. Data changes when stdin can't show it: any
    command, a read included, deletes tasks whose `until` has passed (silently, with no hook call),
    sync brings in other stations' changes, and on-modify may have left a spool. recurrence's
    on-exit is this kind: an early return on empty stdin fails three of its tests (2026-12-18). Say
    so in a comment by the stdin read, so nobody "optimises" it away.
- **Each hook is a process, and imports are most of its cost.** Measured on yoga (2026-12-18, a
  `task count` with 9 hook processes): 0.02 s with hooks off, 0.38 s on. Each Python hook took
  30–40 ms; 21–40 ms of that was imports, and the hooks did almost no work. Python itself starts in
  ~10 ms. The usual imports: `pathlib` 10–17 ms (use `os.path`; `os` is already loaded), `subprocess`
  4–6, `json` 2. So: import inside the function or branch that needs it, after any early return, and
  load a big shared module on first use (recurrence-overhaul `fd43756`: on-exit 59 → 40 ms per read).
  An on-modify hook that only cares about some changes can tell from the raw line and hand the task back
  before importing even `json`: a quote inside a value is escaped, so `"start":` can only be a key
  (timelog, deps-mgmt, tw2nb; 2026-12-25). The fleet's hooks were slimmed then: a modify 786 → 549 ms.
  `lib/tw_hook_lib.py` imports `pathlib` and `subprocess` at the top, so inlining it pays for both.
  One dispatcher process for all hooks (twpm, taskpirate) was considered and not adopted:
  `tw:docs/tw-super-hooks-plan.md`.
- **`aa-` and `zz-` in a hook's name are for sequence only** (2026-12-28). Hooks run in filename order, so
  `on-add_aa-wikitags.py` goes first and `on-add_zz-gittw.py` last; everything else in between, by name. They aren't
  part of the app's name: a program that finds an app's hooks by filename overlooks them (`mobilize hooks` does). Use
  one only when the order matters, and say why in the hook. No other prefix does this.
- **Paths from the environment.** `TW_TASK_DIR` (default `~/.task`) and `TASKRC` (default `~/.taskrc`),
  never a hard-coded `~/.task`. That's what `envar_ready = yes` in `awesome.rc` records.
- **Debug and timing.** `TW_DEBUG=<level>` (set by `tw --debug=N`) and `TW_TIMING=1` (set by
  `tw --timing`) as injected by `make-awesome.py --debug` / `--timing`.
  `debug = no` / `timing = no` in `awesome.rc` holds for the plain pipeline as for `--fleet`: no block is
  added (4.25.0). The debug block loads `pathlib` and `datetime` only while debugging; a release makes an
  older block do the same.

## 6. Rules for clients

- Set §1 on every call; clear it for a real terminal.
- `rc.confirmation=no` on every call; `rc.hooks=off` on every read.
- After every **write**, look for `tw_needs_pty` (and the legacy marker) on stderr and drain the spool;
  look for `tw_preflight` too if the client offers bulk confirmation itself.
- A client that can't give the command a terminal never writes it into a shell script: run it as argv.
- Time-limit every `task` call, so a misbehaving hook can't hang the client.
- Free text goes after `--` (`task add -- <description>`): in 2.6.2 any argument starting with `rc.` is
  an override wherever it appears.

## 7. Configuration and switches

- **Settings:** `~/.task/config/<app>.rc`, keys `<app>.<setting>` (`gittw.autocommit = yes`). The app
  reads its own file directly; calling `task _get` from a hook is slow, and a `task rc.<app>.x=…`
  override never reaches it anyway.
- **A config is discrete unless taskwarrior must read it** (make-awesome 4.19.0+). Discrete, the norm:
  only the app reads it, so it stays out of the include chain, where it could only add a way to stop
  `task` from starting. **Included**, the exception: a file that sets taskwarrior's own keys (`uda.`,
  `report.`, `urgency.`, `alias.`, `context.`, `color.`, `holiday.`, …) or that something else reads
  through the chain (`task _show`, sanity-check's `condition.*` walk). Declare it in the `.meta`:
  `included=agenda.rc` (comma-separated). A generated installer includes only those; it includes a
  `:config` that sets native keys anyway, warning you to declare it, and takes an older include of a
  discrete config out (active or commented). A per-station override in `local.rc` reaches a discrete
  app only if the app reads `local.rc` itself (mobilize does).
- **Include order: what apps set, then what's the user's.** Taskwarrior reads includes in order and the last value
  wins. `tw` (2.29.0) writes the apps' includes, by name, to `config/apps.rc`, which `.taskrc` includes first; then
  come `.taskrc`'s own settings, `included.rc` (the user's files, tw-tweak's too) and `local.rc`. An installer just
  appends its include to `included.rc`, else `.taskrc`, as before: `tw` moves it. A program that adds one itself
  looks in `apps.rc` first. Order between apps doesn't matter: don't set a key another app sets. `tw --recipe`
  (2.32.0) writes a recipe's settings to `config/recipes.rc`, the last include in `apps.rc`: over the apps', under
  the user's.
- **Never leave a dangling `include`.** Taskwarrior refuses to start if an included file is missing, and so
  does every client. An installer's `remove` deletes the include with the file, or keeps both. `tw -r`
  (2.10.2+) comments out any include left dangling after a remove, as a safety net; `taskutil config check`
  (daily timer, tw-web launch) reports one with its file and line. Generated installers re-enable an included config's
  commented-out include on reinstall.
- **A config file is the user's once installed.** A generated installer (make-awesome 4.18.0+) writes a
  `:config` file only when it's absent; otherwise it keeps the user's and puts the new default beside it
  as `<name>.rc.new` (unchanged: no `.new`). `tw -u` (2.21.0+) keeps the app's `~/.task/config/` files
  across its remove + install, whatever the installer does. Until both, every update reset the user's
  settings (tw2nb, 2026-11-03). So a new or changed default reaches existing users only through `.rc.new`:
  the app's code must default every key it reads. Generated installers have no post-install step; an app
  that must write its own config does it itself (tw-events' `events init` writes `events.rc`, keeps
  what's there, and adds its own includes only after the files they name exist).
- **On/off:** a hook runs only when executable. `tw-tweak hooks` toggles the bit, scripts' bits, and
  `include` lines. Prefer a setting when the user may want the feature "paused but installed".

## 8. Packaging and the fleet list

- **The registry is the fleet list.** `registry.d/<app>.meta` + `installers/<app>.install`, installed with
  `tw -I <app>`, which records files in `~/.task/config/.tw_manifest` (what `tw -l` shows).
- **Stations share `~/.task`** (gittw), so an app installed on one is installed on all. The manifest
  records `~/.task/…` paths (tw 2.18.0) so every station writes the same lines; tw hands installers
  absolute paths while they run. What *runs* differs per station: a station's own `hooks.location`
  (tw-mobilize, `hooks.d/<station>`), `hooks`, and `tw.platforms` (desktop or mobile) live in its
  untracked `local.rc`. **`platforms=`** in `.meta` (`desktop`, `mobile`, comma-separated; absent = any)
  says which kinds suit an app: set it for an app that needs a desktop (systemd units, GUI popups,
  `notify-send`). `tw -l` marks an app not at work on this station `[~]`.
- **Which Taskwarrior** (tw 2.36.0): `requires_taskwarrior=2.6.0` in `.meta` is the oldest the app works with, and `tw`
  doesn't install it on an older one. When only part of it needs a newer one: `needs=2.7: what won't work`, said at install.
  In a recipe: `# needs: 2.7: what`. `tw` itself stops at 3.x, so an installer needn't look.
- **`tw -y` means no questions:** an installer then gets no stdin. Ask with `read`, take end of input as your default, and keep
  `/dev/tty` for what must never go by itself.
- **`awesome.rc`** is the developer side: where each app's repo lives, and its flags
  (`envar_ready`, `tw_web`, `status`, …) for `make-awesome.py --fleet`.
- **Checksums are checked, for code.** `tw -I` / `tw -u` fetch each `files=` entry from the head of the
  branch `base_url` names and refuse a code entry (`script`, `hook`, `config`, `systemd`) whose SHA-256
  differs from the registry's `.meta`. `:doc` entries are never checked (git may alter them); make-awesome
  still writes their checksums. An installer may fetch more than `files=` (tw-web's clones its repo).
- **Publish, release.** A *publish* is `make-awesome.py --push` (or the full pipeline, or `--fleet --push`):
  the app repo and the registry go out together, the `.meta`'s checksums recomputed first (4.16.2). A
  version bump is optional: without one, `tw -I` gets the new code and `tw -u` (which compares versions)
  doesn't offer it. A *release* is a GitHub release plus the dev branch bump (vit 1.4.11 → 1.4.12-dev):
  a flagship ritual, the author's call, never required. Since 4.20.0 the registry is pushed only once
  the app has landed on its `base_url` branch (`n` at the commit prompt stops the run); since 4.21.0 a
  repo's hooks show their output, and after the registry push make-awesome fetches every `files=` entry
  at the pushed SHA and fails red if a code entry isn't what the registry says. `--dry-run` works on every
  stage and the full pipeline (4.14.0) and, on `--push`, lists what changed since the registry's checksums.
- **Behind GitHub** (make-awesome 4.26.0). After merging a PR on GitHub, just run make-awesome: `--push` and
  the full pipeline fetch first and, before any stage changes a file, list the commits you don't have and
  offer `git pull --rebase`. Uncommitted edits, a "no" or a conflict stop the run with the repo as it was.
  `--fleet --push` skips such a repo, names it as `BEHIND` and ends red.
- **The pre-push guard** (`lib/fleet-pre-push`, make-awesome 4.22.0). Linked into each app repo's
  `.git/hooks/pre-push` by `--push`, `--fleet --push` and `--fleet --hooks`. It refuses a plain push to the
  `base_url` branch that leaves a code entry the registry lists different from the registry's checksum,
  because every fresh `tw -I` would fail until the next publish. Publish instead, or push to another
  branch; `git push --no-verify` overrides once. make-awesome's own push sets `MAKE_AWESOME_PUBLISH`, and
  then the code need only match the pushed `.meta` (the registry follows). Docs, other branches, tags and
  apps the registry doesn't know pass. A repo's own pre-push moves to `pre-push.local` and runs first.
  Plan and history: `tw:docs/fleet-anti-drift-plan.md`.
- **Handcrafted installers.** An installer make-awesome must never regenerate says so in its header: a
  `# HANDCRAFTED` comment line within its first 12 lines (say why on the next lines). make-awesome then
  only syncs its `VERSION=` with the `.meta`. It's found under the app's name from the `.meta`, not the
  repo folder's (`tw-smart-nag-hook` holds `smart-nag.install`). Write one when the app needs what the
  generator can't do: systemd units, wrapper keywords, includes.
- **`tw_web` in `awesome.rc`:** `yes` = safe under `TW_NOINTERACT`; `partial` = won't hang, some features
  off; `no` = needs a terminal (must signal §2).
- **tw-web is not in the registry,** on purpose: a GUI app, larger than the rest combined. It's the
  reference client for this document. `tw-taskutil` (`taskutil`) is how it joins the fleet's tooling.
- **Wrapper keywords** (`wrapper.N.keyword` in `.meta`, `.tw_wrappers`) dispatch only before task's command
  word and `--`, never after a tw flag (tw 2.11.0), so `tw add sync …` adds a task and a keyword may
  equal its app's name (`events`).
- **Filter wrappers** (`wrapper.N.type=filter`, tw 2.23.0; clog is the one there is): tw pipes a report, never
  another command, through each on stdin/stdout, in `.tw_wrappers` order. They run on a terminal, or when the
  caller asks for colour (`rc._forcecolor=on`, as vit does); `tw next | grep` gets task's plain output. The
  report arrives coloured as task writes it. `TW_REPORT` is its name, `TW_TASK_ARGS` the arguments (JSON).
  A filter must always let the report through, whatever is wrong with its own settings, and must keep column
  widths and rows' IDs: vit reads tasks from them. `.tw_wrappers` is shared between stations, so what a
  filter needs may be missing on one: pass through (`exec cat`).
- **Install folders:** hooks `~/.task/hooks/`, commands `~/.task/scripts/` (on `PATH`), settings
  `~/.task/config/`, docs `~/.task/docs/<app>_README.md`, man pages `~/.task/docs/man/man<N>/`.
- **Man pages** (tw 2.20.0, make-awesome 4.17.0): a `:doc` file named `<name>.<1-9>` (`vit.1`, `vitrc.5`)
  is a man page. It installs to `~/.task/docs/man/man<N>/` (`MAN_DIR` in an installer) and **keeps its
  own name**: `man vit` looks for `vit.1`, so it never gets the `<app>_` prefix a README does. The
  section folder sorts pages by kind (1 commands, 5 file formats), not by app; the manifest records
  which app owns each page. A page another app already owns **stops the install** rather than being
  overwritten (a page shares its name with a command or file, which two apps can't both ship either).
  `man` finds them through `MANPATH="$MANPATH:$HOME/.task/docs/man"` (the leading colon of an unset
  MANPATH keeps the system's folders; man-db and mandoc alike), which tw's `install.sh` offers beside
  the PATH line. `tw -R` lists them and opens one with `man -l` either way. Pages that a build installs
  beside its own binary stay with it: Taskwarrior's `task.1`, `taskrc.5`… are under the prefix `task`
  lives in, not the fleet's to move.

## 9. Tests

- Tests never touch `~/.task`: point `TASKRC` and `TASKDATA` (and `TW_TASK_DIR`) at a temp folder.
- **Layout:** `make-awesome.py --testing` (and the pipeline) looks in `test/` and `tests/` alike: pytest runs
  `test_*.py`, and each `test-*.py` / `test-*.sh` is run as a script (4.23.0). Most of the fleet uses pytest
  in `tests/`. In the full pipeline a failing test stops the
  release before anything is committed (4.24.0; `--skip-tests` goes on without them); no tests only warns.

## 10. Who does what (2026-10-15)

| | Gate | Emits | Notes |
|---|---|---|---|
| tw-web | sets all of §1 | — | reads `tw_needs_pty` and the legacy marker on every task write and opens its in-page console; drains the spool on every write; shows a hook's `reason` / `.reason` (2026-10-31); doesn't read `tw_preflight` (command mode runs in the console, where Taskwarrior confirms bulk changes) |
| ~~nointeract-preflight~~ | `TW_NOINTERACT` | `tw_preflight` | retired 2026-10-26: no client read its signal |
| hledger-add | `TW_NOINTERACT` | `tw_needs_pty` | on done of a transaction; with a `reason` (0.1.3) |
| subtask | `TW_NOINTERACT` | `tw_needs_pty` | on start with dormant subtasks; with a `reason` (1.2.5) |
| deps-mgmt | `TW_NOINTERACT` (and `TW_WEB`) | `tw_needs_pty` | 0.3.0: a delete with dependents (its cascade questions), with a `reason`; other changes go through |
| annn | `TW_NOINTERACT` | spool | 0.7.1: on-exit, a `+ann` task done or deleted: spools its editor step (`on-exit_annn.py --annotate UUID EVENT`) with a `.reason`; in a terminal the editor gets `/dev/tty` |
| gittw | — | — | never prompts (`tw_web = yes`) |
| vit | sets §1 on captured writes (`TW_CLIENT=vit`) | — | a terminal client that captures writes: `tw_needs_pty` and the legacy marker offer the same command in its terminal (§1 cleared there); drains the spool after every write, offering each command; `rc.hooks=off` on reads; captured calls run in their own session (`setsid`), so a hook that ignores `TW_NOINTERACT` finds no `/dev/tty` there, as under tw-web (1.4.3); doesn't read `tw_preflight` (2026-10-26). 1.4.3: shows `tw_needs_pty`'s `reason` and a spooled command's `.reason`. 1.4.1: uses `tw` when installed (report, writes, terminal commands), and `tw.ui=vit` opens tw's reports in it (tw 2.19.0) |

## 11. Open

- §4 questions from hooks, and hooks in test fixtures: with hook interaction.
- §9 test layout.
- deps-mgmt 0.3.0, annn 0.7.1, hledger-add 0.1.3, subtask 1.2.5: through make-awesome, then `tw -u` (the installed copies predate them).
- deps-mgmt: its cascade writes from inside on-modify are lost (review: `tw:docs/deps-mgmt-review.md`).

## 12. The data files: ff4 and JSON lines

Taskwarrior 2.7 can write `pending.data` and `completed.data` as JSON lines (`data.format=json`; "FF5" for short).
ff4 stays the default, and the only format 2.6 writes. *Decided 2026-12-26.*

- **Every fleet app goes on working with ff4.** An update may add support for JSON lines, or features that 2.7 makes
  possible; it may not take anything from someone on 2.6 or on ff4. What needs 2.7 says so and stands aside.
- **Most apps never notice.** `task export` and the JSON that hooks get and give are the same in both formats. Go
  through `task` unless there's a reason not to: speed, watching for changes, or history from git.
- **An app that reads the files reads both formats, line by line.** One file may hold both: 2.7 adds a JSON line to
  an ff4 file, a task that JSON can't hold exactly stays ff4, and 2.6 writes a JSON file back as ff4. Never decide by
  the setting or by the first line. Count the lines that can't be read and say so. `undo.data` and `backlog.data`
  are ff4 always.
- **Changes go through `task`,** so hooks, `undo` and locking work. gittw is the one app that writes the files.
- **Tests of an app that reads the files** cover ff4, JSON lines, and both in one file.

## 13. Auto: filling an attribute from rules

Some on-add hooks fill an attribute of a new task from rules in their config: need-priority (`priority`), gittw
(`group`), and tw-auto (any other text attribute you name in `auto.rc`, such as `area`). What a rule means is written once, in `lib/tw_auto.py`, so it's the same everywhere (2026-12-28; before,
two copies had drifted apart):

```ini
group.dev.auto = project:tw, desc.has:gittw, +dev
```

- **`<something>.<value>.auto = term, term`:** any one term is enough, and the first value that matches wins.
- **Terms:** `+tag`; `project:x` (x and x.anything, not xy; also `proj:`, `pro:`); `project.is:x`; `project.has:x`;
  `desc.has:text`. These run on a task that isn't saved yet, so they aren't Taskwarrior filters.
- **Only on add, and only an empty attribute.** A value the user typed always stays.
- **The hook declares, `auto` matches.** A hook says which attribute, rule keys and files, and optionally the allowed
  values and a default (`AUTO = dict(…)`, see the lib's docstring). When to skip a task and what to print stay its own.
- **For on-add hooks of this one kind.** Values worked out from the task itself (time-defaults, agenda, wikitags) don't
  belong here.
- **Each hook carries a copy,** between `# >>> tw_auto.py >>>` and `# <<< tw_auto.py <<<`, so it works alone. Edit
  only the lib. `make-awesome.py --libs` refreshes the copies in an app, and the pipeline does it before the tests, so
  a change reaches users with each app's next release. `--fleet --libs --dry-run` lists the old copies; a plain
  `--push` only warns, since it runs no tests. A new hook starts with the two marker lines and `--libs`.
  sanity-check, smart-nag's `nag` and dash carry `tw_condition_lib.py` the same way: a lib that no app ships is missing
  from every fresh install (2026-12-28).
- **Order:** wikitags (`aa-`) adds tags, then `on-add_auto.py`, then need-priority, then gittw (`zz-`), so each sees what
  the ones before it filled in.

## 14. Task info in a pager

Taskwarrior 2.7 shows `task 42 info` in the pager that `pager.info` names (`less -FRX`), and reports in
`pager.report`'s; both are empty by default, and 2.6 ignores them (2026-12-30). An app gets this for free if it:

- **Runs `task` on the real terminal**, with stdout inherited. Captured output (a pipe, or a pseudo-terminal that isn't
  `task`'s controlling one) is never paged, so previews and parsers need no change.
- **Gives its own terminal its real size** (`TIOCSWINSZ`, before `task` starts). With 24 rows claimed and 14 shown, the
  top of the info scrolls away: tw-web's console did that.
- **Doesn't ask for a key after the pager.** Just dropping "press any key" won't do: `less -F` leaves at once when the
  text fits, and it would flash by. Where the setting is `less`, on 2.7, override it for that call:

  ```
  rc.pager.info=less -FRX -+F && : > <file>
  ```

  `-+F` makes `less` wait even for a short text. If `<file>` is there afterwards, it was read and left with `q`:
  go on. If not (another pager, or it failed), ask for the key as before. It's one argument, not a shell line; quote
  the file's name inside it. Check the version first: 2.6 would print the override and page nothing.
- **Leaves Ctrl-C to the pager** while it runs. A Python parent that stops on it kills `task` under a live `less`
  (`ctrl_c_is_theirs` in `tw`).
- **Ends the pager when nobody is left to press `q`** (a closed browser tab): close its terminal.

To skip the pager once: `rc.pager.info=`, or `tw -p 42`. Examples: `task_show_info` in vit's `cmds.pl`,
`_waiting_pager` in tw-web's `app.py`.

## 15. Packs: an app's follow-up steps

An app that does nothing, or not its job, until a person has done something says so in `APP.pack`, beside its `.meta`. `tw`
(2.33.0) offers the steps as tasks after `-I`, `-u` and `--recipe`, and `tw --packs` lists them.

```
# gittw: after installing
[connect] Connect your tasks to a private git repository   done-if: .git
    gittw init git@github.com:you/tasks.git
[link] each-station: Link tw-vim into vim on {station}
    tw-vim --link
```

- **Only steps it can't do without**, one to three. What the installer can do, it does. What's nice to know goes in the README.
  A missing program (`fzf`, `nb`) is for the installer to say. Most apps need no pack.
- **`[name]` is for good:** the task's UUID is made of it, so a new name is a new task for everyone who has the old one.
  The words after it can change; tasks already added keep the old ones.
- **Indented lines** become annotations, in order. All of it is text: nothing in a pack is ever run.
- **`{this}`, `{connect}`** in a note is that step's UUID, its first 8 characters (2.39.0): `task {this} done` can be typed as it stands. Use
  it where a step of the pack or recipe is meant, and "ID" where it's the reader's own task.
- **In a page**, write the UUID itself, only of an app's step or a recipe's with `# once`: those are the same for everyone, always. `tw --recipe
  NAME --dry-run` shows a recipe's. `tests/test_tw_uuids.py` checks the ones on our pages.
- **`done-if: FILE`** (under `~/.task`, or `~/...`; no spaces) is there once the step is done. Without it, people who have used the
  app for a year are offered its first step.
- **`each-station:`** is for what doesn't travel with `~/.task`. The installer does it where it runs; the task is for the others.
- **No dates, no priority:** it's someone's own list. Tasks get `project:tw.setup.APP +pack`, and hooks are off while they're added.
- make-awesome (4.29.0) refuses a pack it can't read, and copies it to `registry.d/` and the index. Don't list it in `files=`.
- `~/.task/config/.tw_packs` remembers what was offered, for all stations; gittw (0.16.1) merges it as a union. Lines are only added.

### Names in a recipe with tasks (2027-01-02)

They end up in someone's own list, so each name has one job:

| Name | Rule | Example |
|---|---|---|
| the recipe | one word for what it is, no app's or report's name | `garden`, `tutor` |
| its tag | the recipe's name, given by `tw`, together with `+pack`. It's what finds them all and cleans them up: never use it for something else | `+garden`, `+tutor` |
| `project:` | what it's about, where you'd file it yourself. Learning goes under `learn.`, then the subject. Without one it's the recipe's name | `garden`, `learn.task`, `learn.web` |
| a report | the recipe's name, and only when "what can I do now" needs one | `task garden`, `task tutor` |
| an app's pack | always `project:tw.setup.APP +pack`, by `tw` | `tw.setup.gittw` |

- **The first task is `tw`'s** (2.38.0), called `about`: where they come from, how to see only these, how to be rid of them. Don't write
  your own. `after: about` on the first step lets the rest wait until it's read: for a tutorial, not for a garden.
- **The last one too** (2.40.0), called `end`, for a recipe with `# next: RECIPE, ...`: it waits for all the others. Only for what people
  finish. Everything it waits for counts as blocking, so task ranks those a bit higher.

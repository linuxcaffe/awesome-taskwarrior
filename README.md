- Project: https://github.com/linuxcaffe/awesome-taskwarrior
- Issues:  https://github.com/linuxcaffe/awesome-taskwarrior/issues

# awesome-taskwarrior

**Your whole Taskwarrior: built from parts, the same on every device, and yours.**

```bash
tw -I recurrence-overhaul     # on the laptop: add a hook
gittw sync                    # send it, along with your tasks and config
gittw sync                    # on the phone: there it is, set up the same way
```

Taskwarrior is a small, sharp tool that people build on. This is a set of parts made to be built together: more
than thirty hooks, scripts and apps, and `tw`, the command that installs them.

| You want | The part |
|---|---|
| A solid engine | [Taskwarrior 2](https://github.com/linuxcaffe/taskwarrior-2.x), maintained: `tw -I taskwarrior` |
| To make it do more | `tw -I`: [hooks, wrappers and scripts](#available-extensions) for recurrence, subtasks, alarms, time tracking, notes and more |
| The same setup on every device | [gittw](https://github.com/linuxcaffe/gittw): tasks, config, hooks and scripts, synced through git |
| Taskwarrior on your phone | [mobilize](https://github.com/linuxcaffe/tw-mobilize): the real thing on Android, working offline |
| A browser, or a full-screen terminal | [tw-web](https://github.com/linuxcaffe/tw-web); [vit](https://github.com/linuxcaffe/vit) or [tw-tui](https://github.com/linuxcaffe/tw-tui) |
| To share some tasks with other people | [gittw groups](https://github.com/linuxcaffe/gittw#share-tasks-with-other-people): theirs and yours, and the rest stays private |

**Use one part or all of them.** Start with a single hook if you like, and `tw -r` takes it out again. Your tasks stay in Taskwarrior's own plain-text files, on machines you control.

**Better together.** The parts know about each other. A task you claim with gittw moves to Started on tw-web's Kanban
board. A hook you install runs for the command line, the browser and vit alike. And because it all lives under
`~/.task/`, one git repo can hold all of it, history included: a new device is a clone away from being yours.

**Which Taskwarrior?** These parts are for Taskwarrior 2 (2.6.2 or later). Several of them rely on its plain-text data
files. Taskwarrior 3 keeps tasks in a database instead, and isn't supported here.

**Tested in the open.** The parts everything else stands on run their whole test suites on GitHub after every push.
Click a badge to see the runs:

| | | What's tested |
|---|---|---|
| Taskwarrior 2.6 | [![tests](https://raw.githubusercontent.com/linuxcaffe/taskwarrior-2.x/badges/tests-2.6-dev.svg)](https://github.com/linuxcaffe/taskwarrior-2.x/actions/workflows/tests.yaml?query=branch%3A2.6-dev) | Taskwarrior's own suite, about 4,000 tests, and a build without a single warning, with gcc and clang |
| Taskwarrior 2.7, in development | [![tests](https://raw.githubusercontent.com/linuxcaffe/taskwarrior-2.x/badges/tests-2.7-dev.svg)](https://github.com/linuxcaffe/taskwarrior-2.x/actions/workflows/tests.yaml?query=branch%3A2.7-dev) | the same, and its new recurrence, conversion and sync |
| gittw | [![tests](https://raw.githubusercontent.com/linuxcaffe/gittw/badges/tests-main.svg)](https://github.com/linuxcaffe/gittw/actions/workflows/tests.yml?query=branch%3Amain) | the ways you could lose a task: two devices editing the same one, changes in the middle of a sync, interrupted pulls |
| tw | [![tests](https://raw.githubusercontent.com/linuxcaffe/awesome-taskwarrior/badges/tests-main.svg)](https://github.com/linuxcaffe/awesome-taskwarrior/actions/workflows/tests.yml?query=branch%3Amain) | installing, updating and removing, with your own settings kept; contexts, filters and wrappers |
| tw-web | [![tests](https://raw.githubusercontent.com/linuxcaffe/tw-web/badges/tests-main.svg)](https://github.com/linuxcaffe/tw-web/actions/workflows/tests.yml?query=branch%3Amain) | the server, and the pages themselves in a real browser: dragging, editing, swiping |
| vit | [![tests](https://raw.githubusercontent.com/linuxcaffe/vit/badges/tests-1.3.svg)](https://github.com/linuxcaffe/vit/actions/workflows/tests.yml?query=branch%3A1.3) | whole sessions: each test starts vit in a terminal, types into it, and reads the screen and the tasks |

gittw, tw, tw-web and vit are tested with the released Taskwarrior 2, the first three on Python 3.10 and 3.14,
and vit on 2.7 in development too. The smaller hooks and scripts vary: some have tests of their own, some don't yet.

**Contents:** [Quick install](#quick-install) · [The tw command](#the-tw-command) · [Usage](#usage) ·
[Directory structure](#directory-structure) · [How it works](#how-it-works) ·
[Available extensions](#available-extensions) · [For developers](#for-developers)

---

## Quick install

```bash
curl -fsSL https://raw.githubusercontent.com/linuxcaffe/awesome-taskwarrior/main/install.sh | bash
```

This installs `tw` to `~/.task/scripts/tw`, adds the scripts directory
to your PATH, and sets up documentation in `~/.task/docs/`.

No Taskwarrior 2 yet? `tw -I taskwarrior` installs it: the `task2` deb on Termux, a build into
`~/.local` on Linux. If your distribution brought 3.x, it asks before replacing it, and exports your tasks first.

Then pick your parts, for instance `tw -I gittw` and `tw -I tw-web`.

Verify with:

```bash
tw -v
```
View the available options with
```bash
tw -h
```

---

## The tw command

`tw` wraps `task`: every command you'd give `task` works the same. It adds a package manager, an interactive shell and
shortcuts for daily use. Without it, extending Taskwarrior means copying files, setting permissions, editing `.taskrc`
and hoping nothing breaks.

- **Package manager**
  Install, update, remove, and verify Taskwarrior extensions from a central
  registry. Each extension is self-contained and independently installable.

- **Transparent wrapper**
  `tw list`, `tw add`, `tw 42 done` — everything passes straight through to
  `task`. You don't give anything up by using `tw` instead.

- **Interactive shell**
  Persistent modifiers, readline history, context multiplexing, and shell
  command execution without leaving the session.

- **Context multiplexing**
  Combine multiple Taskwarrior contexts simultaneously with `@+` and `@-`,
  or use one-shot overrides with `@:` and `@_`.

- **Dot-shortcuts**
  Refer to recent tasks without looking up IDs — `.` for last added,
  `..` for last modified, `...` for last completed, `....` for last deleted.

- **Auto-paging**
  Long output can be automatically paged through `less` when it exceeds
  terminal height.

- **File attachments**
  Attach files to tasks via the ranger file browser, stored as annotations.

- **Debug infrastructure**
  Three debug levels with color-coded output, file logging, and per-session
  log files under `~/.task/logs/debug/`.

- **Shell completions**
  Tab completion for bash, zsh, and fish — auto-generated or manually
  installable.

- **Safe updates**
  `tw -u` preflight-downloads new files before touching the old version.
  If anything fails, the working version stays intact.

---

## Usage

### As a task wrapper

Anything you'd type after `task`, you can type after `tw`:

```bash
tw list                     # same as: task list
tw add Fix login bug +work  # same as: task add ...
tw 42 done                  # same as: task 42 done
```

### Package manager

```bash
tw -l                       # List available extensions
tw -l --json                # The same and more, as JSON for programs
tw -I recurrence-overhaul   # Install an extension
tw -u recurrence-overhaul   # Update (safe: preflight staging)
tw -u                       # Update tw and every app with a newer version (asks once)
tw -u tw                    # Update tw itself
tw -r recurrence-overhaul   # Remove an extension
tw -R recurrence-overhaul   # Open recurrence-overhaul_README.md
tw -i recurrence-overhaul   # Show extension info
tw --verify recurrence-overhaul  # Verify checksums
```

### Context shortcuts

```bash
tw @                        # List available contexts
tw @ work                   # Switch to work context
tw @0                       # Context none (clear)
tw @?                       # Context show (details)
tw @: personal list         # One-shot: list with personal context
tw @_ next                  # One-shot: next with no context
tw @+ work                  # Add work to context multiplexing set
tw @- morning               # Remove morning from cmx set
```

Sharing `~/.task` between devices with gittw? Each one keeps its own set: with a `local.rc` included from `.taskrc`,
the set and its filters go in `~/.task/config/cmx.rc`, which isn't synced.

### Dot-shortcuts

```bash
tw add Fix the login bug +work
tw . annotate "See ticket #1234"    # . = last added task
tw . start

tw 42 modify priority:H
tw .. due:tomorrow                  # .. = last modified task

tw 15 done
tw ... (w. no args runs info)       # ... = last completed (by UUID)

tw ....                             # .... = last deleted (by UUID)
```

### Interactive shell

```bash
tw -s                       # Start shell
tw> list +work              # Task commands
tw> :push +work proj:acme   # Persistent modifiers
tw +work proj:acme> next    # Modifiers applied automatically
tw +work proj:acme> !ls     # Shell commands with ! or exec
tw +work proj:acme> !!      # Repeat last shell command
tw +work proj:acme> :pop    # Remove modifiers
tw> :q                      # Quit
```

### Pager and attachments

```bash
tw -p list                  # Auto-page long output
tw -A 42                    # Attach file to task 42 (via ranger)
```

### Debug

```bash
tw --debug list             # Level 1: basic operations
tw --debug=2 -I myapp       # Level 2: detailed + file ops
tw --debug=3 next           # Level 3: everything + TW hooks
```

Logs are written to `~/.task/logs/debug/`.

---

## Directory structure

After installation:

```
~/.task/
├── hooks/                  # Taskwarrior hooks
│   ├── on-add_recurrence.py
│   └── on-exit_recurrence.py
├── scripts/                # Wrapper scripts
│   ├── tw                  # The package manager / wrapper
│   └── rr                  # Extension scripts
├── config/                 # Configuration files
│   ├── .tw_manifest        # Installation tracking
│   └── recurrence.rc       # Extension configs
├── docs/                   # README files
│   └── recurrence_README.md
└── logs/
    └── debug/              # Debug session logs
```

---

## How it works

awesome-taskwarrior is a **registry** that points to extension repositories.
Extension files stay in their own repos — no duplication, no sync issues.

When you install an extension:

1. `tw` fetches the `.install` script from the registry
2. The installer downloads files from the extension's own repo via curl
3. Files are placed directly where Taskwarrior expects them
4. A manifest tracks every installed file for clean removal

Each installer is **standalone** — it works with or without `tw` installed.
Users can always run `bash myapp.install install` directly.

Updates use **preflight staging**: all new files are downloaded and verified
in a temp directory before the old version is touched. If anything fails,
the working version is restored automatically.

---

## Available extensions

Run `tw -l` to see the current registry, or browse:

<!-- extensions: written by make-awesome.py --index from registry.d/*.meta; edit those, not this list -->

### Hooks

- [agenda-edate](https://github.com/linuxcaffe/tw-agenda-hook) v1.1.3 — Adds an "effective date" taken from due, scheduled, wait and until, and agenda reports that sort by it
- [alarms](https://github.com/linuxcaffe/tw-alarms-hook) v0.2.1 — Rings when a task's alarm: says so, on a desktop or an Android phone
- [auto](https://github.com/linuxcaffe/tw-auto-hook) v0.1.0 — Fills an attribute of a new task (an area, a project) from rules on its tags, project and description
- [daily-email](https://github.com/linuxcaffe/tw-daily-email) v0.1.1 — Send a daily Taskwarrior report by email via msmtp and systemd timer
- [gamify](https://github.com/linuxcaffe/tw-gamify-hook) v0.2.0 — Scores what you do and what you ignore, with points, ranks and prizes
- [gittw](https://github.com/linuxcaffe/gittw) v0.14.3 — Syncs your whole ~/.task (tasks, config, hooks, scripts, themes) between stations through git, merging tasks by UUID and field
- [hledger-add](https://github.com/linuxcaffe/tw-hledger-add-hook) v0.1.4 — Runs hledger add when a +txn or +acct task (or one starting "pay" or "buy") is done, pre-filled from the task, and annotates the task with the entry
- [nb-plugins](https://github.com/linuxcaffe/nb-plugins) v1.3.1 — Plugins for nb: cal (a calendar), grep, send, and tw (task notes, nb tw); installs them into nb
- [nbnotes](https://github.com/linuxcaffe/tw-nbnotes-hook) v1.1.2 — Task notes in nb: a bare nb: annotation gets the task its own note, made at once, and a linked note keeps the task's status
- [need-priority](https://github.com/linuxcaffe/tw-need_priority-hook) v0.7.1 — Replaces pri:H/M/L with pri:1-6, after Maslow's hierarchy of needs, with filters to match
- [recurrence-overhaul](https://github.com/linuxcaffe/tw-recurrence_overhaul-hook) v3.3.1 — Replaces Taskwarrior's recurrence with periodic and chained recurrences that carry due, scheduled, wait and until
- [smart-nag](https://github.com/linuxcaffe/tw-smart-nag-hook) v1.4.0 — Shows nag messages built from conditions you configure
- [stop-started](https://github.com/linuxcaffe/tw-stop-started-hook) v1.1.0 — Stops other active tasks when a new one is started, so one task is active at a time
- [subtask](https://github.com/linuxcaffe/tw-subtask-hook) v1.2.6 — Turns "- [ ] ..." annotations into real dependent tasks when the parent starts, and ticks them off as the subtasks finish
- [time-defaults](https://github.com/linuxcaffe/tw-time-defaults-hook) v1.0.2 — Gives date-only due, scheduled, wait and until values a default time of day
- [timelog](https://github.com/linuxcaffe/tw-timelog-hook) v2.2.3 — Records task start and stop times in an hledger timeclock file
- [tod-filter](https://github.com/linuxcaffe/tod-filter) v0.1.3 — Defines blocks of the day and switches filters to hide non-actionable tasks
- [tw2ical](https://github.com/linuxcaffe/tw-ical-hook) v0.2.0 — Export Taskwarrior tasks to VTODO .ics files for CalDAV/khal/Radicale
- [tw2nb](https://github.com/linuxcaffe/tw2nb) v1.5.2 — Archives finished, logged and deleted tasks to nb, with a running daily journal; a task's own note (nbnotes) is its archive
- [wikitags](https://github.com/linuxcaffe/tw-wikitags-hook) v1.3.0 — Lets you write :tags: inline in the description when adding a task, the same as +tags, or as emoji of your choice; moji finds an emoji by name

### Wrappers

- [annn](https://github.com/linuxcaffe/annnotate) v0.8.1 — Opens a task's annotations in your editor: add, list, label or remove them with short commands
- [clog](https://github.com/linuxcaffe/clog) v1.5.1 — Colors the words that matter in Taskwarrior reports, on top of your theme, by regex rules per report; and log files (tail -f x.log | clog)
- [dash](https://github.com/linuxcaffe/tw-dash) v0.2.3 — Your tasks at a glance in the terminal: the most pressing one, totals, what's due, your own panels
- [deps-mgmt](https://github.com/linuxcaffe/tw-deps-mgmt-hook) v0.3.1 — Manages finishing and deleting tasks that have dependencies, and shows dependency trees
- [events](https://github.com/linuxcaffe/tw-events) v0.4.0 — Puts the calendar's non-task entries into Taskwarrior as holidays: public holidays, moon phases, seasons, clock changes and your own events
- [fzf](https://github.com/linuxcaffe/tw-fzf) v0.1.0 — Find a task as you type, and act on it (tw fzf garden, tw +work fzf); needs fzf
- [mobilize](https://github.com/linuxcaffe/tw-mobilize) v0.12.0 — Sets up a station (an Android phone in Termux, or Linux) from your gittw repo, with tw-web, m-sync and task notes
- [taskopen](https://github.com/linuxcaffe/taskopen) v2.2.0 — Acts on a task's annotations (tw 42 open): opens links and files, shows nb notes and hledger transactions, or runs a rule of your own
- [tw-tweak](https://github.com/linuxcaffe/tw-tweak) v1.10.0 — Adjust Taskwarrior from the terminal: tabs for urgency, color themes, hooks, reports, contexts, UDAs and aliases, with a live preview

### Scripts

- [gtk](https://github.com/linuxcaffe/tw-gtk) v1.2.2 — GTK GUI library and extensions for Taskwarrior, powered by YAD
- [matrix-taskbot](https://github.com/linuxcaffe/tw-matrix-bot) v0.2.0 — Matrix bot for Taskwarrior: query and add tasks from any Matrix client
- [powerline-taskwarrior](https://github.com/linuxcaffe/powerline-taskwarrior) v2.0.2 — Powerline segments for Taskwarrior: context, active task, next task, pending count
- [resched](https://github.com/linuxcaffe/tw-sched-sh) v1.0.0 — Review and update stale-dated tasks
- [sanity-check](https://github.com/linuxcaffe/tw-sanity-check) v0.6.3 — Finds and fixes common Taskwarrior problems (overdue tasks, stale dependencies, date conflicts), a key per fix, or edit the task
- [t](https://github.com/linuxcaffe/t) v1.4.0 — A command-line time log: clock in and out, check status, and query periods in hledger timeclock files
- [taskwarrior](https://github.com/linuxcaffe/taskwarrior-2.6) v2.6.4-1 — Installs or updates Taskwarrior 2.6.4: the task2 deb on Termux, or a build into ~/.local on Linux (no sudo); a 3.x is replaced only if you say yes
- [tw-tui](https://github.com/linuxcaffe/tw-tui) v25.4-tw26 — Terminal UI for Taskwarrior 2.6.x: a fork of taskwarrior-tui pinned to the last version for Taskwarrior 2
- [tw-web](https://github.com/linuxcaffe/tw-web) v2.2.0 — A web and phone app for Taskwarrior 2.6.2: List, Kanban, Agenda and Calendar, installable as a PWA, updated in place by tw -u
- [vit](https://github.com/linuxcaffe/vit) v1.4.14 — Full-screen terminal interface for Taskwarrior 2.6.x with Vim key bindings (VIT 1.x, Perl/Curses)

<!-- /extensions -->

---

## For developers

See [DEVELOPERS.md](DEVELOPERS.md) for the full guide on creating extensions,
the `.meta` file format, installer templates, and the curl-based architecture.

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution workflow.

The development pipeline tool `make-awesome.py` handles debug enhancement,
installer generation, and git/registry push in a single command.

---

## Project status

Active development. Core functionality is stable and in daily use.

The package manager, wrapper, shell, and context multiplexing are working.
Extensions are being added to the registry as they reach stable status.

---

## Metadata

- License: MIT
- Language: Python
- Requires: Taskwarrior 2 (2.6.2 or later), Python 3.6+, curl, bash
- Optional: ranger (for file attachments), less (for paging)
- Version: `tw -v` says

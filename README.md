- Project: https://github.com/linuxcaffe/awesome-taskwarrior
- Issues:  https://github.com/linuxcaffe/awesome-taskwarrior/issues

# awesome-taskwarrior

**Your whole Taskwarrior: built from parts, the same on every device, and yours.**

```bash
tw -I subtask      # on the laptop: add a hook
gittw sync         # send it, along with your tasks and settings
gittw sync         # on the phone: there it is, set up the same way
```

Taskwarrior is a small, sharp tool that people build on. This is a set of parts made to be built together: more
than thirty hooks, scripts and apps, and `tw`, the command that installs them.

| You want | The part |
|---|---|
| A solid engine | [Taskwarrior 2](https://github.com/linuxcaffe/taskwarrior-2.x), maintained: `tw -I taskwarrior` |
| To make it do more | `tw -I`: [hooks, wrappers and scripts](#everything-you-can-install) for recurrence, subtasks, alarms, time tracking, notes and more |
| The same setup on every device | [gittw](https://github.com/linuxcaffe/gittw): tasks, config, hooks and scripts, synced through git |
| Taskwarrior on your phone | [mobilize](https://github.com/linuxcaffe/tw-mobilize): the real thing on Android, working offline |
| A browser, or a full-screen terminal | [tw-web](https://github.com/linuxcaffe/tw-web); [vit](https://github.com/linuxcaffe/vit) or [tw-tui](https://github.com/linuxcaffe/tw-tui) |
| To share some tasks with other people | [gittw groups](https://github.com/linuxcaffe/gittw#share-tasks-with-other-people): theirs and yours, and the rest stays private |

**Use one part or all of them.** Start with a single one if you like, and `tw -r` takes it out again. Your tasks stay in
Taskwarrior's own plain-text files, on machines you control.

**Better together.** The parts know about each other. A task you claim with gittw moves to Started on tw-web's Kanban
board. A hook you install works for the command line, the browser and vit alike. And because it all lives in one folder,
`~/.task`, a new device is one copy away from being yours.

**Which Taskwarrior?** Taskwarrior 2, from 2.6.2 on. Taskwarrior 3 keeps its tasks in a database instead of text files,
and isn't supported here. `task --version` tells you which one you have. If it's 3, `tw` offers to try this beside it, in a
folder of its own.

**Contents:** [Install](#install) · [Your first ten minutes](#your-first-ten-minutes) ·
[Everyday use](#everyday-use) · [Everything you can install](#everything-you-can-install) · [Help](#help)

---

## Install

You need Linux, or Android with Termux, and `python3`, `curl` and `git`. Already use Taskwarrior? Make a copy of
`~/.task` and `~/.taskrc` first.

```bash
curl -fsSL https://raw.githubusercontent.com/linuxcaffe/awesome-taskwarrior/main/install.sh | bash
```

It asks before it changes your shell's settings. Then **open a new terminal**, and see that it's there:

```bash
tw -v
```

No Taskwarrior yet, or an older 2.6? This gets you the current one:

```bash
tw -I taskwarrior
```

On Linux it is built on your computer, which takes a few minutes; if tools for that are missing, it says which. If you
have Taskwarrior 3, it asks before replacing it, and exports your tasks first.

---

## Your first ten minutes

`tw` takes everything that `task` does, so you can start with what you know:

```bash
tw add Buy milk +home due:tomorrow
tw list
```

Now add a part. Any of these is a good first one:

```bash
tw -I tw-tweak       # then: tw tweak     change colors, reports and settings, and see the result as you go
tw -I tw-web         # your tasks in the browser: list, Kanban, agenda, calendar and dashboard
tw -I subtask        # a checklist in a task becomes real tasks when you start it
tw --recipe sample   # a dozen invented tasks to play with, and one command that takes them away
```

Or a whole setup at once: **[the Kitchen](recipes/README.md)** has recipes for capturing, reviewing, your phone, or a garden.

| | |
|---|---|
| `tw -l` | what you can install, and what you have |
| `tw -i subtask` | about one part |
| `tw -R subtask` | read its guide |
| `tw -u` | update everything |
| `tw -r subtask` | take it out again |

Updates are safe: the new version is downloaded and checked before the old one is touched, and your own settings are
kept, and keep the last word.

**More than one device?** [gittw](https://github.com/linuxcaffe/gittw) keeps them the same, through a private git
repository of your own. Its guide starts with setting that up. For an Android phone, go on to
[mobilize](https://github.com/linuxcaffe/tw-mobilize).

---

## Everyday use

You can go on typing `task`. `tw` adds a few shortcuts.

**The task you just touched**, without looking up its number:

```bash
tw add Fix the login bug +work
tw . start                      # .    the last one added
tw .. modify due:tomorrow       # ..   the last one changed
tw ...                          # ...  the last one finished
tw ....                         # .... the last one deleted
```

**Contexts**, one or several at once:

```bash
tw @                            # which ones there are
tw @ work                       # switch to work
tw @+ work                      # or build a set: work...
tw @+ urgent                    # ...and urgent: tasks have to match both
tw @- urgent                    # urgent out of the set again
tw @0                           # none
tw @: personal list             # just this once
```

**A shell for tasks**, for when you have a lot to do. What you `:push` is added to every command:

```bash
tw -s
tw> :push +work proj:acme
tw +work proj:acme> next
tw +work proj:acme> :pop
tw> :q
```

**And also:** `tw -p list` shows a long list a page at a time (with Taskwarrior 2.7's `pager.info` or `pager.report` set,
task pages by itself, and `-p` switches that off for once), `tw -A 42` attaches a file to task 42 (it needs
`ranger`), and `Tab` completes commands in bash, zsh and fish. `tw -h` has the rest.

---

## Everything you can install

<!-- extensions: written by make-awesome.py --index from registry.d/*.meta; edit those, not this list -->

### Hooks

- [agenda-edate](https://github.com/linuxcaffe/tw-agenda-hook) v1.2.0 — Adds an "effective date" taken from due, scheduled, wait and until, and agenda reports that sort by it
- [alarms](https://github.com/linuxcaffe/tw-alarms-hook) v0.2.1 — Rings when a task's alarm: says so, on a desktop or an Android phone
- [auto](https://github.com/linuxcaffe/tw-auto-hook) v0.1.0 — Fills an attribute of a new task (an area, a project) from rules on its tags, project and description
- [daily-email](https://github.com/linuxcaffe/tw-daily-email) v0.1.1 — Send a daily Taskwarrior report by email via msmtp and systemd timer
- [gamify](https://github.com/linuxcaffe/tw-gamify-hook) v0.2.0 — Scores what you do and what you ignore, with points, ranks and prizes
- [gittw](https://github.com/linuxcaffe/gittw) v0.16.1 — Syncs your whole ~/.task (tasks, config, hooks, scripts, themes) between stations through git, merging tasks by UUID and field
- [hledger-add](https://github.com/linuxcaffe/tw-hledger-add-hook) v0.1.5 — Runs hledger add when a +txn or +acct task (or one starting "pay" or "buy") is done, pre-filled from the task, and annotates the task with the entry
- [nb-plugins](https://github.com/linuxcaffe/nb-plugins) v1.3.1 — Plugins for nb: cal (a calendar), grep, send, and tw (task notes, nb tw); installs them into nb
- [nbnotes](https://github.com/linuxcaffe/tw-nbnotes-hook) v1.1.2 — Task notes in nb: a bare nb: annotation gets the task its own note, made at once, and a linked note keeps the task's status
- [need-priority](https://github.com/linuxcaffe/tw-need_priority-hook) v0.7.2 — Replaces pri:H/M/L with pri:1-6, after Maslow's hierarchy of needs, with filters to match
- [recurrence-overhaul](https://github.com/linuxcaffe/tw-recurrence_overhaul-hook) v3.3.2 — Replaces Taskwarrior's recurrence with periodic and chained recurrences that carry due, scheduled, wait and until
- [smart-nag](https://github.com/linuxcaffe/tw-smart-nag-hook) v1.4.0 — Shows nag messages built from conditions you configure
- [stop-started](https://github.com/linuxcaffe/tw-stop-started-hook) v1.1.0 — Stops other active tasks when a new one is started, so one task is active at a time
- [subtask](https://github.com/linuxcaffe/tw-subtask-hook) v1.2.8 — Turns "- [ ] ..." annotations into real dependent tasks when the parent starts, and ticks them off as the subtasks finish
- [time-defaults](https://github.com/linuxcaffe/tw-time-defaults-hook) v1.0.3 — Gives date-only due, scheduled, wait and until values a default time of day
- [timelog](https://github.com/linuxcaffe/tw-timelog-hook) v2.2.3 — Records task start and stop times in an hledger timeclock file
- [tod-filter](https://github.com/linuxcaffe/tod-filter) v0.1.3 — Defines blocks of the day and switches filters to hide non-actionable tasks
- [tw2ical](https://github.com/linuxcaffe/tw-ical-hook) v0.2.0 — Export Taskwarrior tasks to VTODO .ics files for CalDAV/khal/Radicale
- [tw2nb](https://github.com/linuxcaffe/tw2nb) v1.5.3 — Archives finished, logged and deleted tasks to nb, with a running daily journal; a task's own note (nbnotes) is its archive
- [wikitags](https://github.com/linuxcaffe/tw-wikitags-hook) v1.3.0 — Lets you write :tags: inline in the description when adding a task, the same as +tags, or as emoji of your choice; moji finds an emoji by name

### Wrappers

- [annn](https://github.com/linuxcaffe/annnotate) v0.8.1 — Opens a task's annotations in your editor: add, list, label or remove them with short commands
- [clog](https://github.com/linuxcaffe/clog) v1.5.1 — Colors the words that matter in Taskwarrior reports, on top of your theme, by regex rules per report; and log files (tail -f x.log | clog)
- [dash](https://github.com/linuxcaffe/tw-dash) v0.2.3 — Your tasks at a glance in the terminal: the most pressing one, totals, what's due, your own panels
- [deps-mgmt](https://github.com/linuxcaffe/tw-deps-mgmt-hook) v0.3.1 — Manages finishing and deleting tasks that have dependencies, and shows dependency trees
- [events](https://github.com/linuxcaffe/tw-events) v0.4.1 — Puts the calendar's non-task entries into Taskwarrior as holidays: public holidays, moon phases, seasons, clock changes and your own events
- [fzf](https://github.com/linuxcaffe/tw-fzf) v0.1.1 — Find a task as you type, and act on it (tw fzf garden, tw +work fzf); needs fzf
- [geo](https://github.com/linuxcaffe/tw-geo) v0.2.0 — Tags get places, and a context hides what you can't do from here (tw geo pin @shop, tw @+ geo)
- [mobilize](https://github.com/linuxcaffe/tw-mobilize) v0.12.1 — Sets up a station (an Android phone in Termux, or Linux) from your gittw repo, with tw-web, m-sync and task notes
- [taskopen](https://github.com/linuxcaffe/taskopen) v2.2.0 — Acts on a task's annotations (tw 42 open): opens links and files, shows nb notes and hledger transactions, or runs a rule of your own
- [tw-tweak](https://github.com/linuxcaffe/tw-tweak) v1.14.0 — Adjust Taskwarrior from the terminal: tabs for urgency, color themes, hooks, reports, contexts, UDAs and aliases, with a live preview

### Scripts

- [gtk](https://github.com/linuxcaffe/tw-gtk) v1.2.2 — GTK GUI library and extensions for Taskwarrior, powered by YAD
- [matrix-taskbot](https://github.com/linuxcaffe/tw-matrix-bot) v0.2.0 — Matrix bot for Taskwarrior: query and add tasks from any Matrix client
- [powerline-taskwarrior](https://github.com/linuxcaffe/powerline-taskwarrior) v2.0.2 — Powerline segments for Taskwarrior: context, active task, next task, pending count
- [resched](https://github.com/linuxcaffe/tw-sched-sh) v1.0.0 — Review and update stale-dated tasks
- [sanity-check](https://github.com/linuxcaffe/tw-sanity-check) v0.6.3 — Finds and fixes common Taskwarrior problems (overdue tasks, stale dependencies, date conflicts), a key per fix, or edit the task
- [t](https://github.com/linuxcaffe/t) v1.4.0 — A command-line time log: clock in and out, check status, and query periods in hledger timeclock files
- [taskwarrior](https://github.com/linuxcaffe/taskwarrior-2.6) v2.6.5-1 — Installs or updates Taskwarrior 2.6.5: the task2 deb on Termux, or a build into ~/.local on Linux (no sudo); a 3.x is replaced only if you say yes
- [tw-tui](https://github.com/linuxcaffe/tw-tui) v25.4-tw26 — Terminal UI for Taskwarrior 2.6.x: a fork of taskwarrior-tui pinned to the last version for Taskwarrior 2
- [tw-vim](https://github.com/linuxcaffe/tw-vim) v2.0.0 — Taskwarrior in vim and neovim: reports as a grid, and colors for Taskwarrior's files
- [tw-web](https://github.com/linuxcaffe/tw-web) v2.3.0 — A web and phone app for Taskwarrior 2.6.2: List, Kanban, Agenda, Calendar and Dashboard, installable as a PWA, updated in place by tw -u
- [vit](https://github.com/linuxcaffe/vit) v1.4.19 — Full-screen terminal interface for Taskwarrior 2.6.x with Vim key bindings (VIT 1.x, Perl/Curses)

<!-- /extensions -->

---

## Help

- **A question, or something broke?** [Open an issue](https://github.com/linuxcaffe/awesome-taskwarrior/issues). "I got
  stuck at this step" is a good one.
- **Is it tested?** After every push: Taskwarrior [![tests](https://raw.githubusercontent.com/linuxcaffe/taskwarrior-2.x/badges/tests-2.6-dev.svg)](https://github.com/linuxcaffe/taskwarrior-2.x/actions/workflows/tests.yaml?query=branch%3A2.6-dev) &nbsp; tw [![tests](https://raw.githubusercontent.com/linuxcaffe/awesome-taskwarrior/badges/tests-main.svg)](https://github.com/linuxcaffe/awesome-taskwarrior/actions/workflows/tests.yml?query=branch%3Amain) &nbsp; gittw [![tests](https://raw.githubusercontent.com/linuxcaffe/gittw/badges/tests-main.svg)](https://github.com/linuxcaffe/gittw/actions/workflows/tests.yml?query=branch%3Amain) &nbsp; tw-web [![tests](https://raw.githubusercontent.com/linuxcaffe/tw-web/badges/tests-main.svg)](https://github.com/linuxcaffe/tw-web/actions/workflows/tests.yml?query=branch%3Amain) &nbsp; vit [![tests](https://raw.githubusercontent.com/linuxcaffe/vit/badges/tests-1.3.svg)](https://github.com/linuxcaffe/vit/actions/workflows/tests.yml?query=branch%3A1.3)
- **Want to make a part of your own**, or know how it works? [DEVELOPERS.md](DEVELOPERS.md), then
  [CONTRIBUTING.md](CONTRIBUTING.md).

License: MIT

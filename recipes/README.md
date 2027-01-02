# The Kitchen

**Recipes for [Taskwarrior](https://github.com/linuxcaffe/taskwarrior-2.x): pick one, and a whole setup is on the table.**

```bash
tw --recipe                      # the menu
tw --recipe garden --dry-run     # what's in it
tw --recipe garden               # cook it
```

A recipe is a small text file. It can bring apps, settings and ready-made tasks. `tw` shows you what it will do and asks
before it does it. What you already have is left alone, and your own settings win over a recipe's.

No `tw` yet? One line [installs it](../README.md#install). New here? `tutor` teaches you Taskwarrior in a week, and `sample` is for looking around.

## Try it

`sample` brings a dozen invented tasks. Theirs are the same codes for everyone, so you can type this as it stands:

```bash
tw --recipe sample
task 4b9bc1fe info                          # go camping, and what has to happen first
task 5a62d359 done                          # the campsite is booked
task blocked                                # what still waits
task add Wash the tent due:4b9bc1fe.due+2d  # two days after you're back
task +pack +sample delete                   # all gone again; your own tasks stay
```

## The menu

**Ready-made tasks**

| Recipe | What you get |
|---|---|
| [`tutor`](tutor.recipe) | Learn Taskwarrior in a week, by doing: small lessons, one at a time. `task tutor` shows the next one |
| [`sample`](sample.recipe) | A dozen invented tasks to play with. `task +sample delete` takes them away again |
| [`garden`](garden.recipe) | Plant a garden this year. It asks for your last frost, and works out when to order, sow and plant. A late frost? The tasks can move along |

**A way of working,** one step at a time. They go together, so take as many as you like:

| Recipe | For |
|---|---|
| [`start`](start.recipe) | Taskwarrior itself, and one place to adjust it. The others bring it along |
| [`capture`](capture.recipe) | Out of your head, fast. `task inbox` shows what still needs sorting |
| [`clarify`](clarify.recipe) | What is it, and what's the next action? |
| [`organize`](organize.recipe) | Everything where and when it belongs |
| [`reflect`](reflect.recipe) | The weekly review |
| [`engage`](engage.recipe) | Choose, and do |
| [`reference`](reference.recipe) | What you keep, but don't do |

**A place to work**

| Recipe | For |
|---|---|
| [`views`](views.recipe) | See it your way: terminal, browser, color |
| [`phone`](phone.recipe) | Android, with Termux: small screen, one thumb, out and about |
| [`everywhere`](everywhere.recipe) | The same tasks on all your machines |
| [`nb`](nb.recipe) | Notes that go with your tasks (needs [nb](https://github.com/xwmx/nb)) |
| [`hledger`](hledger.recipe) | Time and money in plain text (needs [hledger](https://hledger.org)) |
| [`everything`](everything.recipe) | The whole fleet, to look around in |

Would you rather pick by subject? `tw -I +focus` installs every app with that tag, and `tw --tags` lists the tags.

## Cook your own

Put this in a file called `move.recipe`:

```
# Move house: what to do when, counted from the day
ask move: When do you move?

[boxes]   Collect boxes   due: move - 4wk   tags: shop
    The supermarket gives them away in the morning
[pack]    Pack what you don't use every day   due: move - 2wk   after: boxes
[address] Change your address   due: move - 1wk   priority: H
    Bank, post office, work
[keys]    Hand in the old keys   due: move + 1d   after: pack
```

Then:

```bash
tw --recipe ./move.recipe --dry-run
tw --recipe ./move.recipe
```

What can go in one:

| Line | What it does |
|---|---|
| `# Move house: ...` | The first line says what it's for |
| `use capture` | Takes in another recipe, all of it |
| `app wikitags` | Installs an app (`tw -l` lists them) |
| `report.inbox.filter=...` | Any other setting, as in your `.taskrc` |
| `ask move: When do you move?` | One question, answered with a date |
| `[boxes] Collect boxes` | A task. The name in brackets is how the recipe knows it |
| an indented line under a task | A note, added as an annotation |
| `ask move: When do you move?  event: Moving day` | The same, and with [tw-events](https://github.com/linuxcaffe/tw-events) the date is kept in your calendar, every year. The tasks hang on it: when it changes, they can move along |
| `due: move - 4wk` | A date counted from the answer, or from `today`. Also `wait:` and `scheduled:` |
| `after: boxes` | Waits until that task is done. `after: about` waits for the first one, which `tw` writes: how these tasks work |
| `tags: shop`  `priority: H`  `project: home` | As you'd expect. Without a project it gets the recipe's name, and its tasks always have that as a tag |
| `{boxes}` in a note | That task's UUID, and `{this}` its own. The first 8 characters, which work wherever an ID does: `Done? task {this} done` |
| `# once` | Its tasks have the same UUIDs every year: for what you do once, or what a page refers to. Without it, each year has a set of its own |
| `# next: organize, views` | A last task, which waits until all the others are done and suggests these recipes |
| `# also: gamify` | Worth a look: named, but not installed |
| `# needs: 2.7: ...` | Tells people with an older Taskwarrior what won't work |

Good to know:

- **The first task explains the others.** `tw` adds it to every recipe: how to see only these tasks, and how to be rid of them.
- **A last task, if you like,** with `# next:`. It comes up when the rest is done: what you might like now, and how to clean up.
  Good for what you finish (a move, a garden, a course), not for what you throw away (`sample`).
- **Names:** call the recipe what it is (`garden`), and its project what it's about, where you'd file it yourself. Something to
  learn goes under `learn.`: `project: learn.task`.
- **Only text.** `tw` never runs anything written in a recipe's tasks or notes. Apps come from
  [the registry](../README.md#everything-you-can-install) and nowhere else. Still, read a stranger's recipe before you use
  it: a setting can change how your Taskwarrior behaves.
- **Run it twice and nothing doubles.** It offers only what you don't have. Once all its tasks are finished or deleted, you
  can have a new set: next year's garden.
- **Changed your mind?** `task +pack +move delete` removes its tasks. `tw -r APP` removes an app, and its settings are in a
  part of their own in `~/.task/config/recipes.rc`.
- **No questions, please:** `tw -y --recipe sample`. More in `tw --help recipe`.

## Show what's possible

A recipe is also a good place to come across something new. A few that fit in well:

- **`after:`** shows what it is to wait for another task: `task blocked` has those that wait, `task blocking` what they wait for.
- **A note can do something.** A web address, a file (`file: ~/garden/beds.png`) or a note in nb (`nb: garden:beds.md`) opens with
  `tw ID open`, once [taskopen](https://github.com/linuxcaffe/taskopen) is there. `tw ID open any` shows all you can do with it.
- **A date can lean on another date.** `task 12 modify wait:due-2wk` counts from the task's own due, `task add Mulch due:12.due+3wk`
  from task 12's, and `task calc '12.due - 9.due'` says how long there is between two. Worked out once, when you type it; a date
  that should keep following a day is an [event](https://github.com/linuxcaffe/tw-events): `event:last_frost+3w`.
- **`wait:`** keeps a task out of sight until its day, and `scheduled:` says when to start.
- **A note can say what to type next,** right where it's useful: `To be rid of these: task +sample delete`.

## Share yours

Made one that others could use? [Open an issue](https://github.com/linuxcaffe/awesome-taskwarrior/issues) with the recipe in
it, or send a pull request that adds it here. Write it for anyone: invented or general tasks, never a copy of your own list.

Recipes need Taskwarrior 2.6 or later, not 3. If you have 3, `tw` notices, and offers to try this beside it in a folder of
its own.

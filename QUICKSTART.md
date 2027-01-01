# awesome-taskwarrior Quick Start

## Installation

One command:
```bash
curl -fsSL https://raw.githubusercontent.com/linuxcaffe/awesome-taskwarrior/main/install.sh | bash
```

Then, if you don't have Taskwarrior 2.6.2: `tw -I taskwarrior` (Termux or Linux). The web UI: `tw -I tw-web`.

Or manually:
```bash
mkdir -p ~/.task/scripts ~/.task/docs ~/.task/config
curl -fsSL https://raw.githubusercontent.com/linuxcaffe/awesome-taskwarrior/main/tw -o ~/.task/scripts/tw
chmod +x ~/.task/scripts/tw
echo 'export PATH="$HOME/.task/scripts:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

## Basic Commands

```bash
# See what's available
tw --list

# Install an extension
tw --install recurrence-overhaul

# See what you've installed
tw --list

# Get details about an extension
tw --info recurrence-overhaul

# Update an extension
tw --update recurrence-overhaul

# Remove an extension
tw --remove recurrence-overhaul

# Update tw itself
tw --update tw

# Check versions
tw --version

# Debug mode (troubleshooting)
tw --debug --list                    # Basic debug
tw --debug=2 --install recurrence-overhaul # Detailed debug
tw --debug=3 task next               # Full debug + taskwarrior hooks
```

## Your First Extension: recurrence-overhaul

```bash
# Install it
tw --install recurrence-overhaul

# Test it with a periodic task
task add "Take vitamins" r:1d due:tomorrow ty:p

# Test it with a chained task
task add "Exercise" r:3d due:today ty:c

# View your recurring templates
task rtemplates

# Read the docs
less ~/.task/docs/recurrence_README.md
```

## File Locations

Everything is in `~/.task/`:

```
~/.task/
├── config/
│   ├── .tw_manifest        # What's installed
│   └── *.rc                # Extension configs
├── scripts/
│   └── tw                  # Package manager
├── hooks/
│   └── *.py                # Hook scripts
└── docs/
    └── *_README.md         # Documentation
```

## Updating

Update any extension:
```bash
tw --update recurrence-overhaul
```

Update tw itself (before 2.25.0, run the installer again instead):
```bash
tw --update tw
```

## Getting Help

```bash
tw --help              # tw.py help
tw help                # Taskwarrior help
tw --info <app>        # Extension details
less ~/.task/docs/*    # Read docs
```

## Uninstalling

Remove an extension:
```bash
tw --remove recurrence-overhaul
```

Remove tw.py entirely:
```bash
rm ~/.task/scripts/tw ~/.task/config/.tw_manifest
# Remove PATH addition from ~/.bashrc if desired
```

## Tips

- `tw --list` shows installed (✓) and available (○) extensions
- Each extension has docs in `~/.task/docs/`
- The manifest tracks what's installed
- `tw` passes through to `task` for normal taskwarrior commands
  - `tw add "Buy milk"` = `task add "Buy milk"`
  - `tw list` would list installed apps (use `task list` for tasks)

## Troubleshooting

**"tw: command not found"**
```bash
echo 'export PATH="$HOME/.task/scripts:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

**Colors not showing**
Your terminal might not support ANSI colors, but functionality works the same.

**Extension won't install**
Check if it's available:
```bash
tw --list
```

Try with debug to see what's happening:
```bash
tw --debug=2 --install app-name
```

Check debug logs:
```bash
ls -la ~/.task/logs/debug/
cat ~/.task/logs/debug/tw_debug_*.log
cat ~/.task/logs/debug/app-name_debug_*.log
```

Try dry-run to see what would happen:
```bash
tw --dry-run --install app-name
```

**No network, or not published yet**

Install from a folder of git clones instead of GitHub (`tw --help from`):
```bash
tw --from ~/dev --install app-name
```

**Several apps at once**

A recipe is a text file of apps and settings (`tw --help recipe`):
```bash
tw --recipe ./mine.recipe --dry-run
tw --recipe ./mine.recipe
```

**Start fresh**
```bash
rm -rf ~/.task/scripts/tw ~/.task/config/.tw_manifest
curl -fsSL https://raw.githubusercontent.com/linuxcaffe/awesome-taskwarrior/main/install.sh | bash
```

## Debug Mode

When things aren't working as expected, use debug mode:

```bash
# Level 1: See basic operations
tw --debug --list

# Level 2: See detailed operations and file downloads
tw --debug=2 --install recurrence-overhaul

# Level 3: See everything including taskwarrior hook debugging
tw --debug=3 task add "Test task"
```

**Debug output goes to:**
- Screen (stderr, color-coded blue)
- Log file: `~/.task/logs/debug/tw_debug_TIMESTAMP.log`
- Extension logs: `~/.task/logs/debug/APPNAME_debug_TIMESTAMP.log`

**Check logs:**
```bash
# List debug sessions
ls -la ~/.task/logs/debug/

# View latest tw.py log
tail -f ~/.task/logs/debug/tw_debug_*.log

# View latest extension log
tail -f ~/.task/logs/debug/*_debug_*.log
```

## Next Steps

- Browse extensions: `tw --list`
- Read extension docs in `~/.task/docs/`
- Check GitHub: https://github.com/linuxcaffe/awesome-taskwarrior
- Create your own extension and submit it!

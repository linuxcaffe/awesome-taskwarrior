#!/usr/bin/env python3
"""
make-awesome.py - Complete development-to-deployment pipeline for awesome-taskwarrior

This tool provides a full workflow from development through deployment:
- --libs:     Refresh the copies of lib/*.py that hooks carry (tw_auto.py)
- --debug:    Enhance with debug infrastructure (tw --debug=2 compatible)
- --testing:  Run the tests in test/ and tests/ (scripts test-*.py|sh, pytest test_*.py)
- --timing:   Inject TW_TIMING timing block (tw --timing compatible)
- --stdhelp:  Standardise help output [STUB]
- --meta:     Generate .meta registry entry only
- --install:  Generate .install (and .meta if run standalone)
- --push:     Git commit/push + registry update
- --index:    Regenerate registry.d/index.json (fleet mode)

Pipeline order: libs → debug → testing → timing → stdhelp → meta → install → push

Single command: make-awesome.py "commit message"  — runs full pipeline
                (a failing test stops it before anything is published; --skip-tests goes on without them)
Flag combo:     make-awesome.py --meta --push "msg"  — runs selected stages in order

Version: 4.29.0
"""

import ast
import sys
import os
import re
import argparse
import subprocess
import hashlib
import importlib.util
from pathlib import Path
from datetime import datetime
from typing import List, Tuple, Dict, Optional

VERSION = "4.29.0"

# Mode detection
# Fleet mode  — running from the awesome-taskwarrior dir (where awesome.rc lives)
# Project mode — running from any other project directory
SCRIPT_DIR     = Path(__file__).resolve().parent
IS_FLEET_MODE  = Path.cwd() == SCRIPT_DIR
FLEET_PRE_PUSH = SCRIPT_DIR / 'lib' / 'fleet-pre-push'   # anti-drift guard B (4.22.0)

# ANSI color codes
class Colors:
    RED = '\033[0;31m'
    GREEN = '\033[0;32m'
    YELLOW = '\033[1;33m'
    BLUE = '\033[0;34m'
    NC = '\033[0m'

def msg(text):
    print(f"{Colors.BLUE}[make]{Colors.NC} {text}")

def success(text):
    print(f"{Colors.GREEN}[make] [OK]{Colors.NC} {text}")

def error(text):
    print(f"{Colors.RED}[make] [FAIL]{Colors.NC} {text}", file=sys.stderr)

def warn(text):
    print(f"{Colors.YELLOW}[make] [WARN]{Colors.NC} {text}")

def write_atomic(path, lines):
    """Write lines to path atomically: write temp file then rename.
    Prevents partial-write corruption if the process is killed mid-write.
    """
    import tempfile
    dir_ = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=dir_, prefix='.awesome.rc.tmp')
    try:
        with os.fdopen(fd, 'w') as f:
            f.writelines(lines)
        os.rename(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ============================================================================
# DEBUG Enhancement (Smart pattern-aware enhancement from v3.0.0)
# ============================================================================

class DebugPattern:
    """Represents detected debug patterns in existing code"""
    def __init__(self):
        self.has_debug_var = False
        self.debug_var_name = None
        self.debug_var_value = None
        self.has_debug_function = False
        self.debug_function_name = None
        self.has_tw_debug_check = False
        self.path_constants = []


class PythonFileAnalyzer:
    """Analyzes Python files to detect existing patterns"""
    
    @staticmethod
    def analyze(filepath: str) -> DebugPattern:
        """Analyze a Python file for existing debug patterns"""
        pattern = DebugPattern()
        
        with open(filepath, 'r') as f:
            content = f.read()
            lines = content.split('\n')
        
        # Detect debug variables
        debug_var_patterns = [
            r'^\s*DEBUG\s*=\s*(\d+)',
            r'^\s*DEBUG_MODE\s*=\s*(\d+)',
            r'^\s*debug\s*=\s*(\d+)',
        ]
        
        for line in lines:
            for pattern_str in debug_var_patterns:
                match = re.match(pattern_str, line)
                if match:
                    pattern.has_debug_var = True
                    var_match = re.match(r'^\s*(\w+)\s*=', line)
                    if var_match:
                        pattern.debug_var_name = var_match.group(1)
                        pattern.debug_var_value = match.group(1)
                    break
        
        # Detect debug functions
        debug_func_patterns = [
            r'^\s*def\s+(debug_print|debug_log|log_debug|print_debug)\s*\(',
        ]
        
        for line in lines:
            for pattern_str in debug_func_patterns:
                match = re.match(pattern_str, line)
                if match:
                    pattern.has_debug_function = True
                    pattern.debug_function_name = match.group(1)
                    break
        
        # Detect TW_DEBUG
        if 'TW_DEBUG' in content:
            pattern.has_tw_debug_check = True
        
        # Detect path constants
        path_patterns = [
            r'^\s*([A-Z_]+(?:DIR|PATH|FILE))\s*=\s*(.+)$',
        ]
        
        for line in lines:
            for pattern_str in path_patterns:
                match = re.match(pattern_str, line)
                if match:
                    const_name = match.group(1)
                    const_value = match.group(2).strip()
                    pattern.path_constants.append((const_name, const_value))
        
        return pattern


class PythonFileParser:
    """Parses Python file structure"""
    
    @staticmethod
    def parse(filepath: str) -> Dict[str, any]:
        """Parse Python file into structural components"""
        with open(filepath, 'r') as f:
            lines = f.readlines()
        
        result = {
            'shebang': None,
            'docstring': [],
            'imports': [],
            'rest': [],
            'all_lines': lines,
        }
        
        idx = 0
        
        # Extract shebang
        if lines and lines[0].startswith('#!'):
            result['shebang'] = lines[0]
            idx = 1
        
        # Skip blank lines
        while idx < len(lines) and lines[idx].strip() == '':
            idx += 1
        
        # Extract docstring
        if idx < len(lines) and lines[idx].strip().startswith('"""'):
            result['docstring'].append(lines[idx])
            idx += 1
            
            # Multi-line docstring
            if not lines[idx - 1].strip().endswith('"""') or lines[idx - 1].strip().count('"""') == 1:
                while idx < len(lines):
                    result['docstring'].append(lines[idx])
                    if '"""' in lines[idx]:
                        idx += 1
                        break
                    idx += 1
        
        # Skip blank lines
        while idx < len(lines) and lines[idx].strip() == '':
            idx += 1
        
        # Extract imports
        while idx < len(lines):
            line = lines[idx].strip()
            
            if line and not line.startswith('import ') and not line.startswith('from ') and not line.startswith('#'):
                break
            
            if line.startswith('import ') or line.startswith('from ') or line == '' or line.startswith('#'):
                result['imports'].append(lines[idx])
                idx += 1
            else:
                break
        
        # Rest
        result['rest'] = lines[idx:]
        
        return result


class DebugEnhancer:
    """Enhances Python files with debug infrastructure"""

    # The imports the debug block writes. Only these exact lines are dropped from the file's own:
    # `from datetime import datetime, timedelta` stays whole (4.16.1; dropping every
    # `from datetime ...` line broke recurrence-overhaul 3.1.0).
    BLOCK_IMPORTS = {'import os', 'import sys', 'from pathlib import Path', 'from datetime import datetime'}
    
    @staticmethod
    def enhance_existing_debug(pattern: DebugPattern, parsed: Dict) -> List[str]:
        """Enhance existing debug code"""
        enhanced = []
        
        # Shebang and docstring
        if parsed['shebang']:
            enhanced.append(parsed['shebang'])
        
        for line in parsed['docstring']:
            enhanced.append(line)
        
        enhanced.append('\n')
        enhanced.append('# ============================================================================\n')
        enhanced.append('# DEBUG ENHANCED VERSION - Auto-generated by make-awesome.py\n')
        enhanced.append('# ============================================================================\n')
        enhanced.append('\n')
        
        # Add imports together
        enhanced.append('import os\n')
        enhanced.append('import sys\n')
        enhanced.append('from pathlib import Path\n')
        enhanced.append('from datetime import datetime\n')
        
        # Add original imports (skip duplicates)
        for line in parsed['imports']:
            if line.strip() and line.strip() not in DebugEnhancer.BLOCK_IMPORTS:
                enhanced.append(line)
        
        enhanced.append('\n')
        
        # Add TW_DEBUG support
        enhanced.append('# ============================================================================\n')
        enhanced.append('# Enhanced Debug Infrastructure\n')
        enhanced.append('# ============================================================================\n')
        enhanced.append('\n')
        
        if not pattern.has_tw_debug_check:
            enhanced.append('# Check if running under tw --debug\n')
            enhanced.append("tw_debug_level = os.environ.get('TW_DEBUG', '0')\n")
            enhanced.append('try:\n')
            enhanced.append('    tw_debug_level = int(tw_debug_level)\n')
            enhanced.append('except ValueError:\n')
            enhanced.append('    tw_debug_level = 0\n')
            enhanced.append('\n')
        
        # Add log directory detection
        enhanced.append('# Determine log directory\n')
        enhanced.append('def get_log_dir():\n')
        enhanced.append('    """Log dir respects TW_TASK_DIR for dev/test isolation."""\n')
        enhanced.append("    import os as _os\n")
        enhanced.append("    task_dir = Path(_os.environ.get('TW_TASK_DIR', str(Path.home() / '.task')))\n")
        enhanced.append("    log_dir = task_dir / 'logs' / 'debug'\n")
        enhanced.append('    log_dir.mkdir(parents=True, exist_ok=True)\n')
        enhanced.append('    return log_dir\n')
        enhanced.append('\n')
        
        # Original code
        enhanced.append('# ============================================================================\n')
        enhanced.append('# Original Code with Debug Enhancements\n')
        enhanced.append('# ============================================================================\n')
        enhanced.append('\n')
        
        for line in parsed['rest']:
            enhanced.append(line)
        
        # Add wrapper
        if pattern.has_debug_function:
            enhanced.append('\n')
            enhanced.append('# ============================================================================\n')
            enhanced.append('# Enhanced Debug Logging Wrapper\n')
            enhanced.append('# ============================================================================\n')
            enhanced.append('\n')
            enhanced.append(f'_original_{pattern.debug_function_name} = {pattern.debug_function_name}\n')
            enhanced.append('\n')
            enhanced.append(f'if {pattern.debug_var_name} or tw_debug_level >= 2:\n')
            enhanced.append('    DEBUG_LOG_DIR = get_log_dir()\n')
            enhanced.append('    DEBUG_SESSION_ID = datetime.now().strftime("%Y%m%d_%H%M%S")\n')
            enhanced.append('    try:\n')
            enhanced.append('        script_name = Path(__file__).stem\n')
            enhanced.append('    except:\n')
            enhanced.append('        script_name = Path(sys.argv[0]).stem if sys.argv else "script"\n')
            enhanced.append('    DEBUG_LOG_FILE = DEBUG_LOG_DIR / f"{script_name}_debug_{DEBUG_SESSION_ID}.log"\n')
            enhanced.append('    \n')
            enhanced.append(f'    def {pattern.debug_function_name}(msg):\n')
            enhanced.append('        """Enhanced debug with file logging"""\n')
            enhanced.append(f'        if {pattern.debug_var_name} or tw_debug_level >= 2:\n')
            enhanced.append('            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]\n')
            enhanced.append('            log_line = f"{timestamp} [DEBUG] {msg}\\n"\n')
            enhanced.append('            with open(DEBUG_LOG_FILE, "a") as f:\n')
            enhanced.append('                f.write(log_line)\n')
            enhanced.append(f'            _original_{pattern.debug_function_name}(msg)\n')
            enhanced.append('    \n')
            enhanced.append('    with open(DEBUG_LOG_FILE, "w") as f:\n')
            enhanced.append('        f.write("=" * 70 + "\\n")\n')
            enhanced.append('        f.write(f"Debug Session - {datetime.now().strftime(\'%Y-%m-%d %H:%M:%S\')}\\n")\n')
            enhanced.append('        f.write(f"Script: {script_name}\\n")\n')
            enhanced.append(f'        f.write(f"{pattern.debug_var_name}: {{{pattern.debug_var_name}}}\\n")\n')
            enhanced.append('        f.write(f"TW_DEBUG Level: {tw_debug_level}\\n")\n')
            enhanced.append('        f.write(f"Session ID: {DEBUG_SESSION_ID}\\n")\n')
            enhanced.append('        f.write("=" * 70 + "\\n\\n")\n')
            enhanced.append('    \n')
            enhanced.append(f'    {pattern.debug_function_name}("Debug logging initialized")\n')
        
        return enhanced
    
    @staticmethod
    def add_new_debug(parsed: Dict) -> List[str]:
        """Add new debug infrastructure"""
        enhanced = []
        
        if parsed['shebang']:
            enhanced.append(parsed['shebang'])
        
        for line in parsed['docstring']:
            enhanced.append(line)
        
        enhanced.append('\n')
        enhanced.append('# ============================================================================\n')
        enhanced.append('# DEBUG VERSION - Auto-generated by make-awesome.py\n')
        enhanced.append('# ============================================================================\n')
        enhanced.append('\n')
        
        # Imports
        enhanced.append('import os\n')
        enhanced.append('import sys\n')
        enhanced.append('from pathlib import Path\n')
        enhanced.append('from datetime import datetime\n')
        
        for line in parsed['imports']:
            if line.strip() and line.strip() not in DebugEnhancer.BLOCK_IMPORTS:
                enhanced.append(line)
        
        enhanced.append('\n')
        enhanced.append('# Debug configuration (default 0, triggered by tw --debug=2)\n')
        enhanced.append('DEBUG_MODE = 0\n')
        enhanced.append('\n')
        enhanced.append("tw_debug_level = os.environ.get('TW_DEBUG', '0')\n")
        enhanced.append('try:\n')
        enhanced.append('    tw_debug_level = int(tw_debug_level)\n')
        enhanced.append('except ValueError:\n')
        enhanced.append('    tw_debug_level = 0\n')
        enhanced.append('\n')
        enhanced.append('debug_active = DEBUG_MODE == 1 or tw_debug_level >= 2\n')
        enhanced.append('\n')
        enhanced.append('def get_log_dir():\n')
        enhanced.append('    """Log dir respects TW_TASK_DIR for dev/test isolation."""\n')
        enhanced.append("    import os as _os\n")
        enhanced.append("    task_dir = Path(_os.environ.get('TW_TASK_DIR', str(Path.home() / '.task')))\n")
        enhanced.append("    log_dir = task_dir / 'logs' / 'debug'\n")
        enhanced.append('    log_dir.mkdir(parents=True, exist_ok=True)\n')
        enhanced.append('    return log_dir\n')
        enhanced.append('\n')
        enhanced.append('if debug_active:\n')
        enhanced.append('    DEBUG_LOG_DIR = get_log_dir()\n')
        enhanced.append('    DEBUG_SESSION_ID = datetime.now().strftime("%Y%m%d_%H%M%S")\n')
        enhanced.append('    try:\n')
        enhanced.append('        script_name = Path(__file__).stem\n')
        enhanced.append('    except:\n')
        enhanced.append('        script_name = Path(sys.argv[0]).stem if sys.argv else "script"\n')
        enhanced.append('    DEBUG_LOG_FILE = DEBUG_LOG_DIR / f"{script_name}_debug_{DEBUG_SESSION_ID}.log"\n')
        enhanced.append('    \n')
        enhanced.append('    def debug_log(message, level=1):\n')
        enhanced.append('        if debug_active and tw_debug_level >= level:\n')
        enhanced.append('            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]\n')
        enhanced.append('            log_line = f"{timestamp} [DEBUG-{level}] {message}\\n"\n')
        enhanced.append('            with open(DEBUG_LOG_FILE, "a") as f:\n')
        enhanced.append('                f.write(log_line)\n')
        enhanced.append('            print(f"\\033[34m[DEBUG-{level}]\\033[0m {message}", file=sys.stderr)\n')
        enhanced.append('    \n')
        enhanced.append('    with open(DEBUG_LOG_FILE, "w") as f:\n')
        enhanced.append('        f.write("=" * 70 + "\\n")\n')
        enhanced.append('        f.write(f"Debug Session - {datetime.now().strftime(\'%Y-%m-%d %H:%M:%S\')}\\n")\n')
        enhanced.append('        f.write(f"Script: {script_name}\\n")\n')
        enhanced.append('        f.write(f"TW_DEBUG Level: {tw_debug_level}\\n")\n')
        enhanced.append('        f.write("=" * 70 + "\\n\\n")\n')
        enhanced.append('    debug_log(f"Debug logging initialized: {DEBUG_LOG_FILE}", 1)\n')
        enhanced.append('else:\n')
        enhanced.append('    def debug_log(message, level=1):\n')
        enhanced.append('        pass\n')
        enhanced.append('\n')
        enhanced.append('# ============================================================================\n')
        enhanced.append('# Original Code\n')
        enhanced.append('# ============================================================================\n')
        enhanced.append('\n')
        
        for line in parsed['rest']:
            enhanced.append(line)
        
        return enhanced


_DEBUG_NAMES = {'Path':     ('from pathlib import Path', r'(?<![\w.])Path(?=[.(])'),
                'datetime': ('from datetime import datetime', r'(?<![\w.])datetime(?=\.now\b)')}


def _debug_block_nodes(tree) -> list:
    """The debug block's own code: get_log_dir() and the `if` that opens the log file."""
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == 'get_log_dir':
            nodes.append(node)
        elif isinstance(node, ast.If) and any(
                isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'DEBUG_LOG_DIR' for t in n.targets)
                for n in node.body):
            nodes.append(node)
    return nodes


def lighten_debug_block(text: str) -> str:
    """text with its debug block loading pathlib and datetime only while debugging (4.25.0).

    At the top of the file they doubled a small hook's start-up (13 -> 25 ms) on every task command.
    The block now imports them where it uses them, under names of its own, and the import at the top
    goes unless the file's own code counts on it. Reads the code, so the hand-edited blocks in the
    fleet do too. Text without a block, or already light, comes back as it was.
    """
    mark = text.find('Auto-generated by make-awesome')
    if mark < 0:
        return text
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text
    nodes = _debug_block_nodes(tree)
    if not nodes:
        return text
    lines = text.split('\n')
    first = text.count('\n', 0, mark) + 1
    inside = {id(n) for node in nodes for n in ast.walk(node)}
    header = {}
    for name, (line, _) in _DEBUG_NAMES.items():
        for n in tree.body:
            if (isinstance(n, ast.ImportFrom) and first < n.lineno < nodes[0].lineno
                    and lines[n.lineno - 1].strip() == line):
                header[name] = n.lineno
                break

    drop = set()
    for name, at in header.items():
        uses = [n.lineno for n in ast.walk(tree)
                if isinstance(n, ast.Name) and n.id == name and id(n) not in inside]
        own = [n.lineno for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) and n.lineno != at
               and any((a.asname or a.name) == name for a in n.names)]
        if not uses or (own and min(own) < min(uses)):
            drop.add(at)

    insert = {}
    for node in nodes:
        span = range(node.lineno, node.end_lineno + 1)
        needed = []
        for name, (line, pat) in _DEBUG_NAMES.items():
            if not any(re.search(pat, lines[i - 1]) for i in span):
                continue
            for i in span:
                if lines[i - 1].strip() == line:
                    drop.add(i)                   # its own late import, under the plain name
                lines[i - 1] = re.sub(pat, '_' + name, lines[i - 1])
            needed.append(f'{line} as _{name}')
        body = node.body
        doc = (isinstance(node, ast.FunctionDef) and len(body) > 1 and isinstance(body[0], ast.Expr)
               and isinstance(body[0].value, ast.Constant))
        at = body[1 if doc else 0]
        insert[at.lineno] = [' ' * at.col_offset + n for n in needed]

    out = []
    for i, line in enumerate(lines, 1):
        out += insert.get(i, [])
        if i not in drop:
            out.append(line)
    new = '\n'.join(out)
    try:
        ast.parse(new)
    except SyntaxError:
        return text
    return new


def process_python_file(filepath: str, dry_run: bool = False) -> bool:
    """Process a single Python file"""
    msg(f"Processing: {filepath}")

    if dry_run:
        msg(f"[dry-run] Would enhance: {filepath}")
        return True

    pattern = PythonFileAnalyzer.analyze(filepath)

    if pattern.has_debug_var:
        msg(f"  - Found: {pattern.debug_var_name} = {pattern.debug_var_value}")
    if pattern.has_debug_function:
        msg(f"  - Found: {pattern.debug_function_name}()")
    if pattern.path_constants:
        msg(f"  - Found {len(pattern.path_constants)} path constants (preserving)")

    parsed = PythonFileParser.parse(filepath)

    if pattern.has_debug_var or pattern.has_debug_function:
        msg("Enhancing existing debug...")
        enhanced_lines = DebugEnhancer.enhance_existing_debug(pattern, parsed)
    else:
        msg("Adding new debug...")
        enhanced_lines = DebugEnhancer.add_new_debug(parsed)
    enhanced = lighten_debug_block(''.join(enhanced_lines))
    
    # Backup original to .orig
    orig_path = Path(filepath).with_suffix(Path(filepath).suffix + '.orig')
    msg(f"Backing up to: {orig_path}")
    
    # Rename original to .orig
    Path(filepath).rename(orig_path)
    
    # Write enhanced version to original filename
    with open(filepath, 'w') as f:
        f.write(enhanced)
    
    # Copy executable permissions from .orig
    if os.access(orig_path, os.X_OK):
        os.chmod(filepath, os.stat(orig_path).st_mode)
    
    success(f"Enhanced: {filepath} (original saved as {orig_path.name})")
    return True


def find_python_files() -> List[str]:
    """Find Python files"""
    files = []
    
    for f in Path('.').glob('*.py'):
        if f.is_file() and f.name != 'make-awesome.py':
            files.append(str(f))
    
    for f in Path('.').iterdir():
        if not f.is_file() or f.suffix or f.name == 'make-awesome.py':
            continue
        if not os.access(f, os.X_OK):
            continue
        
        try:
            with open(f, 'r') as file:
                if 'python' in file.readline():
                    files.append(str(f))
        except:
            continue
    
    return files


def cmd_debug(args, add: bool = True) -> int:
    """Debug enhancement. add=False (debug = no in awesome.rc): no new blocks, but one that is
    already there still gets light."""
    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} --debug")
    msg("=" * 70)
    print()

    force    = args and hasattr(args, 'force')    and args.force
    dry_run  = args and hasattr(args, 'dry_run') and args.dry_run

    if dry_run:
        msg("[dry-run] No files will be modified")
        print()

    files = find_python_files()

    if not files:
        warn("No Python files found")
        return 0

    success(f"Found {len(files)} file(s)")
    if force:
        msg("--force enabled: will re-enhance all files")
    print()

    processed = 0
    skipped = 0
    for f in files:
        with open(f, 'r') as file:
            text = file.read()
        already_enhanced = 'Auto-generated by make-awesome' in text
        if not add and not already_enhanced:
            continue
        if (not force or not add) and already_enhanced:
            light = lighten_debug_block(text)
            if light != text:
                if dry_run:
                    msg(f"[dry-run] Would lighten the debug block: {f}")
                else:
                    with open(f, 'w') as file:            # in place: keeps its mode; git has the old one
                        file.write(light)
                    success(f"Debug block now loads only when debugging: {f}")
            elif dry_run:
                warn(f"[dry-run] Would skip (already enhanced): {f}")
            else:
                warn(f"Already enhanced: {f}")
            skipped += 1
            continue

        try:
            if process_python_file(f, dry_run=dry_run):
                processed += 1
            print()
        except Exception as e:
            error(f"Failed: {f}: {e}")
    
    if processed > 0:
        success(f"Processed {processed} file(s)")
    elif skipped > 0:
        success(f"All files already enhanced ({skipped} file(s))")
    
    if not add:
        return 0

    msg("Triggered by: tw --debug=2")
    print()
    
    # Success if we processed files OR all files were already enhanced
    return 0 if (processed > 0 or skipped > 0) else 1


# ============================================================================
# LIBS: the copies of lib/*.py that hooks carry
# ============================================================================

# A hook that uses a shared lib carries a copy of it between two marker lines, so it works alone and an
# update of the lib reaches it with the app's own release (4.27.0; CONVENTIONS section 13).
_LIB_BLOCK = re.compile(r'^# >>> (?P<lib>\w+\.py) >>>.*\n(?:.*\n)*?# <<< (?P=lib) <<<$', re.M)
_LIB_MARK = re.compile(r'^# (?:>>>|<<<) \w+\.py (?:>>>|<<<)', re.M)


def lib_body(name: str) -> str:
    """lib/<name> as a hook carries it: without its docstring. ValueError when there's no such lib."""
    path = SCRIPT_DIR / 'lib' / name
    if not path.is_file():
        raise ValueError(f"no {name} in {path.parent}")
    text = path.read_text()
    first = ast.parse(text).body[0]
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
        text = '\n'.join(text.split('\n')[first.end_lineno:])
    return text.strip('\n') + '\n'


def refresh_libs(text: str) -> str:
    """text with every lib copy in it as lib/ has it now. ValueError: an unknown lib, or a marker
    without its other half."""
    if len(_LIB_MARK.findall(text)) != 2 * len(_LIB_BLOCK.findall(text)):
        raise ValueError("a lib marker without its other half")
    return _LIB_BLOCK.sub(lambda m: (f"# >>> {m['lib']} >>> a copy: edit awesome-taskwarrior/lib/{m['lib']}, "
                                     f"then make-awesome.py --libs\n{lib_body(m['lib'])}# <<< {m['lib']} <<<"), text)


def stale_libs(path: Path = Path('.')) -> list:
    """[(file, its text with fresh copies or None, what's wrong)]: the files in path whose copy isn't lib/'s."""
    out = []
    for f in sorted(path.iterdir()):
        if not f.is_file() or f.suffix not in ('', '.py') or f.name == 'make-awesome.py':
            continue
        try:
            text = f.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        if not _LIB_MARK.search(text):
            continue
        try:
            new = refresh_libs(text)
        except ValueError as e:
            out.append((f, None, str(e)))
            continue
        if new != text:
            out.append((f, new, 'an old copy of a shared lib'))
    return out


def cmd_libs(args) -> int:
    """Refresh the lib copies in this app's files. --dry-run only names the old ones."""
    dry_run = getattr(args, 'dry_run', False)
    stale = stale_libs()
    for f, new, why in stale:
        if new is None:
            error(f"{f}: {why}")
        elif dry_run:
            warn(f"[dry-run] would refresh {f}: {why}")
        else:
            with open(f, 'w') as out:                    # in place: keeps its mode
                out.write(new)
            success(f"Lib copy refreshed: {f}")
    if not stale:
        msg("Libs: every copy is current (or there are none)")
    return 1 if any(new is None for _, new, _ in stale) else 0


# ============================================================================
# TIMING Enhancement
# ============================================================================

# The timing block injected into each hook.
# Placed after the shebang (and the module docstring) so _t0 is set before any imports,
# capturing full Python interpreter startup cost.
# Uses atexit so the report fires at natural script exit regardless of
# how the hook terminates.  All names are prefixed with _ to avoid
# colliding with any hook's own namespace.
_TIMING_BLOCK = '''\
import os as _os_timing, time as _time_module
if _os_timing.environ.get('TW_TIMING'):
    import atexit as _atexit
    _t0 = _time_module.perf_counter()

    def _report_timing(_f=__file__):
        elapsed = (_time_module.perf_counter() - _t0) * 1000
        import os.path as _osp
        print(f"[timing] {_osp.basename(_f)}: {elapsed:.1f}ms", file=__import__('sys').stderr)

    _atexit.register(_report_timing)

'''


def _find_shebang_line(lines: list) -> int:
    """Return index of the line immediately after the shebang.

    If no shebang is present, returns 0 (insert at very top).
    The timing block must be the first real code after #!/usr/bin/env python3
    so that _t0 is set before any other imports run.
    """
    if lines and lines[0].startswith('#!'):
        return 1
    return 0


def _timing_insert_index(lines: list) -> int:
    """Where the timing block goes: after the shebang and, when the module has one, its docstring.

    Above the docstring, the docstring stops being the module's first statement and __doc__ is
    None (`nag -h` crashed in smart-nag 1.3.1). Below it is still ahead of every import.
    """
    idx = _find_shebang_line(lines)
    try:
        body = ast.parse(''.join(lines)).body
    except SyntaxError:
        return idx
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        return max(idx, body[0].end_lineno)
    return idx


def _module_docstring(lines: list):
    try:
        return ast.get_docstring(ast.parse(''.join(lines)))
    except SyntaxError:
        return None


def _strip_timing_block(lines: list) -> list:
    """lines without the timing block. The block starts at a known marker line and ends at
    the first blank line that follows '_atexit.register'. We can't stop on the first blank
    because the block itself contains internal blank lines."""
    strip_markers = (
        'import os as _os_timing',        # new-style block start
        '# Timing support',                # old-style banner
        "if os.environ.get('TW_TIMING')",  # old-style (no banner)
    )
    new_lines = []
    skip = False
    seen_register = False
    for line in lines:
        if not skip and any(line.startswith(m) for m in strip_markers):
            skip = True
            seen_register = False
            continue
        if skip:
            if '_atexit.register' in line:
                seen_register = True
                continue
            if seen_register and line.strip() == '':
                # Trailing blank after register — done stripping
                skip = False
                seen_register = False
            continue
        new_lines.append(line)
    return new_lines


def inject_timing_block(filepath: str, force: bool = False, dry_run: bool = False) -> bool:
    """Inject the TW_TIMING block into a Python hook file.

    Inserts after the shebang (and the module docstring, if any) so _t0 is set
    before any other imports, capturing full Python interpreter startup cost.

    Idempotent: skips if TW_TIMING already present unless force=True, except
    that a block sitting above the module docstring is moved below it.
    On --force, strips the existing block before re-injecting.
    """
    with open(filepath, 'r') as f:
        content = f.read()
        lines = content.splitlines(keepends=True)

    # A block above the module's docstring hides it (__doc__ is None): move it below
    misplaced = ('TW_TIMING' in content and _module_docstring(lines) is None
                 and _module_docstring(_strip_timing_block(lines)) is not None)

    if dry_run:
        if misplaced:
            msg(f"[dry-run] Would move the timing block below the docstring: {filepath}")
        elif 'TW_TIMING' in content:
            if not force:
                warn(f"[dry-run] Would skip (already timed): {filepath}")
                return False
            else:
                msg(f"[dry-run] Would re-inject timing block into: {filepath}")
        else:
            msg(f"[dry-run] Would inject timing block into: {filepath}")
        return True

    if misplaced:
        msg(f"Moving the timing block below the docstring: {filepath}")
        lines = _strip_timing_block(lines)
    elif 'TW_TIMING' in content:
        if not force:
            warn(f"Already timed: {filepath}")
            return False  # False = skipped, not an error
        else:
            msg(f"--force: re-injecting timing block into {filepath}")
            lines = _strip_timing_block(lines)

    idx = _timing_insert_index(lines)

    lines = lines[:idx] + _TIMING_BLOCK.splitlines(keepends=True) + lines[idx:]

    # Backup original (only if no .orig already exists)
    orig_path = Path(filepath).with_suffix(Path(filepath).suffix + '.orig')
    if not orig_path.exists():
        msg(f"Backing up to: {orig_path.name}")
        Path(filepath).rename(orig_path)
    else:
        msg(f"Backup exists: {orig_path.name} (overwriting source only)")
        Path(filepath).unlink()

    with open(filepath, 'w') as f:
        f.writelines(lines)

    if orig_path.exists() and os.access(orig_path, os.X_OK):
        os.chmod(filepath, os.stat(orig_path).st_mode)

    success(f"Timing injected: {filepath}")
    return True


def cmd_timing(args) -> int:
    """Inject TW_TIMING timing block into all hook Python files."""
    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} --timing")
    msg("=" * 70)
    print()

    force    = args and hasattr(args, 'force')    and args.force
    dry_run  = args and hasattr(args, 'dry_run') and args.dry_run

    if dry_run:
        msg("[dry-run] No files will be modified")
        print()

    files = find_python_files()

    if not files:
        warn("No Python files found")
        return 0

    success(f"Found {len(files)} file(s)")
    if force:
        msg("--force enabled: will re-inject timing block in all files")
    print()

    injected = 0
    skipped  = 0
    for f in files:
        try:
            result = inject_timing_block(f, force=force, dry_run=dry_run)
            if result:
                injected += 1
            else:
                skipped += 1
            print()
        except Exception as e:
            error(f"Failed: {f}: {e}")

    if injected > 0:
        success(f"Timing block injected into {injected} file(s)")
    if skipped > 0:
        msg(f"Skipped {skipped} file(s) (already timed; use --force to re-inject)")

    msg("Triggered by: tw --timing")
    print()

    return 0 if (injected > 0 or skipped > 0) else 1


# ============================================================================
# StageReport — shared deviation/anomaly reporting for all pipeline stages
# ============================================================================

class StageReport:
    """Accumulates events during a pipeline stage and prints a summary.

    Each stage creates one StageReport, feeds it events, then calls
    print_summary() at the end.  Clean runs (no flags, no failures) stay
    silent so the normal stage output is not cluttered.

    Event types:
      changed  — file/item was successfully modified
      skipped  — already correct, nothing to do
      flagged  — unusual pattern found but NOT auto-fixed (needs human eye)
      failed   — hard error during processing
    """

    def __init__(self, stage_name: str):
        self.stage   = stage_name
        self.changed: list = []   # (item, detail)
        self.skipped: list = []
        self.flagged: list = []
        self.failed:  list = []

    def add_changed(self, item: str, detail: str = ''):
        self.changed.append((item, detail))

    def add_skipped(self, item: str, detail: str = ''):
        self.skipped.append((item, detail))

    def add_flagged(self, item: str, detail: str):
        self.flagged.append((item, detail))

    def add_failed(self, item: str, detail: str):
        self.failed.append((item, detail))

    @property
    def has_issues(self) -> bool:
        return bool(self.flagged or self.failed)

    @property
    def clean(self) -> bool:
        return not self.has_issues

    def print_summary(self):
        """Print report only when there is something worth noting."""
        if not self.has_issues:
            return
        print()
        msg(f"┌─ {self.stage} stage report ({'CLEAN' if self.clean else 'ATTENTION NEEDED'}) ─")
        if self.flagged:
            msg(f"│  {len(self.flagged)} flagged (unusual patterns — review manually):")
            for item, detail in self.flagged:
                warn(f"│    [FLAG] {item}")
                if detail:
                    warn(f"│           {detail}")
        if self.failed:
            msg(f"│  {len(self.failed)} failed:")
            for item, detail in self.failed:
                error(f"│    [FAIL] {item}")
                if detail:
                    error(f"│           {detail}")
        msg(f"└{'─' * 60}")
        print()


# ============================================================================
# EnvarEnhancer — patch hardcoded ~/.task paths to use TW_TASK_DIR
# ============================================================================

class EnvarEnhancer:
    """Scan and patch hardcoded environment-related paths in project files.

    Handles:
      TW_TASK_DIR  — replaces hardcoded ~/.task path constants
      TASKRC       — replaces hardcoded ~/.taskrc references
      TW_DEBUG     — flags non-standard debug implementations (no auto-fix)
      TW_TIMING    — flags non-standard timing blocks (no auto-fix)

    Safe patterns (auto-fixed):
      Python:
        TASK_DIR   = os.path.expanduser("~/.task")
        CONFIG_DIR = os.path.expanduser("~/.task/config")
        HOOK_DIR   = os.path.expanduser("~/.task/hooks")
        <VAR>      = os.path.expanduser("~/.task/config/<file>.rc")
        Path.home() / '.task'  (standalone, not chained)
        taskrc     = os.path.expanduser("~/.taskrc")
      Shell:
        TASK_DIR="${HOME}/.task"  or  TASK_DIR="$HOME/.task"
        TASKRC="${HOME}/.taskrc"  (only if not already using ${TASKRC:-...})

    Flagged (reported, not auto-fixed):
      - Inline ~/.task references inside strings/f-strings
      - ~/.task in comments (informational only)
      - TW_DEBUG / TW_TIMING patterns that differ from injector standard
      - Any remaining ~/.task reference after patching
    """

    import re as _re

    # ── Python patterns ───────────────────────────────────────────────────────

    # TASK_DIR = os.path.expanduser("~/.task")
    _PY_TASK_DIR = _re.compile(
        r'^(\s*TASK_DIR\s*=\s*)os\.path\.expanduser\(["\']~/.task["\']\)',
        _re.MULTILINE
    )
    _PY_TASK_DIR_REPL = r"\1os.environ.get('TW_TASK_DIR', os.path.expanduser('~/.task'))"

    # CONFIG_DIR = os.path.expanduser("~/.task/config")
    _PY_CONFIG_DIR = _re.compile(
        r'^(\s*CONFIG_DIR\s*=\s*)os\.path\.expanduser\(["\']~/.task/config["\']\)',
        _re.MULTILINE
    )
    _PY_CONFIG_DIR_REPL = r"\1os.path.join(TASK_DIR, 'config')"

    # HOOK_DIR = os.path.expanduser("~/.task/hooks")
    _PY_HOOK_DIR = _re.compile(
        r'^(\s*HOOK_DIR\s*=\s*)os\.path\.expanduser\(["\']~/.task/hooks["\']\)',
        _re.MULTILINE
    )
    _PY_HOOK_DIR_REPL = r"\1os.path.join(TASK_DIR, 'hooks')"

    # <VAR> = os.path.expanduser("~/.task/config/<file>")
    _PY_TASK_SUBPATH = _re.compile(
        r'^(\s*\w+\s*=\s*)os\.path\.expanduser\(["\']~/.task/([^"\']+)["\']\)',
        _re.MULTILINE
    )

    # Path.home() / '.task'  (NOT followed by / to avoid chained paths)
    _PY_PATH_HOME = _re.compile(
        r"(?<!\w)Path\.home\(\)\s*/\s*'\.task'(?!\s*/)",
    )
    _PY_PATH_HOME_REPL = "Path(os.environ.get('TW_TASK_DIR', str(Path.home() / '.task')))"

    # taskrc = os.path.expanduser("~/.taskrc")  — any var name
    _PY_TASKRC = _re.compile(
        r'^(\s*\w*[Tt]ask[Rr][Cc]\w*\s*=\s*)os\.path\.expanduser\(["\']~/.taskrc["\']\)',
        _re.MULTILINE
    )
    _PY_TASKRC_REPL = r"\1os.environ.get('TASKRC', os.path.expanduser('~/.taskrc'))"

    # ── Shell patterns ────────────────────────────────────────────────────────

    # TASK_DIR="$HOME/.task" or TASK_DIR="${HOME}/.task"
    _SH_TASK_DIR = _re.compile(
        r'^(\s*TASK_DIR\s*=\s*)["\']?\$\{?HOME\}?/\.task["\']?',
        _re.MULTILINE
    )
    _SH_TASK_DIR_REPL = r'\1"${TW_TASK_DIR:-${HOME}/.task}"'

    # TASKRC="$HOME/.taskrc" — only when NOT already using ${TASKRC:-...}
    _SH_TASKRC = _re.compile(
        r'^(\s*TASKRC\s*=\s*)["\']?\$\{?HOME\}?/\.taskrc["\']?',
        _re.MULTILINE
    )
    _SH_TASKRC_REPL = r'\1"${TASKRC:-${HOME}/.taskrc}"'

    # ── Detection patterns (flag only) ────────────────────────────────────────

    # Remaining ~/.task references after patching
    _REMAINING_TASK = _re.compile(r'~/.task(?!/logs)')
    # Non-standard TW_DEBUG (not from injector)
    _CUSTOM_DEBUG   = _re.compile(r'TW_DEBUG', _re.MULTILINE)
    _INJECTOR_MARK  = 'Auto-generated by make-awesome'

    # ─────────────────────────────────────────────────────────────────────────

    @classmethod
    def _is_python(cls, path: Path) -> bool:
        return path.suffix == '.py' or (
            path.suffix == '' and path.read_bytes()[:2] in (b'#!',) and
            b'python' in path.read_bytes()[:50]
        )

    @classmethod
    def _is_shell(cls, path: Path) -> bool:
        if path.suffix in ('.sh', '.bash'):
            return True
        if path.suffix == '':
            try:
                hdr = path.read_bytes()[:50]
                return b'#!/bin/bash' in hdr or b'#!/bin/sh' in hdr
            except Exception:
                return False
        return False

    @classmethod
    def scan_file(cls, path: Path, report: 'StageReport'):
        """Scan one file and add events to report without modifying anything."""
        try:
            text = path.read_text(errors='replace')
        except Exception as e:
            report.add_failed(path.name, str(e))
            return

        fname = path.name

        if cls._is_python(path) or cls._is_shell(path):
            # Check for already-done
            if 'TW_TASK_DIR' in text:
                report.add_skipped(fname, 'already uses TW_TASK_DIR')
                return

        if cls._is_python(path):
            found = []
            if cls._PY_TASK_DIR.search(text):
                found.append('TASK_DIR')
            if cls._PY_CONFIG_DIR.search(text):
                found.append('CONFIG_DIR')
            if cls._PY_HOOK_DIR.search(text):
                found.append('HOOK_DIR')
            if cls._PY_TASKRC.search(text):
                found.append('TASKRC')
            if cls._PY_PATH_HOME.search(text):
                found.append('Path.home()/.task')
            if found:
                report.add_changed(fname, f"will patch: {', '.join(found)}")

            # Sub-path patterns — auto-fixable, report them
            for m in cls._PY_TASK_SUBPATH.finditer(text):
                subpath = m.group(2)
                # Skip if it's already handled by specific patterns above
                if not subpath.startswith('config') and not subpath.startswith('hooks'):
                    report.add_changed(fname, f"will patch inline path: ~/.task/{subpath}")

            # TW_DEBUG: flag if present but NOT from injector
            if cls._CUSTOM_DEBUG.search(text) and cls._INJECTOR_MARK not in text:
                report.add_flagged(fname, 'custom TW_DEBUG implementation (not from injector) — review')

        elif cls._is_shell(path):
            found = []
            if cls._SH_TASK_DIR.search(text):
                found.append('TASK_DIR')
            if cls._SH_TASKRC.search(text) and '${TASKRC:-' not in text:
                found.append('TASKRC')
            if found:
                report.add_changed(fname, f"will patch: {', '.join(found)}")

    @classmethod
    def patch_file(cls, path: Path, report: 'StageReport', dry_run: bool = False) -> bool:
        """Patch one file. Returns True if file was changed (or would be in dry_run)."""
        import shutil
        try:
            original = path.read_text()
        except Exception as e:
            report.add_failed(path.name, str(e))
            return False

        # Skip if already done
        if 'TW_TASK_DIR' in original:
            report.add_skipped(path.name, 'already uses TW_TASK_DIR')
            return False

        patched = original
        changed_items = []

        if cls._is_python(path):
            # Ensure `import os` is present (needed for os.environ.get)
            has_import_os = bool(_re.search(r'^import os\b', patched, _re.MULTILINE))

            # Apply patches in dependency order
            if cls._PY_TASK_DIR.search(patched):
                patched = cls._PY_TASK_DIR.sub(cls._PY_TASK_DIR_REPL, patched)
                changed_items.append('TASK_DIR')
                if not has_import_os:
                    # Insert `import os` after shebang/docstring block
                    patched = cls._inject_import_os(patched)

            if cls._PY_CONFIG_DIR.search(patched):
                patched = cls._PY_CONFIG_DIR.sub(cls._PY_CONFIG_DIR_REPL, patched)
                changed_items.append('CONFIG_DIR')

            if cls._PY_HOOK_DIR.search(patched):
                patched = cls._PY_HOOK_DIR.sub(cls._PY_HOOK_DIR_REPL, patched)
                changed_items.append('HOOK_DIR')

            # Generic sub-path handler for remaining ~/.task/<path> patterns
            def _subpath_repl(m):
                prefix = m.group(1)
                subpath = m.group(2)
                parts = subpath.strip('/').split('/')
                parts_str = ', '.join(f"'{p}'" for p in parts)
                return f"{prefix}os.path.join(TASK_DIR, {parts_str})"

            if cls._PY_TASK_SUBPATH.search(patched):
                new = cls._PY_TASK_SUBPATH.sub(_subpath_repl, patched)
                if new != patched:
                    patched = new
                    changed_items.append('subpaths')

            if cls._PY_PATH_HOME.search(patched):
                patched = cls._PY_PATH_HOME.sub(cls._PY_PATH_HOME_REPL, patched)
                changed_items.append('Path.home()/.task')

            if cls._PY_TASKRC.search(patched):
                patched = cls._PY_TASKRC.sub(cls._PY_TASKRC_REPL, patched)
                changed_items.append('TASKRC')

            # If any replacement introduced os.path.join(TASK_DIR, ...) but
            # TASK_DIR is not defined, inject the constant before its first use.
            if ('os.path.join(TASK_DIR' in patched and
                    not _re.search(r'^\s*TASK_DIR\s*=', patched, _re.MULTILINE)):
                td_const = ("TASK_DIR = os.environ.get("
                            "'TW_TASK_DIR', os.path.expanduser('~/.task'))\n")
                # Insert just before the first line referencing TASK_DIR
                lines = patched.splitlines(keepends=True)
                insert_at = next(
                    (i for i, l in enumerate(lines) if 'TASK_DIR' in l),
                    len(lines)
                )
                lines.insert(insert_at, td_const)
                patched = ''.join(lines)
                if not has_import_os:
                    patched = cls._inject_import_os(patched)
                if 'TASK_DIR (injected)' not in changed_items:
                    changed_items.append('TASK_DIR (injected)')

            # Flag remaining ~/.task refs that look like actual path code
            # (skip comment lines and plain-text strings like install instructions)
            _path_ops = ('expanduser', 'os.path', 'Path(', 'join(', '= "~/', "= '~/")
            for line in patched.splitlines():
                stripped = line.lstrip()
                if stripped.startswith('#'):
                    continue
                if '~/.task' in line and 'TW_TASK_DIR' not in line:
                    if any(op in line for op in _path_ops):
                        report.add_flagged(path.name,
                            f"residual ~/.task in path code (not auto-fixed): {stripped[:80]}")

            # TW_DEBUG without injector mark
            if cls._CUSTOM_DEBUG.search(patched) and cls._INJECTOR_MARK not in patched:
                report.add_flagged(path.name,
                    'custom TW_DEBUG (not from injector) — run --debug stage first')

        elif cls._is_shell(path):
            if cls._SH_TASK_DIR.search(patched):
                patched = cls._SH_TASK_DIR.sub(cls._SH_TASK_DIR_REPL, patched)
                changed_items.append('TASK_DIR')

            if cls._SH_TASKRC.search(patched) and '${TASKRC:-' not in patched:
                patched = cls._SH_TASKRC.sub(cls._SH_TASKRC_REPL, patched)
                changed_items.append('TASKRC')

        if patched == original:
            report.add_skipped(path.name, 'no matching patterns found')
            return False

        if dry_run:
            report.add_changed(path.name, f"[dry-run] would patch: {', '.join(changed_items)}")
            return True

        # Backup
        orig_path = Path(str(path) + '.orig')
        if not orig_path.exists():
            shutil.copy2(path, orig_path)

        # Write patch
        path.write_text(patched)

        # Verify Python compiles
        # Clear PYTHONPYCACHEPREFIX — if set to /dev/null (a common dev setting)
        # py_compile will crash trying to create cache dirs inside /dev/null.
        if cls._is_python(path):
            import subprocess as _sp
            import os as _os2
            _compile_env = _os2.environ.copy()
            _compile_env.pop('PYTHONPYCACHEPREFIX', None)
            result = _sp.run(
                [sys.executable, '-m', 'py_compile', str(path)],
                capture_output=True,
                env=_compile_env
            )
            if result.returncode != 0:
                # Restore from backup
                shutil.copy2(orig_path, path)
                report.add_failed(path.name,
                    f"syntax error after patch — restored from .orig: "
                    f"{result.stderr.decode().strip()[:120]}")
                return False

        report.add_changed(path.name, f"patched: {', '.join(changed_items)}")
        return True

    @classmethod
    def _inject_import_os(cls, text: str) -> str:
        """Insert `import os` after the first existing import block."""
        lines = text.splitlines(keepends=True)
        insert_at = 0
        for i, line in enumerate(lines):
            if line.startswith('import ') or line.startswith('from '):
                insert_at = i
                break
        if insert_at:
            lines.insert(insert_at, 'import os\n')
        return ''.join(lines)

    @classmethod
    def update_awesome_rc(cls, app_name: str) -> bool:
        """Flip envar_ready = yes for app_name in awesome.rc."""
        rc_path = SCRIPT_DIR / 'awesome.rc'
        if not rc_path.exists():
            return False
        text = rc_path.read_text()
        # Find the section and update envar_ready within it
        import re as _re2
        # Match the section and the envar_ready line within it
        pattern = _re2.compile(
            r'(^\[' + _re2.escape(app_name) + r'\][^\[]*?)'
            r'(envar_ready\s*=\s*)\S+',
            _re2.MULTILINE | _re2.DOTALL
        )
        new_text, n = pattern.subn(r'\g<1>\g<2>yes', text)
        if n:
            rc_path.write_text(new_text)
            return True
        return False


# ─────────────────────────────────────────────────────────────────────────────

import re as _re


# A path to ~/.task built without TW_TASK_DIR: Path.home() / '.task', "~/.task", $HOME/.task
_HARDCODED_TASK_DIR = _re.compile(r"""Path\.home\(\)\s*/\s*['"]\.task\b|['"]~/\.task\b|\$\{?HOME\}?/\.task\b""")


def hardcoded_task_dir(path) -> list:
    """(line number, line) for each code line that hard-codes ~/.task rather than taking
    TW_TASK_DIR (a TW_TASK_DIR default on the same line is fine; comments don't count)."""
    try:
        lines = Path(path).read_text(errors='replace').splitlines()
    except OSError:
        return []
    return [(n, line) for n, line in enumerate(lines, 1)
            if _HARDCODED_TASK_DIR.search(line) and 'TW_TASK_DIR' not in line
            and not line.lstrip().startswith('#')]


def cmd_envar(args) -> int:
    """Patch hardcoded env-related paths to use TW_TASK_DIR / TASKRC."""
    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} --envar")
    msg("=" * 70)
    print()

    dry_run = args and hasattr(args, 'dry_run') and args.dry_run
    force   = args and hasattr(args, 'force')   and args.force

    if dry_run:
        msg("[dry-run] No files will be modified")
        print()

    report = StageReport('Envar')

    # Collect candidate files: .py, shell scripts, executable files without extension
    candidates: list[Path] = []
    for pat in ['*.py', '*.sh']:
        candidates.extend(Path('.').glob(pat))
    for f in Path('.').iterdir():
        if f.is_file() and f.suffix == '' and os.access(f, os.X_OK):
            candidates.append(f)
    candidates = sorted(set(candidates))

    # Skip .orig and __pycache__
    candidates = [f for f in candidates
                  if not f.name.endswith('.orig') and '__pycache__' not in str(f)]

    if not candidates:
        warn("No patchable files found")
        return 0

    msg(f"Scanning {len(candidates)} file(s)...")
    print()

    changed = 0
    for f in candidates:
        if dry_run:
            scan_report = StageReport('scan')
            EnvarEnhancer.scan_file(f, scan_report)
            # Merge into main report
            for item, detail in scan_report.changed:
                report.add_changed(item, detail)
                msg(f"  [would patch] {item}: {detail}")
            for item, detail in scan_report.skipped:
                pass  # silent
            for item, detail in scan_report.flagged:
                report.add_flagged(item, detail)
                warn(f"  [flag] {item}: {detail}")
        else:
            if EnvarEnhancer.patch_file(f, report, dry_run=False):
                changed += 1

    print()

    if not dry_run:
        if changed > 0:
            success(f"Patched {changed} file(s)")
        else:
            msg("No files needed patching")

        # Ready only when no file still hard-codes ~/.task: patch_file doesn't recognise
        # every form (Path.home() / '.task'), and finding nothing to patch isn't readiness
        remaining = [(f, n, line) for f in candidates for n, line in hardcoded_task_dir(f)]
        for f, n, line in remaining:
            warn(f"  hard-coded ~/.task: {f}:{n}: {line.strip()}")

        # Update awesome.rc if no failures
        if remaining:
            warn(f"awesome.rc not updated: {len(remaining)} hard-coded ~/.task path(s) remain")
        elif not report.failed:
            app_name = _get_app_name_from_meta()
            if app_name:
                if EnvarEnhancer.update_awesome_rc(app_name):
                    success(f"awesome.rc: envar_ready = yes  [{app_name}]")
                else:
                    warn(f"Could not update awesome.rc for '{app_name}' "
                         f"(not in fleet or envar_ready field missing)")
            else:
                warn("No .meta found — awesome.rc not updated")
        else:
            warn("awesome.rc not updated (failures present — fix and re-run)")

    report.print_summary()

    msg("Triggered by: TW_TASK_DIR / TASKRC isolation (B+C)")
    print()
    return 0 if not report.failed else 1


def _get_meta_field(key: str) -> str:
    """Read one key= value from the first .meta file in cwd ('' if none)."""
    metas = list(Path('.').glob('*.meta'))
    if not metas:
        return ''
    for line in metas[0].read_text().splitlines():
        if line.startswith(f'{key}='):
            return line.split('=', 1)[1].strip()
    return ''


def _get_app_name_from_meta() -> str:
    """Read app name from the first .meta file in cwd."""
    return _get_meta_field('name')


# A hand-written installer says so in its header: a "# HANDCRAFTED" comment line within its first
# HANDCRAFTED_HEADER_LINES lines. make-awesome never regenerates one; it only syncs VERSION=.
HANDCRAFTED_HEADER_LINES = 12
_HANDCRAFTED_RE = re.compile(r'^#\s*HANDCRAFTED\b')


def is_handcrafted(path) -> bool:
    """True when the installer at path carries the HANDCRAFTED header comment."""
    try:
        with open(path) as f:
            head = [next(f, '') for _ in range(HANDCRAFTED_HEADER_LINES)]
    except OSError:
        return False
    return any(_HANDCRAFTED_RE.match(line) for line in head)


class ProjectInfo:
    def __init__(self):
        self.name = ""
        self.version = "1.0.0"
        self.type = "hook"
        self.description = ""
        self.repo = ""
        self.branch = "main"  # Default branch
        self.author = ""
        self.license = "MIT"
        self.requires_tw = "2.6.0"
        self.requires_py = ""
        self.platforms = ""     # desktop, mobile: which kinds of station suit the app (tw 2.18.0)
        self.tags = ""
        self.files = []
        self.checksums = []
        # Wrapper-specific fields (list of dicts: keyword, script, type)
        self.wrappers = []
        # Symlinks the installer makes: (name, target, type), e.g. one hook file serving two
        # events: links=on-modify_recurrence.py:on-add_recurrence.py:hook
        self.links = []
        # Config files taskwarrior itself must read (included=): the rest are discrete (4.19.0)
        self.included = []


def _detect_github_repo() -> str:
    """user/repo on GitHub, or ''. origin first, then the .meta's repo=, then any other remote or
    push URL: origin may fetch from a mirror (tw-web's is on Codeberg)."""
    def git(*args):
        return subprocess.run(['git', *args], capture_output=True, text=True).stdout

    urls = [git('remote', 'get-url', 'origin').strip(), _get_meta_field('repo')]
    urls += [line.split()[1] for line in git('remote', '-v').splitlines() if len(line.split()) > 1]
    for url in urls:
        match = re.search(r'github\.com[:/](.+?)(\.git)?/?$', url)
        if match:
            return match.group(1)
    return ''


def detect_project_info() -> ProjectInfo:
    info = ProjectInfo()
    # An existing .meta names the app and its version; the folder's name often differs
    # (tw-smart-nag-hook holds smart-nag.meta)
    info.name = _get_app_name_from_meta() or Path.cwd().name
    msg(f"Project: {info.name}")
    
    if _get_meta_field('version'):
        info.version = _get_meta_field('version')
    elif Path("VERSION").exists():
        info.version = Path("VERSION").read_text().strip()
    elif Path("version.txt").exists():
        info.version = Path("version.txt").read_text().strip()
    
    msg(f"Version: {info.version}")
    
    # Detect GitHub repo
    info.repo = _detect_github_repo()
    if info.repo:
        msg(f"GitHub: {info.repo}")
    
    # Detect default branch
    try:
        result = subprocess.run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'],
                              capture_output=True, text=True, check=True)
        info.branch = result.stdout.strip()
        msg(f"Branch: {info.branch}")
    except:
        # Fallback: try to get from remote
        try:
            result = subprocess.run(['git', 'remote', 'show', 'origin'],
                                  capture_output=True, text=True, check=True)
            for line in result.stdout.split('\n'):
                if 'HEAD branch:' in line:
                    info.branch = line.split(':')[1].strip()
                    msg(f"Branch: {info.branch}")
                    break
        except:
            info.branch = "main"  # Default fallback
    
    # Detect author from git
    try:
        result = subprocess.run(['git', 'config', 'user.name'],
                              capture_output=True, text=True, check=True)
        info.author = result.stdout.strip()
    except:
        info.author = os.environ.get('USER', 'Unknown')
    
    return info


def detect_files() -> List[Tuple[str, str]]:
    files = []
    msg("Detecting files...")
    
    # Helper function to detect path marker suffixes
    # Pattern: basename_TYPE.extension or basename_TYPE-x.extension
    # Examples: recurrence_common_hook-x.py, utils_script.sh, README_doc.md
    def get_path_marker_type(filename: str) -> Optional[str]:
        """Check if filename has path marker suffix like _hook, _script, _config, _doc"""
        # Match: basename_TYPE[-x].extension
        match = re.match(r'^.+_(hook|script|config|doc)(-x)?\.\w+$', filename)
        if match:
            return match.group(1)
        return None
    
    # Detect standard hooks (on-add*, on-exit*, on-modify*)
    for hook in ['on-add', 'on-exit', 'on-modify', 'on-launch']:
        for ext in ['py', 'sh']:
            for f in Path('.').glob(f'{hook}*.{ext}'):
                if not f.name.startswith('debug.') and not f.name.endswith('.orig'):
                    if f.is_file():
                        files.append((f.name, 'hook'))
                        msg(f"  Hook: {f.name}")
    
    # Detect files with path marker suffixes
    # These are files that go to non-standard locations (e.g., library in hooks dir)
    for pattern in ['*_hook*.py', '*_hook*.sh', '*_script*.py', '*_script*.sh', '*_config*.rc', '*_config*.conf', '*_doc*.md']:
        for f in Path('.').glob(pattern):
            if f.is_file() and not any(fname == f.name for fname, _ in files):
                path_marker_type = get_path_marker_type(f.name)
                if path_marker_type:
                    files.append((f.name, path_marker_type))
                    msg(f"  {path_marker_type.capitalize()} (path marker): {f.name}")
    
    # Detect scripts - check ALL files in root directory for executables
    exclude_patterns = [
        'debug.',           # debug.* files
        '.orig',            # backup files
        'on-add',           # hooks (handled above)
        'on-modify',        # hooks
        'on-exit',          # hooks
        'make-awesome.py',  # this script itself
        '.install',         # installer files (output, not input)
        '.meta',            # metadata files (output, not input)
        '.git',             # git files
        '__pycache__',      # python cache
    ]
    
    for f in Path('.').iterdir():
        # Skip directories
        if not f.is_file():
            continue
        
        # Skip excluded patterns
        if any(pattern in f.name for pattern in exclude_patterns):
            continue
        
        # Skip files already added as hooks
        if any(fname == f.name for fname, _ in files):
            continue
        
        # Check if executable
        if os.access(f, os.X_OK):
            # Is it a script? (has shebang or common script extension)
            try:
                with open(f, 'rb') as file:
                    first_bytes = file.read(2)
                    if first_bytes == b'#!':  # Has shebang
                        files.append((f.name, 'script'))
                        msg(f"  Script: {f.name}")
                        continue
            except:
                pass
            
            # Or has script extension
            if f.suffix in ['.py', '.sh', '.bash', '.pl', '.rb']:
                files.append((f.name, 'script'))
                msg(f"  Script: {f.name}")
    
    # Detect configs
    for ext in ['rc', 'conf']:
        for f in Path('.').glob(f'*.{ext}'):
            if f.is_file():
                files.append((f.name, 'config'))
                msg(f"  Config: {f.name}")
    
    # Detect docs
    for doc in ['README.md', 'USAGE.md', 'INSTALL.md']:
        if Path(doc).exists():
            files.append((doc, 'doc'))
            msg(f"  Doc: {doc}")

    # Detect man pages: NAME.1-9 starting with roff (.TH, or a .\" comment)
    for f in sorted(Path('.').glob('*.[1-9]')):
        if f.is_file() and not any(fname == f.name for fname, _ in files):
            try:
                head = f.read_text(errors='replace')[:200]
            except OSError:
                continue
            if head.startswith(('.TH', '.\\"', "'\\\"")) or '\n.TH' in head:
                files.append((f.name, 'doc'))
                msg(f"  Man page: {f.name}")
    
    return files


def man_section(filename: str) -> Optional[str]:
    """A man page's section, or None: a doc named NAME.1-9 is a man page (vit.1 -> '1').
    It installs to $MAN_DIR/manN under its own name (man vit looks for vit.1)."""
    m = re.search(r'\.([1-9])$', filename)
    return m.group(1) if m else None


LINK_DIRS = {'hook': '$HOOKS_DIR', 'script': '$SCRIPTS_DIR', 'config': '$CONFIG_DIR'}


# Taskwarrior's own top-level setting names (2.6.2 `task _show` with an empty rc, plus context and
# holiday, which it only shows once defined). A config that sets one must be in the include chain.
NATIVE_RC_ROOTS = frozenset("""
    abbreviation active alias allow avoidlastcolumn bulk calendar color column complete
    confirmation context data date dateformat debug default defaultheight defaultwidth dependency
    detection displayweeknumber due editor exit expressions fontunderline gc holiday hooks hyphenate
    indent journal json limit list locking monthsperline nag news obfuscate print recurrence regex
    report reserved row rule search sugar summary tag taskd uda undo urgency verbose weekstart xterm
""".split())


def native_rc_keys(path) -> list:
    """The keys in an rc file that taskwarrior itself reads (uda.x.type, report.y.filter, ...)."""
    try:
        lines = Path(path).read_text(errors='replace').splitlines()
    except OSError:
        return []
    keys = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or line.startswith('include') or '=' not in line:
            continue
        key = line.split('=', 1)[0].strip()
        if key.split('.', 1)[0] in NATIVE_RC_ROOTS:
            keys.append(key)
    return keys


def meta_included(meta_file) -> list:
    """included= from a .meta: the config files taskwarrior must read (the rest are discrete)."""
    try:
        for line in Path(meta_file).read_text().splitlines():
            if line.startswith('included='):
                return [n.strip() for n in line.split('=', 1)[1].split(',') if n.strip()]
    except OSError:
        pass
    return []


def included_configs(info, configs: list) -> list:
    """Which of the app's standard-place configs go in the include chain: those named in
    included=, and any that sets a native key (included anyway, with a warning to declare it, so a
    missed declaration can't drop an app's UDAs or reports). The rest are discrete (CONVENTIONS 7)."""
    declared = set(getattr(info, 'included', None) or [])
    out = []
    for name, _, dest in configs:
        if dest:
            continue                      # a custom destination was never included
        if name in declared:
            out.append(name)
            continue
        native = native_rc_keys(name)
        if native:
            more = ', ...' if len(native) > 3 else ''
            warn(f"{name} sets taskwarrior's own keys ({', '.join(native[:3])}{more}): "
                 f"including it. Declare it in the .meta: included={name}")
            out.append(name)
    return out


def _rc_name_pattern(name: str) -> str:
    """A config filename as an ERE inside a double-quoted shell string: dots escaped."""
    return re.sub(r'([.+?()\[\]{}^$|*])', r'\\\1', name)


def parse_links(value: str) -> list:
    """links= value -> [(name, target, type)]: name:target:type, comma-separated."""
    links = []
    for entry in value.split(','):
        parts = [p.strip() for p in entry.split(':')]
        if len(parts) == 3 and all(parts):
            links.append(tuple(parts))
    return links


def load_files_from_meta(meta_file: Path) -> list:
    """Parse files= line from .meta. Returns list of 2-tuples (name, type) or
    3-tuples (name, type, dest) when a custom destination is specified."""
    try:
        with open(meta_file) as f:
            for line in f:
                if line.startswith('files='):
                    val = line.split('=', 1)[1].strip()
                    if not val:
                        return []
                    result = []
                    for entry in val.split(','):
                        parts = entry.strip().split(':')
                        if len(parts) >= 3:
                            result.append((parts[0], parts[1], ':'.join(parts[2:])))
                        elif len(parts) == 2:
                            result.append((parts[0], parts[1]))
                    return result
    except Exception:
        pass
    return []


def _load_or_detect_files() -> list:
    """Use files= from existing .meta if available, else detect from filesystem.
    Always supplements with any doc files (README.md etc.) present on disk but
    missing from files= — ensures they're not silently dropped on re-generation."""
    meta_files = list(Path('.').glob('*.meta'))
    if meta_files:
        files = load_files_from_meta(meta_files[0])
        if files:
            msg(f"  Using files= from {meta_files[0].name}")
            for t in files:
                dest = f" → {t[2]}" if len(t) > 2 else ""
                msg(f"    {t[0]}:{t[1]}{dest}")
            # Supplement with doc files present on disk but absent from files=
            existing_names = {t[0] for t in files}
            for doc in ['README.md', 'USAGE.md', 'INSTALL.md']:
                if doc not in existing_names and Path(doc).exists():
                    files.append((doc, 'doc'))
                    msg(f"  Doc (auto-added): {doc}")
            return files
    return detect_files()


def prompt_for_metadata(info: ProjectInfo) -> bool:
    msg("Gathering metadata...")
    print()
    
    # Check for existing .meta file to use as defaults
    # Look for ANY .meta file in current directory (not just matching dir name)
    meta_files = list(Path('.').glob('*.meta'))
    
    if meta_files:
        meta_file = meta_files[0]  # Use first .meta file found
        msg(f"Found existing .meta file: {meta_file.name}")
        try:
            with open(meta_file, 'r') as f:
                for line in f:
                    if line.startswith('name='):
                        info.name = line.split('=', 1)[1].strip()
                    elif line.startswith('version='):
                        info.version = line.split('=', 1)[1].strip()
                    elif line.startswith('description='):
                        info.description = line.split('=', 1)[1].strip()
                    elif line.startswith('author='):
                        info.author = line.split('=', 1)[1].strip()
                    elif line.startswith('tags='):
                        info.tags = line.split('=', 1)[1].strip()
                    elif line.startswith('license='):
                        info.license = line.split('=', 1)[1].strip()
                    elif line.startswith('type='):
                        info.type = line.split('=', 1)[1].strip()
                    elif line.startswith('platforms='):
                        info.platforms = line.split('=', 1)[1].strip()
                    elif line.startswith('links='):
                        info.links = parse_links(line.split('=', 1)[1])
                    elif line.startswith('included='):
                        info.included = [n.strip() for n in line.split('=', 1)[1].split(',') if n.strip()]
                    elif line.startswith('wrapper.'):
                        # Indexed:  wrapper.1.keyword=theme
                        # Legacy:   wrapper.keyword=theme  (treated as index 1)
                        rest = line[len('wrapper.'):].strip()
                        import re as _re
                        m = _re.match(r'^(\d+)\.(keyword|script|type)=(.+)$', rest)
                        if m:
                            idx, field, val = int(m.group(1)), m.group(2), m.group(3).strip()
                        else:
                            m2 = _re.match(r'^(keyword|script|type)=(.+)$', rest)
                            if m2:
                                idx, field, val = 1, m2.group(1), m2.group(2).strip()
                            else:
                                idx = None
                        if idx is not None:
                            while len(info.wrappers) < idx:
                                info.wrappers.append({'keyword': '', 'script': '', 'type': 'command'})
                            info.wrappers[idx - 1][field] = val
                    elif line.startswith('base_url='):
                        # Extract branch from base_url
                        url = line.split('=', 1)[1].strip()
                        # URL format: https://raw.githubusercontent.com/user/repo/BRANCH/
                        parts = url.split('/')
                        if len(parts) >= 6:
                            info.branch = parts[5]
        except Exception as e:
            warn(f"Could not read .meta file: {e}")
    
    response = input(f"App name [{info.name}]: ").strip()
    if response:
        info.name = response
    
    response = input(f"Version [{info.version}]: ").strip()
    if response:
        info.version = response
    
    type_map = {'1': 'hook', '2': 'script', '3': 'config', '4': 'theme', '5': 'wrapper'}
    type_default = {v: k for k, v in type_map.items()}.get(info.type, '1')
    print("Type: (1) hook, (2) script, (3) config, (4) theme, (5) wrapper")
    response = input(f"Select [{type_default}]: ").strip()
    info.type = type_map.get(response, info.type)
    
    # Wrapper-specific prompts
    if info.type == 'wrapper':
        wtype_map = {
            '1': 'command',  '2': 'filter',  '3': 'pre-exec',
            'command': 'command', 'filter': 'filter', 'pre-exec': 'pre-exec',
        }

        def _prompt_one_wrapper(existing=None):
            """Prompt for a single wrapper entry. Returns dict or None to cancel."""
            w = existing.copy() if existing else {'keyword': '', 'script': '', 'type': 'command'}
            if w['keyword']:
                r = input(f"  Keyword [{w['keyword']}]: ").strip()
                if r:
                    w['keyword'] = r
            else:
                w['keyword'] = input("  Keyword (e.g., ann): ").strip()
            if not w['keyword']:
                return None

            if w['script']:
                r = input(f"  Script  [{w['script']}]: ").strip()
                if r:
                    w['script'] = r
            else:
                w['script'] = input("  Script (e.g., annn): ").strip()
            if not w['script']:
                return None

            current_wtype = w.get('type', 'command')
            print(f"  Type: (1) command   — keyword in args triggers dispatch")
            print(f"        (2) filter    — pipes all report output through script")
            print(f"        (3) pre-exec  — runs before task (and after for cleanup)")
            r = input(f"  Select [{current_wtype}]: ").strip().lower()
            w['type'] = wtype_map.get(r, current_wtype)
            return w

        # Edit existing wrappers in place
        if not info.wrappers:
            info.wrappers.append({'keyword': '', 'script': '', 'type': 'command'})

        updated = []
        for i, w in enumerate(info.wrappers, 1):
            print(f"Wrapper {i}: {w['keyword']}|{w['script']}|{w['type']}")
            result = _prompt_one_wrapper(w)
            if result:
                updated.append(result)
        info.wrappers = updated

        if not info.wrappers:
            error("At least one wrapper required")
            return False

        # Offer to add more
        while True:
            r = input("Add another wrapper? [y/N]: ").strip().lower()
            if r != 'y':
                break
            result = _prompt_one_wrapper()
            if result:
                info.wrappers.append(result)
    
    # Description with default if available
    if info.description:
        response = input(f"Description [{info.description}]: ").strip()
        if response:
            info.description = response
    else:
        info.description = input("Description: ").strip()
    
    if not info.description:
        error("Description required")
        return False
    
    if info.repo:
        response = input(f"GitHub repo [{info.repo}]: ").strip()
        if response:
            info.repo = response
    else:
        info.repo = input("GitHub repo (user/repo): ").strip()
    
    if not info.repo:
        error("GitHub repo required")
        return False
    
    # Branch prompt with detected default
    response = input(f"Branch [{info.branch}]: ").strip()
    if response:
        info.branch = response
    
    # Validate branch exists on GitHub by testing a known file.
    # Use the first listed source file (always present) rather than README.md
    # (which may not exist yet on first pipeline run — chicken-and-egg).
    if info.repo:
        probe_file = info.files[0][0] if info.files else "README.md"
        test_url = f"https://raw.githubusercontent.com/{info.repo}/{info.branch}/{probe_file}"
        msg(f"Verifying branch '{info.branch}' on GitHub...")
        try:
            result = subprocess.run(
                ['curl', '-sI', '-o', '/dev/null', '-w', '%{http_code}', test_url],
                capture_output=True, text=True, timeout=10
            )
            http_code = result.stdout.strip()
            if http_code == '200':
                success(f"Branch '{info.branch}' verified")
            elif http_code in ('404', '000'):
                warn(f"Branch '{info.branch}' returned {http_code} - might not exist!")
                # Suggest alternatives
                alternatives = ['main', 'master'] if info.branch not in ('main', 'master') else ['master' if info.branch == 'main' else 'main']
                for alt in alternatives:
                    alt_url = f"https://raw.githubusercontent.com/{info.repo}/{alt}/{probe_file}"
                    alt_result = subprocess.run(
                        ['curl', '-sI', '-o', '/dev/null', '-w', '%{http_code}', alt_url],
                        capture_output=True, text=True, timeout=10
                    )
                    if alt_result.stdout.strip() == '200':
                        response = input(f"  Branch '{alt}' exists. Use it instead? [Y/n]: ").strip().lower()
                        if response != 'n':
                            info.branch = alt
                            success(f"Switched to branch '{alt}'")
                        break
                else:
                    warn("Could not verify any branch. Continuing with current setting.")
                    response = input(f"  Continue with '{info.branch}'? [Y/n]: ").strip().lower()
                    if response == 'n':
                        info.branch = input("  Enter branch name: ").strip() or info.branch
            else:
                warn(f"Got HTTP {http_code} testing branch (might be fine for private repos)")
        except (subprocess.TimeoutExpired, Exception) as e:
            warn(f"Could not verify branch (network issue: {e}). Continuing.")
    
    # Author with default
    if info.author:
        response = input(f"Author [{info.author}]: ").strip()
        if response:
            info.author = response
    else:
        info.author = input("Author: ").strip()
    
    response = input(f"License [{info.license}]: ").strip()
    if response:
        info.license = response
    
    response = input(f"Requires TW [{info.requires_tw}]: ").strip()
    if response:
        info.requires_tw = response
    
    info.requires_py = input("Requires Python (blank if N/A): ").strip()
    
    print()
    msg("Tags (e.g., hook, script, python, bash, stable)")
    # Tags with default
    if info.tags:
        response = input(f"Tags [{info.tags}]: ").strip().lower()
        if response:
            info.tags = response
    else:
        info.tags = input("Tags: ").strip().lower()
    print()
    
    return True


def calculate_checksums(files: List[Tuple[str, str]]) -> List[str]:
    msg("Calculating checksums...")
    checksums = []
    
    for filename, *_ in files:
        try:
            with open(filename, 'rb') as f:
                sha256 = hashlib.sha256(f.read()).hexdigest()
                checksums.append(sha256)
                msg(f"  {filename}: {sha256[:16]}...")
        except Exception as e:
            error(f"Failed: {filename}: {e}")
            return []
    
    return checksums


def generate_meta_file(info: ProjectInfo) -> bool:
    meta_file = f"{info.name}.meta"
    msg(f"Generating {meta_file}...")
    
    def _file_str(t):
        dest = t[2] if len(t) > 2 else None
        return f"{t[0]}:{t[1]}" + (f":{dest}" if dest else "")
    files_list = ','.join(_file_str(t) for t in info.files)
    checksums_list = ','.join(info.checksums)
    base_url = f"https://raw.githubusercontent.com/{info.repo}/{info.branch}"
    repo_url = f"https://github.com/{info.repo}"
    
    try:
        with open(meta_file, 'w') as f:
            f.write(f"# {info.name}.meta\n")
            f.write(f"# {info.description}\n\n")
            f.write(f"name={info.name}\n")
            f.write(f"version={info.version}\n")
            f.write(f"type={info.type}\n")
            f.write(f"description={info.description}\n")
            f.write(f"repo={repo_url}\n")
            f.write(f"base_url={base_url}\n")
            f.write(f"files={files_list}\n")
            if info.links:
                f.write("links=" + ",".join(f"{n}:{t}:{ty}" for n, t, ty in info.links) + "\n")
            if getattr(info, 'included', None):
                f.write("included=" + ",".join(info.included) + "\n")
            f.write(f"tags={info.tags}\n\n")
            f.write(f"checksums={checksums_list}\n\n")
            f.write(f"author={info.author}\n")
            f.write(f"license={info.license}\n")
            f.write(f"requires_taskwarrior={info.requires_tw}\n")
            if info.requires_py:
                f.write(f"requires_python={info.requires_py}\n")
            if info.platforms:
                f.write(f"platforms={info.platforms}\n")
            if info.type == 'wrapper' and info.wrappers:
                f.write('\n')
                for i, w in enumerate(info.wrappers, 1):
                    f.write(f"wrapper.{i}.keyword={w['keyword']}\n")
                    f.write(f"wrapper.{i}.script={w['script']}\n")
                    f.write(f"wrapper.{i}.type={w['type']}\n")
        
        success(f"Created {meta_file}")
        return True
    except Exception as e:
        error(f"Failed: {e}")
        return False


def generate_installer(info: ProjectInfo) -> bool:
    """Generate full bash installer with install/remove functions"""
    install_file = f"{info.name}.install"
    if is_handcrafted(install_file):    # last line of defence: whoever calls, never overwrite one
        warn(f"{install_file} is marked HANDCRAFTED — not regenerated")
        return True
    msg(f"Generating {install_file}...")
    
    try:
        with open(install_file, 'w') as f:
            # Header and variables
            f.write('#!/usr/bin/env bash\n')
            f.write('set -euo pipefail\n\n')
            f.write('# ============================================================================\n')
            f.write(f'# {info.name} - Installer Script\n')
            f.write(f'# Version: {info.version}\n')
            f.write('# Generated by make-awesome.py\n')
            f.write('# ============================================================================\n\n')
            f.write(f'VERSION="{info.version}"\n')
            f.write(f'APPNAME="{info.name}"\n')
            f.write(f'BASE_URL="https://raw.githubusercontent.com/{info.repo}/{info.branch}"\n\n')
            
            # Colors and helper functions
            f.write("# Colors\n")
            f.write("RED='\\033[0;31m'\n")
            f.write("GREEN='\\033[0;32m'\n")
            f.write("BLUE='\\033[0;34m'\n")
            f.write("NC='\\033[0m'\n\n")
            f.write('tw_msg() { echo -e "${BLUE}[tw]${NC} $*"; }\n')
            f.write('tw_success() { echo -e "${GREEN}[tw] [OK]${NC} $*"; }\n')
            f.write('tw_error() { echo -e "${RED}[tw] [FAIL]${NC} $*" >&2; }\n\n')
            
            # Debug support
            f.write('# Debug support\n')
            f.write('DEBUG_LEVEL="${TW_DEBUG:-0}"\n')
            f.write('debug_msg() {\n')
            f.write('    local msg="$1"\n')
            f.write('    local level="${2:-1}"\n')
            f.write('    if [[ $DEBUG_LEVEL -ge $level ]]; then\n')
            f.write('        echo -e "${BLUE}[DEBUG-$level]${NC} $msg" >&2\n')
            f.write('    fi\n')
            f.write('}\n\n')
            f.write('debug_msg "Starting installer with DEBUG_LEVEL=$DEBUG_LEVEL" 1\n\n')
            
            # Directories
            f.write('# Directories\n')
            f.write('HOME="${HOME:-$(eval echo ~$USER)}"\n')
            f.write('TASKRC="${TASKRC:-${HOME}/.taskrc}"\n')
            # gittw links ~/.taskrc to a shared file; sed -i would put a plain copy in the link's place
            f.write('if [ -L "$TASKRC" ]; then TASKRC=$(readlink -f "$TASKRC"); fi\n')
            f.write('TASK_DIR="${TW_TASK_DIR:-${HOME}/.task}"\n')
            f.write('HOOKS_DIR="${TASK_DIR}/hooks"\n')
            f.write('SCRIPTS_DIR="${TASK_DIR}/scripts"\n')
            f.write('CONFIG_DIR="${TASK_DIR}/config"\n')
            f.write('DOCS_DIR="${TASK_DIR}/docs"\n')
            f.write('MAN_DIR="${DOCS_DIR}/man"\n\n')
            
            # Install function
            f.write('# ============================================================================\n')
            f.write('# Installation Function\n')
            f.write('# ============================================================================\n\n')
            f.write('install() {\n')
            f.write(f'    tw_msg "Installing {info.name} v$VERSION..."\n')
            f.write('    debug_msg "Starting installation" 1\n\n')
            # A man page keeps its name, so another app's page by that name would be overwritten:
            # stop before anything is placed (CONVENTIONS: Man pages)
            _pages = [n for n, ft, *rest in info.files
                      if ft == 'doc' and man_section(n) and not (rest and rest[0])]
            if _pages:
                f.write('    # Man pages keep their names: one another app installed stops the install\n')
                f.write('    local page owner\n')
                f.write('    for page in ' + ' '.join(f'"$MAN_DIR/man{man_section(n)}/{n}"' for n in _pages) + '; do\n')
                f.write('        owner=$(awk -F"|" -v f="$page" -v t="~${page#"$HOME"}" -v a="$APPNAME" \'($3 == f || $3 == t) && $1 != a {print $1; exit}\' \\\n')
                f.write('                "${HOME}/.task/config/.tw_manifest" 2>/dev/null || true)\n')
                f.write('        if [ -n "$owner" ]; then\n')
                f.write('            tw_error "$page belongs to $owner; not overwriting it"\n')
                f.write('            return 1\n')
                f.write('        fi\n')
                f.write('    done\n\n')
            f.write('    # Create directories\n')
            f.write('    tw_msg "Creating directories..."\n')
            f.write('    mkdir -p "$HOOKS_DIR" "$SCRIPTS_DIR" "$CONFIG_DIR" "$DOCS_DIR"\n')
            f.write('    debug_msg "Directories created" 2\n\n')
            f.write('    tw_msg "Downloading files..."\n')
            f.write('    debug_msg "Using BASE_URL: $BASE_URL" 2\n\n')
            
            # Normalize to 3-tuples (name, ftype, dest_or_none)
            _nf = [(t[0], t[1], t[2] if len(t) > 2 else None) for t in info.files]
            hooks   = [(n, ft, d) for n, ft, d in _nf if ft == 'hook']
            scripts = [(n, ft, d) for n, ft, d in _nf if ft == 'script']
            configs = [(n, ft, d) for n, ft, d in _nf if ft == 'config']
            docs    = [(n, ft, d) for n, ft, d in _nf if ft == 'doc']

            def _dest_path(filename, dir_var, dest):
                """Return shell dest path: custom (~ expanded) or type-based dir."""
                if dest:
                    return dest.replace('~', '$HOME')
                return f'{dir_var}/{filename}'

            # Download hooks
            for filename, _, dest in hooks:
                is_executable = not (
                    filename.endswith('-x.py') or
                    filename.endswith('-x.sh') or
                    ('_hook' in filename and not filename.startswith('on-'))
                )
                dp = _dest_path(filename, '$HOOKS_DIR', dest)
                if dest:
                    f.write(f'    mkdir -p "$(dirname "{dp}")"\n')
                f.write(f'    debug_msg "Downloading hook: {filename}" 2\n')
                f.write(f'    curl -fsSL "$BASE_URL/{filename}" -o "{dp}" || {{\n')
                f.write(f'        tw_error "Failed to download {filename}"\n')
                f.write(f'        debug_msg "Download failed: {filename}" 1\n')
                f.write('        return 1\n')
                f.write('    }\n')
                if is_executable:
                    f.write(f'    chmod +x "{dp}"\n')
                f.write(f'    debug_msg "Installed hook: {dp}" 2\n\n')

            # Download scripts
            for filename, _, dest in scripts:
                is_executable = not (filename.endswith('-x.sh') or filename.endswith('-x.py'))
                dp = _dest_path(filename, '$SCRIPTS_DIR', dest)
                if dest:
                    f.write(f'    mkdir -p "$(dirname "{dp}")"\n')
                f.write(f'    debug_msg "Downloading script: {filename}" 2\n')
                f.write(f'    curl -fsSL "$BASE_URL/{filename}" -o "{dp}" || {{\n')
                f.write(f'        tw_error "Failed to download {filename}"\n')
                f.write(f'        debug_msg "Download failed: {filename}" 1\n')
                f.write('        return 1\n')
                f.write('    }\n')
                if is_executable:
                    f.write(f'    chmod +x "{dp}"\n')
                f.write(f'    debug_msg "Installed script: {dp}" 2\n\n')

            # Download configs
            for filename, _, dest in configs:
                dp = _dest_path(filename, '$CONFIG_DIR', dest)
                if dest:
                    f.write(f'    mkdir -p "$(dirname "{dp}")"\n')
                # An existing config is the user's: keep it, put the new default beside it as
                # <name>.new (a reinstall reset everyone's settings, 2026-11-04).
                f.write(f'    debug_msg "Downloading config: {filename}" 2\n')
                f.write(f'    curl -fsSL "$BASE_URL/{filename}" -o "{dp}.new" || {{\n')
                f.write(f'        rm -f "{dp}.new"\n')
                f.write(f'        tw_error "Failed to download {filename}"\n')
                f.write(f'        debug_msg "Download failed: {filename}" 1\n')
                f.write('        return 1\n')
                f.write('    }\n')
                f.write(f'    if [[ ! -f "{dp}" ]]; then\n')
                f.write(f'        mv "{dp}.new" "{dp}"\n')
                f.write(f'        debug_msg "Installed config: {dp}" 2\n')
                f.write(f'    elif cmp -s "{dp}" "{dp}.new"; then\n')
                f.write(f'        rm -f "{dp}.new"\n')
                f.write(f'    else\n')
                f.write(f'        tw_msg "Kept your {filename}; the new default is {filename}.new"\n')
                f.write(f'    fi\n\n')

            # The include chain: only for a config taskwarrior itself must read (included=, or one
            # that sets native keys). Every other config is discrete: its app reads it directly, so
            # an include only adds a way to stop `task` from starting; drop one an older version added.
            std_configs = [n for n, _, d in configs if not d]
            inc_names = included_configs(info, configs)
            if std_configs:
                f.write('    INCLUDED_RC="${TASK_DIR}/config/included.rc"\n')
            for name in std_configs:
                pat = _rc_name_pattern(name)
                if name not in inc_names:
                    f.write(f'    # {name} is discrete: no include (drop one an older version added)\n')
                    f.write('    for rcfile in "$INCLUDED_RC" "$TASKRC"; do\n')
                    f.write(f'        if grep -qE "^[[:space:]]*#?[[:space:]]*include[[:space:]].*/{pat}([[:space:]]|$)" "$rcfile" 2>/dev/null; then\n')
                    f.write(f'            sed -i.bak -E "\\%^[[:space:]]*#?[[:space:]]*include[[:space:]].*/{pat}([[:space:]]|$)%d" "$rcfile"\n')
                    f.write(f'            tw_msg "Took {name} out of the include chain: {info.name} reads its own settings"\n')
                    f.write('        fi\n')
                    f.write('    done\n\n')
                    continue
                f.write(f'    # {name} is included: taskwarrior reads it\n')
                f.write('    if [ "$TASK_DIR" = "$HOME/.task" ]; then\n')
                f.write(f'        INC_PATH="~/.task/config/{name}"\n')
                f.write('    else\n')
                f.write(f'        INC_PATH="${{TASK_DIR}}/config/{name}"\n')
                f.write('    fi\n')
                # Only an active include counts; one commented out (e.g. by tw -r's dangling-include
                # repair) is re-enabled rather than mistaken for "already included".
                f.write(f'    if grep -qE "^[[:space:]]*include[[:space:]].*/{pat}([[:space:]]|$)" "$TASKRC" "$INCLUDED_RC" 2>/dev/null; then\n')
                f.write(f'        tw_msg "Config already included: {name}"\n')
                f.write(f'    elif grep -qE "^[[:space:]]*#[[:space:]]*include[[:space:]].*/{pat}([[:space:]]|$)" "$INCLUDED_RC" 2>/dev/null; then\n')
                f.write(f'        sed -i.bak -E "s|^[[:space:]]*#[[:space:]]*(include[[:space:]].*/{pat})([[:space:]].*)?$|\\1|" "$INCLUDED_RC"\n')
                f.write(f'        tw_msg "Re-enabled config include in included.rc: {name}"\n')
                # ~/.task/... when the task dir is the usual one: included.rc is shared by every
                # station (gittw), and another station's home isn't this one's /home/<user> (4.15.0)
                f.write('    elif [ -f "$INCLUDED_RC" ]; then\n')
                f.write('        echo "include $INC_PATH" >> "$INCLUDED_RC"\n')
                f.write(f'        tw_msg "Added config include to included.rc: {name}"\n')
                f.write('    else\n')
                f.write('        echo "include $INC_PATH" >> "$TASKRC"\n')
                f.write(f'        tw_msg "Added config include to .taskrc: {name}"\n')
                f.write('    fi\n\n')

            # Download docs
            for filename, _, dest in docs:
                section = man_section(filename)
                docname = filename if section else f"{info.name}_{filename}"
                dp = _dest_path(docname, f'$MAN_DIR/man{section}' if section else '$DOCS_DIR', dest)
                if section and not dest:
                    f.write(f'    mkdir -p "$MAN_DIR/man{section}"\n')
                if dest:
                    f.write(f'    mkdir -p "$(dirname "{dp}")"\n')
                f.write('    tw_msg "Downloading documentation..."\n')
                f.write(f'    curl -fsSL "$BASE_URL/{filename}" -o "{dp}" 2>/dev/null || true\n')
                f.write(f'    debug_msg "Downloaded doc: {dp}" 2\n\n')

            # Symlinks (links=): ln -sfn replaces an old link or file in place, so an install
            # over a hand-made link never writes through it
            for name, target, ltype in info.links:
                ldir = LINK_DIRS.get(ltype, '$TASK_DIR')
                f.write(f'    ln -sfn "{target}" "{ldir}/{name}"\n')
                f.write(f'    debug_msg "Linked: {ldir}/{name} -> {target}" 2\n\n')

            # Manifest tracking
            f.write('    # Track in manifest\n')
            f.write('    debug_msg "Writing to manifest" 2\n')
            f.write('    MANIFEST_FILE="${HOME}/.task/config/.tw_manifest"\n')
            f.write('    TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")\n')
            f.write('    mkdir -p "$(dirname "$MANIFEST_FILE")"\n\n')

            # Add manifest entries for each file
            for filename, ftype, dest in _nf:
                if dest:
                    manifest_path = dest.replace('~', '$HOME')
                elif ftype == 'hook':
                    manifest_path = f'$HOOKS_DIR/{filename}'
                elif ftype == 'script':
                    manifest_path = f'$SCRIPTS_DIR/{filename}'
                elif ftype == 'config':
                    manifest_path = f'$CONFIG_DIR/{filename}'
                elif ftype == 'doc' and man_section(filename):
                    manifest_path = f'$MAN_DIR/man{man_section(filename)}/{filename}'
                elif ftype == 'doc':
                    manifest_path = f'$DOCS_DIR/{info.name}_{filename}'
                else:
                    manifest_path = f'$TASK_DIR/{filename}'

                f.write(f'    echo "$APPNAME|$VERSION|{manifest_path}||$TIMESTAMP" >> "$MANIFEST_FILE"\n')
                f.write(f'    debug_msg "Manifest entry: {manifest_path}" 3\n')
            for name, _, ltype in info.links:
                manifest_path = f"{LINK_DIRS.get(ltype, '$TASK_DIR')}/{name}"
                f.write(f'    echo "$APPNAME|$VERSION|{manifest_path}||$TIMESTAMP" >> "$MANIFEST_FILE"\n')
            
            # Finish install function
            f.write('\n')
            
            # Register wrappers if applicable
            if info.type == 'wrapper' and info.wrappers:
                f.write('    # Register wrappers with tw\n')
                f.write('    WRAPPERS_FILE="${HOME}/.task/config/.tw_wrappers"\n')
                f.write('    mkdir -p "$(dirname "$WRAPPERS_FILE")"\n')
                for w in info.wrappers:
                    kw, script, wtype = w['keyword'], w['script'], w['type']
                    f.write(f'    if ! grep -q "^{kw}|" "$WRAPPERS_FILE" 2>/dev/null; then\n')
                    f.write(f'        echo "{kw}|{script}|{info.description}|{wtype}" >> "$WRAPPERS_FILE"\n')
                    f.write(f'        tw_msg "Registered wrapper: {kw} -> {script} ({wtype})"\n')
                    f.write(f'        debug_msg "Registered wrapper in .tw_wrappers" 2\n')
                    f.write('    else\n')
                    f.write(f'        tw_msg "Wrapper already registered: {kw}"\n')
                    f.write('    fi\n')
                f.write('\n')
            
            f.write('    debug_msg "Installation complete" 1\n')
            f.write(f'    tw_success "Installed {info.name} v$VERSION"\n')
            f.write('    echo ""\n')
            readmes = [n for n, _, _ in docs if not man_section(n)]
            if readmes:
                f.write(f'    tw_msg "Documentation: $DOCS_DIR/{info.name}_{readmes[0]}"\n')
            _manual = [n.rsplit('.', 1)[0] for n, _, _ in docs if man_section(n)]
            for n in _manual:
                f.write(f'    tw_msg "Manual: man {n}"\n')
            if _manual:
                f.write(f'    man -w {_manual[0]} >/dev/null 2>&1 || tw_msg "NOTE: man looks in $MAN_DIR once MANPATH has it: export MANPATH=\\"\\$MANPATH:\\$HOME/.task/docs/man\\""\n')
            f.write('    echo ""\n\n')
            f.write('    return 0\n')
            f.write('}\n\n')
            
            # Remove function
            f.write('# ============================================================================\n')
            f.write('# Removal Function\n')
            f.write('# ============================================================================\n\n')
            f.write('remove() {\n')
            f.write(f'    tw_msg "Removing {info.name}..."\n')
            f.write('    debug_msg "Starting removal" 1\n\n')
            f.write('    MANIFEST_FILE="${HOME}/.task/config/.tw_manifest"\n')
            f.write('    if [ ! -f "$MANIFEST_FILE" ]; then\n')
            f.write('        tw_error "Manifest file not found"\n')
            f.write('        return 1\n')
            f.write('    fi\n\n')
            f.write('    # Remove files based on manifest\n')
            f.write('    grep "^$APPNAME|" "$MANIFEST_FILE" | cut -d"|" -f3 | while read -r file; do\n')
            f.write('        if [ -f "$file" ] || [ -L "$file" ]; then   # -L: a link, even dangling\n')
            f.write('            rm "$file"\n')
            f.write('            debug_msg "Removed: $file" 2\n')
            f.write('            tw_msg "Removed: $(basename $file)"\n')
            f.write('        fi\n')
            f.write('    done\n\n')
            
            # Remove from manifest
            f.write('    # Remove from manifest\n')
            f.write('    sed -i.bak "/^$APPNAME|/d" "$MANIFEST_FILE"\n')
            f.write('    debug_msg "Removed from manifest" 2\n\n')
            
            # Remove every config's include: an included one's, or a stale one of a discrete config
            std_configs = [n for n, _, d in configs if not d]
            if std_configs:
                f.write('    # Remove config includes from included.rc and .taskrc\n')
                f.write('    INCLUDED_RC="${TASK_DIR}/config/included.rc"\n')
            for name in std_configs:
                pat = _rc_name_pattern(name)
                f.write('    for rcfile in "$INCLUDED_RC" "$TASKRC"; do\n')
                f.write(f'        if grep -qE "^[[:space:]]*#?[[:space:]]*include[[:space:]].*/{pat}([[:space:]]|$)" "$rcfile" 2>/dev/null; then\n')
                f.write(f'            sed -i.bak -E "\\%^[[:space:]]*#?[[:space:]]*include[[:space:]].*/{pat}([[:space:]]|$)%d" "$rcfile"\n')
                f.write(f'            tw_msg "Removed include of {name} from $(basename "$rcfile")"\n')
                f.write('        fi\n')
                f.write('    done\n')
            if std_configs:
                f.write('\n')

            # Unregister wrappers if applicable
            if info.type == 'wrapper' and info.wrappers:
                f.write('    # Unregister wrappers from tw\n')
                f.write('    WRAPPERS_FILE="${HOME}/.task/config/.tw_wrappers"\n')
                for w in info.wrappers:
                    kw = w['keyword']
                    f.write(f'    if grep -q "^{kw}|" "$WRAPPERS_FILE" 2>/dev/null; then\n')
                    f.write(f'        sed -i.bak "/^{kw}|/d" "$WRAPPERS_FILE"\n')
                    f.write(f'        tw_msg "Unregistered wrapper: {kw}"\n')
                    f.write(f'        debug_msg "Removed wrapper from .tw_wrappers" 2\n')
                    f.write('    fi\n')
                f.write('\n')
            
            f.write(f'    tw_success "Removed {info.name}"\n')
            f.write('    return 0\n')
            f.write('}\n\n')
            
            # Main entry point
            f.write('# ============================================================================\n')
            f.write('# Main\n')
            f.write('# ============================================================================\n\n')
            f.write('case "${1:-install}" in\n')
            f.write('    install)\n')
            f.write('        install\n')
            f.write('        ;;\n')
            f.write('    remove|uninstall)\n')
            f.write('        remove\n')
            f.write('        ;;\n')
            f.write('    *)\n')
            f.write('        echo "Usage: $0 {install|remove}"\n')
            f.write('        exit 1\n')
            f.write('        ;;\n')
            f.write('esac\n')
        
        # Make executable
        os.chmod(install_file, 0o755)
        success(f"Created {install_file} (executable)")
        return True
        
    except Exception as e:
        error(f"Failed to create {install_file}: {e}")
        return False


def cmd_meta(args, info=None) -> tuple:
    """Generate .meta file only. Returns (rc, info) so info can flow to cmd_install."""
    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} --meta")
    msg("=" * 70)
    print()

    if getattr(args, 'dry_run', False):
        name = _get_app_name_from_meta() or Path.cwd().name
        state = check_meta_checksums(Path('.'))
        msg(f"[dry-run] would ask the meta questions and write {name}.meta "
            f"(checksums now: {state})")
        return 0, None

    if info is None:
        info = detect_project_info()
        print()

        info.files = _load_or_detect_files()
        if not info.files:
            return 1, None
        print()

        if not prompt_for_metadata(info):
            return 1, None

        info.checksums = calculate_checksums(info.files)
        if not info.checksums:
            return 1, None
        print()

    if not generate_meta_file(info):
        return 1, None

    print()
    success(".meta file generated!")
    print()
    return 0, info


def cmd_install(args, info=None) -> int:
    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} --install")
    msg("=" * 70)
    print()

    standalone = info is None
    dry_run = bool(getattr(args, 'dry_run', False))

    if info is None:
        info = detect_project_info()
        print()

    # Respect hand-crafted installers — skip generation if the header says HANDCRAFTED,
    # but still sync VERSION= from .meta so the manifest records the right version.
    # The .meta names the app (and its installer); the folder's name often differs
    # (tw-smart-nag-hook holds smart-nag.install).
    name = _get_app_name_from_meta() or info.name
    version = _get_meta_field('version') or info.version
    install_file = Path(f"{name}.install")
    if is_handcrafted(install_file):
        warn(f"{install_file} is marked HANDCRAFTED — skipping installer generation")
        old_text = install_file.read_text()
        new_text = re.sub(r'^VERSION="[^"]*"', f'VERSION="{version}"',
                          old_text, count=1, flags=re.MULTILINE)
        if dry_run:
            if new_text != old_text:
                msg(f"[dry-run] would sync VERSION=\"{version}\" in {install_file}")
            return 0
        if new_text != old_text:
            install_file.write_text(new_text)
            msg(f"Synced VERSION=\"{version}\" in {install_file}")
        else:
            msg(f"VERSION already \"{version}\" in {install_file}")
        # Recalculate checksums in .meta — VERSION sync changed the file content
        meta_file = Path(f"{name}.meta")
        if meta_file.exists():
            meta_text = meta_file.read_text()
            if 'checksums=' in meta_text:
                # Reload files= list from meta to recalculate in correct order
                files_line = next((l for l in meta_text.splitlines() if l.startswith('files=')), None)
                if files_line:
                    file_entries = [e.split(':')[0] for e in files_line[6:].split(',')]
                    new_checksums = []
                    ok = True
                    for fname in file_entries:
                        try:
                            sha = hashlib.sha256(Path(fname).read_bytes()).hexdigest()
                            new_checksums.append(sha)
                        except Exception as e:
                            warn(f"Could not checksum {fname}: {e}")
                            ok = False
                            break
                    if ok:
                        new_cs_line = 'checksums=' + ','.join(new_checksums)
                        new_meta = re.sub(r'^checksums=.*$', new_cs_line,
                                          meta_text, flags=re.MULTILINE)
                        meta_file.write_text(new_meta)
                        msg(f"Updated checksums in {meta_file}")
        return 0

    if dry_run:
        what = f"ask the meta questions, write {name}.meta and " if standalone else ''
        msg(f"[dry-run] would {what}generate {install_file}")
        return 0

    if standalone:
        info.files = _load_or_detect_files()
        if not info.files:
            return 1
        print()

        if not prompt_for_metadata(info):
            return 1

        info.checksums = calculate_checksums(info.files)
        if not info.checksums:
            return 1
        print()

        if not generate_meta_file(info):
            return 1

    if not generate_installer(info):
        return 1

    print()
    success("Installation files generated!")
    print()

    return 0


# ============================================================================
# TESTING
# ============================================================================

TEST_DIRS = ('test', 'tests')


def _count_pytest(project_dir: Path, dirs: list) -> str:
    """How many tests pytest will run in dirs, as '147 ' (it lists them without running any, under a
    second); '' if it can't say, and the run itself then shows why."""
    try:
        out = subprocess.run([sys.executable, '-m', 'pytest', '--collect-only', '-q'] + dirs, cwd=project_dir,
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ''
    m = re.search(r'^(\d+)(?:/\d+)? tests? collected', out, re.M)
    return f'{m.group(1)} ' if m else ''


def _run_pytest(project_dir: Path, dirs: list):
    """Run the pytest suites in dirs, their output shown as it comes (a suite can take minutes).
    True passed, False failed, None not run (no pytest, or nothing collected)."""
    if importlib.util.find_spec('pytest') is None:
        warn(f"pytest isn't installed for {sys.executable}: the tests in {', '.join(dirs)} were NOT run")
        return None
    sys.stdout.flush()
    rc = subprocess.run([sys.executable, '-m', 'pytest', '-q'] + dirs, cwd=project_dir,
                        stdin=subprocess.DEVNULL).returncode
    if rc == 5:                                       # pytest's code for "no tests collected"
        warn(f"pytest found no tests to run in {', '.join(dirs)}")
        return None
    return rc == 0


def cmd_testing(args) -> int:
    """test/ and tests/ alike: each test-*.py / test-*.sh is run as a script, and pytest runs the
    folders that hold test_*.py (4.23.0; before, only the scripts in test/ ran)."""
    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} --testing")
    msg("=" * 70)
    print()

    import subprocess as _sp

    project_dir = Path.cwd()
    report      = StageReport('Testing')

    # ── Discover test files ──────────────────────────────────────────────────
    dirs        = [d for d in TEST_DIRS if (project_dir / d).is_dir()]
    test_files  = [f for d in dirs for ext in ('py', 'sh')
                   for f in sorted((project_dir / d).glob(f'test-*.{ext}'))]
    pytest_dirs = [d for d in dirs if any((project_dir / d).rglob('test_*.py'))]

    if not test_files and not pytest_dirs:
        warn("No test files found in test/ or tests/")
        warn("To scaffold one:")
        warn(f"  cp ~/.task/awesome-taskwarrior/templates/test-python-template.py "
             f"test/test-{project_dir.name}.py")
        warn("  # Edit the file, then re-run --testing")
        report.add_skipped("testing", "no test files — pass (warning only)")
        print()
        return 0  # Warn but don't gate: apps without tests still flow through

    if test_files:
        msg(f"Found {len(test_files)} test script(s):")
        for f in test_files:
            msg(f"  {f.relative_to(project_dir)}")
    if pytest_dirs:
        n = _count_pytest(project_dir, pytest_dirs)
        msg(f"Found {n}pytest test{'' if n == '1 ' else 's'} in {', '.join(d + '/' for d in pytest_dirs)}")
    print()

    # ── Run each test file ───────────────────────────────────────────────────
    passed, failed = [], []

    for tf in test_files:
        msg(f"▶ {tf.name}")
        cmd = [sys.executable, str(tf)] if tf.suffix == '.py' else ['bash', str(tf)]
        result = _sp.run(cmd, capture_output=True, text=True, cwd=project_dir)

        # Show TAP / stdout output (trimmed)
        stdout_lines = result.stdout.strip().splitlines()
        if stdout_lines:
            for line in stdout_lines:
                print(f"    {line}")

        if result.returncode == 0:
            success(f"  PASS: {tf.name}")
            passed.append(tf.name)
            report.add_changed(tf.name, "all tests passed")
        else:
            error(f"  FAIL: {tf.name}  (exit {result.returncode})")
            # Show last few stderr lines for diagnosis
            stderr_lines = result.stderr.strip().splitlines()
            for line in stderr_lines[-8:]:
                warn(f"    {line}")
            failed.append(tf.name)
            report.add_failed(tf.name, f"exit {result.returncode}")

        print()

    if pytest_dirs:
        name = 'pytest ' + ' '.join(d + '/' for d in pytest_dirs)
        msg(f"▶ {name}")
        ok = _run_pytest(project_dir, pytest_dirs)
        if ok:
            success(f"  PASS: {name}")
            passed.append(name)
            report.add_changed(name, "all tests passed")
        elif ok is False:
            error(f"  FAIL: {name}")
            failed.append(name)
            report.add_failed(name, "see its output above")
        else:
            report.add_skipped(name, "not run")
        print()

    # ── Summary ──────────────────────────────────────────────────────────────
    total = len(passed) + len(failed)
    if failed:
        error(f"Testing: {len(failed)}/{total} FAILED  "
              f"({', '.join(failed)})")
        report.print_summary()
        print()
        return 1

    if not passed:
        warn("Testing: nothing was run")
    else:
        success(f"Testing: {len(passed)}/{total} passed")
    print()
    return 0


# ============================================================================
# GITIGNORE — ensure fleet-standard .gitignore is present
# ============================================================================

# Patterns that every fleet project .gitignore should contain
_REQUIRED_GITIGNORE_PATTERNS = ['logs/', 'dev/', 'claude/', '*.orig', '__pycache__/']

# Directories to untrack if they were committed before .gitignore was in place
_DIRS_TO_UNTRACK = ['dev', 'claude', 'logs']


def _git_ls_tracked(project_dir: Path, *dirs) -> list:
    """Return list of tracked files inside the given dir names."""
    import subprocess as _sp
    result = _sp.run(
        ['git', 'ls-files'] + list(dirs),
        capture_output=True, text=True, cwd=project_dir
    )
    return [l for l in result.stdout.splitlines() if l.strip()]


def _git_rm_cached(project_dir: Path, *dirs) -> bool:
    """Untrack dirs from git index (files remain on disk). Returns True on success."""
    import subprocess as _sp
    result = _sp.run(
        ['git', 'rm', '--cached', '-r', '--quiet'] + list(dirs),
        capture_output=True, text=True, cwd=project_dir
    )
    return result.returncode == 0


def cmd_gitignore(args) -> int:
    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} --gitignore")
    msg("=" * 70)
    print()

    dry_run = getattr(args, 'dry_run', False)
    report = StageReport('Gitignore')
    project_dir = Path.cwd()
    gitignore_path = project_dir / '.gitignore'
    template_path = SCRIPT_DIR / 'templates' / 'fleet.gitignore'
    is_git_repo = _git(project_dir, 'rev-parse', '--git-dir').returncode == 0

    # ── Step 1: ensure .gitignore exists and has required patterns ──────────
    if not gitignore_path.exists():
        if template_path.exists():
            if not dry_run:
                import shutil
                shutil.copy(template_path, gitignore_path)
            prefix = "[dry-run] " if dry_run else ""
            success(f"{prefix}Created .gitignore (from templates/fleet.gitignore)")
            report.add_changed(".gitignore", "created from fleet template")
        else:
            warn("No .gitignore found and templates/fleet.gitignore is missing")
            warn(f"Expected template at: {template_path}")
            report.add_flagged("No .gitignore", f"template missing at {template_path}")
    else:
        content = gitignore_path.read_text()
        missing = [p for p in _REQUIRED_GITIGNORE_PATTERNS if p not in content]
        if missing:
            if dry_run:
                msg(f"  [dry-run] would append {len(missing)} missing pattern(s): "
                    f"{', '.join(missing)}")
                report.add_changed("[dry-run]", f"would append: {', '.join(missing)}")
            else:
                with open(gitignore_path, 'a') as f:
                    f.write('\n# Added by make-awesome.py --gitignore\n')
                    for p in missing:
                        f.write(f"{p}\n")
                success(f"Appended {len(missing)} missing pattern(s) to .gitignore: "
                        f"{', '.join(missing)}")
                report.add_changed(".gitignore", f"appended: {', '.join(missing)}")
        else:
            success(".gitignore present with all required patterns")
            report.add_skipped(".gitignore", "all required patterns present")

    # ── Step 2: untrack dirs that are committed but should be ignored ───────
    if is_git_repo:
        existing_dirs = [d for d in _DIRS_TO_UNTRACK if (project_dir / d).exists()]
        if existing_dirs:
            tracked = _git_ls_tracked(project_dir, *existing_dirs)
            if tracked:
                msg(f"  Found {len(tracked)} tracked file(s) in ignored dirs "
                    f"({', '.join(existing_dirs)}) — untracking from git index:")
                for f in tracked[:8]:
                    msg(f"    {f}")
                if len(tracked) > 8:
                    msg(f"    ... and {len(tracked) - 8} more")

                if dry_run:
                    msg(f"  [dry-run] would run: git rm --cached -r {' '.join(existing_dirs)}")
                    report.add_changed("[dry-run]", f"would untrack {len(tracked)} files")
                else:
                    if _git_rm_cached(project_dir, *existing_dirs):
                        success(f"  Untracked {len(tracked)} file(s) from git index "
                                f"(files kept on disk)")
                        report.add_changed(
                            f"Untracked {len(tracked)} files",
                            f"from {', '.join(d + '/' for d in existing_dirs)}")
                    else:
                        warn("  git rm --cached failed — manual cleanup may be needed")
                        report.add_flagged("git rm --cached failed",
                                           f"dirs: {', '.join(existing_dirs)}")
            else:
                msg(f"  No tracked files in ignored dirs — index is clean")
    else:
        msg("  (not a git repo — skipping index cleanup)")

    report.print_summary()
    print()
    return 0


# ============================================================================
# STDHELP (Stub)
# ============================================================================

def cmd_stdhelp(args) -> int:
    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} --stdhelp")
    msg("=" * 70)
    print()
    warn("Help standardisation not yet implemented")
    print()
    return 0


# ============================================================================
# PUSH (Git + Registry)
# ============================================================================

def _commits_behind(path: Path):
    """Fetch path's upstream and return the commits it has that HEAD doesn't, as "sha subject" lines.

    [] when level or ahead, or with no upstream branch (the push reports that itself).
    None when it couldn't fetch (offline)."""
    if _git(path, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}').returncode != 0:
        return []
    try:
        # a plain fetch uses the branch's own remote
        fetched = subprocess.run(['git', 'fetch', '-q'], cwd=path, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return None
    if fetched.returncode != 0:
        return None
    return _git(path, 'log', '--format=%h %s', 'HEAD..@{u}').stdout.splitlines()


def pull_first(dry_run: bool = False) -> bool:
    """Before a publish changes anything: bring in commits GitHub has and this clone doesn't (4.26.0).

    True to go on. A clean tree is offered `git pull --rebase`; uncommitted edits, a "no" or a failed
    rebase stop the run with the repo as it was (2026-12-28: a PR merged on GitHub, then timelog 2.2.3
    committed without it; only the push noticed, leaving diverged branches)."""
    here = Path('.')
    behind = _commits_behind(here)
    if behind is None:
        warn("Can't reach the remote to look for new commits: going on (a push would fail safely)")
        return True
    if not behind:
        return True

    n = f"{len(behind)} commit{'s' if len(behind) != 1 else ''}"
    warn(f"GitHub has {n} you don't have:")
    for line in behind[:10]:
        print(f"    {line}")
    if len(behind) > 10:
        print(f"    ... and {len(behind) - 10} more")

    dirty = _git(here, 'status', '--porcelain', '--untracked-files=no').stdout.strip()
    if dry_run:
        msg("[dry-run] would stop: you have uncommitted edits" if dirty
            else "[dry-run] would offer to pull them in first (git pull --rebase)")
        print()
        return True
    if dirty:
        error("Stopped before changing anything: you have uncommitted edits. Either\n"
              "    commit them, then: git pull --rebase\n"
              "    or set them aside and put them back in one go: git pull --rebase --autostash\n"
              "  and run this again")
        return False

    try:
        reply = input("Pull them in first (git pull --rebase)? [Y/n]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        reply = 'n'
    if reply not in ('', 'y', 'yes'):
        error("Stopped before changing anything: GitHub would refuse the push. When ready: git pull --rebase")
        return False

    rebased = _git(here, 'rebase', '@{u}')            # already fetched: the rest of git pull --rebase
    if rebased.returncode == 0:
        success(f"Pulled in {n}")
        print()
        return True
    clashes = _git(here, 'diff', '--name-only', '--diff-filter=U').stdout.split('\n')
    clashes = [c for c in clashes if c]
    if clashes:
        aborted = _git(here, 'rebase', '--abort')
        error(f"Your commits and GitHub's both change: {', '.join(clashes)}")
        if aborted.returncode != 0:
            error(f"git rebase --abort failed too: {aborted.stderr.strip()}\n  Look at: git status")
            return False
    else:
        print(rebased.stderr.rstrip(), file=sys.stderr)
        if _git(here, 'rev-parse', '-q', '--verify', 'REBASE_HEAD').returncode == 0:
            _git(here, 'rebase', '--abort')
    error("Stopped: nothing published, and your repo is as it was. Run git pull --rebase, sort it out, "
          "then run this again")
    return False


def push_project_repo(commit_msg: str) -> bool:
    """Show status, confirm, git add/commit/push the project repo."""
    try:
        result = subprocess.run(['git', 'status', '--short'],
                              capture_output=True, text=True, check=True)

        if not result.stdout.strip():
            msg("Working tree clean, nothing to commit")
            ahead = subprocess.run(['git', 'rev-list', '--count', '@{u}..HEAD'],
                                   capture_output=True, text=True)
            if ahead.returncode != 0:
                error("No upstream branch: nothing pushed (git push -u origin <branch> once)")
                return False
            if ahead.stdout.strip() in ('', '0'):
                msg("Already pushed (will still update registry)")
                return True
            # 4.16.2: commits made before --push were never pushed, and the registry named a
            # version GitHub didn't have (gittw 0.3.5, mobilize 0.6.2, 2026-10-23)
            msg(f"{ahead.stdout.strip()} commit(s) not pushed yet")
            return _git_push_project()

        msg("Files to be committed:")
        print(result.stdout)

        try:
            response = input("Commit and push these files? [Y/n]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            msg("Cancelled")
            return False
        if response == 'n':
            # 4.20.0: this used to say "Skipping project commit" and go on to push the registry,
            # which then promised files GitHub didn't have (vit 1.4.11, 2026-12-08)
            msg("Not committed: nothing pushed")
            return False

        msg("Git add...")
        subprocess.run(['git', 'add', '.'], check=True)
        if subprocess.run(['git', 'diff', '--cached', '--quiet']).returncode == 0:
            msg("Nothing to commit after staging")
            return True

        # 4.21.0: the hook's output passes through. Under capture_output vit's ~2 min pre-commit
        # suite put nothing on screen, --push looked hung, and a Ctrl-C there began 2026-12-08's
        # half-release.
        msg(f"Commit: {commit_msg}")
        if _hook_exists('pre-commit'):
            msg("  the repo's pre-commit hook runs now; its output follows (it can take a while)")
        sys.stdout.flush()
        if subprocess.run(['git', 'commit', '-m', commit_msg]).returncode != 0:
            error("Git commit failed (see above)")
            return False

        return _git_push_project()

    except Exception as e:
        error(f"Git failed: {e}")
        return False


def _git_push_project() -> bool:
    msg("Push...")
    if _hook_exists('pre-push'):
        msg("  the repo's pre-push hook runs now; its output follows")
    sys.stdout.flush()
    if subprocess.run(['git', 'push'], env=_PUBLISH_ENV()).returncode != 0:
        error("Git push failed (see above)")
        return False
    success("Project pushed")
    return True


def _hook_exists(name: str, path: Path = None) -> bool:
    """The repo at path (default cwd) has an executable git hook called name (core.hooksPath honoured)."""
    r = subprocess.run(['git', 'rev-parse', '--git-path', f'hooks/{name}'],
                       cwd=path, capture_output=True, text=True)
    if r.returncode != 0:
        return False
    hook = Path(r.stdout.strip())
    if not hook.is_absolute():
        hook = (path or Path('.')) / hook
    return hook.is_file() and os.access(hook, os.X_OK)


def _PUBLISH_ENV() -> dict:
    """The environment for make-awesome's own app push: tells fleet-pre-push this is a publish, so
    the pushed code need only match the pushed .meta (the registry follows it)."""
    return {**os.environ, 'MAKE_AWESOME_PUBLISH': '1'}


def install_fleet_hook(path: Path, dry_run: bool = False) -> str:
    """Link lib/fleet-pre-push as the repo's pre-push hook (4.22.0, anti-drift B).

    'installed' (linked), 'present' (already ours), 'chained' (the repo's own pre-push moved to
    pre-push.local, which ours runs first), 'conflict' (a pre-push and a pre-push.local both exist:
    left alone), 'not-a-repo'. With dry_run, says what it would do and changes nothing."""
    if not path.is_dir():
        return 'not-a-repo'
    r = subprocess.run(['git', 'rev-parse', '--git-path', 'hooks/pre-push'],
                       cwd=path, capture_output=True, text=True)
    if r.returncode != 0:
        return 'not-a-repo'
    hook = Path(r.stdout.strip())
    if not hook.is_absolute():
        hook = path / hook
    local = hook.with_name('pre-push.local')
    if hook.is_symlink() and hook.resolve() == FLEET_PRE_PUSH.resolve():
        return 'present'
    if hook.exists() or hook.is_symlink():
        if local.exists():
            return 'conflict'
        if not dry_run:
            hook.rename(local)
            hook.symlink_to(FLEET_PRE_PUSH)
        return 'chained'
    if not dry_run:
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.symlink_to(FLEET_PRE_PUSH)
    return 'installed'


def _say_hook(name: str, status: str, dry_run: bool = False):
    if dry_run and status in ('installed', 'chained'):
        msg(f"  [{name}] [dry-run] would install the pre-push guard"
            + (" (the repo's own pre-push moved to pre-push.local)" if status == 'chained' else ''))
        return
    text = {'installed': 'pre-push guard installed',
            'present':   'pre-push guard present',
            'chained':   "pre-push guard installed; the repo's own pre-push moved to pre-push.local, run first",
            'conflict':  'pre-push guard NOT installed: pre-push and pre-push.local both exist',
            'not-a-repo': 'not a git repo'}[status]
    (warn if status in ('conflict', 'not-a-repo') else msg)(f"  [{name}] {text}")


def cmd_fleet_hooks(apps: list, dry_run: bool = False) -> int:
    """--fleet --hooks: link the pre-push guard into every fleet app's repo."""
    for app in apps:
        if app.get('skip'):
            continue
        _say_hook(app['name'], install_fleet_hook(app['path'], dry_run), dry_run)
    return 0


_RAW_RETRY_WAIT = 5     # seconds between tries when raw GitHub doesn't serve a just-pushed SHA yet


def _fetch_url(url: str):
    """The bytes at url, or None (any HTTP or network error)."""
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.read()
    except Exception:
        return None


def _meta_entries(meta_file: Path) -> list:
    """(name, type, checksum) for each files= entry, the checksum '' when checksums= is short."""
    fields = _meta_fields(meta_file.read_text(errors='replace'))
    sums = [c.strip() for c in fields.get('checksums', '').split(',')]
    out = []
    for i, entry in enumerate(e for e in fields.get('files', '').split(',') if e.strip()):
        parts = entry.strip().split(':')
        out.append((parts[0], parts[1] if len(parts) > 1 else '', sums[i] if i < len(sums) else ''))
    return out


def _verify_published(path: Path) -> bool:
    """After a publish: fetch each files= entry from raw GitHub at the app's HEAD SHA (exact, no branch
    cache) and compare with the .meta's checksums (4.21.0, anti-drift A.3). A code entry that differs
    or isn't served is a failure; a :doc only a note, since tw never checks doc checksums."""
    meta_file = next(path.glob('*.meta'), None)
    if not meta_file:
        return True
    base = _meta_fields(meta_file.read_text(errors='replace')).get('base_url', '')
    if not base.startswith(_RAW_PREFIX) or len(base[len(_RAW_PREFIX):].split('/')) < 3:
        warn(f"Can't check what GitHub serves: base_url isn't raw GitHub ({base or 'none'})")
        return True
    owner, repo = base[len(_RAW_PREFIX):].split('/')[:2]
    head = _git(path, 'rev-parse', 'HEAD').stdout.strip()
    import time
    bad, notes, entries = [], [], _meta_entries(meta_file)
    msg(f"Checking what GitHub serves at {head[:7]}...")
    for name, ftype, want in entries:
        url = f"{_RAW_PREFIX}{owner}/{repo}/{head}/{name}"
        data = None
        for attempt in range(3):
            data = _fetch_url(url)
            if data is not None:
                break
            time.sleep(_RAW_RETRY_WAIT)
        problem = 'not served' if data is None else (
            'differs from the checksum' if want and hashlib.sha256(data).hexdigest() != want else '')
        if problem:
            (notes if ftype == 'doc' else bad).append(f"{name} ({ftype}): {problem}")
    for n in notes:
        msg(f"  note: {n} (a doc: tw doesn't check it)")
    for b in bad:
        error(f"  {b}")
    if bad:
        error(f"GitHub doesn't serve what the registry says: tw -I {meta_file.stem} would fail")
        return False
    success(f"GitHub serves what the registry says ({len(entries)} file(s) at {head[:7]})")
    return True


_RAW_PREFIX = 'https://raw.githubusercontent.com/'


def _app_landed(path: Path):
    """None when what tw -I fetches is the app's HEAD, else why not (4.20.0, anti-drift A.1).

    "Landed": no tracked file is uncommitted, and the branch base_url names, on the repo= remote,
    has HEAD. Without repo=/base_url (or a base_url not on raw GitHub), the upstream is the judge.
    The registry is pushed only after this, so it never promises files GitHub doesn't have
    (2026-12-08: vit's registry entry went out while vit.meta sat uncommitted)."""
    dirty = _git(path, 'status', '--porcelain', '--untracked-files=no').stdout.splitlines()
    if dirty:
        names = ', '.join(l[3:] for l in dirty[:5]) + (' …' if len(dirty) > 5 else '')
        return f"uncommitted: {names}"

    meta_file = next(path.glob('*.meta'), None)
    fields = _meta_fields(meta_file.read_text(errors='replace')) if meta_file else {}
    url, base = fields.get('repo', ''), fields.get('base_url', '')
    branch = '/'.join(base[len(_RAW_PREFIX):].split('/')[2:]) if base.startswith(_RAW_PREFIX) else ''
    if not (url and branch):
        up = _git(path, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}')
        if up.returncode != 0:
            return "no repo=/base_url in the .meta and no upstream branch"
        url, _, branch = up.stdout.strip().partition('/')

    fetched = _git(path, 'fetch', '-q', url, f'refs/heads/{branch}')
    if fetched.returncode != 0:
        last = (fetched.stderr.strip().splitlines() or ['?'])[-1]
        return f"can't fetch {branch} from {url}: {last}"
    if _git(path, 'merge-base', '--is-ancestor', 'HEAD', 'FETCH_HEAD').returncode != 0:
        head = _git(path, 'rev-parse', '--short', 'HEAD').stdout.strip()
        return f"{branch} on {url} doesn't have HEAD ({head})"
    return None


def registry_index_text(registry_path: Path) -> str:
    """registry.d/index.json's content: every app's .meta text, verbatim, by name. tw reads it in one
    request for tw -l / -i / --tags (its own parser reads the text, so there is one format)."""
    metas = {p.stem: p.read_text() for p in sorted((registry_path / 'registry.d').glob('*.meta'))}
    recipes = {p.stem: p.read_text() for p in sorted((registry_path / 'recipes').glob('*.recipe'))}   # tw --recipe
    packs = {p.stem: p.read_text() for p in sorted((registry_path / 'registry.d').glob('*.pack'))}         # tw --packs
    import json
    return json.dumps({'format': 1, 'metas': metas, **({'recipes': recipes} if recipes else {}), **({'packs': packs} if packs else {})},
                      indent=1, sort_keys=True) + '\n'


def pack_trouble(app_path: Path, name: str) -> str:
    """What tw would say about the app's NAME.pack (its follow-up steps, CONVENTIONS 15); '' when it's fine or there is none."""
    pack = app_path / f'{name}.pack'
    others = [p.name for p in app_path.glob('*.pack') if p != pack]
    if others:
        return f"{', '.join(others)}: a pack is named after its app, {name}.pack"
    if not pack.is_file():
        return ''
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader('tw_for_packs', str(SCRIPT_DIR / 'tw'))
    tw = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    dont, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        loader.exec_module(tw)
        return '' if tw.Pack(pack.read_text(), name).steps else f'{pack.name}: no steps in it'
    except (ValueError, UnicodeDecodeError) as e:
        return str(e)
    finally:
        sys.dont_write_bytecode = dont


def copy_pack(app_path: Path, name: str, registry_path: Path) -> list:
    """The app's pack to registry.d/, or its removal there. Returns the changed file, as git add takes it."""
    import shutil
    src, dest = app_path / f'{name}.pack', registry_path / 'registry.d' / f'{name}.pack'
    if src.is_file():
        if dest.is_file() and dest.read_bytes() == src.read_bytes():
            return []
        shutil.copy(src, dest)
    elif dest.is_file():
        dest.unlink()
    else:
        return []
    return [f'registry.d/{dest.name}']


def write_registry_index(registry_path: Path) -> bool:
    """Rewrite registry.d/index.json from registry.d/*.meta. True when it changed."""
    index = registry_path / 'registry.d' / 'index.json'
    text = registry_index_text(registry_path)
    if index.exists() and index.read_text() == text:
        return False
    index.write_text(text)
    return True


# README.md's list of extensions is written from registry.d/*.meta, between these two lines
# (djp 2026-11-05: the hand-kept list had drifted, tw2nb v0.1.0 when 1.5.1 was out). Wherever
# index.json is written, so is this; edit the .meta files, never the list.
README_LIST_START = '<!-- extensions: written by make-awesome.py --index from registry.d/*.meta; edit those, not this list -->'
README_LIST_END = '<!-- /extensions -->'
_README_TYPE_ORDER = ('hook', 'wrapper', 'script')


def _meta_fields(text: str) -> dict:
    """A .meta's key=value lines (the first of each key; comments and blanks skipped)."""
    out = {}
    for line in text.splitlines():
        if line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        out.setdefault(key.strip(), value.strip())
    return out


def readme_extensions_text(registry_path: Path) -> str:
    """The README's list: one ### group per type (hooks, wrappers, scripts, then any other),
    one line per app by name: [name](repo) vVERSION — description."""
    groups = {}
    for p in sorted((registry_path / 'registry.d').glob('*.meta')):
        f = _meta_fields(p.read_text())
        name = f.get('name') or p.stem
        head = f"[{name}]({f['repo']})" if f.get('repo') else name
        line = f"- {head} v{f.get('version', '?')} — {f.get('description', '')}".rstrip(' —')
        groups.setdefault(f.get('type', 'other') or 'other', []).append((name.lower(), line))
    order = [t for t in _README_TYPE_ORDER if t in groups] + sorted(set(groups) - set(_README_TYPE_ORDER))
    parts = []
    for t in order:
        parts.append(f"### {t.capitalize()}s\n\n" + '\n'.join(l for _, l in sorted(groups[t])) + '\n')
    return '\n'.join(parts)


def readme_with_extensions(text: str, registry_path: Path) -> str:
    """text with the list between the markers rewritten; unchanged when the markers aren't there."""
    if README_LIST_START not in text or README_LIST_END not in text:
        return text
    head, rest = text.split(README_LIST_START, 1)
    _, tail = rest.split(README_LIST_END, 1)
    return f"{head}{README_LIST_START}\n\n{readme_extensions_text(registry_path)}\n{README_LIST_END}{tail}"


def write_readme_extensions(registry_path: Path) -> bool:
    """Rewrite README.md's list of extensions from registry.d/*.meta. True when it changed."""
    readme = registry_path / 'README.md'
    if not readme.exists():
        return False
    text = readme.read_text()
    new = readme_with_extensions(text, registry_path)
    if new == text:
        return False
    readme.write_text(new)
    return True


def cmd_index() -> int:
    """--index: regenerate registry.d/index.json and README.md's list of extensions [fleet-mode only]."""
    if write_registry_index(SCRIPT_DIR):
        success("registry.d/index.json updated")
    else:
        msg("registry.d/index.json already current")
    if write_readme_extensions(SCRIPT_DIR):
        success("README.md's list of extensions updated")
    else:
        msg("README.md's list of extensions already current")
    return 0


def push_registry(project_name: str) -> bool:
    """Copy .install/.meta to registry repo, commit --only those files, push."""
    registry_path = Path.home() / 'dev' / 'awesome-taskwarrior'

    if not registry_path.exists():
        error(f"Registry not found: {registry_path}")
        return False

    # Resolve file paths BEFORE any chdir
    original_dir = Path.cwd()
    install_file = original_dir / f"{project_name}.install"
    meta_file = original_dir / f"{project_name}.meta"

    if not install_file.exists():
        error(f"Install file not found: {install_file}")
        return False

    if not meta_file.exists():
        error(f"Meta file not found: {meta_file}")
        return False

    try:
        import shutil

        # Self-referential: cwd IS the registry — project commit already done, nothing more to do
        if original_dir.resolve() == registry_path.resolve():
            msg("Self-push: registry sync skipped (awesome-taskwarrior is not a managed app)")
            return True

        # Copy to registry directories
        msg("Copying to registry...")
        shutil.copy(install_file, registry_path / 'installers' / install_file.name)
        shutil.copy(meta_file, registry_path / 'registry.d' / meta_file.name)
        success(f"Copied {install_file.name} -> installers/")
        success(f"Copied {meta_file.name} -> registry.d/")
        pack = copy_pack(original_dir, project_name, registry_path)
        if pack:
            success(f"Updated {pack[0]}")
        if write_registry_index(registry_path):
            success("Updated registry.d/index.json")
        if write_readme_extensions(registry_path):
            success("Updated README.md's list of extensions")

        # Switch to registry repo
        os.chdir(registry_path)

        # Stage only our files
        subprocess.run(['git', 'add',
                       f'installers/{install_file.name}',
                       f'registry.d/{meta_file.name}', *pack, 'registry.d/index.json', 'README.md'], check=True)

        # Commit --only so other dirty files in the registry are untouched
        result = subprocess.run(['git', 'commit', '--only', '-m',
                               f"Updated {project_name}",
                               f'installers/{install_file.name}',
                               f'registry.d/{meta_file.name}', *pack, 'registry.d/index.json', 'README.md'],
                              capture_output=True, text=True)

        if result.returncode != 0:
            if 'nothing to commit' in result.stdout or 'nothing to commit' in result.stderr:
                msg("Registry files unchanged, nothing to commit")
                os.chdir(original_dir)
                return True
            else:
                error("Registry commit failed")
                print(result.stderr)
                os.chdir(original_dir)
                return False

        msg("Push registry...")
        result = subprocess.run(['git', 'push'],
                              capture_output=True, text=True)

        if result.returncode != 0:
            error("Registry push failed")
            print(result.stderr)
            os.chdir(original_dir)
            return False

        success("Registry updated")
        os.chdir(original_dir)
        return True

    except Exception as e:
        error(f"Registry update failed: {e}")
        try:
            os.chdir(original_dir)
        except:
            pass
        return False


def cmd_push(args, commit_msg: str = None) -> int:
    """Push project repo and update registry."""
    # Get project name from .meta file
    meta_files = list(Path('.').glob('*.meta'))
    if not meta_files:
        error("No .meta file found. Run --install first.")
        return 1

    meta_file = meta_files[0]
    project_name = meta_file.stem

    # Default commit message if none provided
    if not commit_msg:
        commit_msg = f"Update {project_name}"

    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} --push")
    msg(f"Project: {project_name}")
    msg(f"Message: {commit_msg}")
    msg("=" * 70)
    print()

    trouble = pack_trouble(Path('.'), project_name)
    if trouble:
        error(f"{trouble}. Nothing pushed")
        return 1

    if getattr(args, 'dry_run', False):
        return _push_dry_run(project_name)

    # Only named here: --push runs no tests, so a refreshed copy would go out untested
    for f, _, why in stale_libs():
        warn(f"{f}: {why}. make-awesome.py --libs refreshes it; then test")

    # The registry's checksums must be the files' that get pushed (4.16.2: a plain --push
    # copied a .meta still holding the last release's checksums)
    recalculate_meta_checksums(Path('.'))

    # Step 1: Push the project repo
    msg("--- Project repo ---")
    status = install_fleet_hook(Path('.'))
    if status != 'present':
        _say_hook(project_name, status)
    if not push_project_repo(commit_msg):
        error("Stopped: the registry is unchanged")
        return 1
    # The registry follows the app, never leads (4.20.0): tw -I must find these files on GitHub
    reason = _app_landed(Path('.'))
    if reason:
        error(f"The app hasn't landed where tw -I fetches it: {reason}")
        error("Stopped: the registry is unchanged")
        return 1
    print()

    # Step 2: Copy to registry and push (no-op when self-push)
    msg("--- Registry ---")
    if not push_registry(project_name):
        return 1

    if Path('.').resolve() != (Path.home() / 'dev' / 'awesome-taskwarrior').resolve():
        print()
        if not _verify_published(Path('.')):
            return 1

    print()
    success("Push complete!")
    msg("tw -I/-u fetch the branch head, which raw GitHub may serve stale for ~5 min: tw -u after that")
    print()

    return 0


def _push_dry_run(project_name: str) -> int:
    """--push --dry-run: say what would be committed, copied and pushed; touch nothing."""
    msg("[dry-run] Nothing will be committed, copied or pushed")
    print()
    msg("--- Project repo ---")
    status = subprocess.run(['git', 'status', '--short'], capture_output=True, text=True)
    if status.returncode != 0:
        error(f"git status failed: {status.stderr.strip()}")
        return 1
    if status.stdout.strip():
        msg("[dry-run] would commit and push:")
        print(status.stdout.rstrip())
    else:
        msg("[dry-run] working tree clean: no project commit")
    # A real --push recalculates them first (4.16.2), so a mismatch is only news, not a fault
    checks = check_meta_checksums(Path('.'))
    if checks == 'mismatch':
        msg("[dry-run] would recalculate the .meta checksums (they don't match the files) and commit the .meta")
    elif checks == 'error':
        meta = next(Path('.').glob('*.meta'), None)
        files = next((l[6:] for l in meta.read_text().splitlines() if l.startswith('files=')), '') if meta else ''
        missing = [f for f in (e.split(':')[0] for e in files.split(',') if e) if not Path(f).is_file()]
        warn("[dry-run] .meta checksums can't be checked: "
             + (f"missing {', '.join(missing)}" if missing else "files= and checksums= differ in length"))
    print()
    msg("--- Registry ---")
    registry_path = Path.home() / 'dev' / 'awesome-taskwarrior'
    for local, dest in ((Path(f"{project_name}.install"), registry_path / 'installers'),
                        (Path(f"{project_name}.meta"), registry_path / 'registry.d'),
                        (Path(f"{project_name}.pack"), registry_path / 'registry.d')):
        target = dest / local.name
        if not local.exists():
            continue
        if not target.exists():
            msg(f"[dry-run] would add {target.relative_to(registry_path)}")
        elif target.read_bytes() != local.read_bytes():
            msg(f"[dry-run] would update {target.relative_to(registry_path)}")
        else:
            msg(f"[dry-run] {target.relative_to(registry_path)} unchanged")
    msg("[dry-run] would regenerate registry.d/index.json and push the registry if anything changed")
    _dry_run_drift(project_name, registry_path / 'registry.d' / f"{project_name}.meta")
    print()
    return 0


def _dry_run_drift(project_name: str, reg_meta: Path):
    """--dry-run: the files= entries whose contents differ from the registry's checksums, by kind,
    and the version against the registry's (4.21.0, anti-drift A.4)."""
    meta = Path(f"{project_name}.meta")
    if not meta.exists() or not reg_meta.exists():
        return
    reg_sums = {n: c for n, _, c in _meta_entries(reg_meta)}
    code, docs = [], []
    for name, ftype, _ in _meta_entries(meta):
        try:
            now = hashlib.sha256(Path(name).read_bytes()).hexdigest()
        except OSError:
            continue
        if reg_sums.get(name) != now:
            (docs if ftype == 'doc' else code).append(name)
    if code or docs:
        msg("[dry-run] changed since the registry's checksums:")
        if code:
            msg(f"[dry-run]   code: {', '.join(code)} (tw -I fails on these until the registry has them)")
        if docs:
            msg(f"[dry-run]   doc:  {', '.join(docs)}")
    else:
        msg("[dry-run] files match the registry's checksums")
    mine = _meta_fields(meta.read_text(errors='replace')).get('version', '?')
    theirs = _meta_fields(reg_meta.read_text(errors='replace')).get('version', '?')
    if mine == theirs and (code or docs):
        msg(f"[dry-run] version {mine} unchanged: tw -I gets the new files, tw -u won't offer them")
    elif mine == theirs:
        msg(f"[dry-run] version {mine} unchanged")
    else:
        msg(f"[dry-run] version {theirs} -> {mine}: tw -u will offer it")


# ============================================================================
# PIPELINE
# ============================================================================
# --nointeract: scan hooks for interactive patterns, check/inject TW_NOINTERACT
# ============================================================================

_INTERACTIVE_PATTERNS = [
    (r'open\s*\(\s*[\'\"]/dev/tty', 'opens /dev/tty'),
    (r'os\.open\s*\([^,]*tty',      'opens /dev/tty via os.open'),
    (r'\binput\s*\(',               'uses input()'),
    (r'\bgetpass\s*\(',             'uses getpass()'),
    (r'\bgetchar\s*\(',             'uses getchar()'),
    (r'subprocess.*\bfzf\b',        'spawns fzf'),
    (r'subprocess.*\bwhiptail\b',   'spawns whiptail'),
    (r'subprocess.*\bdialog\b',     'spawns dialog'),
    (r'\bcurses\b',                 'uses curses'),
    (r'hledger.*add',               'launches hledger add'),
]

_NOINTERACT_GUARD = r'TW_NOINTERACT'
_OLD_GUARD        = r'TW_WEB'
_PTY_SIGNAL       = r'tw_needs_pty'

_FIX_TEMPLATE = '''\
    if os.environ.get('TW_NOINTERACT'):
        import json as _json, sys as _sys
        _sys.stderr.write(_json.dumps({{
            'type': 'tw_needs_pty',
            'cmd':  os.environ.get('TW_PREFLIGHT_CMD', ''),
        }}) + '\\n')
        {exit_call}
'''


def _scan_file_nointeract(filepath: Path):
    """Return dict with scan results for one Python file."""
    import re
    try:
        src = filepath.read_text()
    except OSError:
        return None

    lines = src.splitlines()
    hits = []
    for i, line in enumerate(lines, 1):
        for pattern, label in _INTERACTIVE_PATTERNS:
            if re.search(pattern, line):
                hits.append((i, line.strip(), label))
                break

    has_nointeract = bool(re.search(_NOINTERACT_GUARD, src))
    has_old_guard  = bool(re.search(_OLD_GUARD, src))
    has_pty_signal = bool(re.search(_PTY_SIGNAL, src))

    return {
        'file':           filepath,
        'hits':           hits,
        'has_nointeract': has_nointeract,
        'has_pty_signal': has_pty_signal,
        'has_old_guard':  has_old_guard,
    }


def _apply_nointeract_fix(filepath: Path, result: dict, dry_run: bool) -> bool:
    """Inject TW_NOINTERACT guard before the first interactive line."""
    import re
    src = filepath.read_text()
    lines = src.splitlines(keepends=True)
    first_hit_line = result['hits'][0][0]  # 1-based

    # Detect indentation of the target line
    target = lines[first_hit_line - 1]
    indent = len(target) - len(target.lstrip())
    ind = ' ' * indent

    # Detect exit style: sys.exit(1) or return 1
    exit_call = 'sys.exit(1)' if 'sys.exit' in src else 'return 1'

    guard = (
        f"{ind}if os.environ.get('TW_NOINTERACT'):\n"
        f"{ind}    import json as _json\n"
        f"{ind}    print(_json.dumps({{\n"
        f"{ind}        'type': 'tw_needs_pty',\n"
        f"{ind}        'cmd':  os.environ.get('TW_PREFLIGHT_CMD', ''),\n"
        f"{ind}    }}), file=sys.stderr)\n"
        f"{ind}    {exit_call}\n"
        f"\n"
    )

    insert_at = first_hit_line - 1  # 0-based index before the hit line
    new_lines = lines[:insert_at] + [guard] + lines[insert_at:]

    if dry_run:
        warn(f"  [dry-run] would insert guard before line {first_hit_line} in {filepath.name}")
        return True

    write_atomic(str(filepath), new_lines)
    success(f"  Injected TW_NOINTERACT guard in {filepath.name} before line {first_hit_line}")
    return True


def cmd_nointeract(args) -> int:
    """Scan hook files for interactive patterns; check/inject TW_NOINTERACT guards."""
    import configparser, re

    fix     = getattr(args, 'fix', False)
    dry_run = getattr(args, 'dry_run', False)

    if IS_FLEET_MODE:
        import configparser as _cp
        rc_path = SCRIPT_DIR / 'awesome.rc'
        cfg = _cp.ConfigParser(inline_comment_prefixes=('#',))
        cfg.read(rc_path)
        candidates = []
        for name in cfg.sections():
            s = cfg[name]
            tw_web = s.get('tw_web', 'yes').strip().lower()
            typ    = s.get('type', '').strip().lower()
            skip   = s.get('skip', 'no').strip().lower() == 'yes'
            path   = Path(s.get('path', '')).expanduser()
            if skip:
                continue
            # Only hooks/scripts — not UI apps (theme-select, gtk, tw-tui)
            if tw_web == 'no' and typ in ('hook', 'script'):
                candidates.append((name, path))
    else:
        # Project mode: scan current dir
        candidates = [(Path.cwd().name, Path.cwd())]

    if not candidates:
        msg("No tw_web=no hook entries found.")
        return 0

    any_issues = False
    for name, path in candidates:
        if not path.exists():
            warn(f"[{name}] path not found: {path}")
            continue

        py_files = list(path.glob('*.py'))
        py_files = [f for f in py_files if not f.name.endswith('.orig')]
        if not py_files:
            continue

        msg(f"\n[{name}]  {path}")
        for f in sorted(py_files):
            result = _scan_file_nointeract(f)
            if result is None:
                continue
            if not result['hits']:
                continue  # no interactive code — skip

            if result['has_nointeract'] and result['has_pty_signal']:
                print(f"  ✅ {f.name}  — TW_NOINTERACT + tw_needs_pty guard present")
            elif result['has_nointeract'] and not result['has_pty_signal']:
                print(f"  ⚠️  {f.name}  — TW_NOINTERACT present but no tw_needs_pty signal")
                any_issues = True
            elif result['has_old_guard'] and not result['has_nointeract']:
                print(f"  ⚠️  {f.name}  — TW_WEB guard only (needs upgrade to TW_NOINTERACT)")
                for ln, text, label in result['hits'][:3]:
                    print(f"       line {ln}: {label}  →  {text[:60]}")
                any_issues = True
                if fix:
                    _apply_nointeract_fix(f, result, dry_run)
            else:
                print(f"  ❌ {f.name}  — interactive code, no TW_NOINTERACT guard")
                for ln, text, label in result['hits'][:3]:
                    print(f"       line {ln}: {label}  →  {text[:60]}")
                any_issues = True
                if fix:
                    _apply_nointeract_fix(f, result, dry_run)

    if not any_issues:
        success("All scanned hooks have TW_NOINTERACT guards.")
    elif not fix:
        msg("\nRun with --fix to inject guards automatically.")

    return 0


# ============================================================================

def this_app():
    """The awesome.rc entry of the app in the current folder, or None."""
    here = Path.cwd().resolve()
    return next((a for a in load_fleet_config() if a['path'].resolve() == here), None)


def cmd_pipeline(commit_msg: str, args=None) -> int:
    """Every stage in order. Each gets args, so --dry-run (and --force) reach all of them."""
    msg("=" * 70)
    msg(f"make-awesome.py v{VERSION} - FULL PIPELINE")
    msg(f"Message: {commit_msg}")
    if getattr(args, 'dry_run', False):
        msg("[dry-run] No stage will change a file, commit or push")
    msg("=" * 70)
    print()

    # Stages: (name, gated)  — stubs are not gated so pipeline continues
    stages = [
        ('Gitignore', False),  # non-gated: copies template or flags gaps
        ('Libs',     True),    # before the tests, so they run against the fresh copy (4.27.0)
        ('Debug',    True),
        ('Testing',  True),    # a failing test stops the release (4.24.0); no tests only warns
        ('Timing',   True),
        ('Envar',    False),   # non-gated: isolation patches, won't block pipeline
        ('Stdhelp',  False),
        ('Meta',     True),
        ('Install',  True),
        ('Push',     True),
    ]

    app = this_app()          # its debug/timing settings hold here as under --fleet (4.25.0)
    meta_info = None
    for i, (name, gated) in enumerate(stages, 1):
        msg(f"STAGE {i}/{len(stages)}: {name}")

        # tw itself isn't a registry app (install.sh updates it), so the pipeline run on
        # awesome-taskwarrior builds no awesome-taskwarrior.meta/.install: nothing reads them.
        if IS_FLEET_MODE and name in ('Meta', 'Install'):
            msg(f"{name}: skipped (tw updates via install.sh, not the registry)")
            print()
            continue

        if name == 'Gitignore':
            rc = cmd_gitignore(args)
        elif name == 'Libs':
            rc = cmd_libs(args)
        elif name == 'Debug':
            if app and not app['debug']:
                msg(f"Debug: nothing added (debug = no for {app['name']} in awesome.rc)")
            rc = cmd_debug(args, add=not app or app['debug'])
        elif name == 'Testing':
            if getattr(args, 'skip_tests', False):
                warn("Testing: SKIPPED (--skip-tests), nothing was tested")
                rc = 0
            else:
                rc = cmd_testing(args)
        elif name == 'Timing':
            if app and not app['timing']:
                msg(f"Timing: skipped (timing = no for {app['name']} in awesome.rc)")
                rc = 0
            else:
                rc = cmd_timing(args)
        elif name == 'Envar':
            rc = cmd_envar(args)
        elif name == 'Stdhelp':
            rc = cmd_stdhelp(args)
        elif name == 'Meta':
            rc, meta_info = cmd_meta(args)
        elif name == 'Install':
            rc = cmd_install(args, info=meta_info)
        elif name == 'Push':
            rc = cmd_push(args, commit_msg)

        if rc != 0 and gated:
            error(f"{name} stage failed")
            if name == 'Testing':
                error("Stopped: nothing was committed, pushed or published. Fix the tests and run it again "
                      "(or --skip-tests to go on without them)")
            return 1
        print()

    msg("=" * 70)
    success("PIPELINE COMPLETE!")
    msg("=" * 70)
    print()

    return 0


# ============================================================================
# Fleet
# ============================================================================

def load_fleet_config() -> list:
    """Load awesome.rc from same directory as this script.

    Returns list of dicts, one per non-skipped app, with keys:
      name, path, type, timing, debug, skip
    """
    import configparser
    rc_path = SCRIPT_DIR / 'awesome.rc'
    if not rc_path.exists():
        error(f"awesome.rc not found at {rc_path}")
        return []

    cfg = configparser.ConfigParser(inline_comment_prefixes=('#',))
    cfg.read(rc_path)

    apps = []
    for name in cfg.sections():
        s = cfg[name]
        path = Path(s.get('path', '')).expanduser()
        skip = s.get('skip', 'no').strip().lower() == 'yes'
        status = s.get('status', 'release').strip().lower()
        apps.append({
            'name':        name,
            'path':        path,
            'type':        s.get('type', 'unknown'),
            'timing':      s.get('timing', 'no').strip().lower() == 'yes',
            'debug':       s.get('debug', 'no').strip().lower() == 'yes',
            'skip':        skip,
            'status':      status,
            'envar_ready':   s.get('envar_ready',   'no').strip().lower() == 'yes',
            'skip_testing':  s.get('skip_testing',  'no').strip().lower() == 'yes',
        })
    return apps


def cmd_fleet_status(apps) -> int:
    """Fleet diagnostic: path check, git status, type distribution, eligibility."""
    import subprocess as _sp
    from collections import Counter

    active  = [a for a in apps if not a['skip']]
    skipped = [a for a in apps if a['skip']]

    msg("=" * 70)
    msg(f"Fleet status -- {len(apps)} apps total  ({len(active)} active, {len(skipped)} skipped)")
    msg("=" * 70)
    print()

    type_counts = Counter(a['type'] for a in active)
    msg("Type distribution (active apps):")
    for t, n in sorted(type_counts.items()):
        print(f"  {t:<12} {n}")
    print()

    timing_elig   = sum(1 for a in active if a['timing'])
    debug_elig    = sum(1 for a in active if a['debug'])
    envar_ready   = sum(1 for a in active if a['envar_ready'])
    skip_testing  = sum(1 for a in active if a['skip_testing'])
    msg("Eligibility:")
    print(f"  --timing      {timing_elig} eligible")
    print(f"  --debug       {debug_elig} eligible")
    print()

    from collections import Counter as _Counter2
    status_counts = _Counter2(a['status'] for a in apps)
    msg("Status breakdown:")
    STATUS_ORDER = ['release', 'testing', 'wip', 'suspended', 'archived']
    for st in STATUS_ORDER:
        n = status_counts.get(st, 0)
        if n:
            print(f"  {st:<12} {n}")
    print(f"  envar_ready   {envar_ready}/{len(active)} active apps")
    print(f"  skip_testing  {skip_testing}/{len(active)} active apps (exempt from --fleet --testing gate)")
    print()

    msg("App status:")
    for app in apps:
        name  = app['name']
        atype = app['type']
        path  = app['path']

        if app['skip']:
            warn(f"  SKIP  {name:<24} {atype:<10} {path}")
            continue

        if not path.is_dir():
            error(f"  MISS  {name:<24} {atype:<10} {path}  (path not found)")
            continue

        # Git status
        result = _sp.run(['git', 'status', '--porcelain'], cwd=path,
                         capture_output=True, text=True)
        if result.returncode != 0:
            git_str = 'no-git '
        elif result.stdout.strip():
            git_str = 'dirty  '
        else:
            git_str = 'clean  '

        # Timing block presence
        py_files = list(path.glob('*.py'))
        py_files += [f for f in path.iterdir()
                     if f.is_file() and not f.suffix and os.access(f, os.X_OK)]
        has_timing = any('TW_TIMING' in f.read_text(errors='replace')
                         for f in py_files if f.exists())
        has_debug  = any('Auto-generated by make-awesome' in f.read_text(errors='replace')
                         for f in py_files if f.exists())

        cs_status = check_meta_checksums(path)
        cs_str = {'ok': 'cs:[+]', 'mismatch': 'cs:[!]', 'no-meta': 'cs:[-]', 'error': 'cs:[?]'}[cs_status]

        flags = []
        if app['timing']:
            flags.append(f"timing:[{'T' if has_timing else ' '}]")
        if app['debug']:
            flags.append(f"debug:[{'D' if has_debug else ' '}]")
        if stale_libs(path):
            flags.append('libs:[old]')
        flags.append(cs_str)
        flags.append(f"env:[{'✓' if app['envar_ready'] else ' '}]")
        if app['skip_testing']:
            flags.append("notst:[✓]")
        flag_str = '  '.join(flags)

        status = app['status']
        STATUS_WARN = {'wip', 'testing', 'suspended', 'archived'}
        line = f"  {name:<24} {atype:<10} [{status:<9}] git:{git_str}  {flag_str}"
        if status in STATUS_WARN:
            warn(line)
        else:
            success(line)

    print()
    return 0


def _load_meta_from_file(path: Path) -> dict:
    """Parse a .meta file into a dict of key=value pairs (skips comments/blanks)."""
    m = {}
    try:
        for line in path.read_text(errors='replace').splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, _, v = line.partition('=')
            m[k.strip()] = v.strip()
    except OSError:
        pass
    return m


def _load_meta(name: str, app_path: Path = None) -> dict:
    """Load .meta for a named app: registry.d first, then project dir fallback."""
    registry_d = SCRIPT_DIR / 'registry.d'
    candidates = [registry_d / f"{name}.meta"]
    if app_path:
        candidates.append(app_path / f"{name}.meta")
    for c in candidates:
        if c.exists():
            return _load_meta_from_file(c)
    return {}


def _discover_dev_path(name: str) -> Path | None:
    """Search ~/dev for a directory whose .meta file declares name=<name>.
    Tries common naming patterns first, then does a full scan."""
    dev = Path.home() / 'dev'
    if not dev.is_dir():
        return None
    # Fast path: common naming conventions
    for candidate in [
        dev / name,
        dev / f"tw-{name}",
        dev / f"tw-{name}-hook",
        dev / f"tw-{name}-sh",
        dev / f"{name}-hook",
        dev / f"{name}-sh",
    ]:
        if (candidate / f"{name}.meta").exists():
            return candidate
    # Full scan: any ~/dev/*/{name}.meta
    for meta_file in dev.glob(f"*/{name}.meta"):
        return meta_file.parent
    return None


def _load_manifest_versions() -> dict:
    """Return {app_name: installed_version} from ~/.task/config/.tw_manifest.
    Only the first (oldest) entry per app is used — latest is overwritten on
    reinstall so last entry wins; read all and keep last seen."""
    manifest = Path.home() / '.task/config/.tw_manifest'
    versions = {}
    try:
        for line in manifest.read_text(errors='replace').splitlines():
            parts = line.split('|')
            if len(parts) >= 2 and parts[0] and parts[1]:
                versions[parts[0].strip()] = parts[1].strip()
    except OSError:
        pass
    return versions


def cmd_fleet_list(apps: list, pattern: str = '') -> int:
    """List apps from registry.d (canonical), enriched with awesome.rc fleet data."""
    import shutil as _shutil

    registry_d      = SCRIPT_DIR / 'registry.d'
    home            = str(Path.home())
    installed_vers  = _load_manifest_versions()

    fleet_by_name = {a['name']: a for a in apps}

    # Registry.d is the canonical source — iterate all .meta files
    rows = []
    if registry_d.exists():
        for meta_file in sorted(registry_d.glob('*.meta')):
            name = meta_file.stem
            if pattern and pattern.lower() not in name.lower():
                continue
            meta          = _load_meta_from_file(meta_file)
            fleet         = fleet_by_name.get(name, {})
            inst_ver      = installed_vers.get(name)
            inst          = inst_ver is not None
            reg_ver       = meta.get('version')
            update_avail  = inst and reg_ver and inst_ver and reg_ver != inst_ver
            rows.append((name, meta, fleet, inst, update_avail))

    # Fleet-only entries (in awesome.rc but not in registry.d — e.g. 'tw' core)
    registry_names = {r[0] for r in rows}
    for a in apps:
        if a['name'] not in registry_names:
            if not pattern or pattern.lower() in a['name'].lower():
                rows.append((a['name'], {}, a, False, False))

    if not rows:
        warn(f"No apps{' matching ' + repr(pattern) if pattern else ''}")
        return 0

    term_w = _shutil.get_terminal_size((120, 40)).columns
    NW, TW_, VW, SW = 22, 9, 7, 10
    GW = min(30, max(10, term_w - 4 - NW - TW_ - VW - SW - 10))

    print(f"\n  {'':3} {'NAME':<{NW}} {'TYPE':<{TW_}} {'VER':<{VW}} {'STATUS':<{SW}} TAGS")
    print("  " + "─" * (NW + TW_ + VW + SW + GW + 12))

    STATUS_WARN = {'wip', 'testing', 'suspended', 'archived'}

    n_installed = 0
    n_updates   = 0

    for name, meta, fleet, inst, update_avail in rows:
        if inst:
            n_installed += 1
        if update_avail:
            n_updates += 1

        if update_avail:
            inst_s = '[↑]'
        elif inst:
            inst_s = '[*]'
        else:
            inst_s = '[ ]'

        atype  = (meta.get('type') or fleet.get('type', '?'))[:TW_]
        ver    = meta.get('version', '?')[:VW]
        if fleet:
            status = ('(skip)' if fleet.get('skip') else fleet.get('status', '?'))[:SW]
        else:
            status = '(no rc)'[:SW]
        tags   = meta.get('tags', '')[:GW]

        line = f"  {inst_s} {name:<{NW}} {atype:<{TW_}} {ver:<{VW}} {status:<{SW}} {tags}"

        if update_avail:
            print(f"\033[36m{line}\033[0m")        # cyan  — update available
        elif fleet.get('skip'):
            print(f"\033[2m{line}\033[0m")          # dim   — skipped/core
        elif status in STATUS_WARN or status == '(no rc)':
            print(f"\033[33m{line}\033[0m")         # yellow — wip/testing/no rc
        else:
            print(line)

    # Footer
    footer = f"({len(rows)}) Available applications"
    if n_installed:
        footer += f"  ·  {n_installed} installed"
    if n_updates:
        footer += f"  ·  \033[36m{n_updates} update(s) available\033[0m"
    print(f"\n  {footer}")
    return 0


def cmd_fleet_discover(apps: list, apply: bool = False) -> int:
    """Find registry.d apps not in awesome.rc and hunt for their dev dirs.

    Without --apply: report only.
    With --apply: add found entries to awesome.rc.
    """
    registry_d  = SCRIPT_DIR / 'registry.d'
    fleet_names = {a['name'] for a in apps}

    missing = []
    for meta_file in sorted(registry_d.glob('*.meta')):
        name = meta_file.stem
        if name in fleet_names:
            continue
        meta = _load_meta_from_file(meta_file)
        path = _discover_dev_path(name)
        missing.append((name, meta, path))

    if not missing:
        success("All registry apps have awesome.rc entries — nothing to discover")
        return 0

    home = str(Path.home())
    found    = [(n, m, p) for n, m, p in missing if p]
    notfound = [(n, m, p) for n, m, p in missing if not p]

    msg(f"Registry apps missing from awesome.rc: {len(missing)}")
    print()
    if found:
        msg(f"  Found ({len(found)}):")
        for name, meta, path in found:
            print(f"    + {name:<24} {str(path).replace(home, '~')}")
    if notfound:
        msg(f"  Dev dir not found ({len(notfound)}):")
        for name, meta, path in notfound:
            print(f"    ? {name:<24} (not in ~/dev — add path manually)")

    if not apply:
        print()
        msg("Run with --fleet --discover --apply to add found entries to awesome.rc")
        return 0

    # Apply: add entries for found paths
    rc_path = SCRIPT_DIR / 'awesome.rc'
    added = 0
    for name, meta, path in found:
        path_str   = str(path).replace(home, '~')
        atype      = meta.get('type', 'unknown')
        entry = (
            f"\n[{name}]\n"
            f"path        = {path_str}\n"
            f"type        = {atype}\n"
            f"timing      = no\n"
            f"debug       = yes\n"
            f"status      = release\n"
            f"envar_ready = no\n"
        )
        with open(rc_path, 'a') as f:
            f.write(entry)
        success(f"Added [{name}] path={path_str}")
        added += 1

    print()
    msg(f"Added {added} entr{'y' if added == 1 else 'ies'} to awesome.rc")
    if notfound:
        warn(f"{len(notfound)} app(s) still need manual path entries: "
             + ", ".join(n for n, _, _ in notfound))
    return 0


def cmd_fleet_add(name: str) -> int:
    """Interactively add a new app entry to awesome.rc."""
    rc_path = SCRIPT_DIR / 'awesome.rc'

    apps = load_fleet_config()
    if any(a['name'] == name for a in apps):
        error(f"App '{name}' already exists in awesome.rc")
        return 1

    msg(f"Adding '{name}' to awesome.rc")
    print()

    default_path = f"~/dev/{name}"
    path_in = input(f"  Path [{default_path}]: ").strip() or default_path

    valid_types = ['hook', 'script', 'wrapper', 'ui', 'core']
    type_in = ''
    while type_in not in valid_types:
        type_in = input(f"  Type [{'|'.join(valid_types)}] (default: hook): ").strip().lower()
        if not type_in:
            type_in = 'hook'
            break

    timing_in  = input("  Timing eligible? [y/N]: ").strip().lower()
    timing_val = 'yes' if timing_in in ('y', 'yes') else 'no'

    debug_in  = input("  Debug eligible? [Y/n]: ").strip().lower()
    debug_val = 'no' if debug_in in ('n', 'no') else 'yes'

    valid_statuses = ['release', 'testing', 'wip', 'suspended', 'archived']
    status_in = ''
    while status_in not in valid_statuses:
        status_in = input(f"  Status [{'|'.join(valid_statuses)}] (default: testing): ").strip().lower()
        if not status_in:
            status_in = 'testing'
            break

    envar_in  = input("  Envar-ready (TW_TASK_DIR)? [y/N]: ").strip().lower()
    envar_val = 'yes' if envar_in in ('y', 'yes') else 'no'

    skip_in        = input("  Skip (exclude from fleet ops)? [y/N]: ").strip().lower()
    skip_line      = "skip         = yes\n" if skip_in in ('y', 'yes') else ''

    skiptest_in    = input("  Skip --testing gate in fleet? [y/N]: ").strip().lower()
    skiptest_line  = "skip_testing = yes\n" if skiptest_in in ('y', 'yes') else ''

    entry = (
        f"\n[{name}]\n"
        f"path        = {path_in}\n"
        f"type        = {type_in}\n"
        f"timing      = {timing_val}\n"
        f"debug       = {debug_val}\n"
        f"status      = {status_in}\n"
        f"envar_ready = {envar_val}\n"
        + skip_line
        + skiptest_line
    )

    with open(rc_path, 'a') as f:
        f.write(entry)

    success(f"Added '{name}' to awesome.rc")
    return 0


def cmd_fleet_remove(name: str) -> int:
    """Remove an app entry from awesome.rc, registry.d, installers, and manifest."""
    removed_anything = False
    registry_files_removed = []  # track for git commit

    # Remove from awesome.rc (optional — app may only be in registry.d)
    rc_path = SCRIPT_DIR / 'awesome.rc'
    with open(rc_path, 'r') as f:
        lines = f.readlines()

    new_lines = []
    in_section = False
    found_in_rc = False

    for line in lines:
        if line.strip() == f'[{name}]':
            in_section = True
            found_in_rc = True
            continue
        if in_section:
            if line.startswith('[') and line.strip().endswith(']'):
                in_section = False
                new_lines.append(line)
            # else: skip (belongs to removed section)
        else:
            new_lines.append(line)

    if found_in_rc:
        write_atomic(rc_path, new_lines)
        success(f"Removed '{name}' from awesome.rc")
        registry_files_removed.append('awesome.rc')
        removed_anything = True
    else:
        msg(f"'{name}' not in awesome.rc (may be registry-only)")

    # Remove from registry.d/
    meta_path = SCRIPT_DIR / 'registry.d' / f'{name}.meta'
    if meta_path.exists():
        meta_path.unlink()
        success(f"Removed registry.d/{name}.meta")
        registry_files_removed.append(f'registry.d/{name}.meta')
        removed_anything = True
    else:
        msg(f"No registry.d/{name}.meta to remove")

    # Remove from installers/
    install_path = SCRIPT_DIR / 'installers' / f'{name}.install'
    if install_path.exists():
        install_path.unlink()
        success(f"Removed installers/{name}.install")
        registry_files_removed.append(f'installers/{name}.install')
        removed_anything = True
    else:
        msg(f"No installers/{name}.install to remove")

    # Remove from ~/.task/config/.tw_manifest (installed file records)
    manifest_path = Path.home() / '.task' / 'config' / '.tw_manifest'
    if manifest_path.exists():
        manifest_lines = manifest_path.read_text().splitlines(keepends=True)
        kept = [l for l in manifest_lines if not l.startswith(f'{name}|')]
        removed_count = len(manifest_lines) - len(kept)
        if removed_count:
            manifest_path.write_text(''.join(kept))
            success(f"Removed {removed_count} manifest entr{'y' if removed_count == 1 else 'ies'} for '{name}'")
            removed_anything = True
        else:
            msg(f"No manifest entries for '{name}' (not installed)")
    else:
        msg("No .tw_manifest found — skipping")

    if not removed_anything:
        error(f"App '{name}' not found anywhere — nothing removed")
        return 1

    # Commit registry changes so a git push is all that remains
    if registry_files_removed:
        msg("Committing registry changes...")
        _git(SCRIPT_DIR, 'add', '--', *registry_files_removed)
        r = _git(SCRIPT_DIR, 'commit', '-m', f"Remove {name} from registry")
        if r.returncode == 0:
            success("Registry commit done — run 'git push' to publish removal")
        else:
            warn("Git commit failed — changes are on disk but not committed")
            warn(r.stderr.strip() or r.stdout.strip())

    return 0


def _git(path: Path, *git_args) -> 'subprocess.CompletedProcess':
    """Run a git command in path, capturing output."""
    return subprocess.run(['git'] + list(git_args), cwd=path,
                         capture_output=True, text=True)


def check_meta_checksums(path: Path) -> str:
    """Compare .meta checksums against files on disk.
    Returns: 'ok', 'mismatch', 'no-meta', 'error'
    """
    meta_files = list(path.glob('*.meta'))
    if not meta_files:
        return 'no-meta'
    meta_text = meta_files[0].read_text()
    if 'checksums=' not in meta_text or 'files=' not in meta_text:
        return 'no-meta'
    files_line = next((l for l in meta_text.splitlines() if l.startswith('files=')), None)
    cs_line    = next((l for l in meta_text.splitlines() if l.startswith('checksums=')), None)
    if not files_line or not cs_line:
        return 'no-meta'
    file_entries     = [e.split(':')[0] for e in files_line[6:].split(',')]
    stored_checksums = cs_line[10:].split(',')
    if len(file_entries) != len(stored_checksums):
        return 'error'
    for fname, stored_sha in zip(file_entries, stored_checksums):
        try:
            actual_sha = hashlib.sha256((path / fname).read_bytes()).hexdigest()
            if actual_sha != stored_sha:
                return 'mismatch'
        except Exception:
            return 'error'
    return 'ok'


def recalculate_meta_checksums(path: Path, write: bool = True) -> bool:
    """Recalculate checksums= in the project's .meta file (if one exists).

    Reads the files= list from the existing .meta, recomputes SHA256 for each
    file relative to path, and rewrites the checksums= line in place.
    Returns True if checksums were stale (updated, or would be with write=False),
    False if unchanged, skipped or failed.
    """
    meta_files = list(path.glob('*.meta'))
    if not meta_files:
        return False

    meta_file = meta_files[0]
    meta_text = meta_file.read_text()

    if 'checksums=' not in meta_text or 'files=' not in meta_text:
        return False

    files_line = next((l for l in meta_text.splitlines() if l.startswith('files=')), None)
    if not files_line:
        return False

    file_entries = [e.split(':')[0] for e in files_line[6:].split(',')]
    new_checksums = []
    for fname in file_entries:
        try:
            sha = hashlib.sha256((path / fname).read_bytes()).hexdigest()
            new_checksums.append(sha)
        except Exception as e:
            warn(f"  checksum failed for {fname}: {e}")
            return False

    new_cs_line = 'checksums=' + ','.join(new_checksums)
    new_meta = re.sub(r'^checksums=.*$', new_cs_line, meta_text, flags=re.MULTILINE)
    if new_meta != meta_text:
        if not write:
            msg(f"    [dry-run] checksums stale: {meta_file.name}")
            return True
        meta_file.write_text(new_meta)
        msg(f"    checksums updated: {meta_file.name}")
        return True

    msg(f"    checksums unchanged: {meta_file.name}")
    return False


def _ipush_prompt(name: str, path: Path) -> bool:
    """Per-app interactive prompt for --ipush: version + tags only.
    Reads current values from .meta; writes updated .meta if changed.
    Returns True to proceed with commit, False to skip this app.
    """
    import os as _os
    origin = Path(_os.getcwd())
    _os.chdir(path)
    try:
        # Read current version and tags from .meta (if present)
        meta_files = list(path.glob('*.meta'))
        meta_file  = meta_files[0] if meta_files else None

        cur_version = '1.0.0'
        cur_tags    = ''
        if meta_file:
            for line in meta_file.read_text().splitlines():
                if line.startswith('version='):
                    cur_version = line.split('=', 1)[1].strip()
                elif line.startswith('tags='):
                    cur_tags = line.split('=', 1)[1].strip()

        print()
        msg(f"  [{name}]  {path}")

        r_ver  = input(f"    Version [{cur_version}]: ").strip()
        r_tags = input(f"    Tags    [{cur_tags}]: ").strip()
        r_skip = input(f"    Push?   [Y/n]: ").strip().lower()

        if r_skip in ('n', 'no'):
            warn(f"  SKIP  [{name}]  skipped by user")
            return False

        new_version = r_ver  or cur_version
        new_tags    = r_tags or cur_tags

        # Rewrite .meta if version or tags changed
        if meta_file and (new_version != cur_version or new_tags != cur_tags):
            lines = meta_file.read_text().splitlines()
            out   = []
            for line in lines:
                if line.startswith('version='):
                    out.append(f'version={new_version}')
                elif line.startswith('tags='):
                    out.append(f'tags={new_tags}')
                else:
                    out.append(line)
            meta_file.write_text('\n'.join(out) + '\n')
            recalculate_meta_checksums(path)
            msg(f"    .meta updated  version={new_version}  tags={new_tags}")

        # Also update VERSION file if it exists
        if (path / 'VERSION').exists() and new_version != cur_version:
            (path / 'VERSION').write_text(new_version + '\n')

        return True
    finally:
        _os.chdir(origin)


def _registry_stale(path: Path) -> list:
    """The app's .meta/.install whose registry copy (registry.d/, installers/) is missing or differs."""
    stale = []
    for pattern, sub in (('*.meta', 'registry.d'), ('*.install', 'installers'), ('*.pack', 'registry.d')):
        src = next(path.glob(pattern), None)
        dst = SCRIPT_DIR / sub / src.name if src else None
        if src and (SCRIPT_DIR / sub).is_dir() and (not dst.is_file() or dst.read_bytes() != src.read_bytes()):
            stale.append(f"{sub}/{src.name}")
    gone = next((SCRIPT_DIR / 'registry.d' / f'{m.stem}.pack' for m in path.glob('*.meta')), None)
    if gone and gone.is_file() and not (path / gone.name).is_file():
        stale.append(f"registry.d/{gone.name}")
    return stale


def cmd_fleet_push(apps: list, message: str, dry_run: bool = False,
                   interactive: bool = False) -> int:
    """Commit and push all dirty fleet repos, skipping .orig files; sync each pushed app's .meta
    and .install into the registry, and a clean one's too when its registry copy is stale."""
    results = []

    for app in apps:
        if app['skip']:
            continue

        name = app['name']
        path = app['path']

        if not path.is_dir():
            warn(f"  SKIP  [{name}]  path not found")
            results.append((name, 'SKIP', 'path not found'))
            continue

        # Must be a git repo
        if _git(path, 'rev-parse', '--git-dir').returncode != 0:
            warn(f"  SKIP  [{name}]  not a git repo")
            results.append((name, 'SKIP', 'not a git repo'))
            continue

        # Must have a remote
        if not _git(path, 'remote').stdout.strip():
            warn(f"  SKIP  [{name}]  no remote configured")
            results.append((name, 'SKIP', 'no remote'))
            continue

        # Must have an upstream branch
        if _git(path, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}').returncode != 0:
            warn(f"  SKIP  [{name}]  no upstream branch")
            results.append((name, 'SKIP', 'no upstream branch'))
            continue

        # A file changed since the last --push (a regenerated installer the .meta lists) leaves a
        # clean repo's checksums stale: that's work too. Only looked at here; written after the
        # --ipush prompt, so skipping an app leaves its .meta untouched.
        sums_stale = recalculate_meta_checksums(path, write=False)

        # Check dirty status, ignoring .orig files
        status_lines = _git(path, 'status', '--porcelain').stdout.splitlines()
        pushable = [l for l in status_lines if not l.rstrip().endswith('.orig')]

        if not pushable and sums_stale:
            pushable = [f"(checksums stale: {next(path.glob('*.meta')).name})"]

        # 4.26.0: a repo GitHub is ahead of can't be pushed, and its .meta is old news for the registry.
        # Only fetched where there's work, so a clean fleet stays quick.
        stale = [] if pushable else _registry_stale(path)
        behind = _commits_behind(path) if pushable or stale else []
        if behind is None:
            warn(f"  [{name}]  can't reach the remote to look for new commits: going on")
        elif behind:
            warn(f"  BEHIND  [{name}]  GitHub has {len(behind)} commit(s) you don't have")
            results.append((name, 'BEHIND', f"{len(behind)} new on GitHub: git pull --rebase in {path}"))
            continue

        if not pushable:
            if stale:                            # committed and pushed, never got to the registry
                note = 'registry copy stale: ' + ', '.join(stale)
                if dry_run:
                    msg(f"  [dry-run] [{name}]  would sync {', '.join(stale)}")
                    results.append((name, 'DRY-RUN', note))
                else:
                    msg(f"  SYNC  [{name}]  clean; {note}")
                    results.append((name, 'SYNC', note))
                continue
            msg(f"  SKIP  [{name}]  clean")
            results.append((name, 'SKIP', 'clean'))
            continue

        meta = next(path.glob('*.meta'), None)
        trouble = pack_trouble(path, meta.stem) if meta else ''
        if trouble:
            error(f"  FAIL  [{name}]  {trouble}")
            results.append((name, 'FAIL', trouble))
            continue

        # Show what will be committed
        msg(f"\n  [{name}]  {path}")
        for line in pushable:
            print(f"    {line}")

        # Interactive mode: prompt for version/tags bump before committing
        if interactive and not dry_run:
            if not _ipush_prompt(name, path):
                results.append((name, 'SKIP', 'skipped by user'))
                continue

        # Recalculate .meta checksums if a .meta file exists
        if not dry_run:
            recalculate_meta_checksums(path)

        if dry_run:
            msg(f"    -> [dry-run] would commit: {message!r}")
            results.append((name, 'DRY-RUN', ''))
            continue

        msg(f"    -> commit: {message!r}")

        # Stage everything, then explicitly unstage .orig files
        _git(path, 'add', '-A')
        _git(path, 'reset', 'HEAD', '--', '*.orig')

        status = install_fleet_hook(path)
        if status != 'present':
            _say_hook(name, status)
        # 4.21.0: hooks speak (see push_project_repo)
        if _hook_exists('pre-commit', path):
            msg(f"    {name}'s pre-commit hook runs now; its output follows")
        sys.stdout.flush()
        if subprocess.run(['git', 'commit', '-m', message], cwd=path).returncode != 0:
            error(f"  FAIL  [{name}]  commit failed (see above)")
            results.append((name, 'FAIL', 'commit failed'))
            continue

        sys.stdout.flush()
        if subprocess.run(['git', 'push'], cwd=path, env=_PUBLISH_ENV()).returncode != 0:
            error(f"  FAIL  [{name}]  push failed (see above)")
            results.append((name, 'FAIL', 'push failed'))
            continue

        success(f"  OK    [{name}]  pushed")
        results.append((name, 'OK', ''))

    # The registry follows the app (4.20.0): an app that pushed (or was clean) but whose
    # base_url branch hasn't got HEAD stays out of the registry sync, and is named.
    paths = {a['name']: a['path'] for a in apps}
    if not dry_run:
        for i, (name, status, note) in enumerate(results):
            if status in ('OK', 'SYNC'):
                reason = _app_landed(paths[name])
                if reason:
                    results[i] = (name, 'FAIL', f"not landed, left out of the registry: {reason}")

    # Summary
    print()
    prefix = "[dry-run] " if dry_run else ""
    msg(f"{prefix}Fleet push summary:")
    for name, status, note in results:
        note_str = f"  ({note})" if note else ''
        if status in ('OK', 'SYNC'):
            success(f"  {name}: {status}{note_str}")
        elif status in ('SKIP', 'DRY-RUN'):
            warn(f"  {name}: {status}{note_str}")
        else:
            error(f"  {name}: {status}{note_str}")

    failed = [r for r in results if r[1] == 'FAIL' or (r[1] == 'BEHIND' and not dry_run)]

    # Sync registry.d in awesome-taskwarrior for all successfully pushed apps
    pushed = [app for app, status, _ in results if status in ('OK', 'SYNC')]
    if pushed and not dry_run:
        _sync_fleet_registry(apps, pushed, message)
        unserved = [n for n in pushed if not _verify_published(paths[n])]   # A.3
        if unserved:
            error(f"GitHub doesn't serve what the registry says for: {', '.join(unserved)}")
            return 1

    return 1 if failed else 0


def _sync_fleet_registry(apps: list, pushed_names: list, message: str):
    """Copy updated .meta (and .install) files into awesome-taskwarrior registry.d/installers/
    for each successfully pushed app, then commit+push the registry repo."""
    import shutil
    registry_path = SCRIPT_DIR
    registry_d   = registry_path / 'registry.d'
    installers_d = registry_path / 'installers'

    if not registry_d.exists():
        warn("registry.d not found — skipping registry sync")
        return

    synced = []
    app_map = {a['name']: a for a in apps}

    for name in pushed_names:
        app = app_map.get(name)
        if not app:
            continue
        path = app['path']

        meta_src = next(path.glob('*.meta'), None)
        if meta_src:
            shutil.copy2(meta_src, registry_d / meta_src.name)
            synced.append(f"registry.d/{meta_src.name}")
            synced += copy_pack(path, meta_src.stem, registry_path)

        install_src = next(path.glob('*.install'), None)
        if install_src and installers_d.exists():
            shutil.copy2(install_src, installers_d / install_src.name)
            synced.append(f"installers/{install_src.name}")

    if not synced:
        return
    if write_registry_index(registry_path):
        synced.append('registry.d/index.json')
    if write_readme_extensions(registry_path):
        synced.append('README.md')

    msg(f"\n[registry] Syncing {len(synced)} file(s) to awesome-taskwarrior...")
    r = _git(registry_path, 'add', *synced)
    if _git(registry_path, 'diff', '--cached', '--quiet').returncode == 0:
        msg("[registry] No registry changes to commit")
        return

    r = _git(registry_path, 'commit', '-m', f"[fleet] registry sync: {message}")
    if r.returncode != 0:
        warn(f"[registry] commit failed: {r.stderr.strip()}")
        return

    r = _git(registry_path, 'push')
    if r.returncode != 0:
        warn(f"[registry] push failed: {r.stderr.strip()}")
    else:
        success(f"[registry] pushed ({len(pushed_names)} app(s) synced)")


def cmd_fleet_query(apps: list, terms: list) -> int:
    """Query fleet apps by field=value, field:text, field!=value, or freetext.

    Field sources:
      awesome.rc  — name, type, status, timing, debug, skip, envar_ready,
                    skip_testing, path
      registry.d  — description, tags, version, repo, author, license

    Examples:
      --query theme                          freetext in name+desc+tags
      --query type=hook                      exact field match
      --query tags:reports                   substring in tags
      --query type=hook status!=archived     compound (AND)
      --query envar_ready=no status=release  release apps needing envar update
    """
    import shutil as _shutil

    _FIELD_NEQ = re.compile(r'^(\w+)!=(.*)$')
    _FIELD_EQ  = re.compile(r'^(\w+)=(.*)$')
    _FIELD_HAS = re.compile(r'^(\w+):(.*)$')

    field_filters = []   # (field, op, value)
    free_terms    = []   # bare words → searched in name+description+tags

    for term in (terms or []):
        m = _FIELD_NEQ.match(term)
        if m:
            field_filters.append((m.group(1), '!=', m.group(2).lower()))
            continue
        m = _FIELD_EQ.match(term)
        if m:
            field_filters.append((m.group(1), '=', m.group(2).lower()))
            continue
        m = _FIELD_HAS.match(term)
        if m:
            field_filters.append((m.group(1), ':', m.group(2).lower()))
            continue
        free_terms.append(term.lower())

    _BOOL_FIELDS = {'timing', 'debug', 'skip', 'envar_ready', 'skip_testing'}

    def _fval(app, meta, field):
        if field in _BOOL_FIELDS:
            return 'yes' if app.get(field) else 'no'
        if field in app:
            return str(app[field]).lower()
        return str(meta.get(field, '')).lower()

    def _matches(app, meta):
        for field, op, val in field_filters:
            fv = _fval(app, meta, field)
            if op == '='  and fv != val:      return False
            if op == '!=' and fv == val:       return False
            if op == ':'  and val not in fv:   return False
        for term in free_terms:
            haystack = ' '.join([
                app['name'],
                meta.get('description', ''),
                meta.get('tags', ''),
            ]).lower()
            if term not in haystack:
                return False
        return True

    enriched = [(a, _load_meta(a['name'], a.get('path'))) for a in apps]
    results  = [(a, m) for a, m in enriched if _matches(a, m)]

    if not results:
        warn(f"No apps match: {' '.join(terms)}" if terms else "Fleet is empty")
        return 0

    tw = _shutil.get_terminal_size((120, 40)).columns
    home = str(Path.home())

    header = f"{len(results)} app(s)" + (f" matching: {' '.join(terms)}" if terms else " (all)")
    print(f"\n  {header}\n")

    NW, TW_, VW, SW, GW = 24, 9, 7, 10, 20   # col widths: name type ver status tags
    desc_w = max(10, tw - NW - TW_ - VW - SW - GW - 12)

    print(f"  {'NAME':<{NW}} {'TYPE':<{TW_}} {'VER':<{VW}} {'STATUS':<{SW}} "
          f"{'TAGS':<{GW}} DESCRIPTION")
    print("  " + "─" * (NW + TW_ + VW + SW + GW + desc_w + 10))

    STATUS_WARN = {'wip', 'testing', 'suspended', 'archived'}

    for app, meta in results:
        name   = app['name'][:NW]
        atype  = app['type'][:TW_]
        ver    = meta.get('version', '?')[:VW]
        status = ('(skip)' if app['skip'] else app['status'])[:SW]
        tags   = meta.get('tags', '')[:GW]
        desc   = meta.get('description', '')[:desc_w]

        line = (f"  {name:<{NW}} {atype:<{TW_}} {ver:<{VW}} "
                f"{status:<{SW}} {tags:<{GW}} {desc}")

        if app['skip']:
            print(f"\033[2m{line}\033[0m")         # dim — skipped
        elif app['status'] in STATUS_WARN:
            print(f"\033[33m{line}\033[0m")         # yellow — non-release
        else:
            print(line)

    print()
    return 0


def cmd_fleet_grep(apps: list, pattern: str) -> int:
    """Search source files across all fleet dev dirs for a literal pattern."""
    import subprocess as _sp

    home    = str(Path.home())
    found   = 0
    skipped = []

    for app in apps:
        path = app['path']
        if not path.is_dir():
            skipped.append(app['name'])
            continue

        result = _sp.run(
            ['grep', '-rn', '--include=*.py', '--include=*.sh',
             '--include=*.bash', '--include=*.rc', '--include=*.install',
             pattern, str(path)],
            capture_output=True, text=True
        )
        if result.stdout.strip():
            rel = str(path).replace(home, '~')
            print(f"\n  \033[1m{app['name']}\033[0m  ({rel})")
            for line in result.stdout.splitlines():
                # Trim the path prefix for readability
                short = line.replace(str(path) + '/', '')
                print(f"    {short}")
            found += 1

    print()
    if found:
        msg(f"Pattern {repr(pattern)} found in {found} app(s)")
    else:
        msg(f"Pattern {repr(pattern)} not found in any fleet app")
    if skipped:
        warn(f"Skipped (path not found): {', '.join(skipped)}")
    return 0


def cmd_fleet_checksum(apps: list, dry_run: bool = False) -> int:
    """Recalculate .meta checksums across all fleet apps."""
    updated = skipped = missing = errors = 0

    for app in apps:
        if app['skip']:
            continue

        name = app['name']
        path = app['path']

        if not path.is_dir():
            warn(f"  MISS  [{name}]  path not found")
            errors += 1
            continue

        meta_files = list(path.glob('*.meta'))
        if not meta_files:
            msg(f"  --    [{name}]  no .meta file")
            missing += 1
            continue

        cs_before = check_meta_checksums(path)

        if dry_run:
            status_str = {'ok': 'already ok', 'mismatch': 'would update',
                          'no-meta': 'no .meta', 'error': 'error reading'}.get(cs_before, '?')
            if cs_before == 'mismatch':
                warn(f"  DRY   [{name}]  {status_str}")
            elif cs_before == 'ok':
                msg(f"  --    [{name}]  {status_str}")
            else:
                warn(f"  --    [{name}]  {status_str}")
            skipped += 1
            continue

        changed = recalculate_meta_checksums(path)
        if changed:
            success(f"  OK    [{name}]  checksums updated")
            updated += 1
        else:
            msg(f"  --    [{name}]  checksums already current")
            skipped += 1

    print()
    msg(f"Fleet checksum: updated={updated}  unchanged={skipped}  no-meta={missing}  errors={errors}")
    return 1 if errors else 0


def cmd_fleet(args) -> int:
    """Fleet management: status, list, add, remove, or apply stage(s) across all repos."""
    import os

    apps = load_fleet_config()
    if not apps:
        return 1

    do_libs      = getattr(args, 'libs',      False)
    do_timing    = getattr(args, 'timing',    False)
    do_debug     = getattr(args, 'debug',     False)
    do_testing   = getattr(args, 'testing',   False)
    do_envar     = getattr(args, 'envar',     False)
    do_gitignore = getattr(args, 'gitignore', False)
    do_checksum  = getattr(args, 'checksum',  False)
    dry_run      = getattr(args, 'dry_run',   False)
    list_pat     = getattr(args, 'list',      None)
    add_name     = getattr(args, 'add',       None)
    remove_name  = getattr(args, 'remove',    None)
    push_msg     = getattr(args, 'push',      None)
    ipush_msg    = getattr(args, 'ipush',     None)
    query_terms  = getattr(args, 'query',     None)
    do_discover  = getattr(args, 'discover',  False)
    do_apply     = getattr(args, 'apply',     False)
    grep_pat     = getattr(args, 'grep',      None)
    do_hooks     = getattr(args, 'hooks',     False)

    # Normalise: --ipush feeds into the same push path with interactive=True
    if ipush_msg is not None and push_msg is None:
        push_msg = ipush_msg

    any_stage = any([do_libs, do_timing, do_debug, do_testing, do_envar, do_gitignore])

    # Sub-commands: query / list / discover / add / remove (no stage ops)
    if do_hooks:
        return cmd_fleet_hooks(apps, dry_run=dry_run)
    if grep_pat is not None:
        return cmd_fleet_grep(apps, grep_pat)
    if query_terms is not None:
        return cmd_fleet_query(apps, query_terms)
    if list_pat is not None:
        return cmd_fleet_list(apps, list_pat)
    if do_discover:
        return cmd_fleet_discover(apps, apply=do_apply)
    if add_name is not None:
        return cmd_fleet_add(add_name)
    if remove_name is not None:
        return cmd_fleet_remove(remove_name)
    if do_checksum and not any_stage and push_msg is None:
        return cmd_fleet_checksum(apps, dry_run=dry_run)

    # No flags at all → diagnostic / stats
    if not any_stage and push_msg is None:
        return cmd_fleet_status(apps)

    # Validate push message early if push is requested
    if push_msg is not None and not push_msg:
        error("--fleet --push requires a commit message: --fleet --push \"message\"")
        return 1

    # Stage flags → apply across fleet
    # Tuple: (name, enabled, function, eligibility_fn, gated)
    # gated=True  → stage exit code gates the app (FAIL stops push)
    # gated=False → stage always runs, exit code ignored for gating purposes
    stage_flags = [
        ('envar',     do_envar,     cmd_envar,     lambda a: True,          False),
        ('gitignore', do_gitignore, cmd_gitignore, lambda a: True,          False),
        ('libs',      do_libs,      cmd_libs,      lambda a: True,          True),
        ('timing',    do_timing,    cmd_timing,    lambda a: a['timing'],   True),
        ('debug',     do_debug,     cmd_debug,     lambda a: a['debug'],    True),
        ('testing',   do_testing,   cmd_testing,   lambda a: not a['skip_testing'], True),
    ]
    active_stages = [(n, fn, elig, gated)
                     for n, flag, fn, elig, gated in stage_flags if flag]

    if active_stages:
        origin  = Path.cwd()
        results = []

        for app in apps:
            if app['skip']:
                continue

            # Check per-stage eligibility (timing/debug respect awesome.rc flags)
            eligible = all(elig(app) for _, _, elig, _ in active_stages)
            if not eligible:
                results.append((app['name'], 'SKIP', 'not eligible'))
                continue

            if not app['path'].is_dir():
                warn(f"[{app['name']}] path not found: {app['path']} -- skipping")
                results.append((app['name'], 'SKIP', 'path not found'))
                continue

            msg(f"\n--- [{app['name']}] {app['path']} ---")
            os.chdir(app['path'])

            rc = 0
            for stage_name, stage_fn, _, gated in active_stages:
                if rc == 0 or not gated:  # non-gated always run; gated stops on failure
                    rc_s = stage_fn(args)
                    if gated and rc == 0:
                        rc = rc_s

            results.append((app['name'], 'OK' if rc == 0 else 'FAIL', ''))

        os.chdir(origin)

        print()
        prefix = "[dry-run] " if dry_run else ""
        msg(f"{prefix}Fleet summary:")
        for name, status, note in results:
            note_str = f"  ({note})" if note else ''
            if status == 'OK':
                success(f"  {name}: {status}{note_str}")
            elif status == 'SKIP':
                warn(f"  {name}: {status}{note_str}")
            else:
                error(f"  {name}: {status}{note_str}")

        failed = [r for r in results if r[1] == 'FAIL']
        if failed:
            return 1

    # Checksum pass before push (if --checksum --push)
    if do_checksum and push_msg is not None:
        rc = cmd_fleet_checksum(apps, dry_run=dry_run)
        if rc != 0:
            return rc

    # Push — either standalone or after stage flags
    if push_msg is not None:
        return cmd_fleet_push(apps, push_msg, dry_run=dry_run,
                              interactive=(ipush_msg is not None))

    return 0


# ============================================================================
# Main
# ============================================================================

PIPELINE_ORDER = ['gitignore', 'libs', 'debug', 'testing', 'timing', 'envar', 'stdhelp', 'meta', 'install', 'push']


def main():
    parser = argparse.ArgumentParser(
        description='make-awesome.py - Full pipeline tool',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            f"Pipeline order: {' → '.join(PIPELINE_ORDER)}\n"
            "With commit message: runs full pipeline\n"
            "With flags: runs selected stages in pipeline order\n"
            "  e.g. make-awesome.py --meta --push 'update registry'"
        ),
    )

    parser.add_argument('commit_message', nargs='?',
                       help='Commit message — runs full pipeline')
    parser.add_argument('--gitignore', action='store_true',
                       help='Ensure fleet-standard .gitignore is present')
    parser.add_argument('--libs', action='store_true',
                       help='Refresh the copies of lib/*.py that hooks carry; with --fleet: in every app '
                            '(--dry-run lists the old ones)')
    parser.add_argument('--debug', action='store_true',
                       help='Debug enhancement')
    parser.add_argument('--testing', action='store_true',
                       help='Run test suite [STUB]')
    parser.add_argument('--timing', action='store_true',
                       help='Inject TW_TIMING timing block')
    parser.add_argument('--envar', action='store_true',
                       help='Patch hardcoded ~/.task paths to use TW_TASK_DIR/TASKRC env vars')
    parser.add_argument('--stdhelp', action='store_true',
                       help='Standardise help output [STUB]')
    parser.add_argument('--meta', action='store_true',
                       help='Generate .meta file only')
    parser.add_argument('--install', action='store_true',
                       help='Generate .install (and .meta if run standalone)')
    parser.add_argument('--push', nargs='?', const='', default=None,
                       metavar='MESSAGE',
                       help='Git push + registry (message optional); with --fleet: commit+push all dirty repos (message required)')
    parser.add_argument('--ipush', metavar='MESSAGE',
                       help='Interactive fleet push: prompt for version/tags per app before committing [fleet-mode only]')
    parser.add_argument('--force', action='store_true',
                       help='Force re-enhancement of already enhanced files')
    parser.add_argument('--skip-tests', action='store_true',
                       help="Full pipeline: don't run the tests (a failing one stops the release)")
    parser.add_argument('--dry-run', action='store_true',
                       help='Show what would happen without modifying files')
    parser.add_argument('--fleet', action='store_true',
                       help='Fleet management [fleet-mode only]')
    parser.add_argument('--query', nargs='*', metavar='TERM',
                       help='Query fleet: name=val field:text field!=val freetext (ANDed) [fleet-mode only]')
    parser.add_argument('--list', nargs='?', const='', metavar='PATTERN',
                       help='List fleet apps, optional name filter [fleet-mode only]')
    parser.add_argument('--add', metavar='NAME',
                       help='Add a new app entry to awesome.rc [fleet-mode only]')
    parser.add_argument('--remove', metavar='NAME',
                       help='Remove an app entry from awesome.rc [fleet-mode only]')
    parser.add_argument('--grep', metavar='PATTERN',
                       help='Search source files across all fleet dev dirs [fleet-mode only]')
    parser.add_argument('--discover', action='store_true',
                       help='Find registry apps missing from awesome.rc and hunt for dev dirs [fleet-mode only]')
    parser.add_argument('--apply', action='store_true',
                       help='With --discover: write found entries into awesome.rc [fleet-mode only]')
    parser.add_argument('--index', action='store_true',
                       help='Regenerate registry.d/index.json from registry.d/*.meta [fleet-mode only]')
    parser.add_argument('--checksum', action='store_true',
                       help='Recalculate .meta checksums across fleet [fleet-mode only]')
    parser.add_argument('--hooks', action='store_true',
                       help='With --fleet: link the pre-push guard (lib/fleet-pre-push) into every app repo')
    parser.add_argument('--nointeract', action='store_true',
                       help='Scan hooks for interactive patterns; check/inject TW_NOINTERACT guards')
    parser.add_argument('--fix', action='store_true',
                       help='With --nointeract: auto-inject TW_NOINTERACT guards')
    parser.add_argument('--version', action='version',
                       version=f'v{VERSION}')

    args = parser.parse_args()

    # -------------------------------------------------------------------------
    # Mode banner + guardrails
    # -------------------------------------------------------------------------
    fleet_flags   = (args.fleet or args.list is not None or args.add or args.remove
                     or args.query is not None or args.discover or args.grep
                     or args.ipush is not None or args.index)
    pipeline_flags = (args.commit_message or args.gitignore or args.libs or args.debug or args.testing
                      or args.timing or args.envar or args.stdhelp or args.meta
                      or args.install or args.push is not None)

    if IS_FLEET_MODE:
        msg(f"[fleet-mode] {SCRIPT_DIR}")
    else:
        msg(f"[project-mode] {Path.cwd().name}")

    if fleet_flags and not IS_FLEET_MODE:
        error(
            "Fleet commands (--fleet, --list, --add, --remove) require running from "
            f"the awesome-taskwarrior directory:\n"
            f"  cd {SCRIPT_DIR}"
        )
        return 1

    # -------------------------------------------------------------------------

    # A publish starts from what GitHub has (4.26.0), before any stage changes a file.
    # --fleet --push looks at each repo itself.
    if (args.commit_message or args.push is not None) and not fleet_flags:
        if not pull_first(args.dry_run):
            return 1

    if args.commit_message:
        return cmd_pipeline(args.commit_message, args)

    if args.index:
        return cmd_index()

    if (args.fleet or args.list is not None or args.add or args.remove
            or args.discover or args.query is not None or args.grep
            or args.ipush is not None):
        return cmd_fleet(args)

    if args.nointeract:
        return cmd_nointeract(args)

    # Collect requested steps in pipeline order
    def flag_set(name):
        if name == 'push':
            return args.push is not None
        return bool(getattr(args, name, False))

    steps = [s for s in PIPELINE_ORDER if flag_set(s)]

    if not steps:
        parser.print_help()
        return 1

    # Run steps in pipeline order; meta passes its info to install
    meta_info = None
    for step in steps:
        if step == 'gitignore':
            rc = cmd_gitignore(args)
        elif step == 'libs':
            rc = cmd_libs(args)
        elif step == 'debug':
            rc = cmd_debug(args)
        elif step == 'testing':
            rc = cmd_testing(args)
        elif step == 'timing':
            rc = cmd_timing(args)
        elif step == 'envar':
            rc = cmd_envar(args)
        elif step == 'stdhelp':
            rc = cmd_stdhelp(args)
        elif step == 'meta':
            rc, meta_info = cmd_meta(args)
        elif step == 'install':
            rc = cmd_install(args, info=meta_info)
            meta_info = None
        elif step == 'push':
            rc = cmd_push(args, args.push if args.push else None)

        if rc != 0:
            return rc

    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print()
        sys.exit(1)

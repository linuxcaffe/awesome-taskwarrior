"""tw_auto.py: fill an attribute of a new task from rules in a config file ("auto").

    priority.1.auto = +meds, project:clinic, desc.has:emergency
    group.dev.auto  = project:tw, +dev

An on-add hook declares what it wants and asks auto_assign(); it keeps its own say on when to skip
and what to print:

    AUTO = dict(attr='priority',            # the attribute to fill
                rules='priority.*.auto',    # the rule keys; * is the value to give
                files=['config/need.rc'],   # under the task dir; a later file's rule for a value wins
                values='123456',            # optional: only these values, tried in this order
                default='4',                # optional: when no rule matches
                dotted=True)                # optional: a value may have dots (area.finance.taxes.auto)

    rules = auto_rules(AUTO, task_dir)
    hit = auto_assign(AUTO, rules, task)    # (value, term), (default, None), or None: leave it alone

What a rule means (CONVENTIONS.md section 13): terms are separated by commas and any one is enough;
the first value that matches wins; an attribute that is already set is never replaced. Terms:

    +tag                                  project:x        x and x.anything, not xy  (proj:, pro:)
    desc.has:text  in any case            project.is:x     x alone
    (description.has:)                    project.has:text anywhere in the project's name

Edit it here only. Hooks carry a copy between two marker lines, which make-awesome refreshes
(--libs, and first thing in the pipeline); this docstring stays behind. Keep it light: os, no more.
"""
import os


def auto_rules(auto, task_dir):
    """[(value, [term, ...])]: in the order of auto['values'], else as written."""
    head, _, tail = auto['rules'].partition('*')
    rules = {}
    for name in auto['files']:
        try:
            with open(os.path.join(task_dir, name), encoding='utf-8', errors='replace') as f:
                for line in f:
                    key, sep, terms = line.split('#', 1)[0].partition('=')
                    key = key.strip()
                    value = key[len(head):-len(tail)]
                    if sep and value and ('.' not in value or auto.get('dotted')) and key == head + value + tail:
                        rules[value] = [t.strip() for t in terms.split(',') if t.strip()]
        except OSError:
            pass
    return [(v, rules[v]) for v in auto.get('values', rules) if v in rules]


def auto_term(term, task):
    """Does one term match the task? None: not a term auto knows, so it never matches."""
    if term.startswith('+') and len(term) > 1:
        return term[1:] in (task.get('tags') or [])
    key, _, value = term.partition(':')
    if not value:
        return None
    name, _, how = key.partition('.')
    if name in ('project', 'proj', 'pro'):
        project = task.get('project') or ''
        if how == '':
            return project == value or project.startswith(value + '.')
        if how == 'is':
            return project == value
        if how == 'has':
            return value in project
    if name in ('description', 'desc') and how == 'has':
        return value.lower() in (task.get('description') or '').lower()
    return None


def auto_assign(auto, rules, task):
    """(value, the term that matched), (default, None), or None when set already or nothing matches."""
    if task.get(auto['attr']):
        return None
    for value, terms in rules:
        for term in terms:
            if auto_term(term, task):
                return value, term
    return (auto['default'], None) if auto.get('default') else None

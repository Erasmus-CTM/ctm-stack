"""Keep `options.yml` and the code that reads the options in step.

Every CTM component declares the options its authors can set in one file,
`options.yml`, next to its extension. This module checks that file against the
code, in both directions:

* an option the code reads but `options.yml` does not declare is an error;
* an option `options.yml` declares but no code reads is an error;
* for settings read with `ctm.settings.choice(...)`, the allowed values and a
  literal default in the code must match the file.

The same file is copied into every component repository (a component is
installed on its own, so it cannot import this from another repository). Keep
the copies identical: change one, change all.

Only the standard library and PyYAML are used.
"""
import re
from collections import namedtuple
from pathlib import Path

import yaml

WHERE = ('cell', 'settings')
TYPES = ('boolean', 'choice', 'string', 'text', 'integer', 'number', 'list', 'path', 'json')
REQUIRED = ('key', 'where', 'type', 'description', 'example')

# What one place in the code reads: where the option is written, the metadata
# section (settings only), the option's name, and the place.
Read = namedtuple('Read', 'where section key file line')
# A `ctm.settings.<kind>(section, key, ...)` call, with what it declares.
Call = namedtuple('Call', 'kind section key values default file line')


class Rule:
    """A regular expression that finds option names in some files.

    `pattern` has one group named `key`. For `where='settings'`, `section` is
    the metadata section the rule covers (or a group named `section`). A rule
    with `key=` names the option itself: the pattern then finds a call that
    reads that option without writing its name.
    """

    def __init__(self, files, where, pattern, section=None, key=None):
        self.files = files
        self.where = where
        self.pattern = re.compile(pattern)
        self.section = section
        self.key = key


def load(path):
    """Read options.yml and return (header, options). Raises ValueError for a malformed file."""
    data = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict) or not isinstance(data.get('options'), list):
        raise ValueError('options.yml needs a top-level `options:` list')
    problems = validate(data)
    if problems:
        raise ValueError('options.yml is malformed:\n  ' + '\n  '.join(problems))
    return data


def validate(data):
    """Shape problems of an options.yml mapping, as a list of messages."""
    problems = []
    if not isinstance(data.get('component'), str) or not data['component']:
        problems.append('`component:` must name the component')
    seen = set()
    for index, option in enumerate(data.get('options') or []):
        name = option.get('key') if isinstance(option, dict) else None
        label = 'option %d%s' % (index + 1, ' (%s)' % name if name else '')
        if not isinstance(option, dict):
            problems.append(label + ' is not a mapping')
            continue
        for field in REQUIRED:
            if option.get(field) in (None, ''):
                problems.append('%s needs `%s:`' % (label, field))
        if option.get('where') not in WHERE:
            problems.append('%s: where must be one of %s' % (label, ', '.join(WHERE)))
        if option.get('where') == 'settings' and not option.get('section'):
            problems.append('%s: a settings option needs `section:`' % label)
        if option.get('where') == 'cell' and option.get('section'):
            problems.append('%s: a cell option has no `section:`' % label)
        if option.get('type') not in TYPES:
            problems.append('%s: type must be one of %s' % (label, ', '.join(TYPES)))
        if option.get('type') == 'choice' and not option.get('values'):
            problems.append('%s: a choice needs `values:`' % label)
        if option.get('type') != 'choice' and option.get('values'):
            problems.append('%s: only a choice has `values:`' % label)
        also = option.get('also-in')
        if also is not None and (option.get('where') != 'settings' or not isinstance(also, list)
                                 or not all(isinstance(item, str) and item for item in also)):
            problems.append('%s: `also-in:` is a list of section names, for a settings option' % label)
        if option.get('deprecated') is not None and not isinstance(option['deprecated'], str):
            problems.append('%s: `deprecated:` says what to use instead, as text' % label)
        description = option.get('description')
        if isinstance(description, str):
            if not description.rstrip().endswith('.'):
                problems.append('%s: the description must end with a full stop' % label)
            if len(description.split()) > 40:
                problems.append('%s: the description is longer than 40 words' % label)
        identity = (option.get('where'), option.get('section'), name)
        if identity in seen:
            problems.append('%s is declared twice' % label)
        seen.add(identity)
    return problems


def _line(text, offset):
    return text.count('\n', 0, offset) + 1


def collect(root, rules, exclude=()):
    """Every option the code reads, as Read tuples, found by the rules."""
    root = Path(root)
    reads = []
    for rule in rules:
        for pattern in rule.files:
            for path in sorted(root.glob(pattern)):
                if not path.is_file() or str(path.relative_to(root)) in exclude:
                    continue
                text = path.read_text(encoding='utf-8', errors='replace')
                for found in rule.pattern.finditer(text):
                    section = rule.section
                    if 'section' in found.groupdict() and found.group('section'):
                        section = found.group('section')
                    name = rule.key or found.group('key')
                    reads.append(Read(rule.where, section, name, str(path.relative_to(root)), _line(text, found.start())))
    return reads


CALL = re.compile(
    r"""ctm\.settings\.(?P<kind>choice|bool|string|list|number)\(\s*
        (?P<q1>["'])(?P<section>[\w-]+)(?P=q1)\s*,\s*
        (?P<q2>["'])(?P<key>[\w-]+)(?P=q2)\s*
        (?P<rest>[^()]*(?:\([^()]*\)[^()]*)*)\)""", re.X)


def _table(text):
    """The first `{...}` table of an argument tail, or None."""
    start = text.find('{')
    if start < 0:
        return None, text
    depth = 0
    for position in range(start, len(text)):
        if text[position] == '{':
            depth += 1
        elif text[position] == '}':
            depth -= 1
            if depth == 0:
                return text[start + 1:position], text[position + 1:]
    return None, text


def _literal(text):
    text = text.strip()
    found = re.fullmatch(r"""(["'])(.*)\1""", text)
    if found:
        return found.group(2)
    if text in ('true', 'false'):
        return text == 'true'
    if re.fullmatch(r'-?\d+', text):
        return int(text)
    if re.fullmatch(r'-?\d+\.\d*', text):
        return float(text)
    return None


def settings_calls(root, files, exclude=()):
    """The `ctm.settings.*` calls in the files, with the values and default they declare."""
    root = Path(root)
    calls = []
    for pattern in files:
        for path in sorted(root.glob(pattern)):
            if not path.is_file() or str(path.relative_to(root)) in exclude:
                continue
            text = path.read_text(encoding='utf-8', errors='replace')
            for found in CALL.finditer(text):
                rest = found.group('rest')
                values = None
                if found.group('kind') == 'choice':
                    table, rest = _table(rest)
                    if table is not None:
                        values = [_literal(item) for item in table.split(',') if item.strip()]
                        values = [str(value) for value in values if value is not None]
                table, rest = _table(rest)
                default = None
                if table is not None:
                    given = re.search(r'\bdefault\s*=\s*("[^"]*"|\'[^\']*\'|true|false|-?\d+(?:\.\d+)?)', table)
                    if given:
                        default = _literal(given.group(1))
                calls.append(Call(found.group('kind'), found.group('section'), found.group('key'), values, default,
                                  str(path.relative_to(root)), _line(text, found.start())))
    return calls


def ts_names(text, name):
    """The strings of a TypeScript array `const NAME = [...]`, or the keys of an object `const NAME = {...}`."""
    found = re.search(r'\bconst\s+' + re.escape(name) + r'\b[^=]*=\s*([\[{])', text)
    if not found:
        raise ValueError('no constant %s in the source' % name)
    opener = found.group(1)
    closer = ']' if opener == '[' else '}'
    depth, start = 0, found.end() - 1
    for position in range(start, len(text)):
        if text[position] == opener:
            depth += 1
        elif text[position] == closer:
            depth -= 1
            if depth == 0:
                body = text[start + 1:position]
                break
    else:
        raise ValueError('unterminated constant %s' % name)
    if opener == '[':
        return re.findall(r"""['"]([\w-]+)['"]""", body)
    return re.findall(r"""(?:^|[,{\s])['"]?([\w-]+)['"]?\s*:""", body)


def compare(data, reads, calls=(), internal=(), unread_ok=()):
    """Problems between the declared options and what the code reads.

    `internal`: (where, section, key) the code reads but authors never write.
    `unread_ok`: (where, section, key) declared options no pattern can find, with the reason kept by the caller.
    """
    declared = {}
    for option in data['options']:
        declared[(option['where'], option.get('section'), option['key'])] = option
    read_keys = {}
    for read in reads:
        read_keys.setdefault((read.where, read.section, read.key), read)
    internal = set(internal)
    unread_ok = set(unread_ok)
    problems = []
    for identity, read in sorted(read_keys.items(), key=lambda item: str(item[0])):
        if identity not in declared and identity not in internal:
            problems.append('%s:%d reads %s but options.yml does not declare it' % (read.file, read.line, _name(identity)))
    for identity in sorted(declared, key=str):
        if identity not in read_keys and identity not in unread_ok:
            problems.append('options.yml declares %s but no code reads it' % _name(identity))
    for call in calls:
        identity = ('settings', call.section, call.key)
        option = declared.get(identity)
        if not option:
            continue
        where = '%s:%d' % (call.file, call.line)
        if call.kind == 'choice' and call.values is not None:
            if sorted(map(str, option.get('values') or [])) != sorted(call.values):
                problems.append('%s: %s allows %s in the code but options.yml lists %s' % (where, _name(identity), call.values, option.get('values')))
        if call.default is not None:
            declared_default = option.get('default')
            if isinstance(call.default, bool):
                declared_default = declared_default if isinstance(declared_default, bool) else _literal(str(declared_default))
            if str(declared_default).lower() != str(call.default).lower():
                problems.append('%s: %s defaults to %r in the code but options.yml says %r' % (where, _name(identity), call.default, option.get('default')))
    return problems


def _name(identity):
    where, section, key = identity
    return '%s option `%s`' % ('cell' if where == 'cell' else section + ':', key)

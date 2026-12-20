#!/usr/bin/env python3
"""Before a course moves from stack-sympy to ctm-stack: list its STACK cards and what each one must change.

    python3 stack-sympy-inventory.py [COURSE OR PAGE ...]   (default: the current folder; on Windows `python` or `py`)

For every page of the course it lists the STACK cards with their line, `label:`, `seed:` and `python-checkers:`,
and the changes that ctm-stack asks of each card. The pages are the `.qmd`, `.md` and `.Rmd` files of the course, without
those that Quarto leaves out of a project: files and folders whose names start with `_` or `.`, `README.md`,
`README.qmd` and `README.Rmd`, and what is in folders named `node_modules`, `renv`, `packrat`, `rsconnect`, `venv` or
`env`. A `render:` list under `project:` in `_quarto.yml` is not followed: a page that it leaves out is read too. A file
that a page pulls in with `{{< include _parts/_card.qmd >}}` is read where the page includes it, also when its name starts
with `_`, and its cards are listed under the page with the file and line they are written on. Notebooks (`.ipynb`) are
not read. A page or file given by name is read whatever its name.

The changes that ctm-stack asks of a card:

  * `seed:` was removed: ctm-stack generates variants, which a teacher reviews;
  * `python-checkers:` was removed: a custom check is `checker:` with `check(response, symbols)`;
  * every card needs a `label:` (letters, digits, `.`, `_` and `-`) that no other question in the project uses,
    unless it is the same card (the same XML file and the same options) on another page;
  * `file:` and `question:` are required, and only `#| key: value` lines may be in the block;
  * an option that ctm-stack does not have is ignored with a warning (a strict build stops on it);
  * a card that does not choose its engine is built with Maxima, which does not keep the variants approved with
    SymPy: `stack: cas: sympy` in `_quarto.yml` keeps SymPy;
  * a block written ```{stack-question} (braces, no dot) is not a card: write ```{.stack-question}.

It reads the pages only and changes nothing. It needs Python 3.9 or later and nothing else; with PyYAML it also
reads the YAML of `_quarto.yml`, `_metadata.yml` and page headers in full (without, it reads `stack: cas:` in the
usual layout). The option names come from the `options.yml` of the ctm-stack checkout this file is in, or else of the
ctm-stack installed in the course (it says so, as that list may be older than this file); without either, option names
are not checked (it says so too).

Exit status: 0 when no card needs a change, 1 when at least one does, 2 when a path does not exist.
`--json` prints the same as JSON.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

SAFE_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")
OPTION = re.compile(r"^#\| ?(.*)$")
KEY = re.compile(r"^([A-Za-z0-9_-]+):\s*(.*?)\s*$")
GUIDE = "the authoring guide of ctm-stack, \"Moving an older stack-sympy course\""
REMOVED = {"seed", "python-checkers"}
SUFFIXES = (".qmd", ".md", ".Rmd")
# The files that Quarto leaves out of a project wherever they are (its pattern README.?([Rrq])md).
README = re.compile(r"README\.[Rrq]?md")
# The folders whose files Quarto leaves out of a project wherever they are: packages, and the libraries of R and Python.
IGNORED = frozenset({"node_modules", "renv", "packrat", "rsconnect", "venv", "env"})
# {{< include path >}} on a line of its own, as Quarto reads it (the path may be quoted; {{</* include */>}} is an escaped example).
INCLUDE = re.compile(r"""^\s*\{\{<\s+include\s+(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))[^>]*>\}\}\s*$""")


def pages(paths: list[Path]) -> list[tuple[Path, Path]]:
    """(page, the folder it is shown relative to) for every page under the given folders, and the given pages."""
    found = []
    for path in paths:
        if path.is_file():
            found.append((path, path.parent))
            continue
        for page in sorted(path.rglob("*")):
            relative = page.relative_to(path).parts
            if (page.suffix in SUFFIXES and page.is_file() and not README.fullmatch(page.name)
                    and not any(part.startswith(("_", ".")) for part in relative) and IGNORED.isdisjoint(relative[:-1])):
                found.append((page, path))
    return found


def shown(path: Path, base: Path) -> str:
    """A file as the report names it: relative to the folder it was found in, else in full."""
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return str(path)


def expand(page: Path) -> list[tuple[str, Path, int]]:
    """The lines of a page with the files that it includes in their place, each with the file and the line it comes from.

    As Quarto does: the path of `{{< include path >}}` is read from the folder of the page that is built, also in a file
    that is itself included, or from the project's folder when it starts with `/`; an included file is followed by an
    empty line. A file that is missing or already being included is left out (Quarto stops the build on both).
    """
    page = page.resolve()
    root = project_root(page) or page.parent
    lines: list[tuple[str, Path, int]] = []

    def read(path: Path, within: tuple[Path, ...]) -> None:
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            include = INCLUDE.match(line)
            if include:
                target = next(group for group in include.groups() if group is not None)
                found = ((root / target.lstrip("/")) if target.startswith("/") else page.parent / target).resolve()
                if found.is_file() and found not in within:
                    read(found, within + (found,))
                    lines.append(("", path, number))
                continue
            lines.append((line, path, number))

    read(page, (page,))
    return lines


def blocks(lines: list[str]):
    """The fenced blocks of a page that are not inside another fence: (index of the opening fence, info string, body lines)."""
    index = 0
    while index < len(lines):
        opening = FENCE.match(lines[index])
        if not opening or (opening[2][0] == "`" and "`" in opening[3]):
            index += 1
            continue
        indent, fence, info = len(opening[1]), opening[2], opening[3].strip()
        body, end = [], index + 1
        while end < len(lines):
            closing = re.match(r"^\s*(" + re.escape(fence[0]) + r"{" + str(len(fence)) + r",})\s*$", lines[end])
            if closing:
                break
            line = lines[end]
            body.append(line[indent:] if line[:indent].strip() == "" else line.lstrip())
            end += 1
        yield index, info, body
        index = end + 1


def kind(info: str, name: str) -> str | None:
    """'card' for ```{.name ...} or ```name, 'braces' for ```{name} (Quarto keeps that as code), else None."""
    if info.startswith("{"):
        words = info[1:info.find("}")].split() if "}" in info else info[1:].split()
        if "." + name in words:
            return "card"
        return "braces" if name in words else None
    return "card" if info.split()[:1] == [name] else None


def options(body: list[str]) -> tuple[dict[str, str], list[int]]:
    """The `#| key: value` options of a block, read as ctm-stack reads them, and the lines (from 1) that are not options."""
    found, active, other = {}, None, []
    for number, line in enumerate(body, 1):
        option = OPTION.match(line)
        if option:
            pair = KEY.match(option[1])
            if pair:
                found[pair[1]] = pair[2]
                active = pair[1]
            elif active and option[1][:1].isspace():
                found[active] = ("" if found[active] == "|" else found[active] + "\n") + re.sub(r"^  ", "", option[1])
            elif option[1].strip():
                other.append(number)
        elif line.strip():
            other.append(number)
    return found, other


# ---- the option names of ctm-stack (options.yml), as option-names.lua reads them ---------------------------------
# The list of the ctm-stack checkout that this file is in: the one that goes with this file.
OWN_OPTIONS = Path(__file__).resolve().parents[1] / "_extensions/ctm-stack/options.yml"


def options_file(course: Path) -> Path | None:
    """The checkout's own list, else that of the ctm-stack installed in the course (which may be older than this file)."""
    candidates = [OWN_OPTIONS, course / "_extensions/ctm-stack/options.yml", *sorted(course.glob("_extensions/*/ctm-stack/options.yml"))]
    return next((path for path in candidates if path.is_file()), None)


def cell_keys(text: str) -> set[str]:
    keys, entry = set(), None
    for line in text.splitlines():
        name = re.match(r"^\s*-\s*key:\s*([\w-]+)\s*$", line)
        if name:
            entry = name[1]
        elif entry and re.match(r"^\s+where:\s*cell\s*$", line):
            keys.add(entry)
    return keys


def distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = row
    return previous[-1]


def closest(name: str, keys: set[str]) -> str | None:
    """The listed option at most two edits away (and at most half the name's length), as option-names.lua suggests it."""
    best = min(sorted(keys), key=lambda key: distance(name, key), default=None)
    if best is not None and distance(name, best) <= 2 and distance(name, best) * 2 <= len(name):
        return best
    return None


# ---- `stack: cas:` of the project, a folder and a page ------------------------------------------------------------
def stack_cas(text: str) -> str | None:
    try:
        import yaml
    except ImportError:
        yaml = None
    if yaml is not None:
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError:
            data = None
        stack = data.get("stack") if isinstance(data, dict) else None
        value = stack.get("cas") if isinstance(stack, dict) else None
        return str(value) if value is not None else None
    inline = re.search(r"(?m)^stack:[ \t]*\{[^}\n]*\bcas:[ \t]*[\"']?([\w-]+)", text)
    if inline:
        return inline[1]
    section = re.search(r"(?m)^stack:[ \t]*(?:#.*)?\n((?:[ \t]+.*\n?|[ \t]*\n)*)", text)
    value = section and re.search(r"(?m)^[ \t]+cas:[ \t]*[\"']?([\w-]+)", section[1])
    return value[1] if value else None


def front_matter(text: str) -> str:
    match = re.match(r"^---[ \t]*\r?\n(.*?\r?\n)(?:---|\.\.\.)[ \t]*(\r?\n|$)", text, re.S)
    return match[1] if match else ""


def project_root(page: Path) -> Path | None:
    for folder in page.resolve().parents:
        if (folder / "_quarto.yml").is_file() or (folder / "_quarto.yaml").is_file():
            return folder
    return None


def engine(page: Path, text: str) -> tuple[str | None, str]:
    """The `stack: cas:` that applies to the page (the page's header, then the nearest _metadata.yml, then _quarto.yml), and where it is set."""
    value = stack_cas(front_matter(text))
    if value:
        return value, "the page's header"
    root = project_root(page)
    folder = page.resolve().parent
    while True:
        for name in ("_metadata.yml", "_metadata.yaml"):
            if (folder / name).is_file():
                value = stack_cas((folder / name).read_text(encoding="utf-8", errors="replace"))
                if value:
                    return value, str(folder / name)
        if root is None or folder == root or folder == folder.parent:
            break
        folder = folder.parent
    if root is not None:
        for name in ("_quarto.yml", "_quarto.yaml"):
            if (root / name).is_file():
                value = stack_cas((root / name).read_text(encoding="utf-8", errors="replace"))
                if value:
                    return value, str(root / name)
    return None, ""


# ---- the inventory ----------------------------------------------------------------------------------------------
def inventory(paths: list[Path]) -> dict:
    listed = pages(paths)
    course = paths[0] if paths and paths[0].is_dir() else (project_root(paths[0]) if paths else None) or Path(".")
    known_file = options_file(course)
    known = cell_keys(known_file.read_text(encoding="utf-8")) if known_file else set()
    result = {"optionsFile": str(known_file) if known_file else None,
              "ownOptions": known_file is not None and known_file.resolve() == OWN_OPTIONS, "pages": []}
    labels: dict[str, list[dict]] = {}
    for page, base in listed:
        text = page.read_text(encoding="utf-8", errors="replace")
        entry = {"page": shown(page, base), "cards": []}
        lines = expand(page)
        cas, cas_from = None, None
        for index, info, body in blocks([line for line, _, _ in lines]):
            _, written, line = lines[index]
            # A card in a file that the page includes: the file it is written in, as the page is shown.
            included = shown(written, base) if written != page.resolve() else None
            where = f"{entry['page']} ({included}:{line})" if included else f"{entry['page']}:{line}"
            for name in ("stack-question", "math-exercise"):
                found = kind(info, name)
                if not found:
                    continue
                opts, other = options(body)
                if name == "math-exercise":
                    if found == "card" and opts.get("label"):
                        labels.setdefault(opts["label"], []).append({"page": entry["page"], "where": where, "same": None})
                    continue
                if cas_from is None:
                    cas, cas_from = engine(page, text)
                card = {"line": line, "included": included, "label": opts.get("label"), "seed": opts.get("seed"),
                        "pythonCheckers": "python-checkers" in opts, "changes": []}
                changes = card["changes"]
                if found == "braces":
                    changes.append("```{stack-question} is shown as code, not as a card: write ```{.stack-question}")
                if "seed" in opts:
                    changes.append("remove `seed:`; ctm-stack proposes variants, which you review before they are published")
                if "python-checkers" in opts:
                    changes.append("replace `python-checkers:` with `checker:` and check(response, symbols) (the Python answer test guide)")
                label = opts.get("label")
                if not label:
                    changes.append("add a `label:` that no other question in the project uses, such as week3-product")
                elif not SAFE_LABEL.fullmatch(label) or ".." in label:
                    changes.append(f"the label `{label}` may use only letters, digits, `.`, `_` and `-`, and must start with a letter or a digit")
                else:
                    # The same card on several pages (the same XML file and the same options) is one question and may share its label.
                    same = json.dumps({**opts, "file": str((page.parent / opts.get("file", "")).resolve())}, sort_keys=True)
                    labels.setdefault(label, []).append({"page": entry["page"], "where": where, "same": same, "card": card})
                for key in ("file", "question"):
                    if not opts.get(key):
                        changes.append(f"add `{key}:`")
                if other:
                    changes.append("only `#| key: value` lines may be in the block (line " + ", ".join(str(n) for n in other) + " of the block)")
                if known:
                    for option in sorted(set(opts) - known - REMOVED):
                        suggestion = closest(option, known)
                        changes.append(f"`#| {option}` is not an option of ctm-stack" + (f" (did you mean `{suggestion}`?)" if suggestion else "")
                                       + " and is ignored")
                if not opts.get("cas") and not cas:
                    changes.append("the card is built with Maxima now: set `stack: cas: sympy` in _quarto.yml to keep SymPy and its approved variants")
                entry["cards"].append(card)
        if entry["cards"]:
            result["pages"].append(entry)
    for label, uses in labels.items():
        for use in uses:
            # Another question, or the same card twice on one page (a page may not show two cards with one label).
            others = [o["where"] for o in uses if o is not use and (o["same"] != use["same"] or o["page"] == use["page"])]
            if use.get("card") and others:
                use["card"]["changes"].append(f"the label `{label}` is also used by another question ({', '.join(others)}): rename one of them")
    result["cards"] = sum(len(entry["cards"]) for entry in result["pages"])
    result["needChanges"] = sum(1 for entry in result["pages"] for card in entry["cards"] if card["changes"])
    return result


def counts(cards: list[dict]) -> str:
    return (f"seed: {sum(card['seed'] is not None for card in cards)}, label: {sum(bool(card['label']) for card in cards)}, "
            f"python-checkers: {sum(card['pythonCheckers'] for card in cards)}")


def report(result: dict) -> str:
    out = []
    if result["optionsFile"] is None:
        out.append("Option names were not checked: no options.yml of ctm-stack was found (install CTM Assessment in the course, or run this file from a ctm-stack checkout).")
    elif not result["ownOptions"]:
        out.append(f"Option names are those of the ctm-stack installed in the course ({result['optionsFile']}), which may be older than this file.")
    for entry in result["pages"]:
        cards = entry["cards"]
        changing = sum(1 for card in cards if card["changes"])
        out.append(f"{entry['page']}: {len(cards)} card{'s' * (len(cards) != 1)} ({counts(cards)}); "
                   + (f"{changing} need{'s' * (changing == 1)} changes" if changing else "nothing to change"))
        for card in cards:
            out.append(f"  line {card['line']}" + (f" of {card['included']}" if card["included"] else "") + f": label {card['label'] or '(none)'}, seed {card['seed'] if card['seed'] is not None else '(none)'}, "
                       f"python-checkers {'yes' if card['pythonCheckers'] else 'no'}")
            out.extend("    - " + change for change in card["changes"])
    every = [card for entry in result["pages"] for card in entry["cards"]]
    if not every:
        out.append("No STACK cards were found.")
    else:
        out.append(f"\n{len(result['pages'])} page{'s' * (len(result['pages']) != 1)}, {len(every)} card{'s' * (len(every) != 1)} ({counts(every)}); "
                   + (f"{result['needChanges']} card{'s' * (result['needChanges'] != 1)} need{'s' * (result['needChanges'] == 1)} changes. See {GUIDE}."
                      if result["needChanges"] else "no card needs a change."))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List the STACK cards of a course and what each one must change for ctm-stack.")
    parser.add_argument("paths", nargs="*", type=Path, default=[Path(".")], help="course folders or pages (default: the current folder)")
    parser.add_argument("--json", action="store_true", help="print the inventory as JSON")
    args = parser.parse_args(argv)
    missing = [str(path) for path in args.paths if not path.exists()]
    if missing:
        print("stack-sympy-inventory: not found: " + ", ".join(missing), file=sys.stderr)
        return 2
    result = inventory(args.paths)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(report(result))
    return 1 if result["needChanges"] else 0


if __name__ == "__main__":
    sys.exit(main())

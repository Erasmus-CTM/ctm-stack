#!/usr/bin/env python3
"""Write native/corpus.qmd: the 35 unchanged STACK exports of corpus.qmd, run on Maxima.

Inputs: questions/corpus (the manifest and the SymPy baseline of corpus.qmd) and
reports/native/parity.json (tests/native/parity.py: both backends, seeds 1..3).
`--check` fails when the committed page differs from what these inputs give.
The generator also writes the count of passing questions into the corpus row of native/index.qmd,
and `--check` compares that count too, so the two pages cannot diverge.
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "questions/corpus"
PARITY = ROOT / "reports/native/parity.json"
PAGE = ROOT / "native/corpus.qmd"
INDEX = ROOT / "native/index.qmd"
# The corpus row of native/index.qmd: group 2 is the count of questions that pass on Maxima.
INDEX_COUNT = re.compile(r"(\[The STACK corpus on Maxima\]\(corpus\.qmd\).*?\. )(\d+)( pass all their tests on the seeds tried)")

SYMPY = {
    "qtests_pass": "Passes",
    "qtests_mismatch": "Test mismatch",
    "unsupported_import": "Cannot import",
    "unsupported_instantiate": "Cannot prepare",
    "unsupported_qtest": "Cannot replay tests",
    "timeout": "Timed out",
    "error": "Failed",
}


# A pass that holds only for the seeds tried: the SymPy corpus page diagnoses it (corpus.qmd, AlgMap-8.10).
CAVEATS = {
    "algmap-8-10": (
        "**A latent authoring bug in this question.** Its scoring tree requires `SingleFrac`, which rejects a "
        "sum that simplifies to a product such as `7*(t+y)`; the authored tests 1 and 2 still expect full credit. "
        "The seeds tried on Maxima happen not to draw such a variant, so it passes here. A variant that draws one fails on "
        "Maxima too (the [SymPy corpus page](../corpus.qmd#algmap-8-10) has the diagnosis)."
    ),
    "algmap-2-5": (
        "**An authoring defect in this original.** Its scoring tree gives full marks to answers that it should refuse (the answers 0 and 1 "
        "score full marks), as the README of this repository says of AlgMap-2.5. The first node of its tree is a LowestTerms test that returns true for those answers, "
        "so the build stops on them (an answer test said that they are the model answer); stock STACK gives them full marks too (`scripts/measure/oracle.py`), so the card names them in "
        "`accept-overmark: [ans=0, ans=1]`, and the build reports them as warnings."
    ),
}
# The questions whose card names the answers that over-mark through an answer test (`accept-overmark`): they show the defect above.
OVERMARK = {"algmap-2-5": "[ans=0, ans=1]"}


def maxima_state(row: dict) -> tuple[bool, str]:
    """(passes, plain reason) from one parity row's Maxima summary."""
    summary, detail = row["summary"]["maxima"], row["maxima"]
    if summary.get("prepared"):
        if summary["testsPassed"] == summary["tests"] and summary["seedsAccepted"] == summary["seeds"]:
            return True, ""
        return False, (f"It prepares, but its own tests give no score from the response tree on "
                       f"{summary['seeds'] - summary['seedsAccepted']} of {summary['seeds']} seeds "
                       f"({summary['testsPassed']} of {summary['tests']} tests pass).")
    error = detail.get("error", "")
    if m := re.search(r"unsupported answer test '(\w+)'", error):
        return False, f"The answer test `{m[1]}` is not supported by the native backend yet."
    if m := re.search(r"reserved or unsupported native name (\w+)", error):
        return False, f"The question variables use the name `{m[1]}`, which the native compiler does not accept."
    if m := re.search(r"reassigned question variable (\w+)", error):
        return False, f"The question variables assign `{m[1]}` more than once; the native compiler needs one assignment."
    if "branch-specific penalties" in error:
        return False, "A response-tree branch sets its own penalty, which the native backend does not support yet."
    if "input-specific options" in error:
        return False, "An input has its own options (for example a minimum of significant figures), which the native backend does not support yet."
    if "unsupported Maxima syntax" in error:
        return False, "A response-tree expression uses Maxima syntax that the native compiler does not read yet."
    return False, "The native compiler rejects it: " + error.split(": ", 1)[-1][:200]


def passes(summary: dict) -> bool:
    """Prepared, and every XML test and the teacher answer pass on every seed."""
    return bool(summary.get("prepared")) and summary["testsPassed"] == summary["tests"] and summary["seedsAccepted"] == summary["seeds"]


def generate() -> tuple[str, int]:
    """The page text and the number of questions that pass on Maxima."""
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    baseline = json.loads((CORPUS / "baseline.json").read_text(encoding="utf-8"))
    parity = json.loads(PARITY.read_text(encoding="utf-8"))
    entries = manifest["questions"]
    every = parity["questions"]
    all_mx = {r["file"] for r in every if passes(r["summary"]["maxima"])}
    all_sy = {r["file"] for r in every if passes(r["summary"]["sympy"])}
    reports = {row["id"]: row for row in baseline["questions"]}
    rows = {row["file"]: row for row in parity["questions"]}
    state = {}
    for entry in entries:
        state[entry["id"]] = maxima_state(rows["corpus/" + entry["file"]])
    passing = [e for e in entries if state[e["id"]][0]]
    blocked = [e for e in entries if not state[e["id"]][0]]
    sympy_pass = sum(1 for e in entries if reports[e["id"]]["status"] == "qtests_pass")
    both = sum(1 for e in passing if reports[e["id"]]["status"] == "qtests_pass")
    only_maxima = len(passing) - both
    caveats = [e for e in passing if e["id"] in CAVEATS and reports[e["id"]]["status"] != "qtests_pass"]
    out = [
        '---\ntitle: "The STACK corpus on Maxima"\nsubtitle: "The same 35 unchanged STACK exports, run on the native backend"\n'
        'stack:\n  cas: maxima\n---',
        "",
        "Use the teacher track to see which questions run and to try them. The [developer track](#for-developers) has the test method.",
        "",
        "## For teachers",
        "",
        f"This page runs the same 35 STACK questions as the [SymPy corpus page](../corpus.qmd), unchanged, on the native Maxima backend. "
        f"**{len(passing)} of 35 pass all their author tests on Maxima.** Each of them has a card below. "
        f"The other {len(blocked)} are listed with the reason they do not run yet.",
        "",
        f"On SymPy, {sympy_pass} of 35 pass. {both} pass on both, {only_maxima} pass only on Maxima, "
        f"and {sympy_pass - both} pass only on SymPy."
        + (f" {'One' if len(caveats) == 1 else len(caveats)} of the {only_maxima} that pass only on Maxima "
           f"({', '.join(e['question_name'] for e in caveats)}) passes only because the seeds tried avoid a known authoring bug "
           "in the question, so it is not evidence of a Maxima capability; see its note below." if caveats else "")
        + " The table covers seeds 1 to " + str(max(parity["seeds"])) + " of each backend; the cards show the first seed the question's XML deploys "
        "(Moodle's own variant), as an unapproved variant in review mode: nobody has approved these Maxima variants for teaching yet.",
        "",
        "### All 35 questions",
        "",
        "| Question | SymPy | Maxima | Original XML |",
        "|---|---|---|---|",
    ]
    for entry in entries:
        ok, reason = state[entry["id"]]
        name = html.escape(entry["question_name"]).replace("|", r"\|")
        sym = SYMPY[reports[entry["id"]]["status"]]
        mx = (f"[Passes, with a caveat](#{entry['id']})" if entry["id"] in CAVEATS and ok else f"[Passes](#{entry['id']})") if ok else f"[Does not run](#{entry['id']})"
        out.append(f"| {name} | [{sym}](../corpus.qmd#{entry['id']}) | {mx} | [Download](../questions/corpus/{entry['file']}) |")
    out += ["", "### Try the questions that pass", "",
            "Press **Validate answers**, then **Check answer**. The first Maxima check on a page starts the runtime; later checks are quick.", ""]
    for entry in passing:
        out += [
            f"#### {entry['question_name'].replace('*', chr(92) + '*')} {{#{entry['id']}}}",
            "",
            f"{entry['topic'].replace('-', ' ').replace('_', ' ')} · {entry['input_count']} answer field{'s' if entry['input_count'] != 1 else ''} · {entry['qtest_count']} author test{'s' if entry['qtest_count'] != 1 else ''}.",
            "",
            *([CAVEATS[entry["id"]], ""] if entry["id"] in CAVEATS else []),
            "```{.stack-question}",
            f"#| file: ../questions/corpus/{entry['file']}",
            f"#| question: {entry['question_name']}",
            f"#| label: native-corpus-{entry['id']}",
            *([f"#| accept-overmark: {OVERMARK[entry['id']]}"] if entry["id"] in OVERMARK else []),
            "#| variants: 1",
            "#| review: true",
            "```",
            "",
        ]
    out += ["### Questions that do not run yet", "",
            "You can still download and read these. Each reason is the first problem the native compiler or its tests found.", ""]
    for entry in blocked:
        out += [
            f"#### {entry['question_name'].replace('*', chr(92) + '*')} {{#{entry['id']}}}",
            "",
            f"{entry['topic'].replace('-', ' ').replace('_', ' ')}. {state[entry['id']][1]}",
            "",
            f"[Download original XML](../questions/corpus/{entry['file']})",
            "",
        ]
    out += [
        "## For developers",
        "",
        "### How the table was made",
        "",
        f"`tests/native/parity.py` prepares every question with both backends for seeds 1 to {max(parity['seeds'])}, "
        "runs the question's own XML tests and the teacher answer, and records the result "
        f"([parity.json](../reports/native/parity.json), [parity.md](../reports/native/parity.md)). "
        f"SymPy {parity['sympy']}, Node {parity['node']}, ctm-checkers {parity['checkers']}; the run took {round(parity['seconds'] / 60)} minutes. "
        "The two backends have their own seed sequences, so the comparison is by verdict, not by value. "
        "A question counts as passing on Maxima when it prepares and every XML test and the teacher answer pass on every seed. "
        "The SymPy column is the [baseline of the SymPy corpus page](../questions/corpus/baseline.json).",
        "",
        f"The same run covers all {len(every)} example questions of ctm-checkers (the corpus above and the others): "
        f"{len(all_mx)} pass on Maxima, {len(all_sy)} on SymPy, {len(all_mx & all_sy)} on both, "
        f"{len(all_mx - all_sy)} only on Maxima and {len(all_sy - all_mx)} only on SymPy.",
        "",
        "The report [SymPy and Maxima parity](https://github.com/Erasmus-CTM/ctm-stack/blob/main/reports/2026-11-sympy-maxima-parity.md) describes the method (its figures are those of its own, earlier run). "
        "The XML files are the same unchanged exports; their source and licence are in the [manifest](../questions/corpus/manifest.json).",
        "",
    ]
    return "\n".join(out).rstrip() + "\n", len(passing)


def index_text(count: int) -> str:
    text = INDEX.read_text(encoding="utf-8")
    if not INDEX_COUNT.search(text):
        raise SystemExit("native/index.qmd: the corpus row with the count of passing questions was not found")
    return INDEX_COUNT.sub(lambda m: f"{m[1]}{count}{m[3]}", text, count=1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text, count = generate()
    index = index_text(count)
    if args.check:
        stale = [name for name, path, want in (("native/corpus.qmd", PAGE, text), ("native/index.qmd", INDEX, index))
                 if not path.exists() or path.read_text(encoding="utf-8") != want]
        if stale:
            print(f"{', '.join(stale)} out of date: run scripts/generate_native_corpus_page.py", file=sys.stderr)
            return 1
        return 0
    PAGE.write_text(text, encoding="utf-8")
    INDEX.write_text(index, encoding="utf-8")
    print(f"wrote {PAGE.relative_to(ROOT)} and the count ({count}) in {INDEX.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

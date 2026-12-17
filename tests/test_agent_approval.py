"""Review of generated variants by an AI agent: the three publish levels, the agent commands and the guard.

Everything runs the real wrappers (`question-variants.py`, `variants-review.py`) in a course project
with SymPy cards (no staged Maxima runtime needed), against the installed ctm-checkers. The agent
commands come from ctm-checkers' `ctm_variants.agent`; a ctm-checkers without it fails every test here,
which is intended: ctm-stack calls it.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

import ctm_parts

ROOT = Path(__file__).resolve().parents[1]
QUESTION = ROOT / "questions/polynomial-expansion.xml"
LABEL = "agent-fixture"
AGENT = "Test Agent via pytest"
PERSON_RECORDS = ("CLAUDECODE", "AI_AGENT")
CTM_LIBS_HAS_AGENT = "['required', 'optional', 'agent']" in (ctm_parts.CTM_LIBS / "read-settings.ts").read_text(encoding="utf-8")
needs_libs_agent = pytest.mark.skipif(not CTM_LIBS_HAS_AGENT, reason="this ctm-libs does not accept approval: agent yet")
CARD = ("```{.stack-question}\n#| file: question.xml\n#| question: Expand a product (form-sensitive)\n"
        "#| label: " + LABEL + "\n#| variants: 3\n```\n")


def course(path: Path, settings: str = "") -> Path:
    """A course project with one SymPy card whose variants differ (their notes show a and b)."""
    shutil.copytree(ROOT / "_extensions/ctm-stack", path / "_extensions/ctm-stack")
    ctm_parts.install(path)
    (path / "_quarto.yml").write_text("project:\n  type: default\nfilters:\n  - ctm-stack\nstack:\n  cas: sympy\n" + settings)
    tree = ET.parse(QUESTION)
    tree.getroot().find("question").find("questionnote").find("text").text = "a={@a@}, b={@b@}"
    tree.write(path / "question.xml", encoding="utf-8", xml_declaration=True)
    (path / "test.qmd").write_text("# Test\n\n" + CARD)
    return path


def level_settings(level: str) -> str:
    return f"ctm-assessment:\n  variants:\n    approval: {level}\n"


def environment(*, variants: str | None = None, agent_session: bool = False, page_click: bool = False) -> dict[str, str]:
    """The environment of a call: a level by CTM_VARIANTS, and an agent session only when asked for.

    A caller that is itself an agent session (as in a Claude Code shell) is NOT passed on unless the
    test asks for it, so that the commands under test see what the test names; no test records a
    person's decision this way.
    """
    env = {key: value for key, value in ctm_parts.render_env().items() if key not in PERSON_RECORDS + ("CTM_VARIANTS",)}
    if variants:
        env["CTM_VARIANTS"] = variants
    if agent_session:
        env["CLAUDECODE"] = "1"
    if page_click:
        env["CTM_VARIANTS_REVIEW_PAGE"] = "1"
    return env


def variants(project: Path, command: str, *arguments, env=None, wrapper="question-variants.py") -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(project / "_extensions/ctm-stack" / wrapper), *(
        [command, "--project", str(project), "--file", "test.qmd", "--label", LABEL] if wrapper == "question-variants.py"
        else ["--project", str(project), "--file", "test.qmd", "--label", LABEL, command]), *map(str, arguments)],
        env=env or environment(), capture_output=True, text=True, timeout=330)


def ok(result: subprocess.CompletedProcess):
    assert result.returncode == 0, result.stdout + result.stderr
    return result


def generate(project: Path, level: str | None = None) -> dict:
    return json.loads(ok(variants(project, "generate25more", env=environment(variants=level))).stdout)


def export(project: Path, *, level: str | None = None) -> dict:
    target = project / "proposals.json"
    ok(variants(project, "agent-export", "--output", target, env=environment(variants=level)))
    return json.loads(target.read_text(encoding="utf-8"))


def write_decisions(project: Path, proposals: dict, verdicts: dict[str, str], name: str = "decisions.json") -> Path:
    items = [{"id": item["id"], "hash": item["hash"], "status": verdicts[item["id"]], "reason": "Judged by the test: " + verdicts[item["id"]] + "."}
             for item in proposals["proposals"] if item["id"] in verdicts]
    path = project / name
    path.write_text(json.dumps({"version": 1, "baseHash": proposals["baseHash"], "decisions": items}))
    return path


def person_approves(project: Path, record: dict, base_hash: str) -> None:
    """A person's click on the review page: the request that the review server hands to the wrapper."""
    request = {"version": 1, "label": LABEL, "action": "decide", "baseHash": base_hash, "manifest": f"_variants/{LABEL}.yml",
               "decision": {"id": record["id"], "hash": record["hash"], "status": "approved", "by": "teacher"}}
    path = project / "person.json"
    path.write_text(json.dumps(request))
    ok(variants(project, "apply", path, env=environment(page_click=True)))


def resolve_for_build(project: Path, approval: str) -> subprocess.CompletedProcess:
    """What the filter asks for at build time (`--stdin`, publish mode)."""
    source = CARD.split("\n", 1)[1].rsplit("\n```", 1)[0]
    options = dict(line[3:].split(": ", 1) for line in source.split("\n"))
    request = {"version": 1, "action": "resolve", "source": source, "question": "", "options": options,
               "projectRoot": str(project), "file": "test.qmd", "sourceFile": "test.qmd", "label": LABEL,
               "manifest": f"_variants/{LABEL}.yml", "approval": approval, "renderMode": "publish", "backend": "sympy"}
    return subprocess.run([sys.executable, "-I", str(project / "_extensions/ctm-stack/question-variants.py"), "--stdin"],
                          input=json.dumps(request), env=environment(), capture_output=True, text=True, timeout=330)


@pytest.fixture(scope="module")
def reviewed(tmp_path_factory):
    """A project whose three variants are generated, judged by an agent (two approved, one rejected) and left at that."""
    project = course(tmp_path_factory.mktemp("agent-course"))
    generated = generate(project)
    assert len(generated["records"]) == 3
    proposals = export(project)
    ids = [item["id"] for item in proposals["proposals"]]
    verdicts = {ids[0]: "approved", ids[1]: "approved", ids[2]: "rejected"}
    decided = ok(variants(project, "agent-decide", "--agent", AGENT, "--decisions", write_decisions(project, proposals, verdicts)))
    return project, ids, json.loads(decided.stdout)


# --- the levels ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("level", ["required", "agent", "optional"])
def test_the_commands_follow_the_level_of_the_environment(tmp_path, level):
    """CTM_VARIANTS names the level, as it does for the build (ctm.variants.approval)."""
    project = course(tmp_path)
    generate(project, level)
    assert export(project, level=level)["approval"] == level


@pytest.mark.parametrize("level", ["required", "agent", "optional"])
def test_the_page_setting_gives_the_level(tmp_path, level):
    if level == "agent" and not CTM_LIBS_HAS_AGENT:
        pytest.skip("this ctm-libs does not accept approval: agent yet")
    project = course(tmp_path, level_settings(level))
    generate(project)
    assert export(project)["approval"] == level


def test_no_setting_means_required_and_a_wrong_level_is_refused(tmp_path):
    project = course(tmp_path)
    generate(project)
    assert export(project)["approval"] == "required"
    wrong = variants(project, "agent-export", env=environment(variants="sometimes"))
    assert wrong.returncode != 0 and "CTM_VARIANTS must be required, agent, optional or review" in wrong.stderr, wrong.stderr
    # `review` names a render mode of the build, not a level: the page's setting decides.
    assert export(project, level="review")["approval"] == "required"


def test_the_review_page_knows_the_level(tmp_path, monkeypatch):
    """At `required` a variant that only an agent decided still needs a person; at `agent` it does not."""
    project = course(tmp_path)
    generate(project)
    proposals = export(project)
    verdicts = {item["id"]: "approved" for item in proposals["proposals"]}
    ok(variants(project, "agent-decide", "--agent", AGENT, "--decisions", write_decisions(project, proposals, verdicts)))
    review = load_review()

    def rows(level: str) -> list[str]:
        monkeypatch.setenv("CTM_VARIANTS", level)
        page = review.Review(project, "test.qmd", LABEL).page("/" + "a" * 43 + "/").decode("utf-8")
        return re.findall(r'data-needs="(true|false)" data-by="agent"', page)

    assert rows("required") == ["true"] * 3
    assert rows("agent") == ["false"] * 3


# --- the agent path, end to end -------------------------------------------------------------------------------------

def test_the_export_holds_what_an_agent_needs_to_judge(reviewed):
    project, ids, _ = reviewed
    proposals = export(project)
    assert [item["id"] for item in proposals["proposals"]] == ids
    assert proposals["template"]["questionvariables"].startswith("a:rand(4)+2;")
    assert "#| label: " + LABEL in proposals["template"]["source"]
    assert len(proposals["judge"]) == 3 and "exceptional case" in proposals["judge"][1]
    first = proposals["proposals"][0]
    assert first["variables"] and first["modelAnswer"] and first["testsPassed"] and first["canDecide"]
    assert "Expand" in first["stack"]["questionHtml"]
    assert first["decision"]["by"] == "agent" and first["decision"]["agent"] == AGENT and first["decision"]["reason"]


def test_an_agents_approval_publishes_at_agent_and_is_refused_at_required(reviewed):
    project, ids, decided = reviewed
    assert decided["saved"] and decided["agent"] == AGENT and decided["approved"] == ids[:2] and decided["rejected"] == ids[2:]
    assert decided["approval"] == "required" and "a person still has to approve" in decided["note"]
    at_agent = resolve_for_build(project, "agent")
    assert at_agent.returncode == 0, at_agent.stderr
    published = [record["id"] for record in json.loads(at_agent.stdout)["records"] if record["status"] == "approved"]
    assert published == ids[:2]
    at_required = resolve_for_build(project, "required")
    assert at_required.returncode != 0
    assert "only an agent's approval" in at_required.stderr and "approval: agent" in at_required.stderr, at_required.stderr
    # Every decision is stored as the agent's, with its name and a reason.
    stored = json.loads((project / f"_variants/{LABEL}.yml").read_text(encoding="utf-8"))["decisions"]
    assert [(entry["by"], entry["agent"], bool(entry["reason"])) for entry in stored] == [("agent", AGENT, True)] * 3


def test_a_persons_decision_always_wins(tmp_path):
    project = course(tmp_path)
    generated = generate(project)
    proposals = export(project)
    ids = [item["id"] for item in proposals["proposals"]]
    person_approves(project, generated["records"][0], proposals["baseHash"])
    again = export(project)
    assert [item["canDecide"] for item in again["proposals"]] == [False, True, True]
    assert again["proposals"][0]["decision"]["by"] == "person"
    refused = variants(project, "agent-decide", "--agent", AGENT, "--decisions",
                       write_decisions(project, again, {ids[0]: "rejected", ids[1]: "approved"}))
    assert refused.returncode != 0 and "a person's decision stands" in refused.stderr, refused.stderr
    # Nothing was recorded, not even the valid decision of the same file.
    assert [item["status"] for item in export(project)["proposals"]] == ["approved", "undecided", "undecided"]
    # A person's approval publishes at every level.
    assert resolve_for_build(project, "required").returncode == 0


def test_a_batch_with_one_bad_decision_records_nothing(tmp_path):
    project = course(tmp_path)
    generate(project)
    proposals = export(project)
    good, bad = proposals["proposals"][0], proposals["proposals"][1]
    path = project / "bad.json"
    path.write_text(json.dumps({"version": 1, "baseHash": proposals["baseHash"], "decisions": [
        {"id": good["id"], "hash": good["hash"], "status": "approved", "reason": "fits"},
        {"id": bad["id"], "hash": bad["hash"], "status": "approved", "reason": ""},
        {"id": "seed=99", "hash": "0" * 16, "status": "approved", "reason": "not a proposal"}]}))
    result = variants(project, "agent-decide", "--agent", AGENT, "--decisions", path)
    assert result.returncode != 0 and "not recorded" in result.stderr, result.stderr
    assert "a reason is required" in result.stderr and "not a current proposal" in result.stderr, result.stderr
    assert all(item["status"] == "undecided" for item in export(project)["proposals"])
    # A decisions file that names the agent itself, or an old lease, is refused too.
    path.write_text(json.dumps({"version": 1, "agent": "x", "baseHash": proposals["baseHash"], "decisions": []}))
    assert "name the agent with --agent" in variants(project, "agent-decide", "--agent", AGENT, "--decisions", path).stderr


def test_a_decision_made_in_the_meantime_is_not_overwritten(tmp_path):
    project = course(tmp_path)
    generated = generate(project)
    proposals = export(project)
    person_approves(project, generated["records"][2], proposals["baseHash"])
    stale = write_decisions(project, proposals, {proposals["proposals"][0]["id"]: "approved"})
    result = variants(project, "agent-decide", "--agent", AGENT, "--decisions", stale)
    assert result.returncode != 0 and "export again" in result.stderr and "nothing was recorded" in result.stderr, result.stderr


def test_approve_again_runs_as_the_agent(reviewed, tmp_path):
    project = tmp_path / "again"
    shutil.copytree(reviewed[0], project, ignore=shutil.ignore_patterns("__pycache__"))
    # A grading setting of the input changes the question, not the model answers: the approvals go stale.
    xml = (project / "question.xml").read_text(encoding="utf-8")
    assert "<forbidfloat>1</forbidfloat>" in xml
    (project / "question.xml").write_text(xml.replace("<forbidfloat>1</forbidfloat>", "<forbidfloat>0</forbidfloat>"), encoding="utf-8")
    before = export(project)
    assert [(item["state"], item["answersUnchanged"]) for item in before["proposals"]] == [("changed", True)] * 3
    summary = json.loads(ok(variants(project, "agent-approve-again", "--agent", AGENT, "--reason", "Grading setting only; answers unchanged.")).stdout)
    # The two approved variants are approved again; the agent's rejection is not turned into an approval.
    assert summary["saved"] and summary["approved"] == reviewed[1][:2] and summary["rejected"] == []
    after = export(project)
    assert [item["status"] for item in after["proposals"]] == ["approved", "approved", "undecided"]
    assert all(item["decision"]["by"] == "agent" and item["decision"]["reason"].startswith("Grading setting only")
               for item in after["proposals"][:2])


# --- the guard ------------------------------------------------------------------------------------------------------

def downloaded_request(project: Path, action: str = "decide") -> Path:
    """The decision file of a review page (what `apply` takes), made by a person's click, for the guard to meet."""
    generated = json.loads(ok(variants(project, "review")).stdout)
    record = generated["records"][0]
    request = {"version": 1, "label": LABEL, "action": action, "baseHash": generated["baseHash"], "manifest": f"_variants/{LABEL}.yml"}
    decision = {"id": record["id"], "hash": record["hash"], "status": "approved", "by": "teacher"}
    request.update({"decision": decision} if action == "decide" else {"decisions": [decision]})
    path = project / f"download-{action}.json"
    path.write_text(json.dumps(request))
    return path


@pytest.mark.parametrize("action", ["decide", "decide-many"])
def test_an_agent_session_cannot_apply_a_persons_decisions(tmp_path, action):
    project = course(tmp_path)
    generate(project)
    path = downloaded_request(project, action)
    result = variants(project, "apply", path, env=environment(agent_session=True))
    assert result.returncode != 0 and "this is an agent session" in result.stderr, result.stderr
    assert "--agent NAME" in result.stderr
    assert all(item["status"] == "undecided" for item in export(project)["proposals"])
    other = variants(project, "apply", path, env=dict(environment(), AI_AGENT="some-agent"))
    assert other.returncode != 0 and "this is an agent session" in other.stderr


def test_an_agent_session_cannot_send_a_decide_request_on_standard_input(tmp_path):
    project = course(tmp_path)
    generate(project)
    request = {"version": 1, "action": "decide-many", "label": LABEL}
    result = subprocess.run([sys.executable, "-I", str(project / "_extensions/ctm-stack/question-variants.py"), "--stdin"],
                            input=json.dumps(request), env=environment(agent_session=True), capture_output=True, text=True, timeout=120)
    assert result.returncode != 0 and "this is an agent session" in result.stderr, result.stderr


def test_the_review_page_still_records_a_persons_click_in_an_agent_session(tmp_path, monkeypatch):
    """The review server handles a person's click; the session that started it may be an agent's."""
    project = course(tmp_path)
    generated = generate(project)
    monkeypatch.setenv("CLAUDECODE", "1")
    review = load_review().Review(project, "test.qmd", LABEL)
    record = generated["records"][0]
    review.decide({"baseHash": generated["baseHash"], "decisions": [
        {"id": record["id"], "hash": record["hash"], "status": "approved", "by": "teacher"}]})
    recorded = export(project)["proposals"][0]
    assert recorded["status"] == "approved" and recorded["decision"]["by"] == "person"
    review.preview_directory.cleanup()


def test_a_person_applies_a_download_in_their_own_terminal(tmp_path):
    project = course(tmp_path)
    generate(project)
    result = variants(project, "apply", downloaded_request(project))
    assert result.returncode == 0, result.stderr
    assert export(project)["proposals"][0]["decision"]["by"] == "person"


def test_the_agent_commands_never_take_a_request_file(tmp_path):
    project = course(tmp_path)
    generate(project)
    path = downloaded_request(project)
    for command, extra in (("agent-export", []), ("agent-decide", ["--agent", AGENT, "--decisions", path]),
                           ("agent-approve-again", ["--agent", AGENT])):
        result = variants(project, command, path, *extra)
        assert result.returncode != 0 and "agent commands take no request file" in result.stderr, (command, result.stderr)


def test_the_export_does_not_overwrite_the_source_or_the_history(tmp_path):
    project = course(tmp_path)
    generate(project)
    for target in ("test.qmd", f"_variants/{LABEL}.yml"):
        before = (project / target).read_bytes()
        result = variants(project, "agent-export", "--output", project / target)
        assert result.returncode != 0 and "must not replace" in result.stderr, result.stderr
        assert (project / target).read_bytes() == before
    out = ok(variants(project, "agent-export"))
    assert json.loads(out.stdout)["kind"] == "ctm-variants-agent-proposals"


def test_the_agent_commands_need_history_and_a_name(tmp_path):
    project = course(tmp_path)
    nothing = variants(project, "agent-export")
    assert nothing.returncode != 0 and "no retained proposals" in nothing.stderr
    generate(project)
    assert "needs --agent NAME" in variants(project, "agent-decide", "--decisions", project / "x.json").stderr
    assert "needs --decisions FILE" in variants(project, "agent-decide", "--agent", AGENT).stderr
    assert "needs --agent NAME" in variants(project, "agent-approve-again").stderr
    assert "belong to the agent commands" in variants(project, "review", "--agent", AGENT).stderr


# --- variants-review.py ---------------------------------------------------------------------------------------------

def test_variants_review_exposes_the_agent_path(tmp_path):
    project = course(tmp_path)
    generate(project)
    target = project / "proposals.json"
    exported = variants(project, "--agent-export", target, wrapper="variants-review.py")
    assert exported.returncode == 0, exported.stderr
    proposals = json.loads(target.read_text(encoding="utf-8"))
    ids = [item["id"] for item in proposals["proposals"]]
    path = write_decisions(project, proposals, {ids[0]: "approved", ids[1]: "rejected"})
    recorded = subprocess.run([sys.executable, "-I", str(project / "_extensions/ctm-stack/variants-review.py"), "--project", str(project),
                               "--file", "test.qmd", "--label", LABEL, "--agent", AGENT, "--decisions", str(path)],
                              env=environment(), capture_output=True, text=True, timeout=330)
    assert recorded.returncode == 0, recorded.stderr
    summary = json.loads(recorded.stdout)
    assert summary["approved"] == ids[:1] and summary["rejected"] == ids[1:2] and summary["stillUndecided"] == ids[2:]
    # No variant is stale, so there is nothing to approve again, and that is said plainly.
    again = subprocess.run([sys.executable, "-I", str(project / "_extensions/ctm-stack/variants-review.py"), "--project", str(project),
                            "--file", "test.qmd", "--label", LABEL, "--agent", AGENT, "--approve-again"],
                           env=environment(), capture_output=True, text=True, timeout=330)
    assert again.returncode != 0 and again.stderr.count("ctm-stack variants:") == 1 and "no changed variant" in again.stderr, again.stderr


def test_variants_review_checks_its_agent_options(tmp_path):
    project = course(tmp_path)
    base = [sys.executable, "-I", str(project / "_extensions/ctm-stack/variants-review.py"), "--project", str(project), "--file", "test.qmd", "--label", LABEL]
    for arguments, message in ((["--decisions", "x.json"], "need --agent NAME"), (["--agent", "A"], "goes with --decisions or --approve-again"),
                               (["--agent", "A", "--decisions", "x", "--approve-again"], "not both"),
                               (["--agent-export", "x.json", "--agent", "A"], "stands alone"), (["--reason", "r"], "goes with --approve-again")):
        result = subprocess.run(base + arguments, env=environment(), capture_output=True, text=True, timeout=60)
        assert result.returncode == 2 and message in result.stderr, (arguments, result.stderr)


# --- the help ------------------------------------------------------------------------------------------------------

def help_text(project: Path, wrapper: str) -> str:
    result = subprocess.run([sys.executable, "-I", str(project / "_extensions/ctm-stack" / wrapper), "--help"],
                            env=environment(), capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_the_help_lets_an_agent_work_without_other_docs(tmp_path):
    project = course(tmp_path)
    for wrapper, export_words, decide_words in (
            ("question-variants.py", "agent-export --project . --file PAGE.qmd --label LABEL --output proposals.json",
             "agent-decide --project . --file PAGE.qmd --label LABEL"),
            ("variants-review.py", "--agent-export proposals.json", '--agent "Claude Opus 5.5 via Claude Code" --decisions decisions.json')):
        text = " ".join(help_text(project, wrapper).split())
        for needed in (export_words, decide_words,
                       '"decisions": [{"id": "...", "hash": "...", "status": "approved" or "rejected", "reason"',
                       "id, hash and baseHash are copied from the export", "A reason is required for every decision, approvals too",
                       "cannot be approved", "Nothing is recorded unless every decision in the file is valid",
                       "Never edit the files in _variants/ by hand", "A person's decision on the same variant always wins",
                       "approval: agent", "required", "those record a person's decision", "approve-again"):
            assert needed in text, (wrapper, needed)
    assert "refuses inside an agent session" in help_text(project, "question-variants.py")
    # Nothing an agent reads names what the guard looks at, or how the review server passes it.
    for wrapper in ("question-variants.py", "variants-review.py"):
        text = help_text(project, wrapper)
        assert not any(word in text for word in ("CLAUDECODE", "AI_AGENT", "REVIEW_PAGE", "review-page", "person-click"))


def test_every_option_that_the_help_shows_exists(tmp_path):
    """The examples in the help are the commands that work: each option named in them is one of the parser's."""
    project = course(tmp_path)
    for wrapper in ("question-variants.py", "variants-review.py"):
        text = help_text(project, wrapper)
        options = set(re.findall(r"^\s{2}(--[a-z-]+)", text, re.M))
        epilog = text[text.index("review by an agent (no API key"):]
        for named in set(re.findall(r"(?<![\w-])(--[a-z][a-z-]+)", epilog)):
            assert named in options, (wrapper, named)
        if wrapper == "question-variants.py":
            commands = set(re.findall(r"question-variants\.py ([a-z0-9-]+)", epilog))
            assert commands == {"agent-export", "agent-decide"} and "agent-approve-again" in epilog


@needs_libs_agent
def test_a_page_at_the_agent_level_builds_with_the_agents_variants(reviewed, tmp_path):
    """The whole build, with the page setting: the agent's two approved variants publish."""
    project, ids, _ = reviewed
    site = tmp_path / "site"
    shutil.copytree(project, site, ignore=shutil.ignore_patterns("__pycache__"))
    (site / "_quarto.yml").write_text((site / "_quarto.yml").read_text() + level_settings("agent"))
    env = dict(ctm_parts.render_env())
    env.pop("CTM_VARIANTS", None)
    built = subprocess.run([os.environ.get("QUARTO", "quarto"), "render", "test.qmd"], cwd=site, env=env, capture_output=True, text=True, timeout=300)
    assert built.returncode == 0, built.stdout + built.stderr
    page = (site / "test.html").read_text(encoding="utf-8")
    assert page.count('class="ctm-stack') >= 1 and "approved by an agent only" in built.stdout + built.stderr or "ctm-stack-data" in page
    (site / "_quarto.yml").write_text((site / "_quarto.yml").read_text().replace("approval: agent", "approval: required"))
    refused = subprocess.run([os.environ.get("QUARTO", "quarto"), "render", "test.qmd"], cwd=site, env=env, capture_output=True, text=True, timeout=300)
    assert refused.returncode != 0 and "only an agent's approval" in refused.stdout + refused.stderr


def strict_site(project: Path, level: str, tmp_path: Path) -> Path:
    """A copy of the project built strictly (ctm-assessment: strict: true, with ctm-libs' last filter) at the given level."""
    site = tmp_path / ("strict-" + level)
    shutil.copytree(project, site, ignore=shutil.ignore_patterns("__pycache__"))
    (site / "_quarto.yml").write_text("project:\n  type: default\nfilters:\n  - ctm-stack\n  - _extensions/ctm-libs/ctm-libs-end.lua\nstack:\n  cas: sympy\n"
                                     + "ctm-assessment:\n  strict: true\n  variants:\n    approval: " + level + "\n")
    return site


def strict_render(site: Path) -> subprocess.CompletedProcess:
    env = dict(ctm_parts.render_env())
    env.pop("CTM_VARIANTS", None)
    return subprocess.run([os.environ.get("QUARTO", "quarto"), "render", "test.qmd", "--log-level", "debug"], cwd=site, env=env, capture_output=True, text=True, timeout=300)


@needs_libs_agent
def test_a_strict_render_at_the_agent_level_passes_and_the_agent_only_approvals_are_a_note(tmp_path):
    """The level was chosen on purpose: "approved by an agent only" is information, so strict: true does not stop on it."""
    project = course(tmp_path / "agent-all")
    generate(project)
    proposals = export(project)
    verdicts = {item["id"]: "approved" for item in proposals["proposals"]}
    ok(variants(project, "agent-decide", "--agent", AGENT, "--decisions", write_decisions(project, proposals, verdicts)))
    built = strict_render(strict_site(project, "agent", tmp_path))
    log = built.stdout + built.stderr
    assert built.returncode == 0, log
    assert re.search(r"3 of 3 published variants were approved by an agent only", log), log
    assert not re.search(r"\(W\)[^\n]*approved by an agent only", log), log
    assert "strict: true stops the render" not in log


@needs_libs_agent
def test_a_strict_render_at_the_optional_level_still_stops_on_unapproved_variants(tmp_path):
    project = course(tmp_path / "optional-none")
    generate(project)
    built = strict_render(strict_site(project, "optional", tmp_path))
    log = built.stdout + built.stderr
    assert built.returncode != 0, log
    assert re.search(r"strict: true stops the render, because the CTM filters gave \d+ warnings?", log), log
    assert "unapproved variants are visible" in log


def load_review():
    spec = importlib.util.spec_from_file_location("variants_review", ROOT / "_extensions/ctm-stack/variants-review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

"""Eval harness (opsward#51): judge + golden tasks, exercised with fakes only (no paid calls)."""

import json
import sys
from types import SimpleNamespace

import pytest

from opsward.evals import (
    GoldenTask,
    Primitive,
    find_primitive,
    run_primitive_eval,
    JudgeRequest,
    anthropic_agent,
    anthropic_judge,
    claude_cli_judge,
    echo_agent,
    judge_claude_md,
    load_golden_tasks,
    parse_verdict,
    rubric_judge,
    run_golden_tasks,
)

CLAUDE_MD = "# Proj\n\n## Commands\n\n```bash\npytest\n```\n\n- Run `ruff check opsward/` before committing.\n"


class FakeClient:
    """Stands in for ``anthropic.Anthropic()``: records requests, returns canned text."""

    def __init__(self, *replies, stop_reason="end_turn"):
        self.replies, self.calls, self.stop_reason = list(replies), [], stop_reason
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        text = self.replies.pop(0) if self.replies else ""
        return SimpleNamespace(stop_reason=self.stop_reason,
                               content=[SimpleNamespace(type="text", text=text)])


def test_the_rubric_judge_reproduces_the_rubric_score():
    report = judge_claude_md(CLAUDE_MD)
    for v in report.scores.values():
        assert v.score == v.rubric_score and v.errors == []


def test_samples_give_a_median_and_a_spread():
    replies = iter(['{"reasoning": "a", "score": 9}', '{"reasoning": "b", "score": 13}',
                    '{"reasoning": "c", "score": 10}'])
    report = judge_claude_md(CLAUDE_MD, judge=lambda req: next(replies),
                             dimensions=["actionability"], samples=3)
    v = report.scores["actionability"]
    assert v.score == 10 and v.spread == 4 and v.reasoning == ["a", "b", "c"]


def test_an_unparseable_reply_is_an_error_not_a_crash():
    report = judge_claude_md(CLAUDE_MD, judge=lambda req: "I think it's fine",
                             dimensions=["conciseness"])
    v = report.scores["conciseness"]
    assert v.score is None and "no JSON object" in v.errors[0]
    assert "n/a" in str(report)


@pytest.mark.parametrize("reply", ['{"score": 16}', '{"score": 9.5}', '{"score": true}', '{"score": -1}', '{"a": 1}'])
def test_out_of_range_or_non_integer_scores_are_rejected(reply):
    with pytest.raises(ValueError):
        parse_verdict(reply, max_score=15)


def test_the_judge_prompt_carries_the_rubric_and_the_bias_controls():
    prompt = JudgeRequest("actionability", CLAUDE_MD).prompt
    assert "Length is not quality" in prompt and "13-15" in prompt and CLAUDE_MD in prompt


def test_anthropic_judge_sends_the_prompt_and_parses_the_reply():
    client = FakeClient('{"reasoning": "concrete", "score": 12}')
    report = judge_claude_md(CLAUDE_MD, judge=anthropic_judge(client=client, model="m"),
                             dimensions=["actionability"])
    assert report.judge == "m" and report.scores["actionability"].score == 12
    (call,) = client.calls
    assert call["model"] == "m" and "claude_md" in call["messages"][0]["content"]


def test_a_refusal_is_recorded_as_an_error():
    client = FakeClient("", stop_reason="refusal")
    report = judge_claude_md(CLAUDE_MD, judge=anthropic_judge(client=client), dimensions=["conciseness"])
    assert "refusal" in report.scores["conciseness"].errors[0]


def _fake_aix(monkeypatch, *, login):
    """aix's CLI module, replaced: *login* is its login check, the call records and answers."""
    calls = []

    def complete(messages, *, model):
        calls.append((messages, model))
        return SimpleNamespace(texts=('{"reasoning": "tight", ', '"score": 13}'))

    fake = SimpleNamespace(claude_cli_login=login, claude_cli_complete=complete)
    monkeypatch.setitem(sys.modules, "aix", SimpleNamespace(claude_cli=fake))
    monkeypatch.setitem(sys.modules, "aix.claude_cli", fake)
    return calls


@pytest.mark.parametrize("model", ["haiku", "claude-cli/haiku"])
def test_claude_cli_judge_checks_the_login_then_sends_the_prompt(monkeypatch, model):
    logins = []
    calls = _fake_aix(monkeypatch, login=lambda: logins.append(1))
    judge = claude_cli_judge(model=model)
    assert logins == [1] and calls == []
    report = judge_claude_md(CLAUDE_MD, judge=judge, dimensions=["conciseness"])
    assert report.judge == "claude-cli/haiku" and report.scores["conciseness"].samples == [13]
    prompt = JudgeRequest("conciseness", CLAUDE_MD).prompt
    assert calls == [([{"role": "user", "content": prompt}], "claude-cli/haiku")]


def test_claude_cli_judge_without_a_plan_login_makes_no_judge(monkeypatch):
    def refuse():
        raise RuntimeError("not signed in to a plan")

    calls = _fake_aix(monkeypatch, login=refuse)
    with pytest.raises(RuntimeError, match="not signed in"):
        claude_cli_judge()
    assert calls == []


def test_claude_cli_judge_with_its_own_complete_checks_no_login(monkeypatch):
    def refuse():
        raise RuntimeError("not signed in to a plan")

    _fake_aix(monkeypatch, login=refuse)
    judge = claude_cli_judge(complete=lambda messages, *, model: SimpleNamespace(texts=('{"score": 4}',)))
    assert parse_verdict(judge(JudgeRequest("conciseness", CLAUDE_MD)), max_score=15) == (4, "")


def test_golden_tasks_measure_what_the_config_changes():
    tasks = [
        GoldenTask("keyword-only", "Write f(a, b, c).", expect=[r"\*,"]),
        GoldenTask("no-print", "Log it.", forbid=[r"\bprint\("]),
    ]
    report = run_golden_tasks(tasks, agent=echo_agent, config="Put `*,` before the third arg.", runs=2)
    assert report.results["keyword-only"] == {"with": 2, "without": 0, "with_errors": 0, "without_errors": 0}
    assert report.results["no-print"]["with"] == report.results["no-print"]["without"] == 2
    assert report.delta() == pytest.approx(0.5)
    assert json.loads(json.dumps(report.to_dict()))["delta"] == pytest.approx(0.5)


def test_an_agent_error_is_recorded_and_left_out_of_the_rate():
    calls = iter([RuntimeError("boom"), "ok", "nope", "nope"])

    def flaky(task, config):
        out = next(calls)
        if isinstance(out, Exception):
            raise out
        return out

    report = run_golden_tasks([GoldenTask("t", "p", expect=["ok"])], agent=flaky, config="c", runs=2)
    assert report.results["t"] == {"with": 1, "without": 0, "with_errors": 1, "without_errors": 0}
    assert report.rate("with") == 1.0 and report.rate("without") == 0.0  # 1/1 completed, 0/2
    assert "with: RuntimeError: boom" in report.errors["t"][0]


def test_duplicate_task_names_and_bad_regexes_are_refused():
    with pytest.raises(ValueError, match="unique"):
        run_golden_tasks([GoldenTask("a", "p"), GoldenTask("a", "q")], agent=echo_agent, config="")
    with pytest.raises(ValueError, match="bad regex"):
        GoldenTask("a", "p", expect=["("])
    with pytest.raises(ValueError, match="list of regexes"):
        GoldenTask("a", "p", expect="abc")


@pytest.mark.parametrize("reply, score", [
    ('{"score": 9.0}', 9),
    ('{"score": "9"}', 9),
    ('Quote {"a": 1}. Verdict: {"reasoning": "r {x}", "score": 7}', 7),
    ('{"reasoning": "first", "score": 2}\n{"reasoning": "final", "score": 4}', 4),
    ('```json\n{"reasoning": "f", "score": 3}\n```', 3),
])
def test_verdicts_are_read_robustly(reply, score):
    assert parse_verdict(reply, max_score=15)[0] == score


def test_bad_judge_calls_are_refused():
    with pytest.raises(ValueError, match="samples"):
        judge_claude_md(CLAUDE_MD, samples=0)
    with pytest.raises(ValueError, match="unknown dimension"):
        judge_claude_md(CLAUDE_MD, dimensions=["vibes"])


def test_anthropic_agent_puts_the_config_in_the_system_prompt():
    client = FakeClient("def f(a, b, *, c): ...", "def f(a, b, c): ...")
    agent = anthropic_agent(client=client)
    report = run_golden_tasks([GoldenTask("kw", "Write f.", expect=[r"\*,"])], agent=agent, config="Use *,")
    assert (report.results["kw"]["with"], report.results["kw"]["without"]) == (1, 0)
    assert client.calls[0]["system"] == "Use *," and "system" not in client.calls[1]


def test_golden_tasks_load_from_json(tmp_path):
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps([{"name": "a", "prompt": "p", "expect": ["x"]}]))
    assert load_golden_tasks(path) == [GoldenTask("a", "p", ("x",), ())]
    path.write_text("{}")
    with pytest.raises(ValueError, match="JSON list"):
        load_golden_tasks(path)
    path.write_text('[{"prompt": "p"}]')
    with pytest.raises(ValueError, match="task 0: needs a string `name`"):
        load_golden_tasks(path)
    path.write_text('[{"name": "a", "prompt": "p", "expect": "abc"}]')
    with pytest.raises(ValueError, match="must be a list"):
        load_golden_tasks(path)


def test_rubric_judge_reply_is_valid_json():
    reply = json.loads(rubric_judge(JudgeRequest("conciseness", CLAUDE_MD)))
    assert 0 <= reply["score"] <= 15


def test_a_primitive_is_the_only_difference_between_the_arms():
    tasks = [GoldenTask("env", "Set up.", expect=["use uv"]), GoldenTask("lint", "Lint.", expect=["ruff"])]
    skill = Primitive("skill", "py", "Always use uv.")
    report = run_primitive_eval(tasks, agent=echo_agent, config="# P: ruff", primitive=skill, runs=2)
    assert report.golden.results["env"] == {"with": 2, "without": 0, "with_errors": 0, "without_errors": 0}
    assert report.golden.results["lint"]["with"] == report.golden.results["lint"]["without"] == 2
    assert (report.golden.rate("with"), report.golden.rate("without")) == (1.0, 0.5)
    assert report.golden.arm_label == "the primitive"
    assert report.delta() == 0.5 and not report.regressed()


def test_a_primitive_that_hurts_is_flagged_below_the_bound():
    tasks = [GoldenTask("clean", "Do it.", forbid=["pip install"])]
    bad = Primitive("agent", "x", "Run pip install first.")
    report = run_primitive_eval(tasks, agent=echo_agent, config="# P", primitive=bad)
    assert report.delta() == -1.0 and report.regressed()
    assert "FLAG" in str(report) and report.to_dict()["regressed"] is True
    assert not run_primitive_eval(tasks, agent=echo_agent, config="# P", primitive=bad, min_delta=-1.0).regressed()


def test_an_arm_with_no_completed_run_is_inconclusive_never_a_flag_or_an_ok():
    def flaky(task, config):
        if "useful" in config:
            raise RuntimeError("boom")
        return "use uv"

    tasks = [GoldenTask("t", "x", expect=["use uv"])]
    report = run_primitive_eval(tasks, agent=flaky, config="# P", primitive=Primitive("skill", "s", "useful"))
    assert report.golden.results["t"]["with_errors"] == 1 and report.golden.errors["t"]
    assert report.verdict() == "inconclusive" and not report.regressed()
    assert "INCONCLUSIVE" in str(report) and report.to_dict()["verdict"] == "inconclusive"
    both = run_primitive_eval(tasks, agent=lambda t, c: 1 / 0, config="# P", primitive=Primitive("skill", "s", "x"))
    assert both.verdict() == "inconclusive"


def test_the_injected_text_has_no_header_a_task_pattern_could_match():
    seen = []

    def spy(task, config):
        seen.append(config)
        return config

    tasks = [GoldenTask("no-skill-word", "x", forbid=["skill", "agent", "py-env"])]
    report = run_primitive_eval(tasks, agent=spy, config="# P", primitive=Primitive("skill", "py-env", "nothing useful"))
    assert report.golden.results["no-skill-word"] == {"with": 1, "without": 1, "with_errors": 0, "without_errors": 0}
    assert seen[0].endswith("---\n\nnothing useful") and report.delta() == 0.0


def test_find_primitive_reads_a_skill_or_an_agent_and_says_what_exists(tmp_path):
    from opsward.scan import scan

    (tmp_path / "pyproject.toml").write_text("")
    skill = tmp_path / ".claude" / "skills" / "a"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: a\ndescription: d\n---\nskill body\n")
    agents = tmp_path / ".claude" / "agents"
    agents.mkdir()
    (agents / "b.md").write_text("---\nname: b\ndescription: d\n---\nagent body\n")
    sr = scan(tmp_path, claude_config_dir=None)
    assert "skill body" in find_primitive(sr, "a").text and find_primitive(sr, "b").kind == "agent"
    with pytest.raises(LookupError, match="found: agent:b, skill:a"):
        find_primitive(sr, "zzz")
    with pytest.raises(LookupError, match="kind must be"):
        find_primitive(sr, "hook:a")
    (skill / "SKILL.md").write_text("")
    with pytest.raises(LookupError, match="no readable text"):
        find_primitive(sr, "a")

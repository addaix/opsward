"""The scheduled weekly job: history by default, several homes, thresholds, silence (opsward#95).

No GitHub write: the standing-issue update is a fake, and ``gh`` itself is refused.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from opsward import scheduled as s

NOW = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)
QUIET = {k: {} for k in s.DFLT_THRESHOLDS}


@pytest.fixture(autouse=True)
def _no_gh(monkeypatch):
    def refuse(argv, **kw):
        raise AssertionError(f"a test ran {argv[:3]}")

    monkeypatch.setattr(s.subprocess, "run", refuse)


def _home(tmp_path, name, sid, tools=(), memory=()):
    home = tmp_path / name
    proj = home / "projects" / "-w-pkg"
    proj.mkdir(parents=True)
    records = [
        {"type": "assistant", "cwd": "/w/pkg",
         "message": {"content": [{"type": "tool_use", "name": n, "input": a}]}}
        for n, a in tools
    ]  # fmt: skip
    (proj / f"{sid}.jsonl").write_text("\n".join(json.dumps(r) for r in records))
    (home / "skills" / "alpha").mkdir(parents=True)
    (home / "skills" / "alpha" / "SKILL.md").write_text("---\nname: alpha\n---\n")
    for i, text in enumerate(memory):
        mem = home / "projects" / "-w-pkg" / "memory"
        mem.mkdir(exist_ok=True)
        (mem / f"m{i}.md").write_text(
            f"---\nname: m{i}\nmetadata:\n  type: feedback\n---\n{text}\n"
        )
    return home


class Fake:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, repo, marker, title, body):
        if self.fail:
            raise RuntimeError("gh auth expired")
        self.calls.append((repo, marker, title, body))
        return "https://example.invalid/issues/1"


def _run(tmp_path, homes, config, fake, monkeypatch, now=NOW, stranded=0, **seams):
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "history"))
    seams.setdefault("is_private", lambda r: False)
    if stranded is not None:
        monkeypatch.setattr(s, "stranded", lambda h: (stranded, []))
    return s.run(
        config=config, homes=homes, update_issue=fake, **seams,
        weekly_kwargs={"search": lambda **_: 2, "events": [], "now": now},
    )  # fmt: skip


def test_trips_and_news_compare_with_what_was_reported():
    th = {"corrections": {"min": 0.5}, "stranded_rules": {"max": 3}}
    r = {"numbers": {"corrections": 0.2, "stranded_rules": 2}}
    assert [t.key for t in s.trips(r, th)] == ["corrections"]
    assert s.news(r, {}, th) and s.news(r, None, th)
    assert s.news(r, {"corrections": 0.3}, th)  # worse than when it was reported
    assert not s.news(r, {"corrections": 0.2}, th)
    assert not s.news(r, {"corrections": 0.1}, th)  # better than reported: not news


def test_a_value_reported_on_an_older_basis_is_not_compared(tmp_path, monkeypatch):
    history = tmp_path / "history"
    (history / "scheduled").mkdir(parents=True)  # the job's own history
    old = {"at": "2026-11-15", "numbers": {"corrections": 0.2}, "reported": {"corrections": 0.2}}
    (history / "scheduled" / "2026-11-15.json").write_text(json.dumps(old))
    home = _home(tmp_path, "h", "s1")
    events = [{"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "strength": "strong"}] * 3 + [
        {"ts": "2026-11-20T11:00:00", "event": "writeback-seen"}]  # fmt: skip
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(history))
    monkeypatch.setattr(s, "stranded", lambda h: (0, []))
    fake = Fake()
    out = s.run(config={"repo": "o/r", "thresholds": {"corrections": {"min": 0.5}}}, homes=[home],
                update_issue=fake, is_private=lambda r: False,
                weekly_kwargs={"search": lambda **_: 2, "events": events, "now": NOW})  # fmt: skip
    assert "corrections" in out["news"]  # 0.333 is news: the 0.2 was counted another way


def test_a_report_on_an_older_basis_is_still_cleared(tmp_path, monkeypatch):
    history = tmp_path / "history"
    (history / "scheduled").mkdir(parents=True)
    old = {"at": "2026-11-15", "numbers": {"corrections": 0.2}, "reported": {"corrections": 0.2}}
    (history / "scheduled" / "2026-11-15.json").write_text(json.dumps(old))
    events = [{"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "strength": "strong"},
              {"ts": "2026-11-20T11:00:00", "event": "writeback-seen"}]  # fmt: skip
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(history))
    monkeypatch.setattr(s, "stranded", lambda h: (0, []))
    fake = Fake()
    out = s.run(config={"repo": "o/r", "thresholds": {**QUIET, "corrections": {"min": 0.5}}},
                homes=[_home(tmp_path, "h", "s1")], update_issue=fake, is_private=lambda r: False,
                weekly_kwargs={"search": lambda **_: 2, "events": events, "now": NOW})  # fmt: skip
    assert out.get("cleared") and "All clear" in fake.calls[-1][3]


def test_a_run_saves_its_own_history_and_reads_every_home(tmp_path, monkeypatch):
    a = _home(tmp_path, ".claude", "s1", [("Skill", {"skill": "alpha"})])
    b = _home(tmp_path, ".claude-iq", "s2")
    _run(tmp_path, [a, b], {"thresholds": QUIET}, Fake(), monkeypatch)
    saved = json.loads((tmp_path / "history" / "scheduled" / "2026-11-22.json").read_text())
    assert saved["sessions"] == 2 and len(saved["homes"]) == 2
    assert "stranded_rules" in saved["numbers"]
    assert not list((tmp_path / "history").glob("*.json"))  # the manual folder is untouched


def test_silent_under_the_default_thresholds_when_nothing_crossed(tmp_path, monkeypatch):
    home = _home(tmp_path, ".claude", "s1", [("Skill", {"skill": "alpha"})])
    fake = Fake()

    def search(**_):
        return 40

    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "history"))
    monkeypatch.setattr(s, "stranded", lambda h: (0, []))
    out = s.run(
        config={"repo": "o/r", "thresholds": {"search_before_write": {}, "claude_md_before_edit": {}, "corrections": {}}},
        homes=[home], update_issue=fake,
        weekly_kwargs={"search": search, "events": [], "now": NOW},
    )  # fmt: skip
    assert out == {"spoke": False, "news": [], "issue": None} and not fake.calls


def test_loud_once_then_silent_then_all_clear(tmp_path, monkeypatch):
    home = _home(tmp_path, ".claude", "s1")  # alpha is never invoked: 0% used
    fake = Fake()
    loud = {"repo": "o/r", "thresholds": {**QUIET, "skill_use": {"min": 0.5}}}
    out = _run(tmp_path, [home], loud, fake, monkeypatch)
    assert out["spoke"] and out["news"] == ["skill_use"] and out["issue"]
    (repo, marker, _t, body), = fake.calls
    assert repo == "o/r" and marker in body and "skill_use" in body
    later = NOW + timedelta(days=7)
    again = _run(tmp_path, [home], loud, fake, monkeypatch, now=later)
    assert again["spoke"] is False and len(fake.calls) == 1
    # the skill gets used: the number is back on the right side, said once
    used = _home(tmp_path, ".claude2", "s9", [("Skill", {"skill": "alpha"})])
    clear = _run(tmp_path, [used], loud, fake, monkeypatch, now=later + timedelta(days=7))
    assert clear["spoke"] and clear["cleared"] and "All clear" in fake.calls[-1][3]
    quiet = _run(tmp_path, [used], loud, fake, monkeypatch, now=later + timedelta(days=14))
    assert quiet["spoke"] is False and len(fake.calls) == 2


def test_a_failed_post_is_not_recorded_so_it_is_retried(tmp_path, monkeypatch):
    home = _home(tmp_path, ".claude", "s1")
    loud = {"repo": "o/r", "thresholds": {**QUIET, "skill_use": {"min": 0.5}}}
    with pytest.raises(RuntimeError):
        _run(tmp_path, [home], loud, Fake(fail=True), monkeypatch)
    assert not (tmp_path / "history" / "scheduled").exists()
    fake = Fake()
    out = _run(tmp_path, [home], loud, fake, monkeypatch, now=NOW + timedelta(days=7))
    assert out["spoke"] and len(fake.calls) == 1


def test_without_a_repo_the_report_is_returned_not_posted(tmp_path, monkeypatch):
    home = _home(tmp_path, ".claude", "s1")
    fake = Fake()
    cfg = {"thresholds": {**QUIET, "skill_use": {"min": 0.5}}}
    out = _run(tmp_path, [home], cfg, fake, monkeypatch)
    assert out["spoke"] and "report" in out and not fake.calls


def test_the_real_stranded_rule_count_reads_the_memories(tmp_path):
    home = _home(
        tmp_path, ".claude", "s1",
        memory=["Always run the linter before every commit, in every project.", "The staging box is at the usual place."],
    )  # fmt: skip
    n = s.stranded_rules([home, home])  # the same home twice counts once
    assert n == 1


@pytest.mark.parametrize(
    "cfg",
    [
        [],
        {"repo": "not a repo"},
        {"days": "7"},
        {"homes": "~/x"},
        {"thresholds": {"corrections": {"minimum": 0.5}}},
        {"thresholds": {"search_before_writes": {"min": 0.5}}},
        {"thresholds": {"corrections": {"min": "high"}}},
    ],
)
def test_a_bad_config_is_refused_by_name(cfg, tmp_path):
    p = tmp_path / "w.json"
    p.write_text(json.dumps(cfg))
    with pytest.raises(ValueError):
        s.load_config(p)


def test_config_file_missing_and_corrupt(tmp_path):
    assert s.load_config(tmp_path / "missing.json") == {}
    p = tmp_path / "w.json"
    p.write_text("{nope")
    with pytest.raises(ValueError):
        s.load_config(p)
    assert s.main(["--config", str(p)]) == 1


def test_default_homes_without_astern_is_the_claude_dir(tmp_path, monkeypatch):
    import sys

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Windows reads this one
    monkeypatch.setitem(sys.modules, "astern", None)  # an import of it raises ImportError
    monkeypatch.setitem(sys.modules, "astern.sources", None)
    assert s.known_homes() == [Path(tmp_path / ".claude")]


def test_the_intent_is_package_data_and_runs_the_module(capsys):
    assert s.main(["--print-intent"]) == 0
    path = Path(capsys.readouterr().out.strip())
    intent = json.loads(path.read_text())
    assert intent["key"] == "opsward-weekly"
    assert intent["command"] == "{python} -m opsward.scheduled"
    assert intent["phrases"] and intent["description"]


class _Done:
    def __init__(self, stdout=""):
        self.stdout = stdout


def _gh(monkeypatch, listing):
    calls = []

    def fake_run(argv, **kw):
        calls.append(argv[1:3])
        return _Done(json.dumps(listing) if argv[1:3] == ["issue", "list"] else "https://example.invalid/new")

    monkeypatch.setattr(s.subprocess, "run", fake_run)
    return calls


def test_the_gh_seam_edits_and_comments_on_the_marked_issue(monkeypatch):
    calls = _gh(monkeypatch, [{"number": 7, "url": "https://example.invalid/7", "body": s.MARKER + " x"}])
    assert s.gh_update_issue("o/r", s.MARKER, "t", "b") == "https://example.invalid/7"
    assert ["issue", "edit"] in calls and ["issue", "comment"] in calls and ["issue", "create"] not in calls


def test_the_gh_seam_creates_when_no_issue_holds_the_marker(monkeypatch):
    calls = _gh(monkeypatch, [{"number": 3, "url": "u", "body": "someone else's issue"}])
    assert s.gh_update_issue("o/r", s.MARKER, "t", "b") == "https://example.invalid/new"
    assert ["issue", "create"] in calls and ["issue", "edit"] not in calls


def test_the_gh_seam_refuses_a_repo_that_could_be_a_flag():
    with pytest.raises(ValueError):
        s.gh_update_issue("--repo=x", s.MARKER, "t", "b")


# --------------------------------------------------------------------------- candidates and the stranded list (opsward#95)


def _stranded(*names):
    from opsward.candidates import Candidate

    return [Candidate("stranded-rule", n, "skill:x", f"say {n}") for n in names]


def test_the_standing_issue_lists_the_stranded_rules(tmp_path, monkeypatch):
    home = _home(tmp_path, ".claude", "s1")
    monkeypatch.setattr(s, "stranded", lambda h: (2, _stranded("one", "two")))
    fake = Fake()
    loud = {"repo": "o/r", "thresholds": {**QUIET, "skill_use": {"min": 0.5}}}
    _run(tmp_path, [home], loud, fake, monkeypatch, stranded=None, is_private=lambda r: True)
    body = fake.calls[0][3]
    assert "Stranded rules (2)" in body and "`one` → `skill:x`" in body


def test_the_stranded_rules_are_not_listed_in_a_public_issue(tmp_path, monkeypatch):
    home = _home(tmp_path, ".claude", "s1")
    monkeypatch.setattr(s, "stranded", lambda h: (2, _stranded("one", "two")))
    fake = Fake()
    loud = {"repo": "o/r", "thresholds": {**QUIET, "skill_use": {"min": 0.5}}}
    _run(tmp_path, [home], loud, fake, monkeypatch, stranded=None, is_private=lambda r: False)
    assert "each with the owner" not in fake.calls[0][3] and "`one`" not in fake.calls[0][3]


def test_the_components_a_look_could_not_check_are_not_named_in_the_issue(tmp_path, monkeypatch):
    """They may be issues of a private repository, and the standing issue may be public."""
    url = "https://github.com/some-org/some-repo/issues/12"
    closed = [{"url": url, "closed_at": "2026-11-05T12:00:00Z", "added": None}]
    fake = Fake()
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "history"))
    monkeypatch.setattr(s, "stranded", lambda h: (0, []))
    s.run(
        config={"repo": "o/r", "thresholds": {**QUIET, "skill_use": {"min": 0.5}}}, homes=[_home(tmp_path, ".claude", "s1")],
        update_issue=fake, is_private=lambda r: False,
        weekly_kwargs={"search": lambda **_: 2, "events": [], "closed_components": lambda **kw: closed, "now": NOW},
    )  # fmt: skip
    body = fake.calls[0][3]
    assert "Components reused: of 1 component issues" in body and "some-repo" not in body


def test_a_failing_candidate_opener_does_not_stop_the_issue_update(tmp_path, monkeypatch):
    home = _home(tmp_path, ".claude", "s1")
    monkeypatch.setattr(s, "stranded", lambda h: (1, _stranded("one")))
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "w"))

    def boom(cands, repo):
        raise ValueError("not private")

    fake = Fake()
    out = s.run(
        config={"repo": "o/r", "thresholds": {**QUIET, "skill_use": {"min": 0.5}},
                "candidates": {"open_prs": True, "repo": "o/pub"}},
        homes=[home], update_issue=fake, open_candidates=boom, is_private=lambda r: True,
        weekly_kwargs={"search": lambda **_: 2, "events": [], "now": NOW},
    )  # fmt: skip
    assert fake.calls and out["candidates_errors"] == ["not private"]


def test_no_pr_is_opened_unless_the_flag_is_on(tmp_path, monkeypatch):
    home = _home(tmp_path, ".claude", "s1")
    monkeypatch.setattr(s, "stranded", lambda h: (1, _stranded("one")))
    opened = []
    base = {"repo": "o/r", "thresholds": {**QUIET, "skill_use": {"min": 0.5}}}

    def go(config, name):
        monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / name))
        return s.run(
            config=config, homes=[home], update_issue=Fake(), is_private=lambda r: True,
            open_candidates=lambda cands, repo: opened.append((len(cands), repo)) or ["u"],
            weekly_kwargs={"search": lambda **_: 2, "events": [], "now": NOW},
        )  # fmt: skip

    assert "candidates" not in go(base, "h1") and opened == []
    on = {**base, "candidates": {"open_prs": True, "repo": "o/private"}}
    assert go(on, "h2")["candidates"] == ["u"] and opened == [(1, "o/private")]


@pytest.mark.parametrize(
    "bad",
    [{"candidates": {"open_prs": "yes"}}, {"candidates": {"open_prs": True}},
     {"candidates": {"repo": "nope"}}, {"candidates": {"other": 1}}],
)
def test_the_candidates_config_is_validated(bad):
    with pytest.raises(ValueError, match="candidates"):
        s._validate(bad, "config")


def test_a_mixed_window_reports_its_ratio_once_not_every_week(tmp_path, monkeypatch):
    # prompts logged before the hook rated strength stay in the 30-day window for weeks:
    # the same ratio on the same (mixed) basis is not news again (#126 review)
    events = [{"ts": "2026-11-20T10:00:00", "event": "trigger-prompt"}] * 5 + [
        {"ts": "2026-11-20T11:00:00", "event": "writeback-seen"}]  # fmt: skip
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "history"))
    monkeypatch.setattr(s, "stranded", lambda h: (0, []))
    fake = Fake()
    config = {"repo": "o/r", "thresholds": {**QUIET, "corrections": {"min": 0.5}}}
    home = _home(tmp_path, "h", "s1")
    for week, spoke in ((0, True), (7, False), (14, False)):
        out = s.run(config=config, homes=[home], update_issue=fake, is_private=lambda r: False,
                    weekly_kwargs={"search": lambda **_: 2, "events": events,
                                   "now": NOW + timedelta(days=week)})  # fmt: skip
        assert out["spoke"] is spoke, (week, out)
    assert len(fake.calls) == 1


def test_a_window_turning_resolvable_does_not_post_the_same_ratio_again(tmp_path, monkeypatch):
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "history"))
    monkeypatch.setattr(s, "stranded", lambda h: (0, []))
    fake = Fake()
    config = {"repo": "o/r", "thresholds": {**QUIET, "corrections": {"min": 0.5}}}
    home = _home(tmp_path, "h", "s1")
    unrated = [{"ts": "2026-11-20T10:00:00", "event": "trigger-prompt"}] * 5 + [
        {"ts": "2026-11-20T11:00:00", "event": "writeback-seen"}]  # fmt: skip
    rated = [{**e, "strength": "strong"} if e["event"] == "trigger-prompt" else e for e in unrated]
    for week, events in ((0, unrated), (7, rated), (14, unrated), (21, rated)):
        s.run(config=config, homes=[home], update_issue=fake, is_private=lambda r: False,
              weekly_kwargs={"search": lambda **_: 2, "events": events,
                             "now": NOW + timedelta(days=week)})  # fmt: skip
    assert len(fake.calls) == 1  # 0.2 throughout: said once, whatever the basis


def _folders(n, again, *, rated=True):
    """``n`` folders with a write-back, ``again`` of them corrected again afterwards."""
    done = [{"ts": "2026-11-05T10:00:00", "event": "writeback-seen", "cwd": f"/{i}"} for i in range(n)]
    more = {"strength": "strong"} if rated else {}
    return done + [
        {"ts": "2026-11-14T10:00:00", "event": "trigger-prompt", "cwd": f"/{i}", **more} for i in range(again)
    ]


def _held_weeks(tmp_path, monkeypatch, *weeks, thresholds=None):
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "history"))
    monkeypatch.setattr(s, "stranded", lambda h: (0, []))
    config = {"repo": "o/r", "thresholds": {**QUIET, **(thresholds or {"corrections_held": {"min": 0.8}})}}
    home, fakes = _home(tmp_path, "h", "s1"), []
    for i, events in enumerate(weeks):
        fakes.append(Fake())
        s.run(config=config, homes=[home], update_issue=fakes[-1], is_private=lambda r: False,
              weekly_kwargs={"search": lambda **_: 2, "events": events, "now": NOW + timedelta(days=i)})  # fmt: skip
    last = sorted((tmp_path / "history" / "scheduled").glob("*.json"))[-1]
    return fakes, json.loads(last.read_text())


def test_folders_corrected_again_past_the_threshold_are_said_once(tmp_path, monkeypatch):
    fine, bad, worse = _folders(10, 1), _folders(10, 3), _folders(10, 5)
    fakes, last = _held_weeks(tmp_path, monkeypatch, fine, bad, bad, worse)
    assert [len(f.calls) for f in fakes] == [0, 1, 0, 1]
    assert "`corrections_held` is 0.7, below its min of 0.8" in fakes[1].calls[0][3]
    assert last["reported"] == {"corrections_held": 0.5}
    assert s.DFLT_THRESHOLDS["corrections_held"] == {"min": 0.8} and "corrections" not in s.DFLT_THRESHOLDS


def test_unrated_prompts_alone_do_not_make_the_held_share_news_again(tmp_path, monkeypatch):
    mixed = _folders(10, 3) + _folders(10, 5, rated=False)  # 0.5, though 0.7 for certain
    fakes, last = _held_weeks(tmp_path, monkeypatch, _folders(10, 3), mixed, _folders(10, 4))
    assert [len(f.calls) for f in fakes] == [1, 0, 1]
    assert (last["reported"], last["held_reported_basis"]) == ({"corrections_held": 0.6}, "resolvable")


def test_a_share_over_too_few_folders_crosses_no_line(tmp_path, monkeypatch):
    fakes, last = _held_weeks(tmp_path, monkeypatch, _folders(4, 1), _folders(5, 2))
    assert [len(f.calls) for f in fakes] == [0, 1] and last["numbers"]["corrections_held"] == 0.6


def test_a_good_share_over_few_folders_clears_what_was_reported(tmp_path, monkeypatch):
    fakes, last = _held_weeks(tmp_path, monkeypatch, _folders(10, 5), _folders(4, 1), _folders(4, 0))
    assert [len(f.calls) for f in fakes] == [1, 0, 1] and "All clear" in fakes[2].calls[0][3]
    assert last["reported"] == {}


def test_a_number_no_longer_judged_is_remembered_until_the_rest_is_clear(tmp_path, monkeypatch):
    history = tmp_path / "history" / "scheduled"
    history.mkdir(parents=True)
    old = {"at": "2026-11-15T12:00:00", "numbers": {}, "reported": {"corrections": 0.2, "corrections_held": 0.5},
           "reported_basis": "resolvable", "held_reported_basis": "resolvable",
           "corrections": {"basis": "resolvable"}}  # fmt: skip
    (history / "2026-11-15.json").write_text(json.dumps(old))
    fakes, last = _held_weeks(tmp_path, monkeypatch, _folders(10, 5), _folders(10, 0))
    assert [len(f.calls) for f in fakes] == [0, 1] and "All clear" not in fakes[1].calls[0][3]
    assert "`corrections`" in fakes[1].calls[0][3] and "dropped" not in last


def test_a_week_without_a_value_keeps_the_basis_of_what_was_reported(tmp_path, monkeypatch):
    mixed = _folders(20, 0) + _folders(20, 10, rated=False)
    fakes, last = _held_weeks(tmp_path, monkeypatch, mixed, [], _folders(20, 8), _folders(20, 9))
    assert [len(f.calls) for f in fakes] == [1, 0, 0, 1]  # 0.6 takes the mixed 0.5's place, so 0.55 is news
    assert last["reported"] == {"corrections_held": 0.55}


def test_a_number_without_a_threshold_any_more_is_not_said_to_be_back(tmp_path, monkeypatch):
    history = tmp_path / "history" / "scheduled"
    history.mkdir(parents=True)
    old = {"at": "2026-11-15T12:00:00", "numbers": {"corrections": 0.2}, "reported": {"corrections": 0.2},
           "reported_basis": "resolvable", "corrections": {"basis": "resolvable"}}  # fmt: skip
    (history / "2026-11-15.json").write_text(json.dumps(old))
    (fake, again), last = _held_weeks(tmp_path, monkeypatch, _folders(10, 0), _folders(10, 0))
    assert "All clear" not in fake.calls[0][3] and "no longer judged" in fake.calls[0][3]
    assert "`corrections`" in fake.calls[0][3] and last["reported"] == {} and not again.calls


def test_a_held_share_with_no_value_for_a_week_keeps_what_was_reported(tmp_path, monkeypatch):
    unrated = [{"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "cwd": "/x"}]
    fakes, last = _held_weeks(tmp_path, monkeypatch, _folders(10, 3), unrated, _folders(10, 3))
    assert [len(f.calls) for f in fakes] == [1, 0, 0] and last["reported"] == {"corrections_held": 0.7}


def test_the_old_number_in_a_stored_run_is_not_the_new_ones_floor(tmp_path, monkeypatch):
    history = tmp_path / "history" / "scheduled"
    history.mkdir(parents=True)
    old = {"at": "2026-11-15T12:00:00", "numbers": {"corrections": 0.2}, "reported": {"corrections": 0.2},
           "corrections": {"basis": "resolvable"}}  # fmt: skip
    (history / "2026-11-15.json").write_text(json.dumps(old))
    (fake,), last = _held_weeks(tmp_path, monkeypatch, _folders(10, 3))
    assert len(fake.calls) == 1 and last["reported"]["corrections_held"] == 0.7


def _events(prompts, writebacks, *, rated):
    prompt = {"ts": "2026-11-20T10:00:00", "event": "trigger-prompt"}
    prompt |= {"strength": "strong"} if rated else {}
    done = {"ts": "2026-11-20T11:00:00", "event": "writeback-seen"}
    return [prompt] * prompts + [done] * writebacks


def _weeks(tmp_path, monkeypatch, *weeks):
    """Whether each weekly run spoke, and what the last one stored."""
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "history"))
    monkeypatch.setattr(s, "stranded", lambda h: (0, []))
    config = {"repo": "o/r", "thresholds": {**QUIET, "corrections": {"min": 0.5}}}
    home, spoke = _home(tmp_path, "h", "s1"), []
    for i, events in enumerate(weeks):
        out = s.run(config=config, homes=[home], update_issue=Fake(), is_private=lambda r: False,
                    weekly_kwargs={"search": lambda **_: 2, "events": events,
                                   "now": NOW + timedelta(days=7 * i)})  # fmt: skip
        spoke.append(out["spoke"])
    last = sorted((tmp_path / "history" / "scheduled").glob("*.json"))[-1]
    return spoke, json.loads(last.read_text())


def test_a_mixed_ratio_below_a_reported_resolvable_one_is_not_news(tmp_path, monkeypatch):
    # unrated prompts may be weak ones, which only lower the ratio: no drop is shown (#127)
    spoke, last = _weeks(
        tmp_path, monkeypatch,
        _events(10, 4, rated=True),
        _events(10, 3, rated=False),
        _events(10, 4, rated=True),
        _events(10, 3, rated=True),  # a real drop is still news
    )  # fmt: skip
    assert spoke == [True, False, False, True]
    assert (last["reported"], last["reported_basis"]) == ({"corrections": 0.3}, "resolvable")


def test_a_diluted_mixed_report_is_not_the_floor_once_resolvable(tmp_path, monkeypatch):
    spoke, last = _weeks(
        tmp_path, monkeypatch,
        _events(20, 1, rated=False),  # 0.05, mixed
        _events(10, 2, rated=True),  # 0.2, resolvable: the new floor, not posted
        _events(10, 1, rated=True),  # 0.1: worse than 0.2, though not than 0.05
    )  # fmt: skip
    assert spoke == [True, False, True]
    assert last["reported"] == {"corrections": 0.1}


def test_a_lower_mixed_ratio_after_a_mixed_report_is_still_news(tmp_path, monkeypatch):
    spoke, last = _weeks(
        tmp_path, monkeypatch, _events(10, 4, rated=False), _events(10, 3, rated=False)
    )
    assert spoke == [True, True] and last["reported_basis"] == "mixed"


def test_a_mixed_ratio_that_no_weak_prompt_explains_is_news(tmp_path, monkeypatch):
    # with every unrated prompt left out, 1 of 19 and 0 of 5 are still below 0.4
    strong, unrated = _events(1, 0, rated=True), _events(1, 0, rated=False)
    done = _events(0, 1, rated=True)
    spoke, last = _weeks(
        tmp_path, monkeypatch, _events(10, 4, rated=True), strong * 19 + unrated + done
    )
    assert spoke == [True, True] and last["reported"] == {"corrections": 0.05}
    spoke, _ = _weeks(
        tmp_path / "b", monkeypatch, _events(10, 4, rated=True), strong * 5 + unrated * 5
    )
    assert spoke == [True, True]


def test_a_report_kept_through_a_mixed_run_of_an_earlier_version(tmp_path, monkeypatch):
    # that version said no reported_basis: 0.4 was reported before its 0.45 (mixed), and is
    # not raised to a later 0.42, below which 0.41 would be news
    history = tmp_path / "history" / "scheduled"
    history.mkdir(parents=True)
    stored = {
        "at": "2026-11-15T12:00:00",
        "numbers": {"corrections": 0.45},
        "corrections": {"basis": "mixed", "unrated": 3},
        "reported": {"corrections": 0.4},
    }
    (history / "2026-11-15.json").write_text(json.dumps(stored))
    spoke, last = _weeks(
        tmp_path, monkeypatch, _events(100, 42, rated=True), _events(100, 41, rated=True)
    )
    assert spoke == [False, False] and last["reported"] == {"corrections": 0.4}


def test_a_mixed_ratio_is_compared_as_it_was_reported(tmp_path, monkeypatch):
    # 1 of 6 is reported as 0.167; the same six and one unrated prompt are no drop
    rated, unrated = _events(6, 1, rated=True), _events(1, 0, rated=False)
    spoke, _ = _weeks(tmp_path, monkeypatch, rated, rated + unrated)
    assert spoke == [True, False]
    mixed = rated + unrated * 4
    spoke, _ = _weeks(tmp_path / "b", monkeypatch, mixed, rated, mixed)
    assert spoke == [True, False, False]


def test_no_write_back_at_all_is_news_in_a_mixed_window(tmp_path, monkeypatch):
    spoke, _ = _weeks(
        tmp_path, monkeypatch, _events(10, 4, rated=True), _events(10, 0, rated=False)
    )
    assert spoke == [True, True]


def test_a_zero_is_said_once_across_a_mixed_week(tmp_path, monkeypatch):
    none, some = _events(10, 0, rated=True), _events(10, 1, rated=True)
    mixed = none + _events(1, 0, rated=False)
    spoke, _ = _weeks(tmp_path, monkeypatch, none, mixed, some, none)
    assert spoke == [True, False, False, False]


def test_a_bound_on_the_wrong_side_of_a_share_is_refused(tmp_path):
    path = tmp_path / "weekly.json"
    path.write_text(json.dumps({"thresholds": {"skill_use": {"max": 0.5}}}))
    with pytest.raises(ValueError, match="better higher"):
        s.load_config(path)


def test_the_page_is_refreshed_and_its_failure_does_not_lose_the_run(tmp_path, monkeypatch):
    home, seen = _home(tmp_path, ".claude", "s1"), []
    cfg = {"thresholds": QUIET, "page": {"since": "2026-07-06"}}
    out = _run(tmp_path, [home], cfg, Fake(), monkeypatch, refresh_page=lambda p, f, homes: seen.append((p, f)) or f / "x.html")
    assert out["page"].endswith("x.html") and seen[0][0] == cfg["page"] and not out["spoke"]

    def broken(page, folder, homes):
        raise KeyError("no index")  # whatever it is

    out = _run(tmp_path, [home], cfg, Fake(), monkeypatch, now=NOW + timedelta(days=7), refresh_page=broken)
    assert out["page_error"] == "KeyError: 'no index'"
    assert len(list((tmp_path / "history" / "scheduled").glob("*.json"))) == 2


@pytest.mark.parametrize("page", [
    {"publish": ["annals"]}, {"publish": "annals {file}"}, {"marks": [{"date": "2026-01-01"}]}, {"since": "July"}, {"x": 1},
    {"notes": ["a"]}, {"notes": {"skill_use": "abc"}}, {"worry": {"skill_use": 1}}, {"appendix": 3},
    {"marks": [{"date": "2026-01-01", "letter": 1, "label": "x"}]},
])  # fmt: skip
def test_a_bad_page_section_is_refused(tmp_path, page):
    path = tmp_path / "weekly.json"
    path.write_text(json.dumps({"page": page}))
    with pytest.raises(ValueError, match="page"):
        s.load_config(path)


@pytest.mark.parametrize("bound", [1, 1.5, -0.1])
def test_a_line_left_from_the_count_per_week_is_refused(tmp_path, bound):
    path = tmp_path / "weekly.json"
    path.write_text(json.dumps({"thresholds": {"component_issues": {"min": bound}}}))
    with pytest.raises(ValueError, match="share"):
        s.load_config(path)


def _component_weeks(tmp_path, monkeypatch, *filed, step=7):
    """Runs the job once per ``(filed, closed)`` pair and gives what each run said."""
    home, said = _home(tmp_path, ".claude", "s1"), []
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "history"))
    monkeypatch.setattr(s, "stranded", lambda h: (0, []))
    cfg = {"repo": "o/r", "thresholds": {**QUIET, "component_issues": {"min": 0.5}},
           "fixes": {"component_issues": "read the oldest"}}  # fmt: skip
    for i, (n, closed) in enumerate(filed):
        fake = Fake()
        search = lambda *, state=None, **_: closed if state else n
        out = s.run(config=cfg, homes=[home], update_issue=fake, is_private=lambda r: True,
                    weekly_kwargs={"search": search, "events": [], "now": NOW + timedelta(days=step * i)})  # fmt: skip
        said.append((out["spoke"], out.get("cleared", False), fake.calls[0][3] if fake.calls else ""))
    return said


def test_a_reported_number_without_a_value_is_not_all_clear(tmp_path, monkeypatch):
    runs = _component_weeks(tmp_path, monkeypatch, (10, 2), (0, 0), (10, 2), (10, 8))
    assert [r[:2] for r in runs] == [(True, False), (False, False), (False, False), (True, True)]


def test_the_issue_says_what_to_do_about_the_number(tmp_path, monkeypatch):
    ((_, _, body),) = _component_weeks(tmp_path, monkeypatch, (10, 2))
    assert "**What to do:** read the oldest" in body


def test_a_second_run_on_the_same_day_does_not_say_it_again(tmp_path, monkeypatch):
    runs = _component_weeks(tmp_path, monkeypatch, (10, 2), (10, 2), step=0)
    assert [r[0] for r in runs] == [True, False]


def test_the_page_reads_the_homes_the_config_names(tmp_path, monkeypatch):
    home, seen = _home(tmp_path, ".claude", "s1"), []
    cfg = {"thresholds": QUIET, "page": {}, "homes": [str(home)]}
    refresh = lambda p, f, homes: seen.append(homes) or f
    _run(tmp_path, None, {**cfg, "page": {"since": "2026-07-06"}}, Fake(), monkeypatch, refresh_page=refresh)
    assert seen == [[home]]


def test_fixes_are_checked(tmp_path):
    path = tmp_path / "weekly.json"
    path.write_text(json.dumps({"fixes": {"no_such_number": "x"}}))
    with pytest.raises(ValueError, match="fixes"):
        s.load_config(path)

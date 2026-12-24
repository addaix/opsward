"""The numbers week by week, on made-up sources: no transcript, no ``gh``, no astern."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from opsward import trend as t
from opsward import weekly as w

NOW = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)  # a Wednesday
WEEK = "2026-11-16"  # the last week that ended


def _call(day, name, target="", *, ident=None, cwd="/w/p", hour=10):
    return [f"{day}T{hour:02}:00:00", ident or f"{day}{hour}{name}{target}", name, target, 1, cwd]


def _sources(*sessions, **kw):
    given = {"listings": [], "issues": [], "events": [], "installed": []}
    sessions = [(f"s{i}", t._as_records(rows)) for i, rows in enumerate(sessions)]
    return t.Sources(sessions, **{**given, **kw})


def _trend(sources, **kw):
    kw = {"now": NOW, "since": "2026-11-02", "is_file": lambda p: False, "born": lambda p: "", **kw}
    return t.trend(sources, **kw)


def _points(result, key):
    return result["series"][key]["points"]


def test_weeks_run_from_since_to_the_last_week_that_ended():
    assert _trend(_sources([_call("2026-11-03", "Read", "/a")]))["weeks"] == ["2026-11-02", "2026-11-09", WEEK]


def test_a_write_counts_in_its_own_week_and_a_repeated_call_once():
    search = [_call(WEEK, "Skill", "fleet-protocol", hour=8)]
    writes = [_call(WEEK, "Write", f"/w/p/f{i}.py") for i in range(10)]
    old = [_call("2026-11-09", "Write", f"/w/p/g{i}.py", hour=7) for i in range(10)]
    r = _trend(_sources(old + search + writes, old))  # the second session resumes the first
    assert _points(r, "search_before_write") == {"2026-11-02": None, "2026-11-09": 0.0, WEEK: 1.0}
    assert r["series"]["search_before_write"]["cases"]["2026-11-09"] == 10


def test_the_first_definition_leaves_out_the_search_tools_made_later():
    writes = [_call(WEEK, "Write", f"/w/p/f{i}.py") for i in range(10)]
    r = _trend(_sources([_call(WEEK, "Agent", "prior-art", hour=8), *writes]))
    assert _points(r, "search_before_write")[WEEK] == 1.0
    assert _points(r, "search_before_write_first")[WEEK] == 0.0


def test_skills_are_installed_from_the_day_they_were_listed_and_used_within_thirty_days():
    names = [f"k{i}" for i in range(10)]
    listings = [["2026-10-01T09:00:00", "a", 9, 100, True, names[:9]],
                ["2026-11-10T09:00:00", "b", 10, 100, True, names]]  # fmt: skip
    calls = [_call("2026-10-01", "Read", "/x"), _call("2026-11-04", "Skill", "k0"),
             _call("2026-11-12", "Read", "/h/skills/k9/SKILL.md")]  # fmt: skip
    r = _trend(_sources(calls, listings=listings, installed=names))
    assert _points(r, "skills_installed") == {"2026-11-02": 9, "2026-11-09": 10, WEEK: 10}
    assert _points(r, "skills_used") == {"2026-11-02": 1, "2026-11-09": 2, WEEK: 2}
    assert _points(r, "skill_use") == {"2026-11-02": None, "2026-11-09": 0.2, WEEK: 0.2}


def test_skill_use_has_no_value_while_its_window_reaches_before_the_first_transcript():
    names = [f"k{i}" for i in range(10)]
    listings = [["2026-11-03T09:00:00", "a", 10, 100, True, names]]
    r = _trend(_sources([_call("2026-11-03", "Skill", "k0")], listings=listings, installed=names))
    assert set(_points(r, "skill_use").values()) == {None}


def test_a_package_counts_from_the_day_its_claude_md_was_committed():
    roots = [f"/w/p{i}" for i in range(12)]
    edits = [_call(WEEK, "Edit", f"{root}/a.py", cwd="/elsewhere") for root in roots]
    read = [_call(WEEK, "Read", f"{root}/CLAUDE.md", cwd="/elsewhere", hour=8) for root in roots[:6]]
    kw = {"is_file": lambda p: p.name == "CLAUDE.md" and p.parent.as_posix() in roots, "stop": "/nowhere"}
    r = _trend(_sources(read + edits), **kw)
    assert _points(r, "claude_md_before_edit")[WEEK] == 0.5
    late = lambda p: "2026-11-24" if p.parent.name in ("p10", "p11") else "2026-01-01"
    assert _trend(_sources(read + edits), **kw, born=late)["series"]["claude_md_before_edit"]["cases"][WEEK] == 10


def test_requests_are_judged_only_once_they_had_time_to_be_resolved():
    issue = lambda made, closed="": {"created": made, "closed": closed}
    soon = [issue("2026-11-03", "2026-11-05")] * 6
    late = [issue("2026-11-03", "2026-11-24"), issue("2026-11-03")] * 2
    r = _trend(_sources([_call(WEEK, "Read")], issues=soon + late + [issue("2026-11-17", "2026-11-18")] * 6))
    assert _points(r, "component_issues") == {"2026-11-02": 0.6, "2026-11-09": None, WEEK: None}
    assert _points(r, "component_issues_filed") == {"2026-11-02": 10, "2026-11-09": 0, WEEK: 6}


def test_corrections_and_subagents_by_week():
    ts = lambda h: f"{WEEK}T{h:02}:00:00Z"
    events = [{"ts": ts(h), "event": "trigger-prompt", "strength": "strong", "session": f"s{h}"} for h in range(10)]
    events += [{"ts": ts(h), "event": "writeback-seen", "session": f"s{h}"} for h in range(4)]
    agents = [_call(WEEK, "Agent", kind, ident=f"{kind}{i}") for kind in ("general-purpose", "Explore|haiku") for i in range(5)]
    r = _trend(_sources(agents, events=events))
    assert _points(r, "corrections")[WEEK] == 0.4
    assert _points(r, "agents_specialist")[WEEK] == 0.5


def test_corrections_held_by_week_looks_back_thirty_days():
    """Ten folders with a write-back; four are corrected again a week later, one of them by a session's first prompt."""
    done = [{"ts": f"2026-10-26T{h:02}:00:00", "event": "writeback-seen", "cwd": f"/f{h}", "session": f"w{h}"}
            for h in range(10)]  # fmt: skip
    again = [{"ts": f"2026-11-10T{h:02}:00:00", "event": "trigger-prompt", "strength": "strong", "cwd": f"/f{h}",
              "session": f"a{h}"} for h in range(4)]  # fmt: skip
    old = [{"ts": "2026-10-01T10:00:00", "event": "stop-block"}]  # the log's first day
    r = _trend(_sources([_call(WEEK, "Read", "/a")], events=old + done + again, opened={"a0": "2026-11-10T00:00:01Z"}))
    assert _points(r, "corrections_held") == {"2026-11-02": 1.0, "2026-11-09": 0.7, WEEK: 0.7}
    assert "corrections_held" in t.FIVE and "corrections" not in t.FIVE
    few = _trend(_sources([_call(WEEK, "Read", "/a")], events=old + done[:9] + again))
    assert _points(few, "corrections_held")[WEEK] is None and "corrections_held" in t.WINDOWED
    young = _trend(_sources([_call(WEEK, "Read", "/a")], events=done + again))
    assert _points(young, "corrections_held") == {"2026-11-02": None, "2026-11-09": None, WEEK: None}


def test_weeks_with_unrated_prompts_are_drawn_and_compared_with_none():
    """Nothing changes but the hook, which starts to say which prompts are weak."""
    first, events = datetime(2026, 7, 6), []
    for i in range(20):
        day = lambda n: (first + timedelta(days=7 * i + n)).date().isoformat()
        rated = {"strength": "weak"} if i >= 10 else {}
        events += [{"ts": f"{day(0)}T{h:02}:00:00", "event": "writeback-seen", "cwd": f"/{i}-{h}"} for h in range(12)]
        events += [{"ts": f"{day(1)}T{h:02}:00:00", "event": "trigger-prompt", "cwd": f"/{i}-{h}", "session": f"{i}-{h}", **rated}
                   for h in range(6)]  # fmt: skip
    r = _trend(_sources([_call("2026-07-06", "Read", "/a")], events=events), since="2026-07-06")
    s = r["series"]["corrections_held"]
    known = [v for v in s["points"].values() if v is not None]
    assert known[0] < 0.55 and known[-1] == 1.0 and s["uneven"]
    # the last windows are both rated, and the first is not
    assert (s["verdict"]["word"], s["since_start"]["word"]) == ("no change", "cannot tell")
    assert "those weeks read low and are compared with none" in t.render_page(r)


def test_the_sources_say_when_each_session_opened(monkeypatch):
    row = lambda at, who: [f"2026-11-12T{at}", at, who, 9]
    rows = [{"home": "h", "project": "p", "session": "s1", "kind": "session", "about": {},
             "prompts": [row("10:05:00", "person"), row("09:58:00", "harness"), row("10:00:00", "session")]}]  # fmt: skip

    class Facts:
        @staticmethod
        def transcripts(*, tables, **_):
            return ({k: v for k, v in r.items() if k != "prompts" or k in tables} for r in rows)

    monkeypatch.setattr(t, "_facts", lambda: Facts)
    assert t.load_sources(issues=list, events=[], skills_dirs=[]).opened == {"s1": "2026-11-12T10:00:00"}


def _series(values, **kw):
    first = datetime(2026, 9, 7)
    weeks = [(first + timedelta(days=7 * i)).date().isoformat() for i in range(len(values))]
    s = t.Series("k", "K", kw.pop("better", "higher"), dict(zip(weeks, values)), **kw)
    return t.judge(s, weeks)


@pytest.mark.parametrize(
    "values, better, lately, since",
    [
        ([0.1] * 4 + [0.3] * 4 + [0.6, 0.62, 0.61, 0.6], "higher", "better", "better"),
        ([0.1] * 4 + [0.3] * 4 + [0.6, 0.62, 0.61, 0.6], "lower", "worse", "worse"),
        ([0.1] * 4 + [0.3] * 4 + [0.6, 0.62, 0.61, 0.6], "", "up", "up"),
        ([0.5] * 4 + [0.5] * 4 + [0.51] * 4, "higher", "no change", "no change"),
        # eight points more, in weeks that differ by ten: not told, and not "no change"
        ([0.45, 0.55, 0.46, 0.54] * 2 + [0.53, 0.63, 0.54, 0.62], "higher", "cannot tell", "cannot tell"),
        ([0.5] * 4 + [0.1, 0.9, 0.2, 0.8] + [0.6] * 4, "higher", "cannot tell", "better"),
        ([None] * 8 + [0.6] * 4, "higher", "cannot tell", "cannot tell"),
        # a number that is known late is judged on the weeks it has
        ([0.1] * 4 + [0.3] * 4 + [0.6] * 4 + [None, None], "higher", "better", "better"),
    ],
)
def test_verdicts(values, better, lately, since):
    s = _series(values, better=better)
    assert (s.verdict.word, s.since_start.word) == (lately, since)


@pytest.fixture
def page_result():
    values = [0.1] * 4 + [0.3] * 4 + [0.6] * 4
    series = {}
    for key in (*t.FIVE, "extra"):
        s = _series(values)
        s.key, s.label = key, f"Number <{key}>"
        series[key] = t.asdict(s)
    return {"at": "2026-11-25T12:00:00+00:00", "weeks": list(s.points), "series": series}


def test_the_page_says_the_verdict_in_words_and_escapes_labels(page_result):
    page = t.render_page(
        page_result, marks=[{"date": "2026-10-01", "letter": "A", "label": "a rule"}],
        notes={t.FIVE[0]: ["a caveat"]}, worry={t.FIVE[0]: "not much"},
    )  # fmt: skip
    assert "▲ better" in page and "was 30%" in page and "was 10%" in page
    assert "Number &lt;extra&gt;" in page and "<extra>" not in page
    assert "a caveat" in page and "not much" in page and "a rule" in page
    assert page.count("<svg") == len(t.FIVE) + 1


def test_a_share_is_drawn_from_zero_to_a_hundred(page_result):
    svg = t.chart(page_result, t.FIVE[0])
    assert ">0%<" in svg and ">100%<" in svg


def test_a_number_with_no_value_is_said_not_drawn(page_result):
    s = page_result["series"]["extra"]
    s["points"] = dict.fromkeys(s["points"])
    assert "Too few cases" in t.render_page(page_result)


def test_weekly_and_trend_leave_out_what_a_program_started():
    records = lambda entry: [{"type": "user", "entrypoint": entry}, *t._as_records([_call(WEEK, "Skill", "a")])]
    r = w.weekly(sessions=[("1", records("cli")), ("2", records("sdk-cli"))], skills_dirs=[Path("/none")],
                 events=[], search=lambda **kw: 0, save=False, now=NOW)  # fmt: skip
    assert (r["sessions"], r["headless_sessions"]) == (1, 1)


def _windowed(values, same, cases=200):
    first = datetime(2026, 9, 7)
    weeks = [(first + timedelta(days=7 * i)).date().isoformat() for i in range(len(values))]
    mk = lambda v: t.Series("skill_use", "K", "higher", dict(zip(weeks, v)), dict.fromkeys(weeks, cases))
    return t.judge_windowed(mk(values), weeks, same=mk(same))


def test_a_rolling_number_is_compared_with_a_window_that_shares_no_day():
    s = _windowed([0.3, 0.4, 0.4, 0.45, 0.5, 0.55, 0.6], [0.2, 0.2, 0.25, 0.3, 0.3, 0.35, 0.4])
    assert (s.verdict.word, s.verdict.before, s.verdict.now) == ("better", 0.4, 0.6)  # five weeks back
    assert s.since_start.before == 0.3


def test_a_share_that_rises_only_with_the_number_of_sessions_cannot_be_told():
    s = _windowed([0.3, 0.4, 0.4, 0.45, 0.5, 0.55, 0.6], [0.3, 0.28, 0.27, 0.25, 0.22, 0.21, 0.2])
    assert (s.verdict.word, s.since_start.word) == ("cannot tell", "cannot tell")


def test_a_rolling_count_says_its_direction_and_never_better():
    weeks = [(datetime(2026, 9, 7) + timedelta(days=7 * i)).date().isoformat() for i in range(7)]
    count = t.Series("skills_same", "K", "higher", dict(zip(weeks, (30, 39, 40, 45, 50, 55, 58))), share=False)
    s = t.judge_windowed(count, weeks)
    assert (s.verdict.word, s.since_start.word) == ("up", "up")


def test_the_headline_says_the_verdicts(page_result):
    title, opening = t.headline(page_result)
    assert "five of the five numbers clearly better, none clearly worse" in title
    assert "10% to 60%" in opening and "Worse" not in opening


def test_refresh_page_scans_writes_and_publishes(tmp_path):
    done = []
    (tmp_path / "more.html").write_text("<p>an appendix</p>")
    page = {"since": "2026-11-02", "appendix": str(tmp_path / "more.html"), "publish": ["pub", "{file}", "--x"]}
    path = t.refresh_page(
        page, tmp_path / "out", scan=lambda: done.append("scan"), publish=done.append, now=NOW,
        sources=lambda homes, own, leave_out: _sources([_call(WEEK, "Read", "/a")]), is_file=lambda p: False, born=lambda p: "",
    )  # fmt: skip
    assert done == ["scan", ["pub", str(path), "--x"]]
    assert "an appendix" in path.read_text(encoding="utf-8") and (tmp_path / "out" / "trend.json").exists()


def test_retiring_skills_does_not_change_the_past():
    names = [f"k{i}" for i in range(20)]
    listings = [["2026-10-01T09:00:00", "a", 20, 100, True, names], ["2026-11-15T09:00:00", "b", 20, 100, True, names]]
    calls = [_call("2026-10-01", "Read", "/x"), *(_call("2026-11-04", "Skill", f"k{i}") for i in range(4))]
    r = _trend(_sources(calls, listings=listings, installed=names[:10], retired=names[10:]))
    assert _points(r, "skill_use") == {"2026-11-02": 0.2, "2026-11-09": 0.2, WEEK: 0.4}
    assert _points(r, "skills_installed")[WEEK] == 10


def test_a_retired_skill_is_one_most_projects_were_shown():
    row = lambda day, *names: [f"{day}T09:00:00", "", 1, 9, True, list(names)]
    shown = [("p1", row("2026-10-01", "kept", "old", "p1-only", "a:b")), ("p2", row("2026-10-02", "kept", "old", "a:b")),
             ("p3", row("2026-10-03", "kept", "old")), ("p1", row("2026-10-04", "kept", "p1-only")),
             ("p2", row("2026-11-20", "kept", "built-in"))]  # fmt: skip
    assert t.retired_skills(shown, installed=["kept"]) == ["old"]
    assert t.retired_skills([], installed=[]) == []


def _pages(*answers):
    answers = iter(answers)
    return lambda *a, **kw: next(answers)


def test_a_part_of_the_issues_is_never_drawn_as_all_of_them(monkeypatch):
    issue = {"title": w.COMPONENT_TITLE, "createdAt": "2026-11-03T00:00:00Z", "closedAt": None}
    page = lambda n, more: {"search": {"issueCount": 2, "nodes": [issue] * n,
                                       "pageInfo": {"hasNextPage": more, "endCursor": "c" if more else None}}}  # fmt: skip
    monkeypatch.setattr(w, "_graphql", _pages((page(1, True), ""), (page(1, False), "")))
    assert t.gh_issue_dates() == [{"created": "2026-11-03", "closed": ""}] * 2
    monkeypatch.setattr(w, "_graphql", _pages((page(1, True), ""), ({}, "HTTP 502")))
    with pytest.raises(RuntimeError, match="1 of 2"):
        t.gh_issue_dates()
    monkeypatch.setattr(w, "_graphql", _pages((page(1, False), "")))  # the search's own limit
    with pytest.raises(RuntimeError, match="1 of 2"):
        t.gh_issue_dates()


def test_no_week_yet_is_said(tmp_path):
    with pytest.raises(ValueError, match="no week has ended"):
        _trend(_sources([_call("2026-11-24", "Read", "/a")]), since="2026-11-23")


def test_an_index_is_not_scanned_without_the_shells_path(tmp_path, monkeypatch):
    monkeypatch.setattr(t.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="PATH"):
        t.refresh_page({}, tmp_path)


def test_reuse_is_the_share_of_new_files_that_import_another_own_package():
    row = lambda i, path, *names: [f"{WEEK}T10:00:00", f"i{i}", path, 9, list(names)]
    rows = [row(i, f"/w/app/m{i}.py", "os", "mylib") for i in range(3)]
    rows += [row(9, "/w/mylib/mylib/b.py", "mylib"), row(10, "/w/ui/a.ts", "@me/kit", "react")]  # itself; reuse
    rows += [row(20 + i, f"/w/app/n{i}.py", "json") for i in range(5)]
    rows += [row(0, "/w/app/m0.py", "mylib"), row(40, "/w/app/tests/test_a.py", "mylib")]  # repeated; a test
    rows += [row(41, "/private/tmp/x.py", "mylib"), row(42, "/w/notes/y.py", "mylib")]  # not kept
    r = _trend(_sources([_call(WEEK, "Read", "/a")], imports=rows, own=["mylib", "@me/kit"], leave_out=["notes"]))
    assert _points(r, "reuse") == {"2026-11-02": None, "2026-11-09": None, WEEK: 0.4}
    assert "reuse" not in _trend(_sources([_call(WEEK, "Read", "/a")]))["series"]


def test_own_packages_are_names_or_the_lines_of_a_file(tmp_path):
    (tmp_path / "all.pth").write_text("# mine\n/w/i/mylib\n\n/w/t/other\n")
    assert t.own_packages(["@me/kit", str(tmp_path / "all.pth")]) == ["@me/kit", "mylib", "other"]

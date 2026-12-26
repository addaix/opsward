"""opsward weekly: the setup's five numbers and one proposed change (addaix/opsward#80)."""

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from opsward import weekly as w

NOW = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)


def _use(name, cwd="/w/pkg", **args):
    return {"type": "assistant", "cwd": cwd, "message": {"content": [{"type": "tool_use", "name": name, "input": args}]}}


def _home(tmp_path):
    home = tmp_path / ".claude"
    proj = home / "projects" / "-w-pkg"
    proj.mkdir(parents=True)
    records = [
        _use("Skill", skill="fleet-protocol"),
        _use("Write", file_path="/w/pkg/new.py"),
        _use("Read", file_path="/w/other/CLAUDE.md"),
        _use("Edit", file_path="/w/other/mod.py"),
        _use("Edit", file_path="/w/third/mod.py"),
    ]
    (proj / "s1.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\nnot json\n")
    for name in ("fleet-protocol", "unused"):
        (home / "skills" / name).mkdir(parents=True)
        (home / "skills" / name / "SKILL.md").write_text("---\nname: x\n---\n")
    return home


def _claude_md(path: Path) -> bool:
    return path.as_posix() in ("/w/other/CLAUDE.md", "/w/third/CLAUDE.md")


def test_the_five_numbers_and_the_history(tmp_path, monkeypatch):
    monkeypatch.setattr(w.Path, "is_file", lambda self: _claude_md(self) or Path.exists(self))
    events = [
        {"ts": "2026-11-20T10:00:00", "event": "trigger-prompt"},
        {"ts": "2026-11-20T10:05:00", "event": "trigger-fix-commit"},
        {"ts": "2026-11-20T10:06:00", "event": "writeback-seen"},
        {"ts": "2026-09-01T10:00:00", "event": "trigger-prompt"},  # outside the window
    ]
    history = tmp_path / "hist"

    def search(filed, closed):
        return lambda since, until=None, state=None: closed if state else filed

    first = w.weekly(home=str(_home(tmp_path)), search=search(6, 3), events=events, history=history, now=NOW)
    assert first["numbers"] == {
        "search_before_write": 1.0, "skill_use": 0.5, "claude_md_before_edit": 0.5,
        "component_issues": 0.5, "corrections_held": None,
    }  # fmt: skip
    assert first["guards"]["corrections"] == 0.5
    assert first["skill_use"]["never_invoked"] == ["unused"] and first["previous"] is None
    assert (history / "2026-11-22.json").is_file()

    later = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)
    second = w.weekly(home=str(_home(tmp_path / "b")), search=search(10, 2), events=events, history=history, now=later)
    assert second["previous"]["numbers"]["component_issues"] == 0.5
    assert second["proposal"]["key"] == "component_issues"  # fell from 0.5 to 0.2
    page = w.render(second)
    assert "| 4 | Component issues resolved (a week old or more) | 0.2 | 0.5 | higher |" in page and "proposed target condition" in page


def test_a_failing_issue_search_is_reported_not_raised(tmp_path):
    def broken(since):
        raise RuntimeError("gh: not logged in")

    out = w.weekly(home=str(tmp_path), search=broken, events=[], history=tmp_path / "h", save=False, now=NOW)
    assert out["component_issues"]["error"].startswith("gh") and out["numbers"]["component_issues"] is None
    assert "not counted" in w.render(out) and not (tmp_path / "h").exists()
    assert "`component_issues.error`" in w.render(out) and out["component_issues"]["error"] not in w.render(out)


def _skill_sessions():
    loaded_by_read = [_use("Read", file_path="/h/.claude/skills/landing/SKILL.md")]
    by_cat = [_use("Bash", command="cat ~/.claude/skills/catted/SKILL.md")]
    by_tool = [_use("Skill", skill="plugin:tooled")]
    audit = [_use("Read", file_path=f"/h/.claude/skills/audited{i}/SKILL.md") for i in range(3)]
    return [("a", loaded_by_read), ("b", by_cat), ("c", by_tool), ("d", audit)]


def test_a_skill_loaded_only_by_reading_its_skill_md_is_not_never_invoked():
    installed = ["landing", "catted", "tooled", "idle", "audited0"]
    found = w.skill_use(_skill_sessions(), installed=installed, census_threshold=3)
    assert found["never_invoked"] == ["audited0", "idle"]
    assert found["never_by_skill_tool"] == ["audited0", "catted", "idle", "landing"]
    assert found["read"] == {"landing": 1, "catted": 1}
    assert found["invoked"] == {"tooled": 1} and found["census_sessions"] == 1


def test_other_files_in_a_skill_folder_do_not_count_as_loading_it():
    records = [
        _use("Read", file_path="/h/.claude/skills/x/references/SKILL.md.bak"),
        _use("Read", file_path="/h/.claude/skills/x/notes.md"),
        _use("Bash", command="ls ~/.claude/skills/x/SKILL.md"),
    ]
    assert w.skill_use([("s", records)], installed=["x"])["never_invoked"] == ["x"]


def _use(tool, **args):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": tool, "input": args}]}}


def test_skill_use_counts_provider_is_a_seam_and_the_default_is_the_transcript_pass():
    from opsward.weekly import SkillCounts, skill_use

    sessions = [("s1", [_use("Skill", skill="a")])]
    fake = lambda sess: SkillCounts({"b": 3}, {"c": 1}, 2)  # noqa: E731
    assert skill_use(sessions, installed=["a", "b", "c", "d"], counts=fake) == {
        **skill_use(sessions, installed=["a", "b", "c", "d"], counts=fake),
        "invoked": {"b": 3},
        "never_invoked": ["a", "d"],
        "census_sessions": 2,
    }
    assert skill_use(sessions, installed=["a"]) == skill_use(sessions, installed=["a"], counts=None)


def test_astern_provider_agrees_with_the_transcript_pass_on_skill_tool_calls():
    """One synthetic corpus, both providers: the invoked counts match; only reads differ."""
    from opsward.weekly import astern_counts, skill_use, transcript_counts

    corpus = [
        ("s1", [_use("Skill", skill="plug:a"), _use("Skill", skill="a"), _use("Skill", skill="b")]),
        ("s2", [_use("Read", file_path="/h/skills/c/SKILL.md")]),
        ("s3", [_use("Skill", skill="z")]),  # outside the window: no finding is looked up for it
    ]

    class Store:
        findings = {
            "tooling/s1": [{"evidence": {"skills": {"plug:a": 1, "a": 1, "b": 1}}}],
            "tooling/s2": [{"evidence": {"skills": {}}}],
            "tooling/other": [{"evidence": {"skills": {"zz": 9}}}],
        }

    window = corpus[:2]
    mine, theirs = transcript_counts(window), astern_counts(Store())(window)
    assert dict(mine.invoked) == dict(theirs.invoked) == {"a": 2, "b": 1}
    assert dict(mine.read) == {"c": 1} and dict(theirs.read) == {}  # the known difference
    installed = ["a", "b", "c"]
    assert skill_use(window, installed=installed)["never_invoked"] == []
    assert skill_use(window, installed=installed, counts=astern_counts(Store()))["never_invoked"] == ["c"]


def test_astern_provider_only_imports_astern_when_it_needs_a_store(tmp_path):
    from opsward.weekly import astern_counts

    assert astern_counts(type("S", (), {"findings": {}})())([("s", [])]).invoked == {}


# --------------------------------------------------------------------------- each number's guard (opsward#95)


def test_every_number_has_exactly_one_guard_and_a_value_slot():
    assert [g.number for g in w.GUARDS] == [n.key for n in w.NUMBERS]
    assert set(w.guard_values({})) == {g.key for g in w.GUARDS}


def test_corrections_recurred_counts_folders_where_a_correction_was_prompted_again():
    ev = [
        {"ts": "2026-11-05T10:00:00", "event": "writeback-seen", "cwd": "/a"},
        {"ts": "2026-11-10T10:00:00", "event": "trigger-prompt", "cwd": "/a"},
        {"ts": "2026-11-05T10:00:00", "event": "writeback-seen", "cwd": "/b"},
        {"ts": "2026-11-04T10:00:00", "event": "trigger-prompt", "cwd": "/b"},  # before: not a recurrence
        {"ts": "2026-11-05T10:00:00", "event": "writeback-seen", "cwd": "/c"},
        {"ts": "2026-11-12T10:00:00", "event": "trigger-fix-commit", "cwd": "/c"},  # routine: not counted
        {"ts": "2026-11-20T10:00:00", "event": "writeback-seen", "cwd": "/new"},  # too recent to judge
        {"ts": "2026-09-01T10:00:00", "event": "writeback-seen", "cwd": "/old"},  # outside the window
    ]
    out = w.corrections_recurred(ev, days=30, now=NOW.replace(tzinfo=None))
    assert out == {"folders_with_writeback": 3, "recurred": 1, "ratio": 0.333}
    assert w.corrections_recurred([], days=30, now=NOW)["ratio"] is None


def test_corrections_count_only_triggers_a_write_back_can_resolve():
    ev = [
        {"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "strength": "strong"},
        {"ts": "2026-11-20T10:01:00", "event": "trigger-prompt", "strength": "weak"},  # never arms the stop
        {"ts": "2026-11-20T10:02:00", "event": "trigger-prompt", "strength": "weak"},
        {"ts": "2026-11-20T10:03:00", "event": "trigger-prompt"},  # logged before the hook rated strength: counted
        {"ts": "2026-11-20T10:04:00", "event": "trigger-fix-commit"},
        {"ts": "2026-11-20T10:05:00", "event": "writeback-seen"},
        {"ts": "2026-11-20T10:06:00", "event": "writeback-seen"},
        {"ts": "2026-09-01T10:00:00", "event": "trigger-prompt", "strength": "weak"},  # outside the window
    ]
    out = w.corrections(ev, days=7, now=NOW)
    assert out == {
        "triggers": 3, "writebacks": 2, "stop_blocks": 0, "weak": 2, "unknown_strength": 0, "unrated": 1,
        "surplus": 0, "basis": "mixed", "ratio": 0.667,
    }  # fmt: skip
    rated = [e for e in ev if e.get("event") != "trigger-prompt" or "strength" in e]
    assert w.corrections(rated, days=7, now=NOW)["basis"] == "resolvable"


def test_odd_strengths_are_not_counted_and_surplus_write_backs_are_said():
    """An allow-list: only ``strong`` (or no strength at all) is a trigger (#126)."""
    ev = [
        {"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "strength": None},
        {"ts": "2026-11-20T10:01:00", "event": "trigger-prompt", "strength": "WEAK"},
        {"ts": "2026-11-20T10:01:30", "event": "trigger-prompt", "strength": "medium"},
        {"ts": "2026-11-20T10:01:40", "event": "trigger-prompt", "strength": " weak"},
        {"ts": "2026-11-20T10:01:50", "event": "trigger-prompt", "strength": ""},
        {"ts": "2026-11-20T10:01:55", "event": "trigger-prompt", "strength": "strong"},
        {"ts": "2026-11-20T10:02:00", "event": "writeback-seen"},
        {"ts": "2026-11-20T10:03:00", "event": "writeback-seen"},
    ]
    out = w.corrections(ev, days=7, now=NOW)
    assert (out["triggers"], out["unknown_strength"], out["unrated"], out["weak"]) == (1, 5, 0, 0)
    assert (out["surplus"], out["ratio"], out["basis"]) == (1, 1.0, "resolvable")


def test_a_mixed_basis_ratio_is_compared_with_no_other_week(tmp_path, monkeypatch):
    """The issue's example: 10 unrated + 2 write-backs stored 0.2; a later clean week must not read as better or worse (#126)."""
    monkeypatch.setattr(w.Path, "is_file", lambda self: _claude_md(self) or Path.exists(self))
    history = tmp_path / "hist"
    history.mkdir()
    unrated = [{"ts": f"2026-11-1{i % 9}T10:00:00", "event": "trigger-prompt"} for i in range(10)]
    early = unrated + [{"ts": "2026-11-18T11:00:00", "event": "writeback-seen"}] * 2
    first = w.weekly(home=str(_home(tmp_path)), search=lambda since: 6, events=early, history=history, now=NOW)
    assert (first["corrections"]["basis"], first["corrections"]["ratio"]) == ("mixed", 0.2)
    later = [{"ts": "2026-11-26T10:00:00", "event": "trigger-prompt", "strength": "strong"}] * 4 + [
        {"ts": "2026-11-26T10:00:00", "event": "trigger-prompt", "strength": "weak"}] * 6 + [
        {"ts": "2026-11-26T11:00:00", "event": "writeback-seen"}]  # fmt: skip
    again = w.weekly(home=str(_home(tmp_path / "b")), search=lambda since: 6, events=later, history=history,
                     now=NOW + timedelta(days=7), days=6)  # fmt: skip
    assert again["corrections"]["basis"] == "resolvable"
    assert "corrections" not in again["previous"]["numbers"]
    assert again["corrections"]["compared"] is False
    assert "Last week's ratio was counted on another basis" in w.render(again)
    # and a mixed window this week is not compared with a clean one before it
    clean = {"corrections": {"basis": "resolvable"}, "numbers": {"corrections": 0.5, "x": 1}}
    assert w.comparable(clean, {"corrections": {"basis": "mixed"}})["numbers"] == {"x": 1}
    assert w.comparable(clean, {"corrections": {"basis": "resolvable"}}) is clean
    # a record #121 labelled resolvable while it held unrated prompts is mixed all the same
    mislabelled = {"corrections": {"basis": "resolvable", "unrated": 3}, "numbers": {"corrections": 0.5}}
    assert w.comparable(mislabelled)["numbers"] == {}


def test_the_page_says_what_the_ratio_left_out():
    ev = [
        {"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "strength": "weak"},
        {"ts": "2026-11-20T10:01:00", "event": "trigger-prompt"},
    ]
    result = {"window_days": 7, "sessions": 1, "numbers": {}, "proposal": {"text": "x"},
              "search_before_write": {}, "skill_use": {"never_invoked": [], "installed": 0},
              "component_issues": {}, "corrections": w.corrections(ev, days=7, now=NOW)}  # fmt: skip
    line = next(x for x in w.render(result).splitlines() if x.startswith("Corrections:"))
    assert line == (
        "Corrections: 1 triggers, 0 written back, 0 stop blocks (weak prompts, not counted: 1;"
        " prompts logged before the hook rated strength, counted: 1)."
        " Unrated prompts may include weak ones, so this ratio is approximate (it can only read low)"
        " and is compared with no other week's."
    )
    odd = w.corrections([{"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "strength": "medium"}], days=7, now=NOW)
    result["corrections"] = odd
    assert "a strength the hook does not write, not counted: 1)." in w.render(result)
    ev += [{"ts": "2026-11-20T10:02:00", "event": "writeback-seen"}] * 2
    result["corrections"] = w.corrections(ev, days=7, now=NOW)
    assert "; write-backs beyond the triggers: 1)." in w.render(result)
    result["corrections"] = w.corrections([], days=7, now=NOW)
    assert "Corrections: 0 triggers, 0 written back, 0 stop blocks." in w.render(result)


def test_a_past_ratio_counted_on_another_basis_is_not_compared(tmp_path, monkeypatch):
    monkeypatch.setattr(w.Path, "is_file", lambda self: _claude_md(self) or Path.exists(self))
    history = tmp_path / "hist"
    history.mkdir()
    old = {"at": "2026-11-15", "numbers": {"corrections": 0.25, "claude_md_before_edit": 1.0}, "corrections": {"ratio": 0.25}}
    (history / "2026-11-15.json").write_text(json.dumps(old))
    events = [{"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "strength": "strong"},
              {"ts": "2026-11-20T10:01:00", "event": "writeback-seen"}]  # fmt: skip
    r = w.weekly(home=str(_home(tmp_path)), search=lambda since: 6, events=events, history=history, now=NOW)
    assert "corrections" not in r["previous"]["numbers"] and r["previous"]["numbers"]["claude_md_before_edit"] == 1.0
    assert w.comparable({"guards": {"corrections_recurred": 0.5, "x": 1}})["guards"] == {"x": 1}
    assert w.comparable({"corrections": 0.25, "numbers": {"corrections": 0.25}})["numbers"] == {}  # not a dict: another basis
    again = w.weekly(home=str(_home(tmp_path / "b")), search=lambda since: 6, events=events, history=history,
                     now=NOW + timedelta(days=7))  # fmt: skip
    assert again["previous"]["guards"]["corrections"] == 1.0  # same basis: compared


def _event(ts, kind, cwd, **more):
    return {"ts": ts, "event": kind, "cwd": cwd, **more}


def _held_events():
    """/again is corrected again after its write-back, /held is not, /brief only gets a task."""
    done = [_event("2026-11-05T10:00:00", "writeback-seen", f"/{d}", session=d) for d in ("again", "held", "brief")]
    return done + [
        _event("2026-11-12T10:00:00", "trigger-prompt", "/again", strength="strong", session="s1"),
        _event("2026-11-12T11:00:00", "trigger-prompt", "/again", strength="strong", session="s1"),
        _event("2026-11-04T10:00:00", "trigger-prompt", "/held", strength="strong", session="s2"),
        _event("2026-11-12T11:00:01", "trigger-prompt", "/brief", strength="strong", session="s3"),
    ]


def test_corrections_held_is_the_share_of_folders_not_corrected_again():
    out = w.corrections_held(_held_events(), days=30, now=NOW)
    assert (out["folders_with_writeback"], out["corrected_again"], out["ratio"]) == (3, 2, 0.333)
    assert w.corrections_held([], days=30, now=NOW)["ratio"] is None


def test_a_prompt_that_opens_its_session_is_a_task_not_a_correction_again():
    # the log says local time without its zone, an hour ahead here; s1's second prompt still counts
    opened = {"s1": "2026-11-12T09:00:00.400Z", "s3": "2026-11-12T10:00:00.900Z"}
    out = w.corrections_held(_held_events(), days=30, now=NOW, opened=opened)
    assert (out["corrected_again"], out["opening_prompts"], out["ratio"]) == (1, 2, 0.667)
    later = w.corrections_held(_held_events(), days=30, now=NOW, opened={"s3": "2026-11-12T09:20:00Z"})
    assert later["opening_prompts"] == 0  # that session had begun before: the prompt is not its first


@pytest.mark.parametrize("apart, same", [
    ({"seconds": 5}, True), ({"seconds": 7}, False), ({"hours": 5, "minutes": 45}, True), ({"hours": -10}, True),
    ({"minutes": 7}, False), ({"hours": 20}, False),
])  # fmt: skip
def test_the_same_moment_in_a_log_without_a_time_zone(apart, same):
    at = datetime(2026, 11, 12, 10)
    assert w._same_moment((at + timedelta(**apart)).isoformat(), f"{at.isoformat()}Z") is same


def test_only_the_openings_that_would_have_counted_are_said():
    ev = _held_events() + [
        _event("2026-11-12T11:00:00", "trigger-prompt", "/nothing-written-back", strength="strong", session="s8"),
        _event("2026-11-12T11:00:00", "trigger-prompt", "/held", strength="weak", session="s9"),
    ]
    opened = dict.fromkeys(("s3", "s8", "s9"), "2026-11-12T11:00:00Z")
    assert w.corrections_held(ev, days=30, now=NOW, opened=opened)["opening_prompts"] == 1


def test_unrated_prompts_are_said_apart_from_the_certain_ones():
    ev = _held_events() + [_event("2026-11-13T10:00:00", "trigger-prompt", "/held", session="s4")]
    out = w.corrections_held(ev, days=30, now=NOW)
    assert (out["corrected_again"], out["again_for_certain"]) == (3, 2)


def test_the_weekly_look_reads_when_each_session_opened(tmp_path):
    proj = tmp_path / "home" / "projects" / "-brief"
    proj.mkdir(parents=True)
    # neither what the harness adds, nor a bare command, nor a tool's result opens a session
    early = {"type": "user", "entrypoint": "cli", "timestamp": "2026-11-12T09:58:00Z"}
    hook = {**early, "isMeta": True, "message": {"content": "PRIVATE"}}
    clear = {**early, "message": {"content": "<command-name>/clear</command-name><command-args></command-args>"}}
    result = {**early, "message": {"content": [{"type": "tool_result", "content": "PRIVATE"}]}}
    brief = {"type": "user", "timestamp": "2026-11-12T10:00:00Z", "message": {"content": "PRIVATE brief"}}
    (proj / "s3.jsonl").write_text("\n".join(map(json.dumps, [hook, clear, result, brief, _use("Read", file_path="/a")])))
    ((_, records),) = w.transcripts(tmp_path / "home", days=9999)
    assert "PRIVATE" not in json.dumps(records) and w.opened_at([("s3", records)]) == {"s3": brief["timestamp"]}
    r = w.weekly(home=str(tmp_path / "home"), days=9999, search=lambda **_: 0, events=_held_events(), save=False,
                 history=tmp_path / "none", now=NOW)  # fmt: skip
    assert r["corrections_held"]["opening_prompts"] == 1 and r["numbers"]["corrections_held"] == 0.667
    assert "corrections" not in r["numbers"] and r["guards"]["corrections"] == 0.75
    page = w.render(r)
    assert "Corrected again: 1 of the 3 folders" in page and "opened a session, left out: 1." in page
    r["corrections_held"]["again_for_certain"] = 0
    assert "(1 only by unrated prompts, which may be weak)" in w.render(r)


def test_a_stored_run_of_the_old_number_is_not_compared_with_the_new_one(tmp_path):
    history = tmp_path / "hist"
    history.mkdir()
    old = {"at": "2026-11-15", "numbers": {"corrections": 0.9}, "corrections": {"ratio": 0.9, "basis": "resolvable"}}
    (history / "2026-11-15.json").write_text(json.dumps(old))
    r = w.weekly(home=str(tmp_path), search=lambda **_: 0, events=_held_events(), history=history, now=NOW)
    line = next(x for x in w.render(r).splitlines() if x.startswith("| 5 |"))
    assert "| 0.333 |  |" in line  # nothing under "last time", though the old share was 0.9
    assert "no value to compare" in r["proposal"]["text"]
    mixed = {"numbers": {"corrections_held": 0.9}, "corrections": {"basis": "mixed"}}
    assert w.comparable(mixed)["numbers"] == {}


def test_a_weak_prompt_after_a_write_back_is_not_a_recurrence():
    ev = [
        {"ts": "2026-11-05T10:00:00", "event": "writeback-seen", "cwd": "/a"},
        {"ts": "2026-11-10T10:00:00", "event": "trigger-prompt", "strength": "weak", "cwd": "/a"},
        {"ts": "2026-11-05T10:00:00", "event": "writeback-seen", "cwd": "/b"},
        {"ts": "2026-11-10T10:00:00", "event": "trigger-prompt", "strength": "strong", "cwd": "/b"},
    ]
    assert w.corrections_recurred(ev, days=30, now=NOW.replace(tzinfo=None))["recurred"] == 1


def test_component_issues_acted_on_looks_at_issues_a_week_old_and_asks_for_closed_ones():
    asked = []

    def search(**kw):
        asked.append((kw.get("state"), kw.get("until")))
        return 4 if kw.get("state") == "closed" else 8

    out = w.component_issues_acted_on(days=30, now=NOW, search=search)
    assert out == {"filed": 8, "closed": 4, "ratio": 0.5}
    assert asked == [(None, "2026-11-15"), ("closed", "2026-11-15")]


def test_a_search_seam_that_cannot_count_closed_issues_is_said_so_not_hidden(tmp_path, monkeypatch):
    monkeypatch.setattr(w.Path, "is_file", lambda self: _claude_md(self) or Path.exists(self))
    r = w.weekly(home=str(_home(tmp_path)), search=lambda since: 3, events=[], history=tmp_path / "h", now=NOW)
    assert "takes no state" in r["component_issues_acted_on"]["error"]


def test_local_only_share_excludes_the_fleet_searches():
    sbw = {"new_source_files": 4, "searched_first": 4, "local_first": 4}  # every search was a fleet search
    assert w.guard_values({"search_before_write": sbw})["local_only_share"] == 0.0
    sbw = {"new_source_files": 4, "searched_first": 1, "local_first": 4}
    assert w.guard_values({"search_before_write": sbw})["local_only_share"] == 0.75


def test_installed_skills_change_is_only_compared_over_the_same_homes():
    r = {"homes": ["/a"], "skill_use": {"installed": 5}}
    assert w.guard_values(r, {"homes": ["/a"], "skill_use": {"installed": 8}})["skills_installed_change"] == -3
    assert w.guard_values(r, {"homes": ["/b"], "skill_use": {"installed": 8}})["skills_installed_change"] is None


def test_the_guards_are_in_the_result_the_page_and_the_history(tmp_path, monkeypatch):
    monkeypatch.setattr(w.Path, "is_file", lambda self: _claude_md(self) or Path.exists(self))
    events = [
        {"ts": "2026-11-01T10:00:00", "event": "trigger-prompt", "cwd": "/a"},
        {"ts": "2026-11-01T10:06:00", "event": "writeback-seen", "cwd": "/a"},
    ]
    history = tmp_path / "hist"

    def search(since, until=None, state=None):
        return 2 if state == "closed" else 4

    r = w.weekly(home=str(_home(tmp_path)), search=search, events=events, history=history, now=NOW)
    assert r["numbers"]["component_issues"] == 0.5 and r["guards"]["component_issues_per_week"] == 0.93
    assert r["guards"]["corrections"] == 1.0
    page = w.render(r)
    assert "Caught by" in page and "Gamed by" in page
    saved = json.loads((history / "2026-11-22.json").read_text())
    assert saved["guards"] == r["guards"]


# --- components reused (#119) ------------------------------------------------------------------------------------


def _timed(ts, name, **args):
    return {**_use(name, **args), "timestamp": ts}


CLOSED = [
    {"url": "u/1", "closed_at": "2026-11-05T12:00:00Z", "added": ["src/pkg/tool.py", "tests/test_tool.py"]},
    {"url": "u/2", "closed_at": "2026-11-05T12:00:00Z", "added": ["skills/use-it/SKILL.md"]},
    {"url": "u/3", "closed_at": "2026-11-05T12:00:00Z", "added": ["scripts/thing.py"]},
    {"url": "u/4", "closed_at": "2026-11-05T12:00:00Z", "added": None},  # closed by a commit
    {"url": "u/5", "closed_at": "2026-11-05T12:00:00Z", "added": ["lib/src/fill.ts"]},  # nothing a command names
    {"url": "u/6", "closed_at": "2026-11-05T12:00:00Z", "added": ["other/lib_only.py"]},  # a module no command shows
]


def test_a_component_counts_as_reused_when_a_later_call_imports_runs_or_loads_it():
    sessions = [
        ("before", [_timed("2026-11-04T10:00:00Z", "Bash", command="python -m pkg.tool")]),  # before the close
        ("long-lived", [_timed("2026-11-01T10:00:00Z", "Bash", command="ls"),  # started before, used after
                        _timed("2026-11-06T10:00:00Z", "Bash", command="cd /w && python -c 'from pkg import tool'")]),
        ("skill", [_timed("2026-11-07T10:00:00Z", "Read", file_path="/h/.claude/skills/use-it/SKILL.md")]),
        ("read-only", [_timed("2026-11-07T10:00:00Z", "Bash", command="cat scripts/thing.py"),
                       _timed("2026-11-07T10:01:00Z", "Bash", command='rg "import other.lib_only" .'),
                       _timed("2026-11-07T10:02:00Z", "Read", file_path="/w/scripts/thing.py")]),
        ("no-time", [_use("Bash", command="python scripts/thing.py")]),
    ]  # fmt: skip
    asked = []

    def closed(**kw):
        asked.append(kw)
        return CLOSED

    out = w.components_reused(days=30, now=NOW, sessions=sessions, closed=closed)
    assert asked == [{"since": "2026-10-23", "until": "2026-11-15"}]  # closed 7 to 30 days ago
    assert {c["url"]: c["reused"] for c in out["components"]} == {"u/1": True, "u/2": True, "u/3": False}
    assert (out["closed_completed"], out["traceable"], out["reused"], out["cannot_tell"]) == (6, 3, 2, 3)
    assert out["ratio"] is None and out["traced_share"] == 0.5  # 3 of the 6: too few for a ratio
    enough = w.components_reused(days=30, now=NOW, sessions=sessions, closed=closed, min_traceable=3)
    assert abs(enough["ratio"] - 2 / 3) < 0.01
    assert out["untraced"] == ["u/4", "u/5", "u/6"] and out["components"][0]["days_since_close"] == 17
    assert "truncated" not in out
    listed = w.Listed(CLOSED)
    listed.truncated = True
    assert w.components_reused(days=30, now=NOW, sessions=[], closed=lambda **kw: listed)["truncated"] is True


def test_the_handles_of_a_component():
    h = w.component_handles(["crowsnest/pace.py", "scripts/run.sh", "tools/x.mjs", "pkg/_private.py",
                             "agent_trash/put.py", "newpkg/__init__.py", "packages/foo/foo/bar.py", "solo.py",
                             ".claude/hooks/hook.py", "app/util.ts"])  # fmt: skip
    hit = lambda cmd: w._used_after(h, w._calls([_timed("2026-12-01T00:00:00Z", "Bash", command=cmd)]), NOW - timedelta(days=30))  # noqa: E731
    for cmd in ("crowsnest pace --week", "python -m crowsnest pace", "cd /w; crowsnest pace", "uv run crowsnest pace",
                "bash scripts/run.sh", "./scripts/run.sh", "cd scripts && bash run.sh", "node /abs/tools/x.mjs --x",
                "import pkg._private", "agent-trash put x", "python -c 'import newpkg'", "python -m newpkg",
                "python -c 'from foo.bar import y'", "python -c 'import solo'",
                "python - <<'X'\nfrom crowsnest import (\n    other,\n    pace,\n)\nX"):
        assert hit(cmd), cmd
    for cmd in ("crowsnest paced", "cat scripts/run.sh", "pkg private", "grep crowsnest/pace.py",
                "from crowsnest.pace_old import x", 'git commit -m "fix crowsnest pace output"',
                'gh issue create --title "replace crowsnest pace"', 'rg -n "from crowsnest.pace import" .',
                "python -c 'from crowsnest import x as pace'", "python .claude/hooks/hook.py", "tsx app/util.ts"):
        assert not hit(cmd), cmd
    assert w.component_handles(["tests/test_x.py", "src/__tests__/a.test.ts", "README.md"]) == {
        "commands": [], "imports": [], "skills": [], "words": []}


def test_the_look_counts_reuse_only_from_a_source_it_was_given(tmp_path, monkeypatch):
    monkeypatch.setattr(w.Path, "is_file", lambda self: _claude_md(self) or Path.exists(self))
    called = []
    monkeypatch.setattr(w, "gh_closed_components", lambda **kw: called.append(kw) or [])
    r = w.weekly(home=str(_home(tmp_path)), search=lambda since: 3, events=[], history=tmp_path / "h", now=NOW)
    assert "no source" in r["components_reused"]["error"] and not called  # gh is never asked behind the caller's back
    assert "Components reused: not counted" in w.render(r)

    def closed(**kw):
        return CLOSED[2:3]

    r = w.weekly(home=str(_home(tmp_path / "b")), search=lambda since: 3, closed_components=closed, events=[],
                 history=tmp_path / "h2", now=NOW)
    assert r["components_reused"]["traceable"] == 1
    assert "Components reused: of 1 component issues closed as completed between 2026-10-23 and 2026-11-15" in w.render(r)


def _reuse_on_page(tmp_path, monkeypatch, components):
    """What the look counts of these components, and the page's one line on it."""
    monkeypatch.setattr(w.Path, "is_file", lambda self: _claude_md(self) or Path.exists(self))
    r = w.weekly(home=str(_home(tmp_path)), search=lambda since: 3, closed_components=lambda **kw: components,
                 events=[], history=tmp_path / "h", now=NOW)
    (line,) = [x for x in w.render(r).splitlines() if x.startswith("Components reused")]
    return r["components_reused"], line


def test_the_page_says_for_how_many_components_a_later_use_could_be_checked(tmp_path, monkeypatch):
    out, line = _reuse_on_page(tmp_path, monkeypatch, CLOSED)
    assert out["ratio"] is None and out["traced_share"] == 0.333  # no call shows the module u/1 in use
    assert "of 6 component issues" in line and "could be checked for 2, and 0 of these 2 were used" in line
    assert "(no ratio under 5 of them)" in line and " 4 cannot be told" in line
    assert out["untraced"] == ["u/1", "u/4", "u/5", "u/6"] and "components_reused.untraced" in line


def test_the_page_gives_the_reuse_ratio_once_there_are_enough_cases(tmp_path, monkeypatch):
    enough = [{**CLOSED[2], "url": f"u/{n}"} for n in range(w.MIN_TRACEABLE)]
    out, line = _reuse_on_page(tmp_path, monkeypatch, enough)
    assert (out["ratio"], out["traced_share"], out["untraced"]) == (0.0, 1.0, [])
    assert "0 of these 5 were used" in line and "(a ratio of 0)" in line
    assert "cannot be told" not in line and "cut short" not in line


@pytest.mark.parametrize("n_seen", [0, 5])
def test_the_page_says_when_the_ratio_can_read_high_and_when_the_list_was_cut(tmp_path, monkeypatch, n_seen):
    listed = w.Listed([{**CLOSED[2], "url": f"u/{n}"} for n in range(n_seen)] + CLOSED[5:] * bool(n_seen))
    listed.truncated = True
    _, line = _reuse_on_page(tmp_path, monkeypatch, listed)
    assert line.endswith("some issues or files were not read.")
    assert ("a ratio of 0, which can read high" in line and "1 cannot be told" in line) is bool(n_seen)


@pytest.mark.parametrize("components, said", [
    ([], "no component issue was closed as completed between 2026-10-23 and 2026-11-15."),
    (CLOSED[3:], "a later use could be checked for none, so their reuse is not known. 3 cannot be told"),
])  # fmt: skip
def test_nothing_to_check_does_not_read_as_no_reuse(tmp_path, monkeypatch, components, said):
    _, line = _reuse_on_page(tmp_path, monkeypatch, components)
    assert said in line and "ratio" not in line and "were used" not in line


def test_the_least_number_of_cases_for_a_reuse_ratio_can_be_set():
    look = lambda n, closed: w.components_reused(  # noqa: E731
        days=30, now=NOW, sessions=[], closed=lambda **kw: closed, min_traceable=n)["ratio"]
    assert (look(2, CLOSED), look(3, CLOSED), look(0, [])) == (0.0, None, None)


def test_a_failing_closed_components_source_is_said_so(tmp_path, monkeypatch):
    monkeypatch.setattr(w.Path, "is_file", lambda self: _claude_md(self) or Path.exists(self))

    def broken(**kw):
        raise RuntimeError("gh api graphql failed: rate limited")

    r = w.weekly(home=str(_home(tmp_path)), search=lambda since: 3, closed_components=broken, events=[],
                 history=tmp_path / "h", now=NOW)
    assert r["components_reused"] == {"error": "gh api graphql failed: rate limited"}
    assert "Components reused: not counted; " in w.render(r) and "`components_reused.error`" in w.render(r)
    assert "rate limited" not in w.render(r)


def test_gh_closed_components_reads_the_closing_pull_requests_added_files(monkeypatch):
    payload = {"data": {"search": {"nodes": [
        {"url": "u/1", "title": "Component: x", "closedAt": "2026-11-05T12:00:00Z", "timelineItems": {"nodes": [
            {"closer": {"__typename": "PullRequest", "files": {"nodes": [
                {"path": "pkg/x.py", "changeType": "ADDED"}, {"path": "pkg/y.py", "changeType": "MODIFIED"}]}}}]}},
        {"url": "u/2", "title": "Component: y", "closedAt": "2026-11-05T12:00:00Z", "timelineItems": {"nodes": [
            {"closer": {"__typename": "Commit"}}]}},
        {"url": "u/3", "title": "Not one", "closedAt": "2026-11-05T12:00:00Z", "timelineItems": {"nodes": []}},
        {},
    ]}}}  # fmt: skip
    seen = []

    class Done:
        returncode, stdout, stderr = 0, json.dumps(payload), ""

    monkeypatch.setattr(w.subprocess, "run", lambda argv, **kw: seen.append(argv) or Done())
    out = w.gh_closed_components(since="2026-10-23", until="2026-11-15")
    assert out == [{"url": "u/1", "closed_at": "2026-11-05T12:00:00Z", "added": ["pkg/x.py"]},
                   {"url": "u/2", "closed_at": "2026-11-05T12:00:00Z", "added": None}]
    assert any("reason:completed closed:2026-10-23..2026-11-15" in a for a in seen[0])
    assert out.truncated is False


@pytest.mark.parametrize("code,stdout,expect", [
    (0, '{"data": null}', []),
    (1, '{"data": {"search": {"issueCount": 3, "nodes": [{"url": "u", "title": "Component: a", "closedAt": "x"}]}}, '
        '"errors": [{"message": "no access"}]}', ["u"]),
])  # fmt: skip
def test_gh_closed_components_keeps_a_partial_answer_and_survives_an_empty_one(monkeypatch, code, stdout, expect):
    class Done:
        returncode, stderr = code, "partial"

    Done.stdout = stdout
    monkeypatch.setattr(w.subprocess, "run", lambda argv, **kw: Done())
    out = w.gh_closed_components(since="a", until="b")
    assert [c["url"] for c in out] == expect
    assert out.truncated is bool(expect)  # 3 issues, 1 came back


def test_gh_closed_components_raises_when_nothing_came_back(monkeypatch):
    class Done:
        returncode, stdout, stderr = 1, "", "HTTP 502"

    monkeypatch.setattr(w.subprocess, "run", lambda argv, **kw: Done())
    with pytest.raises(RuntimeError, match="502"):
        w.gh_closed_components(since="a", until="b")


def test_written_text_is_not_a_use_but_code_given_to_python_is():
    h = w.component_handles(["src/pkg/tool.py", "scripts/run.sh"])
    hit = lambda cmd, cwd="/w/pkg": w._used_after(  # noqa: E731
        h, w._calls([{**_timed("2026-12-01T00:00:00Z", "Bash", command=cmd), "cwd": cwd}]), NOW - timedelta(days=30))
    for cmd in ('rg -n "import x|from pkg import tool" .', 'echo "done; python -m pkg.tool next"',
                "git commit -m \"$(cat <<'EOF'\nUse python -m pkg.tool now.\nEOF\n)\"",
                "gh pr create --body \"$(cat <<'EOF'\n- bash scripts/run.sh\nEOF\n)\"",
                "cat > README.md <<'EOF'\nfrom pkg import tool\nEOF",
                "cd /root/other && bash run.sh", "/opt/elsewhere/run.sh", "gh-tools pr"):
        assert not hit(cmd), cmd
    for cmd in ("python - <<'EOF'\nfrom pkg import tool\nEOF", "python -c \"from pkg.tool import f\"",
                "scripts/run.sh --go", "timeout 60 bash scripts/run.sh", "sudo bash scripts/run.sh",
                "(cd scripts; ./run.sh)", "source scripts/run.sh", "~/proj/scripts/run.sh",
                "nohup python -m pkg.tool &"):
        assert hit(cmd), cmd
    assert hit("bash run.sh", cwd="/w/pkg/scripts")  # a bare name, from a call made in its folder


def test_a_module_under_a_tools_or_bin_package_is_a_module_and_a_skill_under_claude_counts():
    for path in ("src/pkg/tools/fetch.py", "pkg/scripts/__init__.py", "pkg/bin/cli.py"):
        h = w.component_handles([path])
        assert not h["commands"] and h["imports"], path
    assert w.component_handles([".claude/skills/foo/SKILL.md"])["skills"] == ["foo"]
    assert w.component_handles([".claude/hooks/x.py"]) == {"commands": [], "imports": [], "skills": [], "words": []}


def test_a_mixed_component_unseen_cannot_be_told_and_the_building_session_is_not_a_reuse():
    closed = [
        {"url": "https://github.com/o/pkg/issues/1", "closed_at": "2026-11-05T12:00:00Z",
         "added": ["src/pkg/core.py", "docker/entrypoint.sh"]},  # a module and a script, neither seen
        {"url": "https://github.com/o/pkg/issues/2", "closed_at": "2026-11-05T12:00:00Z",
         "added": ["scripts/release.sh"]},  # used only by the session that built it
    ]  # fmt: skip
    builder = [{**_timed("2026-11-05T10:00:00Z", "Edit", file_path="/w/pkg/scripts/release.sh"), "cwd": "/w/pkg"},
               {**_timed("2026-11-05T13:00:00Z", "Bash", command="bash scripts/release.sh"), "cwd": "/w/pkg"}]
    out = w.components_reused(days=30, now=NOW, sessions=[("builder", builder)], closed=lambda **kw: closed)
    assert (out["cannot_tell"], out["traceable"], out["reused"]) == (1, 1, 0)
    later = [{**_timed("2026-11-09T10:00:00Z", "Bash", command="bash scripts/release.sh"), "cwd": "/w/pkg"}]
    out = w.components_reused(days=30, now=NOW, sessions=[("builder", builder), ("later", later)],
                              closed=lambda **kw: closed)
    assert out["reused"] == 1  # a later session in the same repository is a reuse


def test_a_script_counts_only_from_its_own_repository_and_the_builder_is_who_wrote_it():
    closed = [{"url": "https://github.com/o/pkg/issues/1", "closed_at": "2026-11-05T12:00:00Z",
               "added": ["scripts/release.sh", "skills/ship/SKILL.md"]}]

    def session(cwd, command, ts="2026-11-09T10:00:00Z"):
        return [{**_timed(ts, "Bash", command=command), "cwd": cwd}]

    def reused(*sessions):
        out = w.components_reused(days=30, now=NOW, sessions=list(enumerate(sessions)), closed=lambda **kw: closed)
        return out["reused"]

    assert reused(session("/w/other", "bash scripts/release.sh")) == 0  # another repository's script of that name
    assert reused(session("/w/other/scripts", "./release.sh")) == 0
    assert reused(session("/w/pkg", "bash scripts/release.sh")) == 1
    assert reused(session("/w", "bash pkg/scripts/release.sh")) == 1  # named through the repository
    builder = [{**_timed("2026-11-05T10:00:00Z", "Write", file_path="/root/worktrees/o/pkg-feat/scripts/release.sh"),
                "cwd": "/root/worktrees/o/pkg-feat"},
               *session("/root/worktrees/o/pkg-feat", "bash scripts/release.sh", ts="2026-11-05T13:00:00Z")]
    assert reused(builder) == 0  # its own run after the merge, from a worktree: not a reuse
    lookout = [{**_timed("2026-11-01T10:00:00Z", "Bash", command="ls"), "cwd": "/root/py/proj"},
               {**_timed("2026-11-09T10:00:00Z", "Skill", skill="ship"), "cwd": "/root/py/proj"}]
    assert reused(lookout) == 1  # a long-lived session that wrote nothing of it
    assert reused([{**_timed("2026-11-09T10:00:00Z", "Skill", skill="otherplugin:ship"), "cwd": "/w"}]) == 0
    assert reused([{**_timed("2026-11-09T10:00:00Z", "Skill", skill="pkg:ship"), "cwd": "/w"}]) == 1


def test_a_run_from_a_worktree_or_after_cd_counts_and_a_readme_does_not_make_a_builder():
    closed = [{"url": "https://github.com/o/pkg/issues/1", "closed_at": "2026-11-05T12:00:00Z",
               "added": ["scripts/release.sh", "README.md"]}]

    def reused(*sessions):
        out = w.components_reused(days=30, now=NOW, sessions=list(enumerate(sessions)), closed=lambda **kw: closed)
        return out["reused"]

    def call(cwd, command, ts="2026-11-09T10:00:00Z"):
        return {**_timed(ts, "Bash", command=command), "cwd": cwd}

    assert reused([call("/root/worktrees/o/pkg-wt", "bash scripts/release.sh")]) == 1
    assert reused([call("/w/other", "cd /w/pkg && bash scripts/release.sh")]) == 1
    assert reused([call("/w/other", "bash /w/other-pkg/scripts/release.sh")]) == 0
    assert reused([call("/w/other", "cp x /tmp/pkg/ ; bash scripts/release.sh")]) == 0
    wrote_a_readme = {**_timed("2026-11-01T10:00:00Z", "Write", file_path="/w/zzz/README.md"), "cwd": "/w/zzz"}
    wrote_elsewhere = {**_timed("2026-11-01T10:00:00Z", "Write", file_path="/w/zzz/scripts/release.sh"), "cwd": "/w"}
    assert reused([wrote_a_readme, call("/w/pkg", "bash scripts/release.sh")]) == 1
    assert reused([wrote_elsewhere, call("/w/pkg", "bash scripts/release.sh")]) == 1
    h = w.component_handles(["pkg/a_b_c.py"])
    assert w._used_after(h, w._calls([_timed("2026-12-01T00:00:00Z", "Bash", command="pkg a-b_c")]), NOW)


def test_a_sibling_repository_is_not_a_worktree_and_cd_is_followed_faithfully():
    closed = [{"url": "https://github.com/o/pkg/issues/1", "closed_at": "2026-11-05T12:00:00Z",
               "added": ["scripts/release.sh"]}]

    def reused(cwd, command):
        rec = {**_timed("2026-11-09T10:00:00Z", "Bash", command=command), "cwd": cwd}
        return w.components_reused(days=30, now=NOW, sessions=[(0, [rec])], closed=lambda **kw: closed)["reused"]

    assert reused("/w/pkg-other", "bash scripts/release.sh") == 0  # a sibling repository, not a worktree
    assert reused("/w/other", "bash /w/pkg-other/scripts/release.sh") == 0
    assert reused("/root/worktrees/o/pkg-feat", "bash scripts/release.sh") == 1
    assert reused("/w/pkg", "cd ../other && bash scripts/release.sh") == 0
    assert reused("/w/other", "(cd /w/pkg && make) ; bash scripts/release.sh") == 0
    assert reused("/w/other", "bash scripts/release.sh /w/pkg/out") == 0
    assert reused("/w/pkg", "bash /w/other/scripts/release.sh") == 0  # an absolute path elsewhere wins
    assert reused("/w/other", "bash /w/pkg/scripts/release.sh") == 1
    assert w._in_repo("/w/pkg-other/x", "pkg") is False and w._in_repo("/root/worktrees/a/pkg-x/y", "pkg") is True


def test_command_substitution_home_and_one_segment_subshells():
    closed = [{"url": "https://github.com/o/pkg/issues/1", "closed_at": "2026-11-05T12:00:00Z",
               "added": ["scripts/release.sh"]}]

    def reused(cwd, command):
        rec = {**_timed("2026-11-09T10:00:00Z", "Bash", command=command), "cwd": cwd}
        return w.components_reused(days=30, now=NOW, sessions=[(0, [rec])], closed=lambda **kw: closed)["reused"]

    assert reused("/w/other", "cd /w/pkg && export V=$(cat VERSION) && bash scripts/release.sh") == 1
    assert reused("/w/other", "cd ~/proj/pkg && bash scripts/release.sh") == 1
    assert reused("/w/pkg", "cd ~/proj/other && bash scripts/release.sh") == 0
    assert reused("/w/pkg", "cd - && bash scripts/release.sh") == 0
    assert reused("/w/other", "(cd /w/pkg/sub) ; bash scripts/release.sh") == 0
    assert reused("/w/other", "ROOT=/w/pkg/scripts/x bash scripts/release.sh") == 0
    assert reused("/w/pkg", "bash ~/proj/other/scripts/release.sh") == 0
    assert reused("/w/other", "bash ~/proj/pkg/scripts/release.sh") == 1
    assert reused("/w/other", "(cd /w/pkg && bash scripts/release.sh)") == 1
    assert reused("/w/other", "(cd /w/pkg && export V=$(cat VERSION) && bash scripts/release.sh)") == 1
    assert reused("/w/other", "X=/w/pkg/scripts/release.sh bash scripts/release.sh") == 0


# --- remaining misses and over-counts (#123) --------------------------------------------------------------------


def _hit(handles, cmd, cwd="/w/pkg"):
    rec = {**_timed("2026-12-01T00:00:00Z", "Bash", command=cmd), "cwd": cwd}
    return w._used_after(handles, w._calls([rec]), NOW - timedelta(days=30))


def test_python_c_inside_quoted_text_is_not_code():
    h = w.component_handles(["src/pkg/tool.py"])
    assert not _hit(h, "git commit -m \"docs: run python -c 'import pkg.tool'\"")
    assert not _hit(h, "echo 'python -c \"import pkg.tool\"'")
    assert _hit(h, "python -c 'import pkg.tool' && git commit -m \"python -c 'x'\"")
    assert w._command_parts("python3 -c \"from pkg.tool import f; print('a;b')\"")[1] == [
        "from pkg.tool import f; print('a;b')"]


def test_loops_conditions_env_watch_and_pushd_launch_a_script():
    h = w.component_handles(["scripts/run.sh"])
    for cmd in ("for f in a b; do bash scripts/run.sh $f; done", "if true; then bash scripts/run.sh; fi",
                "if false; then :; else bash scripts/run.sh; fi", "if false; then :; elif bash scripts/run.sh; then :; fi",
                "if bash scripts/run.sh; then :; fi", "while bash scripts/run.sh; do :; done", "! bash scripts/run.sh",
                "env X=1 bash scripts/run.sh", "env -i PATH=/bin bash scripts/run.sh", "watch -n 5 bash scripts/run.sh",
                "pushd scripts && ./run.sh"):
        assert _hit(h, cmd), cmd


def test_a_comment_with_an_apostrophe_does_not_hide_the_run():
    h = w.component_handles(["scripts/run.sh"])
    assert _hit(h, "# don't forget the flag\nbash scripts/run.sh --go")
    assert _hit(h, "ls  # it's here\nbash scripts/run.sh")
    assert not _hit(h, "# bash scripts/run.sh")
    assert _hit(h, "echo a#b; bash scripts/run.sh")  # a # inside a word is no comment


def test_heredocs_to_python_on_a_pipeline_and_odd_terminators():
    h = w.component_handles(["src/pkg/tool.py", "scripts/run.sh"])
    for cmd in ("cat <<EOF | python -\nfrom pkg import tool\nEOF", "uv run python - <<'EOF'\nimport pkg.tool\nEOF",
                "VAR=x python - <<EOF\nfrom pkg.tool import f\nEOF", "python3 <<EOF\nimport pkg.tool\nEOF",
                "python - <<-EOF\n\timport pkg.tool\n\tEOF"):
        assert _hit(h, cmd), cmd
    assert w._command_parts("x=$(python - <<'EOF'\nimport pkg.tool\nEOF)\nls")[1] == ["import pkg.tool"]
    for cmd in ("cat > notes.md <<'EOF'\nbash scripts/run.sh\n", "cat > f <<EOF\nbash scripts/run.sh\nEOF)",
                "cat > f <<'E O'\nbash scripts/run.sh"):  # unclosed, or closed with a ")": the body is never run
        assert not _hit(h, cmd), cmd
    assert _hit(h, "cat > f <<EOF\ntext\nEOF\nbash scripts/run.sh")  # what follows the terminator is run


def _seconds(command):
    import time

    start = time.perf_counter()
    w._command_parts(command)
    return time.perf_counter() - start


def _best(fn, text, runs=3):
    import time

    best = float("inf")
    for _ in range(runs):
        start = time.perf_counter()
        fn(text)
        best = min(best, time.perf_counter() - start)
    return best


def test_odd_input_is_read_in_linear_time():
    units = ("echo a << b{}\n", "x <<a ", "x << ", "\"$(x <<a \" ", "| a=b ", "(", "$(echo $(", "x=$(( (1) << 2 )) ",
             "'$(' <<a ", "case a in a) x <<a ")
    for unit in units:
        small, large = (_best(w._command_parts, "".join(unit.format(i) for i in range(n)) + " <<a\nzz scripts/run.sh")
                        for n in (500, 4000))
        assert large < max(0.05, 20 * small), (unit, small, large)  # 8 times the input: linear is ~8x, not 64x
    named = w.component_handles(["src/pkg/tool.py", "scripts/run.sh"])["commands"][0]["named"]
    for unit in ("watch -n1 ", "sudo -u x ", "uv run --with a "):
        small, large = (_best(named.search, unit * n + "!") for n in (500, 4000))
        assert large < max(0.05, 20 * small), (unit, small, large)


def test_quotes_across_lines_and_heredocs_in_a_command_substitution():
    h = w.component_handles(["src/pkg/tool.py", "scripts/run.sh"])
    assert _hit(h, 'git commit -m "title\n\nbody" && python3 - <<\'EOF\'\nimport pkg.tool\nEOF')
    assert _hit(h, "gh pr create --body \"$(cat <<'EOF'\nIt's \"odd\nEOF\n)\" && bash scripts/run.sh")
    assert w._command_parts("x=\"$(python - <<'EOF'\nimport pkg.tool\nEOF\n)\"")[1] == ["import pkg.tool"]
    assert not _hit(h, "echo 'a <<EOF\nbash scripts/run.sh\nEOF'")  # a << in single quotes opens nothing


def test_what_the_shell_reads_as_code_and_as_commands():
    parts = w._command_parts
    assert parts("x=$(( y << 2 ))\nbash scripts/run.sh")[0][-1] == "bash scripts/run.sh"  # a shift, no heredoc
    assert parts('echo "$(( 1 << 4 ))"\nbash scripts/run.sh')[0][-1] == "bash scripts/run.sh"
    assert parts('gh pr create --body "$(date) see <<EOF for details"\nbash scripts/run.sh')[0][-1] == "bash scripts/run.sh"
    assert parts('echo \\"x\\" && bash scripts/run.sh')[0][-1] == "bash scripts/run.sh"  # escaped quotes
    assert parts("echo don\\'t\nbash scripts/run.sh")[0][-1] == "bash scripts/run.sh"
    assert parts("printf $'a\\'b'\nbash scripts/run.sh")[0][-1] == "bash scripts/run.sh"
    assert parts("cat <<< 'x'\nbash scripts/run.sh")[0][-1] == "bash scripts/run.sh"  # a here-string
    for body_end in ("\tEOF", "  EOF", "EOF )"):  # not its terminator under a plain <<, outside $( )
        assert parts(f"tee f <<EOF\n{body_end}\nbash scripts/run.sh\nEOF")[0] == ["tee f <<EOF"], body_end
    assert parts("cat > f <<-EOF\n\tbody\n\tEOF\nbash scripts/run.sh")[0][-1] == "bash scripts/run.sh"
    assert parts("tee f <<a-b.c\nbody\na-b.c\nmake x")[0] == ["tee f <<a-b.c", "make x"]
    assert parts("cat > notes.md <<A; python - <<B\nimport pkg.tool\nA\nprint(1)\nB")[1] == ["print(1)"]
    assert parts("echo python - <<EOF\nimport pkg.tool\nEOF")[1] == []
    assert parts("ssh h python - <<EOF\nimport pkg.tool\nEOF")[1] == []
    assert parts("cat <<EOF | python3 -\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]
    assert parts("cat <<EOF | python3 -<x\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]
    assert parts("python -c 'import pkg.tool' --x")[1] == ["import pkg.tool"]
    assert parts('git commit -m "a\nb" && python3 - <<EOF\nimport pkg.tool\nEOF')[1] == ["import pkg.tool"]
    assert parts("echo 'a\nb'; bash scripts/run.sh")[0] == ["bash scripts/run.sh"]  # the quote is carried
    assert parts("echo 'a <<EOF\nbash scripts/run.sh\nEOF'")[0] == []  # in single quotes, even after $(
    assert parts("echo '$(x <<EOF'\nbash scripts/run.sh")[0] == ["bash scripts/run.sh"]


def test_the_contexts_a_heredoc_opens_in():
    parts = w._command_parts
    run = "bash scripts/run.sh"
    # a "$(" in single quotes opens nothing, so "EOF)" does not end the body
    assert parts(f"echo '$(' && tee f <<EOF\nEOF)\n{run}\nEOF")[0] == ["tee f <<EOF"]
    # nested substitutions: the reader is in the inner one's pipeline, and the body ends at "EOF)"
    nested = parts(f"x=$(echo $(date) && python - <<'EOF'\nimport pkg.tool\nEOF\n)\n{run}")
    assert (nested[0][-1], nested[1]) == (run, ["import pkg.tool"])
    # a ")" in quotes, and a case pattern's ")", do not close the substitution
    assert parts(f'x="$(printf \')\'; cat <<\'EOF\'\nsay "hi\nEOF\n)"\n{run}')[0][-1] == run
    assert parts(f'x="$(case a in a) cat <<\'EOF\'\nsay "hi\nEOF\nesac)"\n{run}')[0][-1] == run
    # a quoted heredoc in a substitution whose pipeline reads it
    assert parts("x=\"$(cd /w; python3 - <<'EOF'\nimport pkg.tool\nEOF\n)\"")[1] == ["import pkg.tool"]
    # arithmetic: nested parentheses, and over two lines
    assert parts(f"x=$(( ((a)) << 2 ))\n{run}")[0][-1] == run
    assert parts(f"x=$(( a <<\n 2 ))\n{run}")[0][-1] == run
    # an escaped newline in a quoted string
    assert parts(f'git commit -m "one \\\ntwo" && {run}')[0][-1] == run
    # redirections are not pipeline ends; |& is a pipe
    assert parts("python3 - 2>&1 <<'EOF'\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]
    assert parts("cat <<EOF |& python3 -\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]
    assert parts("cat <<EOF & python3 -\nimport pkg.tool\nEOF")[1] == []
    # wrappers
    for launch in ("uv run --with pandas python -", "sudo -u x python3 -", "{ python3 -"):
        assert parts(f"{launch} <<'EOF'\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"], launch
    # an escaped delimiter is a quoted one
    assert parts(f"tee f <<\\EOF\n{run}\nEOF")[0] == ["tee f <<\\EOF"]
    # the terminator's closing ")" closes the substitution
    assert parts(f"x=$(cat <<EOF\nbody\nEOF)\n{run}")[0][-1] == run
    # what the scan hides and skips: single quotes and comments are not searched for a reader
    assert parts("echo '| python -' <<EOF\nimport pkg.tool\nEOF")[1] == []
    assert parts("tee f <<EOF # | python -\nimport pkg.tool\nEOF")[1] == []
    assert parts("python3 - <<<x <<'EOF'\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]  # a here-string ends nothing
    # "$(( ))" inside "$( )" closes only itself; "(( ))" is arithmetic too
    assert parts(f"x=$(echo $((1)) && tee f <<EOF\nbody\nEOF)\n{run}")[0][-1] == run
    assert parts(f"(( x << 2 ))\n{run}")[0][-1] == run
    # the ")" after a terminator closes the substitution, so the next heredoc is outside it
    assert parts(f"x=$(cat <<EOF\nbody\nEOF)\ntee g <<EOF\nEOF)\n{run}\nEOF")[0][-1] == "tee g <<EOF"


def test_a_closed_substitution_never_lends_its_bounds_to_a_later_one():
    parts = w._command_parts
    assert parts("x=$(date); y=$(python - <<'EOF'\nimport pkg.tool\nEOF\n)")[1] == ["import pkg.tool"]
    assert parts("A=$(x; python -); B=$(cat <<EOF\nimport pkg.tool\nEOF\n)")[1] == []


def test_a_stray_case_word_is_not_a_case():
    parts = w._command_parts
    assert parts("x=\"$(grep -c case f)\"; cat > f.py <<'EOF'\nimport pkg.tool\nEOF")[1] == []
    assert parts("x=\"$(grep -c case f)\"; python - <<'EOF'\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]
    assert parts("y=$(git log --grep=case); python - <<EOF\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]


def test_a_reader_behind_an_assignment_holding_a_substitution():
    parts = w._command_parts
    assert parts("PYTHONPATH=$(pwd)/src python - <<'EOF'\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]
    assert parts("cat <<'EOF' | X=$(pwd) python -\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]
    for launch in ("/usr/bin/env python3 -", "nice -n 10 python -", "env -i python -"):
        assert parts(f"{launch} <<EOF\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"], launch


def test_prefixes_are_read_one_way_only():
    named = w.component_handles(["src/pkg/tool.py", "scripts/run.sh"])["commands"][0]["named"]
    for unit in ("sudo -u do ", "watch -n do ", "sudo -u then ", "sudo -u A=b "):
        assert _best(named.search, unit * 40 + "x") < 0.05, unit
        assert _best(w._command_parts, "cat <<E | " + unit * 40 + "x\nE") < 0.05, unit
    for unit in ("xargs -|", "env -|"):
        small, large = (_best(w._command_parts, "cat <<E |" + unit * n + "\nE") for n in (300, 3000))
        assert large < max(0.05, 20 * small), (unit, small, large)
    small, large = (_best(w._command_parts, "$(" * n + "\n" * n + "<<") for n in (300, 3000))
    assert large < max(0.05, 20 * small), (small, large)


def test_every_prefix_word_is_read_one_way():
    named = w.component_handles(["src/pkg/tool.py", "scripts/run.sh"])["commands"][0]["named"]
    for x in ("nohup", "time", "exec", "!", "{", "env", "/usr/bin/env", "sudo"):
        unit = f"sudo -u {x} "
        assert _best(named.search, unit * 24 + "x") < 0.05, unit
        assert _best(w._command_parts, "cat <<E | " + unit * 24 + "x\nE") < 0.05, unit
    assert _best(named.search, "A=/env " * 24 + "x") < 0.05
    assert _best(w._command_parts, "-python " * 3000) < 0.5
    parts = w._command_parts
    for launch in ("sudo -E python -", "sudo -u root -E python -", "sudo -u nohup python -", "env -u X python -"):
        assert parts(f"{launch} <<EOF\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"], launch


def test_a_substitution_in_an_option_still_ends_the_readers_span():
    parts = w._command_parts
    assert parts("cat <<'EOF' > f.py --x=$(python - <<<1)\nimport nope.a\nEOF")[1] == []


def test_an_option_holding_a_path_env_is_read_one_way():
    named = w.component_handles(["src/pkg/tool.py", "scripts/run.sh"])["commands"][0]["named"]
    for lead, unit in (("env ", "-a/env "), ("xargs ", "-/env "), ("watch ", "-d/env "), ("env ", "-0/usr/bin/env ")):
        assert _best(named.search, lead + unit * 24 + "x") < 0.05, unit
        assert _best(w._command_parts, "cat <<E | " + lead + unit * 24 + "x\nE") < 0.05, unit
    parts = w._command_parts
    assert parts("sudo -iu x python - <<EOF\nimport pkg.tool\nEOF")[1] == ["import pkg.tool"]
    assert _hit(w.component_handles(["src/pkg/tool.py", "scripts/run.sh"]), "sudo -Hu deploy bash scripts/run.sh")
    for x in ("nohup", "env", "sudo"):
        assert _best(named.search, f"sudo -iu {x} " * 24 + "x") < 0.05, x


# --- which reads count, which transcripts, the builder's span, pagination (#123) ---------------------------------


def _reuse(closed, sessions, **kw):
    return w.components_reused(days=30, now=NOW, sessions=sessions, closed=lambda **_: closed, **kw)


SKILL = [{"url": "https://github.com/o/kit/issues/1", "closed_at": "2026-11-05T12:00:00Z",
          "added": ["skills/use-it/SKILL.md"]}]  # fmt: skip


def test_a_skill_read_counts_through_its_repository_or_an_installed_folder_and_only_as_a_read():
    def reused(name, cwd="/w", **args):
        return _reuse(SKILL, [(0, [{**_timed("2026-11-09T10:00:00Z", name, **args), "cwd": cwd}])])["reused"]

    assert reused("Read", file_path="/h/.claude/skills/use-it/SKILL.md") == 1
    assert reused("Read", file_path="/w/kit/skills/use-it/SKILL.md") == 1
    assert reused("Read", file_path="/w/other/skills/use-it/SKILL.md") == 0  # another repository's skill
    assert reused("Bash", command="cat skills/use-it/SKILL.md", cwd="/w/kit") == 1
    assert reused("Bash", command="cat skills/use-it/SKILL.md", cwd="/w/other") == 0
    assert reused("Bash", command="sed -n 1,20p ~/.claude/skills/use-it/SKILL.md") == 1
    assert reused("Bash", command="sed -i s/a/b/ /w/kit/skills/use-it/SKILL.md") == 0  # a write, not a read
    assert reused("Bash", command="sed -ni p /w/kit/skills/use-it/SKILL.md") == 0
    assert w._skills_read("Bash", {"command": "sed -i x ~/.claude/skills/a/SKILL.md"}) == set()
    # a redirect onto the SKILL.md, or --in-place, writes it
    for write in ("cat > ~/.claude/skills/use-it/SKILL.md <<'EOF'", "cat <<EOF > ~/.claude/skills/use-it/SKILL.md",
                  "cat x >> ~/.claude/skills/use-it/SKILL.md", "head -n3 a >'/w/kit/skills/use-it/SKILL.md'",
                  "sed --in-place s/a/b/ ~/.claude/skills/use-it/SKILL.md", "cat >~/.claude/skills/use-it/SKILL.md <<'EOF'",
                  "cat x >>/w/kit/skills/use-it/SKILL.md", "head a 2>/w/kit/skills/use-it/SKILL.md"):
        assert reused("Bash", command=write) == 0, write
    assert reused("Bash", command="cat ~/.claude/skills/use-it/SKILL.md > /tmp/copy.md") == 1
    assert reused("Bash", command="cat <~/.claude/skills/use-it/SKILL.md") == 1
    assert reused("Read", file_path="/h/.claude-iq/skills/use-it/SKILL.md") == 1  # another account's home
    assert reused("Read", file_path="/h/.claudeish/skills/use-it/SKILL.md") == 0


def _session(tmp, project, sid, records, sub=None):
    folder = tmp / "projects" / project
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{sid}.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\n")
    if sub is not None:
        (folder / sid / "subagents").mkdir(parents=True)
        (folder / sid / "subagents" / "agent-a1.jsonl").write_text("\n".join(json.dumps(r) for r in sub) + "\n")


def test_subagent_transcripts_join_their_session_for_the_reuse_look_only(tmp_path):
    use = {**_timed("2026-11-09T10:00:00Z", "Read", file_path="/h/.claude/skills/use-it/SKILL.md"), "isSidechain": True}
    _session(tmp_path, "p", "s1", [_timed("2026-11-09T09:00:00Z", "Bash", command="ls")], sub=[use, "not a record"])
    assert [sid for sid, _ in w.subagent_transcripts(tmp_path, days=30)] == ["s1"]
    out = w.weekly(home=str(tmp_path), days=30, search=lambda **kw: 0, closed_components=lambda **kw: SKILL,
                   events=[], save=False, now=NOW)
    assert out["components_reused"]["reused"] == 1
    assert out["sessions"] == 1 and out["skill_use"]  # the other numbers read the main transcript alone
    merged = w._with_subagents([("s1", [1])], [("s1", [2]), ("orphan", [3])])
    assert merged == [("s1", [1, 2]), ("orphan", [3])]


def test_homes_all_reads_what_astern_knows(monkeypatch, tmp_path):
    import sys
    import types

    _session(tmp_path / "a", "p", "s1", [])
    _session(tmp_path / "b", "p", "s2", [])
    fake = types.ModuleType("astern.sources")
    fake.homes = lambda which: [types.SimpleNamespace(path=tmp_path / "a"), types.SimpleNamespace(path=tmp_path / "b")]
    monkeypatch.setitem(sys.modules, "astern", types.ModuleType("astern"))
    monkeypatch.setitem(sys.modules, "astern.sources", fake)
    out = w.weekly(homes="all", days=30, search=lambda **kw: 0, closed_components=lambda **kw: [], events=[],
                   save=False, now=NOW)
    assert out["sessions"] == 2 and out["homes"] == [str(tmp_path / "a"), str(tmp_path / "b")]
    monkeypatch.setitem(sys.modules, "astern.sources", None)
    with pytest.raises(RuntimeError, match="astern"):
        w.all_homes()
    kw = dict(days=30, search=lambda **kw: 0, closed_components=lambda **kw: [], events=[], save=False, now=NOW)
    out = w.weekly(homes="all", home=str(tmp_path / "a"), **kw)  # astern missing: the default home, said so
    assert out["homes"] == [str(tmp_path / "a")] and "astern" in out["homes_error"]
    fake.homes = lambda which: {}["boom"]
    monkeypatch.setitem(sys.modules, "astern.sources", fake)
    out = w.weekly(homes="all", home=str(tmp_path / "a"), **kw)
    assert "KeyError" in out["homes_error"]
    fake.homes = lambda which: []
    assert "no Claude home" in w.weekly(homes="all", home=str(tmp_path / "a"), **kw)["homes_error"]
    for one in (str(tmp_path / "b"), tmp_path / "b"):  # one home, as a string or a path
        out = w.weekly(homes=one, **kw)
        assert out["homes"] == [str(tmp_path / "b")] and out["sessions"] == 1 and "homes_error" not in out
    assert w.weekly(homes="", home=str(tmp_path / "a"), **kw)["homes"] == [str(tmp_path / "a")]
    fake.homes = lambda which: []
    page = w.render(w.weekly(homes="all", home=str(tmp_path / "a"), **kw))
    assert "Homes: not every home was read (astern knows no Claude home" in page


def test_subagents_are_read_only_when_a_component_closed(monkeypatch, tmp_path):
    _session(tmp_path, "p", "s1", [], sub=[])
    read = []
    monkeypatch.setattr(w, "subagent_transcripts", lambda h, **kw: read.append(h) or iter(()))
    kw = dict(home=str(tmp_path), days=30, search=lambda **kw: 0, events=[], save=False, now=NOW)
    w.weekly(closed_components=lambda **kw: [], **kw)
    assert read == []
    w.weekly(closed_components=lambda **kw: SKILL, **kw)
    assert read == [tmp_path]


def test_the_builder_counts_after_its_span():
    closed = [{"url": "https://github.com/o/pkg/issues/1", "closed_at": "2026-11-05T12:00:00Z",
               "added": ["scripts/release.sh"]}]  # fmt: skip
    wrote = {**_timed("2026-11-05T10:00:00Z", "Write", file_path="/w/pkg/scripts/release.sh"), "cwd": "/w/pkg"}

    def reused(when, **kw):
        run = {**_timed(when, "Bash", command="bash scripts/release.sh"), "cwd": "/w/pkg"}
        return _reuse(closed, [(0, [wrote, run])], **kw)["reused"]

    assert reused("2026-11-05T20:00:00Z") == 0  # still finishing it
    assert reused("2026-11-09T10:00:00Z") == 1  # days later: a reuse
    assert reused("2026-11-09T10:00:00Z", builder_span=timedelta(days=10)) == 0


def test_gh_closed_components_reads_every_page():
    def issue(n, files=None, more=False, changed=0):
        connection = {"nodes": files or [], "pageInfo": {"hasNextPage": more, "endCursor": "F1" if more else None}}
        return {"url": f"u/{n}", "title": "Component: x", "closedAt": "2026-11-05T12:00:00Z", "timelineItems": {
            "nodes": [{"closer": {"__typename": "PullRequest", "id": f"PR{n}", "changedFiles": changed,
                                  "files": connection}}]}}

    pages = {
        None: {"search": {"issueCount": 2, "pageInfo": {"hasNextPage": True, "endCursor": "C1"},
                          "nodes": [issue(1, [{"path": "a.py", "changeType": "ADDED"}], more=True, changed=3)]}},
        "C1": {"search": {"issueCount": 2, "pageInfo": {"hasNextPage": False, "endCursor": "C2"}, "nodes": [issue(2)]}},
        "F1": {"node": {"files": {"pageInfo": {"hasNextPage": False}, "nodes": [
            {"path": "b.py", "changeType": "ADDED"}, {"path": "c.py", "changeType": "MODIFIED"}]}}},
    }  # fmt: skip
    asked = []

    def run(argv, **kw):
        after = next((a.split("=", 1)[1] for a in argv if a.startswith("after=")), None)
        asked.append(after)
        return types_done(0, json.dumps({"data": pages[after]}))

    out = w.gh_closed_components(since="a", until="b", run=run)
    assert [c["added"] for c in out] == [["a.py", "b.py"], []] and out.truncated is False
    assert asked == [None, "F1", "C1"] or asked == [None, "C1", "F1"]
    endless = {"search": {"issueCount": 999, "pageInfo": {"hasNextPage": True, "endCursor": "again"}, "nodes": []}}
    out = w.gh_closed_components(since="a", until="b", run=lambda argv, **kw: types_done(0, json.dumps({"data": endless})))
    assert out.truncated is True  # stopped after MAX_PAGES pages

    def flaky(argv, **kw):  # a later page times out, or fails with nothing in it
        after = next((a.split("=", 1)[1] for a in argv if a.startswith("after=")), None)
        if after == "F1":
            raise subprocess.TimeoutExpired(argv, 120)
        if after == "C1":
            return types_done(1, "", "HTTP 502")
        return types_done(0, json.dumps({"data": pages[after]}))

    out = w.gh_closed_components(since="a", until="b", run=flaky)
    assert [c["added"] for c in out] == [["a.py"]] and out.truncated is True
    page2_failed = dict(pages, C1={"search": {"issueCount": 0}})  # an empty failed page is never "complete"
    assert w._walk(lambda c: (page2_failed[c]["search"], "" if c is None else "HTTP 502"))[1] is True
    partial = {"nodes": [1], "pageInfo": {"hasNextPage": False}}  # gh failed, but the page came back whole
    assert w._walk(lambda c: (partial, "a GraphQL error")) == ([1], False)
    with pytest.raises(RuntimeError, match="TimeoutExpired"):
        w._walk(lambda c: (_ for _ in ()).throw(subprocess.TimeoutExpired("gh", 1)))


def types_done(code, stdout, stderr=""):
    import types

    return types.SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)


def test_an_armed_prompt_is_a_trigger_whatever_its_strength():
    """The hook's own word (``armed``) wins over the strength (#127)."""
    ev = [
        {"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "strength": "strong", "armed": True},
        {"ts": "2026-11-20T10:01:00", "event": "trigger-prompt", "strength": "firm", "armed": True},
        {"ts": "2026-11-20T10:02:00", "event": "trigger-prompt", "strength": "weak", "armed": False},
        {"ts": "2026-11-20T10:03:00", "event": "trigger-prompt", "strength": "strong", "armed": False},
        {"ts": "2026-11-20T10:04:00", "event": "writeback-seen"},
    ]  # fmt: skip
    out = w.corrections(ev, days=7, now=NOW)
    assert (out["triggers"], out["weak"], out["unknown_strength"], out["unrated"]) == (2, 1, 1, 0)
    assert (out["basis"], out["ratio"]) == ("resolvable", 0.5)


def test_a_number_with_no_comparable_value_is_proposed_when_no_other_got_worse():
    r = {"search_before_write": {"ratio": 0.9}, "corrections_held": {"ratio": 0.1}}
    out = w.propose(r, {"numbers": {"search_before_write": 0.9}})
    assert out["key"] == "corrections_held" and "no value to compare" in out["text"]
    # a number that did get worse comes first, however weak the other is
    assert w.propose(r, {"numbers": {"search_before_write": 0.95}})["key"] == "search_before_write"
    # nothing is proposed for a number already at its best
    best = {"search_before_write": {"ratio": 0.9}, "corrections_held": {"ratio": 1.0}}
    assert w.propose(best, {"numbers": {"search_before_write": 0.9}})["key"] is None


def test_the_page_says_when_the_log_holds_no_trigger():
    result = {"window_days": 7, "sessions": 1, "numbers": {}, "proposal": {"text": "x"},
              "search_before_write": {}, "skill_use": {"never_invoked": [], "installed": 0},
              "component_issues": {}, "corrections": w.corrections([], days=7, now=NOW)}  # fmt: skip
    assert "The log holds no trigger in this window" in w.render(result)
    weak = [{"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "strength": "weak"}]
    result["corrections"] = w.corrections(weak, days=7, now=NOW)
    assert "holds no trigger" not in w.render(result)


def test_prompts_that_did_not_arm_the_check_are_counted_as_left_out():
    now = datetime(2026, 11, 22, tzinfo=timezone.utc)
    prompt = {"ts": "2026-11-20T10:00:00", "event": "trigger-prompt", "armed": False}
    events = [{**prompt, "strength": s} for s in ("firm", "strong", "weak")]
    out = w.corrections(events, days=30, now=now)
    assert (out["triggers"], out["unknown_strength"], out["weak"]) == (0, 2, 1)


def test_a_share_with_no_earlier_value_is_proposed_only_when_it_is_the_weakest():
    r = {"search_before_write": {"ratio": 0.1}, "corrections_held": {"ratio": 0.9}}
    before = {"numbers": {"search_before_write": 0.1}}
    assert w.propose(r, before)["key"] is None  # 0.1 did not move and is weaker
    r["corrections_held"]["ratio"] = 0.05
    assert w.propose(r, before)["key"] == "corrections_held"


def test_a_number_that_changed_direction_is_not_compared_with_its_old_self():
    old = {"skill_use": {"never_share": 0.4}, "component_issues": {"per_week": 3},
           "numbers": {"skill_use": 0.4, "component_issues": 3, "x": 1}, "reported": {"skill_use": 0.6}}  # fmt: skip
    kept = w.comparable(old)
    assert kept["numbers"] == {"x": 1} and kept["reported"] == {}
    new = {"skill_use": {"used_share": 0.6}, "component_issues": {"resolved_share": 0.5},
           "numbers": {"skill_use": 0.6, "component_issues": 0.5}}  # fmt: skip
    assert w.comparable(new)["numbers"] == new["numbers"]


def test_of_a_transcript_only_the_tool_calls_are_kept_and_no_text(tmp_path):
    proj = tmp_path / "projects" / "-w"
    proj.mkdir(parents=True)
    lines = [
        {"type": "user", "entrypoint": "cli", "message": {"content": "PRIVATE"}},
        {"type": "user", "entrypoint": "cli", "message": {"content": "PRIVATE again"}},
        {**_use("Write", file_path="/w/a.py", content="PRIVATE"), "timestamp": "2026-11-20T10:00:00Z"},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "PRIVATE tool_use"}]}},
        {"type": "assistant", "message": {"content": "about a \"tool_use\""}},
    ]
    (proj / "s1.jsonl").write_text("\n".join(map(json.dumps, lines)))
    ((sid, records),) = w.transcripts(tmp_path, days=9999)
    assert sid == "s1" and "PRIVATE" not in json.dumps(records) and len(records) == 2
    assert w.is_headless(records) is False
    assert [(u.name, u.args) for u in w.timed_tool_uses(records)] == [("Write", {"file_path": "/w/a.py"})]


def test_a_transcript_that_goes_away_while_being_read_is_passed_over(tmp_path):
    proj = tmp_path / "projects" / "-w"
    proj.mkdir(parents=True)
    (proj / "gone.jsonl").symlink_to(proj / "nowhere")
    (proj / "s1.jsonl").write_text(json.dumps(_use("Read", file_path="/a")))
    assert [sid for sid, _ in w.transcripts(tmp_path, days=9999)] == ["s1"]


def test_scratch_files_need_no_search_and_are_not_counted():
    paths = ["/w/a.py", "/private/tmp/x/b.py", "/w/scratch/c.py", "/var/folders/z/d.py", "/w/template/e.py"]
    r = w.search_before_write([("s", [_use("Write", file_path=p) for p in paths])])
    assert r["new_source_files"] == 2
    old = {"search_before_write": {"ratio": 0.3}, "numbers": {"search_before_write": 0.3}}
    assert w.comparable(old)["numbers"] == {}  # counted otherwise: not compared


def _loaded_first(*calls):
    """Per package, whether its CLAUDE.md was loaded before the session's first edit in it."""
    have = {"/w/pkg", "/w/pkg/sub", "/w/other"}
    root_of = lambda path: w._nearest_claude_md(  # noqa: E731
        path, is_file=lambda p: p.parent.as_posix() in have, stop=Path("/nowhere")
    )
    records = [{**_use(name, file_path=path), "cwd": cwd} for name, path, cwd in calls]
    return {root.as_posix(): loaded for _, root, loaded in w.package_first_edits(records, root_of=root_of)}


@pytest.mark.parametrize("cwd", ["/w", "/"])
def test_a_file_read_below_the_session_loads_the_claude_md_of_its_package(cwd):
    edit = ("Edit", "/w/pkg/b.py", cwd)
    assert _loaded_first(("Read", "/w/pkg/a.py", cwd), edit) == {"/w/pkg": True}
    assert _loaded_first(("Read", "/w/pkg/deep/er/a.py", cwd), edit) == {"/w/pkg": True}
    # one read loads every CLAUDE.md on the way down, and so does an edit, for what comes after it
    assert _loaded_first(("Read", "/w/pkg/sub/a.py", cwd), edit) == {"/w/pkg": True}
    assert _loaded_first(("Write", "/w/pkg/sub/a.py", cwd), edit) == {"/w/pkg/sub": False, "/w/pkg": True}


def test_a_file_below_the_folder_the_session_started_in_counts_after_it_moved():
    calls = [("Bash", "", "/w"), ("Read", "/w/pkg/a.py", "/w/other"), ("Edit", "/w/pkg/a.py", "/w/other")]
    assert _loaded_first(*calls) == {"/w/pkg": True}
    assert _loaded_first(*calls[1:]) == {"/w/pkg": False}


def test_a_session_that_started_in_the_package_has_its_claude_md_also_after_it_moved():
    assert _loaded_first(("Bash", "", "/w/pkg"), ("Edit", "/w/pkg/a.py", "/else")) == {"/w/pkg": True}


def test_one_package_is_one_package_however_its_path_is_written():
    calls = [("Read", "/w/other/a.py", "/w"), ("Edit", "/w/pkg/../other/a.py", "/w"), ("Edit", "/w/other/b.py", "/w")]
    assert _loaded_first(*calls) == {"/w/other": True}


def test_a_claude_md_stays_loaded_when_the_session_moves():
    assert _loaded_first(("Read", "/w/pkg/a.py", "/w"), ("Edit", "/w/pkg/b.py", "/else")) == {"/w/pkg": True}


@pytest.mark.parametrize(
    "calls",
    [
        [],  # the edit itself loads it too late
        [("Read", "/w/other/a.py", "/w")],
        [("Read", "/w/a.py", "/w")],
        [("Read", "/w/pkg/a.py", "/else")],  # not below the session's folder
        [("Read", "/w/pkg/a.py", "/w/pk")],
        [("Read", "/w/pkg/a.py", "")],
        [("Read", "/w/pkg/../other/a.py", "/w")],
    ],
)
def test_what_loads_no_claude_md_of_the_package_does_not_count(calls):
    assert _loaded_first(*calls, ("Edit", "/w/pkg/b.py", "/w")) == {"/w/pkg": False}


def test_a_value_from_before_nested_loads_counted_is_not_compared():
    old = {"claude_md_before_edit": {"ratio": 0.3}, "numbers": {"claude_md_before_edit": 0.3, "x": 1},
           "reported": {"claude_md_before_edit": 0.3}}  # fmt: skip
    assert w.comparable(old)["numbers"] == {"x": 1} and w.comparable(old)["reported"] == {}
    new = {**old, "claude_md_before_edit": w.claude_md_before_edit([])}
    assert w.comparable(new)["numbers"] == old["numbers"]

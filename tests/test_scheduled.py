"""The scheduled weekly job: history by default, several homes, thresholds, silence (opsward#95).

No GitHub write: the standing-issue update is a fake.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from opsward import scheduled as s

NOW = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)


def _home(tmp_path, name, sid, tools=()):
    home = tmp_path / name
    proj = home / "projects" / "-w-pkg"
    proj.mkdir(parents=True)
    records = [
        {
            "type": "assistant",
            "cwd": "/w/pkg",
            "message": {"content": [{"type": "tool_use", "name": n, "input": a}]},
        }
        for n, a in tools
    ]
    (proj / f"{sid}.jsonl").write_text("\n".join(json.dumps(r) for r in records))
    (home / "skills" / "alpha").mkdir(parents=True)
    (home / "skills" / "alpha" / "SKILL.md").write_text("---\nname: alpha\n---\n")
    return home


class Fake:
    def __init__(self):
        self.calls = []

    def __call__(self, repo, marker, title, body):
        self.calls.append((repo, marker, title, body))
        return "https://example.invalid/issues/1"


def _run(tmp_path, homes, config, fake, monkeypatch, now=NOW):
    monkeypatch.setenv("OPSWARD_WEEKLY_DIR", str(tmp_path / "history"))
    monkeypatch.setattr(s, "stranded_rules", lambda h: 0)
    return s.run(
        config=config,
        homes=homes,
        update_issue=fake,
        weekly_kwargs={"search": lambda **_: 2, "events": [], "now": now},
    )


def test_trips_and_news():
    th = {"corrections": {"min": 0.5}, "stranded_rules": {"max": 3}}
    r = {"numbers": {"corrections": 0.2, "stranded_rules": 2}}
    assert [t.key for t in s.trips(r, th)] == ["corrections"]
    # new, worse, or absent last time are news; the same or better wrong value is not
    assert s.news(r, {"corrections": 0.6}, th)
    assert s.news(r, {"corrections": 0.3}, th)
    assert s.news(r, None, th)
    assert not s.news(r, {"corrections": 0.2}, th)
    assert not s.news(r, {"corrections": 0.1}, th)


def test_a_run_saves_history_by_default_and_reads_every_home(tmp_path, monkeypatch):
    a = _home(tmp_path, ".claude", "s1", [("Skill", {"skill": "alpha"})])
    b = _home(tmp_path, ".claude-iq", "s2")
    fake = Fake()
    _run(tmp_path, [a, b], {"thresholds": {}}, fake, monkeypatch)
    saved = json.loads((tmp_path / "history" / "2026-11-22.json").read_text())
    assert saved["sessions"] == 2 and len(saved["homes"]) == 2
    assert "stranded_rules" in saved["numbers"]


def test_silent_when_nothing_crossed_and_loud_once_when_something_does(
    tmp_path, monkeypatch
):
    home = _home(tmp_path, ".claude", "s1")
    fake = Fake()
    quiet = {"repo": "o/r", "thresholds": {k: {} for k in s.DFLT_THRESHOLDS}}
    out = _run(tmp_path, [home], quiet, fake, monkeypatch)
    assert out == {"spoke": False, "news": [], "issue": None} and not fake.calls
    # the one never-invoked skill is 100% of the installed: past a max of 0.5
    loud = {"repo": "o/r", "thresholds": {**quiet["thresholds"], "skill_use": {"max": 0.5}}}
    out = _run(tmp_path, [home], loud, fake, monkeypatch)
    assert out["spoke"] and out["news"] == ["skill_use"] and out["issue"]
    (repo, marker, _title, body), = fake.calls
    assert repo == "o/r" and marker in body and "skill_use" in body
    # the same wrong value next week is not news: silence again, issue untouched
    again = _run(tmp_path, [home], loud, fake, monkeypatch, now=NOW + timedelta(days=7))
    assert again["spoke"] is False and len(fake.calls) == 1


def test_without_a_repo_the_report_is_returned_not_posted(tmp_path, monkeypatch):
    home = _home(tmp_path, ".claude", "s1")
    fake = Fake()
    out = _run(
        tmp_path, [home], {"thresholds": {**{k: {} for k in s.DFLT_THRESHOLDS}, "skill_use": {"max": 0.5}}},
        fake,
        monkeypatch,
    )
    assert out["spoke"] and "report" in out and not fake.calls


def test_config_file_and_default_homes(tmp_path, monkeypatch):
    cfg = tmp_path / "w.json"
    cfg.write_text(json.dumps({"repo": "o/r", "days": 7}))
    assert s.load_config(cfg)["days"] == 7
    assert s.load_config(tmp_path / "missing.json") == {}
    cfg.write_text("{nope")
    with pytest.raises(ValueError):
        s.load_config(cfg)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert s.known_homes() == [Path(tmp_path / ".claude")]


def test_the_intent_is_package_data_and_runs_the_module():
    path = Path(s.__file__).parent / "data" / "intents" / "opsward-weekly.json"
    intent = json.loads(path.read_text())
    assert intent["key"] == "opsward-weekly"
    assert intent["command"] == "{python} -m opsward.scheduled"
    assert intent["phrases"] and intent["description"]


def test_the_gh_seam_edits_the_marked_issue_and_creates_none_twice(monkeypatch):
    calls = []

    def fake_run(argv, **kw):
        calls.append(argv[1:3])

        class Done:
            stdout = (
                json.dumps([{"number": 7, "body": s.MARKER + " x"}])
                if argv[1:3] == ["issue", "list"]
                else "https://example.invalid/7"
            )

        return Done()

    monkeypatch.setattr(s.subprocess, "run", fake_run)
    url = s.gh_update_issue("o/r", s.MARKER, "t", "b")
    assert url == "https://example.invalid/7"
    assert ["issue", "edit"] in calls and ["issue", "create"] not in calls

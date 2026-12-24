"""What the weeks cost and what set the work off, on made-up rows."""

import pytest

from opsward import trend as t
from opsward import trend_cost as c
from tests.test_trend import NOW, WEEK, _call, _sources

WEEKS = ["2026-11-09", WEEK]


def _message(ident, minute, *, day=WEEK, model="claude-opus-5", effort="high", tokens=(1000, 0, 0, 0)):
    return [f"{day}T10:{minute:02}:00", ident, model, effort, *tokens]


def _prompt(minute, writer, *, day=WEEK):
    return [f"{day}T10:{minute:02}:00", f"p{day}{minute}", writer, 9]


def _series(*usage, **kw):
    return {s.key: s for s in c.cost_series(usage, WEEKS, **kw)}


def _ten(prefix, minute=1, **kw):
    return [_message(f"{prefix}{i}", minute, **kw) for i in range(10)]


def test_a_message_repeated_in_two_transcripts_is_counted_once():
    first = c.Usage(messages=_ten("m"), prompts=[_prompt(0, "person")])
    resumed = c.Usage(messages=[*_ten("m"), _message("new", 5)], prompts=[_prompt(0, "person"), _prompt(4, "task")])
    r = _series(first, resumed)
    assert r["cost_units"].points == {"2026-11-09": None, WEEK: 0.011}
    assert r["cost_units"].cases[WEEK] == 11
    assert r["cost_set_off_the_person"].points[WEEK] == 0.909
    assert r["cost_set_off_a_finished_background_task"].points[WEEK] == 0.091


def test_what_follows_a_repeated_message_still_belongs_to_who_asked_first():
    # the new message of the resumed session has no prompt of its own: the repeated one set it off
    first = c.Usage(messages=_ten("m"), prompts=[_prompt(0, "schedule")])
    r = _series(first, c.Usage(messages=[*_ten("m"), *_ten("n", 7)], prompts=[_prompt(0, "schedule")]))
    assert r["cost_set_off_a_schedule"].points[WEEK] == 1.0


def test_a_session_a_program_started_costs_but_is_set_off_by_nobody():
    asked = c.Usage(messages=_ten("a"), prompts=[_prompt(0, "person")])
    program = c.Usage(messages=_ten("b"), headless=True, prompts=[_prompt(i, "session") for i in range(5)])
    r = _series(asked, program)
    assert r["cost_units"].points[WEEK] == 0.02 and r["cost_units"].cases[WEEK] == 20
    assert r["cost_set_off_the_person"].points[WEEK] == 1.0 and r["cost_set_off_the_person"].cases[WEEK] == 10
    assert r["session_run"].points[WEEK] == 0


def test_a_subagent_costs_but_is_set_off_by_nobody():
    r = _series(c.Usage(messages=_ten("a"), main=False, prompts=[_prompt(0, "session")]))
    assert r["cost_units"].points[WEEK] == 0.01 and r["session_run"].points[WEEK] == 0
    assert r["cost_set_off_the_person"].points[WEEK] is None


def test_units_are_weighted_and_the_weights_are_an_argument():
    one = c.Usage(messages=[_message("a", 1, tokens=(100_000, 200_000, 1_000_000, 10_000))])
    assert _series(one)["cost_units"].points[WEEK] == 0.5
    hour = c.Usage(messages=[_message("a", 1, tokens=(100_000, 200_000, 1_000_000, 10_000, 200_000))])
    assert _series(hour)["cost_units"].points[WEEK] == 0.65  # all of the cache write was kept an hour
    row, one_price = hour.messages[0], {k: w for k, w in c.WEIGHTS.items() if k != "cache_write_hour"}
    assert c.units(row, one_price) == c.units(row[:8])
    assert c.units([*row[:8], 10**9]) == c.units(row) and c.units([*row[:8], -5]) == c.units(row[:8])
    flat = {**c.WEIGHTS, "cache_read": 1.0, "output": 1.0}
    assert _series(one, weights=flat)["cost_units"].points[WEEK] == 1.36


def test_models_and_efforts_past_the_first_few_are_one_line():
    names = ["claude-opus-5", "claude-sonnet-5", "claude-haiku-4-5-20251001", "claude-fable-5", "gpt-6", "other-1"]
    rows = [m for i, name in enumerate(names)
            for m in _ten(name, model=name, tokens=(1000 * (len(names) - i), 0, 0, 0))]  # fmt: skip
    rows += _ten("old", effort="", tokens=(9000, 0, 0, 0))
    r = _series(c.Usage(messages=rows))
    models = [s for k, s in r.items() if k.startswith("cost_model")]
    assert [s.label for s in models] == ["Opus", "Sonnet", "Haiku", "Fable", "Other"]
    assert sum(s.points[WEEK] for s in models) == pytest.approx(1, abs=0.003)
    assert {s.within for s in models} == {"cost_model"}
    assert r["cost_effort_not_recorded"].points[WEEK] == 0.3


def _month(*weeks):
    """One transcript with ten messages for each ``(model, thousands of tokens)`` of each week."""
    days = ["2026-10-05", "2026-10-12", "2026-10-19", "2026-10-26", "2026-11-02", "2026-11-09"][-len(weeks) :]
    rows = [m for day, spent in zip(days, weeks) for model, n in spent.items()
            for m in _ten(f"{day}{model}", day=day, model=model, tokens=(1000 * n, 0, 0, 0))]  # fmt: skip
    return days, c.Usage(messages=rows)


def test_a_new_family_that_takes_over_is_drawn():
    old = {"opus-1": 400, "fable-1": 300, "sonnet-1": 200, "haiku-1": 100}
    days, usage = _month(old, old, *[{"opus-1": 3, "haiku-1": 1, "newer-1": 9}] * 4)
    models = [s for s in c.cost_series([usage], days) if s.key.startswith("cost_model")]
    assert [s.label for s in models][:3] == ["Newer", "Opus", "Fable"]  # Fable is gone, and was much of it


def test_a_week_in_which_most_is_not_recorded_has_no_value():
    rows = _ten("a", effort="", tokens=(3000, 0, 0, 0)) + _ten("b", effort="high", tokens=(1000, 0, 0, 0))
    r = _series(c.Usage(messages=rows))
    assert r["cost_effort_high"].points[WEEK] is None is r["cost_effort_not_recorded"].points[WEEK]
    assert r["cost_model_opus"].points[WEEK] == 1.0


def test_what_was_not_recorded_in_weeks_without_a_value_takes_no_line():
    old, new = {"": 900}, {"opus-1": 4, "fable-1": 3, "sonnet-1": 2, "haiku-1": 1}
    days, usage = _month(old, old, old, new, new, new)
    models = [s.label for s in c.cost_series([usage], days) if s.key.startswith("cost_model")]
    assert models == ["Opus", "Fable", "Sonnet", "Haiku"]


def test_rows_in_any_order_and_messages_without_an_id():
    late, early = _message("late", 9, tokens=(1000, 0, 0, 0)), _ten("m", 1)
    nameless = [["", *_message("", 1)[1:]], *[_message("", 2) for _ in range(9)]]
    usage = c.Usage(messages=[late, *early, *nameless], prompts=[_prompt(8, "task"), _prompt(0, "person"), ["", "p", "session", 1]])
    r = _series(usage)
    assert r["cost_units"].cases[WEEK] == 20  # the one without a time is in no week
    assert (r["cost_set_off_the_person"].points[WEEK], r["cost_set_off_a_finished_background_task"].points[WEEK]) == (0.95, 0.05)
    assert r["session_run"].points == {"2026-11-09": None, WEEK: 0}


def test_names_of_any_shape_have_keys_of_their_own():
    names = ["very.high", "\u00e9lev\u00e9", "very high", 'x"y', 3, "other", "low"]
    rows = [m for i, n in enumerate(names) for m in _ten(f"{n}", effort=n, tokens=(1000 * (9 - i), 0, 0, 0))]
    efforts = [s for s in c.cost_series([c.Usage(messages=rows)], WEEKS) if s.key.startswith("cost_effort")]
    assert len({s.key for s in efforts}) == 5 and sum(s.points[WEEK] for s in efforts) == pytest.approx(1, abs=0.003)
    rows = [m for n in ("other", "a", "b", "c", "d") for m in _ten(n, effort=n, tokens=(9000 if n == "other" else 1000, 0, 0, 0))]
    both = [s for s in c.cost_series([c.Usage(messages=rows)], WEEKS) if s.label == "Other"]
    assert [s.key for s in both] == ["cost_effort_other", "cost_effort_other__2"]


def test_a_message_first_met_in_a_subagents_transcript_is_still_set_off_by_someone():
    main, sub = c.Usage(messages=_ten("m"), prompts=[_prompt(0, "person")]), c.Usage(messages=_ten("m"), main=False)
    for order in ((main, sub), (sub, main)):
        r = _series(*order)
        assert r["cost_units"].points[WEEK] == 0.01 and r["cost_set_off_the_person"].points[WEEK] == 1.0


def test_who_set_work_off_when_nobody_can_say_and_through_an_app():
    messages = [*_ten("a", 1), *_ten("b", 3), *_ten("c", 5), *_ten("d", 7, tokens=(9000, 0, 0, 0)), ["", "x", "", "", 9, 9, 9, 9]]
    prompts = [_prompt(6, "connector"), _prompt(4, "program"), _prompt(2, "unknown")]
    r = _series(c.Usage(messages=messages, prompts=prompts))
    assert (r["cost_set_off_not_recorded"].points[WEEK], r["cost_set_off_the_person"].points[WEEK]) == (0.25, 0.75)
    few = _series(c.Usage(messages=_ten("a")[:9], prompts=[_prompt(0, "person")]))
    assert few["cost_set_off_the_person"].points[WEEK] is None and few["cost_units"].points[WEEK] == 0.009


def test_the_longest_run_ends_at_a_person_and_goes_on_over_a_task_and_a_new_week():
    before = [_prompt(i, "session", day="2026-11-15") for i in range(3)]
    after = [_prompt(0, "task"), _prompt(1, "session"), _prompt(2, "harness"), _prompt(3, "session")]
    ended = [_prompt(4, "connector"), *(_prompt(i, "session") for i in range(5, 8))]
    messages = [*_ten("a", day="2026-11-09"), *_ten("b")]
    r = _series(c.Usage(messages=messages, prompts=before + after + ended))
    assert r["session_run"].points == {"2026-11-09": 3, WEEK: 5}
    unknown = [_prompt(i, "session") for i in range(2)] + [_prompt(2, "unknown"), _prompt(3, "session")]
    assert _series(c.Usage(messages=messages, prompts=unknown))["session_run"].points[WEEK] == 2


def test_a_summary_of_a_compacted_context_sets_nothing_off():
    r = _series(c.Usage(messages=_ten("a", 5), prompts=[_prompt(0, "person"), _prompt(4, "harness")]))
    assert r["cost_set_off_the_person"].points[WEEK] == 1.0


def test_the_page_draws_them_under_a_heading_of_their_own_with_what_can_mislead():
    prompts = [_prompt(i, who) for i, who in enumerate(("person", "task", "session", "schedule"))]
    messages = [m for i in range(4) for m in _ten(f"m{i}", i, tokens=(1_000_000 * (4 - i), 0, 0, 0))]
    sources = _sources([_call(WEEK, "Read", "/a")], usage=[c.Usage(messages=messages, prompts=prompts)])
    result = t.trend(sources, now=NOW, since="2026-11-02", is_file=lambda p: False, born=lambda p: "")
    result["series"]["cost_model_opus"]["label"] = "Opus <&>"
    page = t.render_page(result, notes={"cost_units": ["a <b>caveat</b> of the caller"], "cost_model": ["on models"]},
                         worry={"cost_effort": "not at all"})  # fmt: skip
    before, apart = page.split(f"<h2>{c.SECTION}</h2>")
    apart = apart.split("<details><summary>Every value")[0]
    assert 'id="cost_' not in before and 'id="session_run"' in apart
    assert apart.count("<figure") == 5 == apart.count("What can mislead here")
    assert "a <b>caveat</b> of the caller" in apart and "better" not in apart
    assert "on models" in apart and "not at all" in apart and "<&>" not in page and 'id="cost_model"' in apart
    drawn = apart.split('id="cost_set_off"')[1].split("</svg>")[0]
    assert "Another session" in drawn.split("<svg")[1] and "A schedule" not in drawn.split("<svg")[1]
    assert "The person 40%" in apart and "A schedule 10% (not drawn)" in apart
    assert "<figure" in before and "Share of token units by model family: Opus" in page.replace("&lt;&amp;&gt;", "")  # the table of values


def test_a_page_with_no_usage_has_no_such_heading():
    result = t.trend(_sources([_call(WEEK, "Read", "/a")]), now=NOW, since="2026-11-02",
                     is_file=lambda p: False, born=lambda p: "")  # fmt: skip
    assert c.SECTION not in t.render_page(result)
    for s in result["series"].values():  # as an older version stored it
        for k in ("section", "within", "title", "misleads", "uneven"):
            del s[k]
    assert "<figure" in t.render_page(result)


def test_the_index_is_read_again_each_time_and_only_for_the_homes_asked(monkeypatch):
    rows = [{"home": h, "session": h, "kind": k, "messages": [], "prompts": [], "about": a}
            for h, k, a in (("a", "session", {"entrypoint": "sdk-cli"}), ("b", "subagent", {}), ("c", "session", {}))]  # fmt: skip

    class Facts:
        transcripts = staticmethod(lambda **kw: iter(rows))

    monkeypatch.setattr(t, "_facts", lambda: Facts)
    usage = t.IndexedUsage(homes=frozenset("ab"))
    for _ in range(2):
        assert [(u.session, u.main, u.headless) for u in usage] == [("a", True, True), ("b", False, False)]
    monkeypatch.setattr(t, "_home_names", lambda homes: {"c"})
    everything = t.load_sources(db="x", issues=list, events=[], skills_dirs=[]).usage
    assert (everything.db, len(list(everything))) == ("x", 3)
    one = t.load_sources(homes=["/c"], issues=list, events=[], skills_dirs=[]).usage
    assert [u.session for u in one] == ["c"]

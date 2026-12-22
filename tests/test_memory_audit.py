"""opsward memory-audit: fleet-wide rules stranded in project memory (addaix/opsward#79)."""

from pathlib import Path

import pytest

from opsward import memory_audit as ma


def _mem(home: Path, slug: str, filename: str, body: str, *, kind="feedback", name=None, description=""):
    folder = home / "projects" / slug / "memory"
    folder.mkdir(parents=True, exist_ok=True)
    front = f"---\nname: {name or filename}\ndescription: {description}\nmetadata:\n  type: {kind}\n---\n"
    (folder / f"{filename}.md").write_text(front + body)


def _home(tmp_path):
    home = tmp_path / ".claude"
    _mem(home, "-w-t-priv", "llm-via-aix", "Always route LLM generation calls through aix, never a vendor SDK directly.")
    _mem(home, "-w-t-kodokan", "aix-for-llm", "Never call a vendor SDK directly: always route LLM generation calls through aix.")
    _mem(home, "-w-t-priv", "priv-golden", "In priv, the CLI golden is re-recorded after each surface change.")
    _mem(home, "-w-t-priv", "old-merge", "Moved to the landing-a-branch skill.", name="old-merge-SUPERSEDED")
    _mem(home, "-w-t-priv", "who-i-am", "Python expert.", kind="user")
    (home / "projects" / "-w-t-priv" / "memory" / "MEMORY.md").write_text("- index\n")
    skill = home / "skills" / "aix-routing"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: aix-routing\ndescription: route LLM generation calls through aix\n---\nbody")
    (home / "CLAUDE.md").write_text("# Global\n")
    return home


def test_the_audit_finds_strandings_duplicates_owners_and_stubs(tmp_path):
    out = ma.audit(home=_home(tmp_path))
    by = {m["name"]: m for m in out["memories"]}
    assert set(by) == {"llm-via-aix", "aix-for-llm", "priv-golden", "old-merge-SUPERSEDED"}  # feedback only, no index
    assert by["llm-via-aix"]["scope"] == "fleet" and by["llm-via-aix"]["owner"] == "skill:aix-routing"
    assert [Path(d).stem for d in by["llm-via-aix"]["duplicates"]] == ["aix-for-llm"]
    assert by["priv-golden"]["scope"] == "project" and not by["priv-golden"]["duplicates"]
    assert by["old-merge-SUPERSEDED"]["stub"] and not by["old-merge-SUPERSEDED"]["owner"]
    assert out["counts"] == {"memories": 4, "projects": 2, "fleet": 2, "with_duplicates": 2, "stubs": 1, "covered": 2}


def test_not_yet_said_by_its_owner(tmp_path):
    out = ma.audit(home=_home(tmp_path), read_owner=lambda owner: "Something else entirely.")
    assert not [m for m in out["memories"] if m["covered"]]


def test_the_page_names_no_home_path_and_puts_fleet_rules_first(tmp_path):
    home = _home(tmp_path)
    page = ma.render(ma.audit(home=home), home=home)
    rows = [line for line in page.splitlines() if line.startswith("| ") and "Memory" not in line]
    assert rows[0].split(" | ")[2] == "fleet" and "delete (stub)" in rows[-1]
    assert str(home) not in page


def test_a_memory_naming_its_own_project_is_kept_with_it_despite_the_lossy_slug(tmp_path):
    """tw_platform's slug is ``...-tw-platform``; the real cwd comes from its transcripts (addaix/opsward#90)."""
    import json

    home = tmp_path / ".claude"
    cwd = "/w/tt/tw_platform"
    slug = ma.project_slug(cwd)
    _mem(home, slug, "deploys", "In tw_platform, deploys go through deploy.py; never rsync by hand.")
    _mem(home, slug, "naming", "The tw-platform CLI golden is re-recorded after each surface change.")
    folder = home / "projects" / slug
    records = [{"type": "mode"}, {"type": "system", "cwd": "/elsewhere"}, {"type": "system", "cwd": cwd}]
    (folder / "s1.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\n")

    assert ma.project_dir(folder) == cwd
    found = ma.memories(home)
    assert {m.project_dir for m in found} == {cwd}
    by = {m.name: ma.classify(m) for m in found}
    assert by["naming"] == ("project", "names its own project (tw_platform)")
    assert by["deploys"][0] == "fleet" and "though it names tw_platform" in by["deploys"][1]


def test_without_transcripts_the_slug_name_still_matches_inside_an_underscored_name(tmp_path):
    m = ma.Memory("p", "-w-tt-tw-platform", "feedback", "n", "", "The tw_platform golden is re-recorded.", "")
    assert ma.project_dir(tmp_path / "missing") == ""
    assert ma.classify(m) == ("project", "names its own project (platform)")


def _skill(home, name, description, body, *, called=None):
    folder = home / "skills" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(f"---\nname: {called or name}\ndescription: {description}\n---\n\n{body}\n")


def _fleet(tmp_path, rule, *, claude_md="# Global\n"):
    """A home with two skills beside the one rule, and the audit's row for that rule."""
    home = tmp_path / ".claude"
    _mem(home, "-w-t-priv", "the-rule", rule)
    _skill(home, "storage", "Read before touching files, blobs or databases.", "# Storage\n\n- Go through dol stores.\n- Keep exported ledgers under the user data folder, never beside the code.\n")
    _skill(home, "releases", "Publish packages to the index.", "# Releases\n\n- Tag after the build is green.\n\nLong notes on ledgers, folders, code and users, each word apart.\n")
    (home / "CLAUDE.md").write_text(claude_md)
    return home, lambda **kw: ma.audit(home=home, **kw)["memories"][0]


def test_a_rule_held_by_one_line_of_a_skill_finds_its_owner_and_the_line(tmp_path):
    """The description shares no word with the rule: only triage's rule lookup finds it (addaix/opsward#133)."""
    home, row = _fleet(tmp_path, "Always keep exported ledgers under the user data folder.\n\n**Why:** a deploy once wiped a build output that held receipts.")
    m = row()
    assert (m["owner"], m["covered"]) == ("skill:storage", True)
    assert m["said_at"].endswith("SKILL.md:9") and "exported ledgers" in Path(m["said_at"][:-2]).read_text().splitlines()[8]
    page = ma.render(ma.audit(home=home), home=home)
    assert "perhaps, skills/storage/SKILL.md:9" in page and str(home) not in page


def test_the_global_file_can_be_the_owner_that_says_it(tmp_path):
    _, row = _fleet(tmp_path, "Never delete project files with rm: use the trash command.", claude_md="# Global\n\n- Never delete files of a project with rm, use the trash command.\n")
    m = row()
    assert (m["owner"], m["covered"]) == ("CLAUDE.md", True) and m["said_at"].endswith("CLAUDE.md:3")


def test_a_rule_nothing_holds_goes_to_the_global_file_and_is_not_covered(tmp_path):
    _, row = _fleet(tmp_path, "Always answer invoices from violin makers within two weekdays.")
    m = row()
    assert (m["owner"], m["covered"], m["said_at"]) == ("CLAUDE.md", False, "")


def test_words_scattered_over_a_long_owner_do_not_cover_a_rule(tmp_path):
    scattered = "# Global\n\n" + "\n\n".join(f"- The {w} is elsewhere." for w in "violin makers invoices answer weekdays".split())
    _, row = _fleet(tmp_path, "Always answer invoices from violin makers within weekdays.", claude_md=scattered + "\n")
    assert not row()["covered"]
    assert not row(read_owner=lambda owner: scattered)["covered"]


def test_a_skill_is_named_by_its_folder_and_a_machine_without_instructions_still_audits(tmp_path):
    home, row = _fleet(tmp_path, "Always calibrate both telescopes before observing comets tonight.")
    _skill(home, "sky", "Calibrate both telescopes before observing comets tonight.", "# Sky\n", called="Night sky")
    assert row()["owner"] == "skill:sky" and Path(row()["said_at"]) == home / "skills" / "sky" / "SKILL.md"
    empty = ma.audit(home=tmp_path / "none", found=ma.memories(home))["memories"][0]
    assert (empty["owner"], empty["covered"]) == ("CLAUDE.md", False)


WHY = "\n\n**Why:** in May a customer waited three weeks because the courier misplaced the parcel twice."


@pytest.mark.parametrize("rule, line", [
    ("Always squash commits before merging a feature branch.", "Never squash commits before merging a feature branch."),
    ("Never store database blobs or files beside the code.", "Store database blobs and files beside the code."),
    ("Wait 30 days before deleting old customer backups.", "Wait 7 days before deleting old customer backups."),
    ("Always route customer payments through Zebrapay, never Quuxbank.", "Always route customer mail through the archive."),
    ("Prefer dol.", "Prefer pandas over dol for tables."),
    ("Never run the slow tests before a local commit.",
     "Tests are slow. A commit on a branch is local. We run many things before lunch, and never on Friday."),
])  # fmt: skip
def test_a_line_that_says_something_else_does_not_cover_a_rule(tmp_path, rule, line):
    _, row = _fleet(tmp_path, rule + WHY, claude_md=f"# Global\n\n- {line}\n")
    assert not row()["covered"]
    assert not row(read_owner=lambda owner: line)["covered"]


@pytest.mark.parametrize("body", [
    "# Storage\n{}" + WHY, "Feedback from the user on 2026-03-04:\n\n{}" + WHY, "Feedback from the user:\n{}\n**Why:** a deploy wiped the build output."])
def test_the_rule_is_read_past_a_heading_or_a_lead_in(tmp_path, body):
    rule = "Always keep exported ledgers under the user data folder."
    m = ma.Memory("p", "x", "feedback", "n", "", body.format(rule), "")
    assert ma.subject(m) == rule
    _, row = _fleet(tmp_path, body.format(rule))
    assert (row()["owner"], row()["covered"]) == ("skill:storage", True)


def test_a_description_that_is_a_title_is_not_taken_for_the_rule_in_the_body(tmp_path):
    home, _ = _fleet(tmp_path, "x")
    _skill(home, "invoices", "How customer invoices get emailed and printed.", "# Invoices\n")
    m = ma.Memory("p", "x", "feedback", "n", "How customer invoices get emailed and printed", "Always post invoices; never have customer invoices emailed or printed.", "")
    row = ma.audit(home=home, found=[m])["memories"][0]
    assert (row["owner"], row["covered"]) == ("skill:invoices", False)


@pytest.mark.parametrize("front", ["\ufeff---\nname: real-name\ndescription: d\n---\n", "---\nname: >\n  'real-name'\ndescription: d\n---\n"])
def test_a_skill_whose_name_is_read_two_ways_is_one_owner(tmp_path, front):
    home, row = _fleet(tmp_path, "Always polish brass telescopes with linen cloth." + WHY)
    (home / "skills" / "odd").mkdir()
    (home / "skills" / "odd" / "SKILL.md").write_text(front + "\n- Polish brass telescopes with linen cloth.\n", encoding="utf-8")
    assert (row()["owner"], row()["covered"]) == ("skill:odd", True)


def test_two_skills_with_one_name_keep_their_own_lines(tmp_path):
    home, row = _fleet(tmp_path, "Always polish brass telescopes with linen cloth." + WHY)
    _skill(home, "aaa", "First.", "- Polish brass telescopes with linen cloth.", called="same")
    _skill(home, "bbb", "Second.", "- Nothing here.", called="same")
    assert row()["owner"] == "skill:aaa" and Path(row()["said_at"].rpartition(":")[0]).parent.name == "aaa"


def test_the_page_quotes_the_line_and_names_no_path_outside_the_home(tmp_path):
    home, _ = _fleet(tmp_path, "Always polish brass telescopes with linen cloth." + WHY)
    elsewhere = tmp_path / "elsewhere" / "CLAUDE.md"
    elsewhere.parent.mkdir()
    elsewhere.write_text("- Polish brass telescopes with linen cloth.\n")
    page = ma.render(ma.audit(home=home, global_claude_md=elsewhere), home=home)
    assert "yes, elsewhere/CLAUDE.md:1: Polish brass telescopes with linen cloth." in page
    assert str(tmp_path) not in page


def test_owner_at_sets_how_much_a_skill_must_hold(tmp_path):
    _, row = _fleet(tmp_path, "Always keep exported ledgers under the user data folder for seven winters in Norway.")
    score = row(owner_at=0.1)["owner_score"]
    assert 0.1 < score < 1 and row(owner_at=0.1)["owner"] == "skill:storage"
    assert row(owner_at=score + 0.01)["owner"] == "CLAUDE.md"


def test_a_title_that_the_owner_s_description_shares_does_not_cover_the_body(tmp_path):
    home, _ = _fleet(tmp_path, "x")
    title = "How exported ledgers and customer reports get archived"
    _skill(home, "ledgers", title + ".", "# Ledgers\n")
    m = ma.Memory("p", "x", "feedback", "n", title, "Always gzip them first and name them after the quarter.", "")
    assert not ma.audit(home=home, found=[m])["memories"][0]["covered"]


def test_a_lead_in_that_forbids_is_part_of_the_rule(tmp_path):
    rule = "Never do any of these on the production server:\n- restart the customer database\n- delete old audit logs"
    _, row = _fleet(tmp_path, rule + WHY, claude_md="# Global\n\n- Restart the customer database and delete old audit logs.\n")
    assert not row()["covered"]


SAME = "Squash the commits of a feature branch before merging."


@pytest.mark.parametrize("claude_md, body, verbatim", [
    (f"# Global\n\n- **{SAME}**\n", f"# Rule\nAlways squash the commits of a feature branch before merging.{WHY}", True),
    ("# Global\n\n- Merge a feature branch before the squash of commits.\n", SAME, False),
    (f"# Global\n\n- Never {SAME.lower()}\n", SAME, False),
    (f"# Global\n\nNever do these:\n\n- {SAME}\n", SAME, False),
    (f"# Global\n\n## What you never do\n\n- {SAME}\n", SAME, False),
    (f"# Global\n\n- {SAME}\n", f"{SAME}\n\nOn release branches keep them apart.{WHY}", False),
])  # fmt: skip
def test_only_the_same_words_take_a_rule_off_the_stranded_ones(tmp_path, claude_md, body, verbatim):
    from opsward.candidates import is_stranded, stranded_candidates

    _, row = _fleet(tmp_path, body, claude_md=claude_md)
    m = {**row(), "scope": "fleet"}
    assert m["verbatim"] is verbatim and is_stranded(m) is not verbatim
    if m["covered"] and not verbatim:
        assert "perhaps already said" in stranded_candidates([m])[0].description

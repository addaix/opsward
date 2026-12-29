"""CLI dispatch for opsward."""

import json
import shutil
import signal
import sys
import threading
from contextlib import contextmanager
from dataclasses import asdict
from functools import partial
from pathlib import Path

from opsward.base import DiagnosisReport
from opsward.generate import generate as _generate, generate_skills as _generate_skills
from opsward.maintain import maintain as _maintain
from opsward.recommend import recommend_skills as _recommend_skills
from opsward.scan import scan
from opsward.score import diagnose as _diagnose


def _serialize_report(report: DiagnosisReport) -> dict:
    """Convert a DiagnosisReport to a JSON-serialisable dict."""
    d = asdict(report)
    d["project_root"] = str(report.project_root)
    d["project_type"] = report.project_type.value
    d["overall_score"] = report.overall_score
    d["grade"] = report.grade
    return d


def diagnose(
    *project_roots: str,
    format: str = "text",
    verbose: bool = False,
    min_score: int = 80,
):
    """Diagnose the AI agent setup of one or more projects.

    :param project_roots: one or more paths to project directories
    :param format: output format — 'text' or 'json'
    :param verbose: show additional detail in text output
    :param min_score: minimum overall score to pass (exit 0); below this exits 1
    """
    if not project_roots:
        project_roots = (".",)

    reports = []
    for root_str in project_roots:
        root = Path(root_str).resolve()
        if not root.is_dir():
            print(f"Error: {root_str} is not a directory", file=sys.stderr)
            sys.exit(2)

        sr = scan(root)
        report = _diagnose(sr)
        reports.append(report)

    if format == "json":
        data = [_serialize_report(r) for r in reports]
        output = data[0] if len(data) == 1 else data
        print(json.dumps(output, indent=2, default=str))
    else:
        for i, report in enumerate(reports):
            if i > 0:
                print("\n" + "=" * 60 + "\n")
            print(report)
            if verbose:
                sr = scan(report.project_root)
                _print_verbose(sr)

    worst = min(r.overall_score for r in reports)
    sys.exit(0 if worst >= min_score else 1)


def generate(
    *project_roots: str,
    write: bool = False,
    format: str = "text",
    agents_md: bool = False,
    hooks: bool = False,
):
    """Generate missing AI setup artifacts for one or more projects.

    By default, shows what would be created (dry run). Use --write to
    actually write files. Existing files are never overwritten.

    :param project_roots: one or more paths to project directories
    :param write: actually write files (default: dry run)
    :param format: output format — 'text' or 'json'
    :param agents_md: also generate AGENTS.md (cross-platform agent instructions)
    :param hooks: also generate starter hook scripts
    """
    if not project_roots:
        project_roots = (".",)

    all_files = []
    for root_str in project_roots:
        root = Path(root_str).resolve()
        if not root.is_dir():
            print(f"Error: {root_str} is not a directory", file=sys.stderr)
            sys.exit(2)

        sr = scan(root)
        files = _generate(sr, agents_md=agents_md, hooks=hooks)
        all_files.extend(files)

        if format == "json":
            continue

        # Text output
        if not files:
            print(f"{root.name}: nothing to generate — all artifacts present")
            continue

        action = "Creating" if write else "Would create"
        print(f"{root.name}: {len(files)} artifact(s)\n")
        for gf in files:
            rel = _relative_path(gf.target_path, root)
            exists = gf.target_path.exists()
            if exists:
                holds_hooks = gf.target_path.name == "settings.json"
                todo = "; add a `hooks` key to it by hand" if holds_hooks else ""
                print(f"  SKIP {rel}  (already exists{todo})")
            else:
                print(f"  {action} {rel}")

            if write and not exists:
                gf.target_path.parent.mkdir(parents=True, exist_ok=True)
                gf.target_path.write_text(gf.content, encoding="utf-8")

        if not write:
            print(f"\nDry run — pass --write to create files.")

    if format == "json":
        data = [
            {
                "target_path": str(gf.target_path),
                "exists": gf.target_path.exists(),
                "overwrite_policy": gf.overwrite_policy,
                "content_length": len(gf.content),
            }
            for gf in all_files
        ]
        print(json.dumps(data, indent=2))


def maintain(
    *project_roots: str,
    format: str = "text",
):
    """Check for stale references, out-of-sync docs, and other drift.

    Each finding carries a recommended triage: align (update the config to match the
    code), revert (restore the code the config describes) or ignore (a legitimately
    volatile reference: put `opsward: ignore-path` on its line).

    :param project_roots: one or more paths to project directories
    :param format: output format — 'text' or 'json'
    """
    if not project_roots:
        project_roots = (".",)

    all_suggestions = []
    for root_str in project_roots:
        root = Path(root_str).resolve()
        if not root.is_dir():
            print(f"Error: {root_str} is not a directory", file=sys.stderr)
            sys.exit(2)

        sr = scan(root)
        suggestions = _maintain(sr)
        all_suggestions.extend(suggestions)

        if format == "json":
            continue

        if not suggestions:
            print(f"{root.name}: no maintenance issues found")
            continue

        print(f"{root.name}: {len(suggestions)} issue(s)\n")
        for ms in suggestions:
            tag = f"{ms.category} → {ms.triage}" if ms.triage else ms.category
            print(f"  [{tag}] {ms.description}")
            if ms.diff:
                for line in ms.diff.splitlines():
                    print(f"    {line}")
        print()

    if format == "json":
        data = [
            {
                "category": ms.category,
                "description": ms.description,
                "diff": ms.diff,
                "triage": ms.triage,
            }
            for ms in all_suggestions
        ]
        print(json.dumps(data, indent=2))

    sys.exit(0 if not all_suggestions else 1)


def _relative_path(path: Path, base: Path) -> str:
    """Return path relative to base, or absolute if not under base.

    Rendered with forward slashes regardless of host OS (#21): this is display
    text, not a filesystem path, and a Windows-separated path leaking into
    printed output (or into generated doc content) is not portable.
    """
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return str(path)


def _print_verbose(sr):
    """Print extra scan details."""
    print("\nDetailed inventory:")
    print(f"  Skills:  {len(sr.skills)}")
    for s in sr.skills:
        print(f"    - {s.name} (SKILL.md: {'yes' if s.has_skill_md else 'no'})")
    print(f"  Agents:  {len(sr.agents)}")
    for a in sr.agents:
        print(f"    - {a.name}")
    print(f"  Rules:   {len(sr.rules)}")
    for r in sr.rules:
        print(f"    - {r.name}")
    print(f"  Docs:    {len(sr.docs)}")
    for d in sr.docs:
        print(f"    - {d.name} ({d.size_bytes} bytes)")
    print(f"  Hooks:   {'yes' if sr.hooks_config else 'no'}")


def install_skills(
    target: str = ".",
    *,
    global_install: bool = False,
    agents: bool = True,
    write: bool = False,
):
    """Install opsward's Claude Code skills (and agents) into a project or globally.

    By default, shows what would be created (dry run). Use --write to
    actually write files. Existing files are never overwritten.

    :param target: project directory (ignored when --global is set)
    :param global_install: install into ~/.claude/ instead of the project
    :param agents: also install agent definitions (default: True)
    :param write: actually write files (default: dry run)
    """
    if global_install:
        target_dir = Path.home() / ".claude"
    else:
        target_dir = Path(target).resolve() / ".claude"

    # Optionally scan the project for variable substitution
    sr = None
    if not global_install:
        project_root = Path(target).resolve()
        if project_root.is_dir():
            sr = scan(project_root)

    files = _generate_skills(
        target_dir,
        scan_result=sr,
        include_agents=agents,
    )

    if not files:
        print("Nothing to install — all skills already present.")
        return

    action = "Installing" if write else "Would install"
    print(f"{action} into {target_dir}/\n")

    for gf in files:
        rel = _relative_path(gf.target_path, target_dir)
        exists = gf.target_path.exists()
        if exists:
            print(f"  SKIP {rel}  (already exists)")
        else:
            print(f"  {action} {rel}")

        if write and not exists:
            gf.target_path.parent.mkdir(parents=True, exist_ok=True)
            gf.target_path.write_text(gf.content, encoding="utf-8")

    if not write:
        print("\nDry run — pass --write to install files.")


def recommend(
    *project_roots: str,
    format: str = "text",
):
    """Recommend ecosystem skills based on the project's tech stack.

    Analyzes dependencies and suggests skills from the community catalog.

    :param project_roots: one or more paths to project directories
    :param format: output format — 'text' or 'json'
    """
    if not project_roots:
        project_roots = (".",)

    all_recs = []
    for root_str in project_roots:
        root = Path(root_str).resolve()
        if not root.is_dir():
            print(f"Error: {root_str} is not a directory", file=sys.stderr)
            sys.exit(2)

        sr = scan(root)
        recs = _recommend_skills(sr)
        all_recs.extend(recs)

        if format != "json":
            if not recs:
                print(f"{root.name}: no skill recommendations")
            else:
                print(f"{root.name}: {len(recs)} recommended skill(s)\n")
                for rec in recs:
                    print(f"  {rec.name}")
                    print(f"    Reason: {rec.reason}")
                    print(f"    Source: {rec.source}")
                print()

    if format == "json":
        data = [
            {"name": r.name, "reason": r.reason, "source": r.source} for r in all_recs
        ]
        print(json.dumps(data, indent=2))


def find(
    query: str,
    *project_roots: str,
    kinds: str = "skill,agent",
    semantic: bool = False,
    limit: int = 10,
):
    """Find assets (skills, agents, docs) across one or more projects by QUERY.

    Cross-repo asset discovery via the toolery package
    (install with: pip install 'opsward[discovery]').

    :param query: search query
    :param project_roots: one or more project directories (default: current dir)
    :param kinds: comma-separated asset kinds — skill, agent, doc
    :param semantic: use toolery's ir semantic backend (needs toolery[ir])
    :param limit: max results to show
    """
    from opsward.discover import find_assets

    roots = project_roots or (".",)
    try:
        hits = find_assets(
            *roots, query=query, kinds=kinds, semantic=semantic, limit=limit
        )
    except ImportError as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)
    if not hits:
        print(f"No assets matching {query!r} in {', '.join(roots)}.")
        return
    for card, score in hits:
        print(f"{score:6.2f}  [{card.kind}] {card.name}")
        if card.source_uri:
            print(f"          {card.source_uri}")


def fleet(
    *project_roots: str,
    under: str = "",
    depth: int = 1,
    format: str = "text",
    manifest: str = "",
):
    """Diagnose many projects at once and roll the results up into one fleet report.

    The fleet is the given roots, plus the git repos found under --under. With --manifest
    the fleet is remembered: the roots and the latest summary are written to that JSON
    file, and a later run with only --manifest re-diagnoses the same roots (given roots or
    --under replace them). The manifest holds this machine's absolute paths, so keep it
    out of version control. Exits 1 when any root could not be diagnosed.

    :param project_roots: project directories to diagnose
    :param under: also diagnose every git repo found under this directory
    :param depth: how many levels below --under to look for git repos
    :param format: output format — 'text' or 'json' (the name-keyed summary)
    :param manifest: JSON file that remembers the fleet's roots and its latest summary
    """
    from opsward.fleet import (
        fleet as _fleet,
        git_roots_under,
        manifest_roots,
        write_manifest,
    )

    roots = [str(Path(r).resolve()) for r in project_roots]
    if under:
        parent = Path(under)
        if not parent.is_dir():
            print(f"Error: {under} is not a directory", file=sys.stderr)
            sys.exit(2)
        roots += [str(p.resolve()) for p in git_roots_under(parent, depth=depth)]
        if not roots:
            print(f"Error: no git repos under {under}", file=sys.stderr)
            sys.exit(2)
    if manifest and not project_roots and not under:
        try:
            roots = manifest_roots(manifest)
        except (ValueError, OSError) as e:  # JSONDecodeError is a ValueError
            print(f"Error: cannot read the manifest: {e}", file=sys.stderr)
            sys.exit(2)
    if not roots:
        print(
            "Error: no roots — give project directories, --under DIR, "
            "or an existing --manifest",
            file=sys.stderr,
        )
        sys.exit(2)

    roots = list(dict.fromkeys(roots))
    report = _fleet(roots)
    if format == "json":
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report)
    if manifest:
        # A typo'd root is not a fleet member: remember only roots that exist.
        members = [r for r in roots if report.errors.get(r) != "not a directory"]
        try:
            path = write_manifest(manifest, members, report)
        except OSError as e:
            print(f"Error: cannot write the manifest: {e}", file=sys.stderr)
            sys.exit(2)
        if _not_ignored_in_a_repo(path):
            print(
                f"Warning: {path.name} is inside a git work tree and not ignored; "
                "it holds this machine's paths, so add it to .gitignore",
                file=sys.stderr,
            )
    sys.exit(1 if report.errors else 0)


def lint(
    *project_roots: str,
    validators: str = "auto",
    format: str = "text",
):
    """Check skill specs and the hooks config: pass or fail, no score (exit 1 on any finding).

    The strict counterpart of `diagnose --min-score`, for CI and pre-commit. Validators:
    opsward (its own agentskills.io check, always there), skill (the skill package's
    validate(); pip install 'opsward[lint]'), and the external agnix and skillcheck
    linters (opt-in by name). auto runs opsward and skill, each when installed.

    :param project_roots: one or more project directories (default: current dir)
    :param validators: 'auto', or a comma list of: opsward, skill, agnix, skillcheck
    :param format: output format — 'text' or 'json'
    """
    from opsward.lint import lint as _lint, resolve_validators

    if format not in ("text", "json"):
        print("Error: format must be 'text' or 'json'", file=sys.stderr)
        sys.exit(2)
    try:
        chosen = resolve_validators(validators)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)
    findings = []
    for root_str in project_roots or (".",):
        root = Path(root_str).resolve()
        if not root.is_dir():
            print(f"Error: {root_str} is not a directory", file=sys.stderr)
            sys.exit(2)
        found = list(_lint(scan(root, claude_config_dir=None), validators=chosen))
        findings += [{"project": root.name, **f.to_dict()} for f in found]
        if format == "json":
            continue
        if not found:
            print(f"{root.name}: clean ({', '.join(chosen)})")
            continue
        print(f"{root.name}: {len(found)} finding(s) ({', '.join(chosen)})")
        for f in found:
            print(f"  {f}")
    if format == "json":
        print(json.dumps(findings, indent=2))
    sys.exit(1 if findings else 0)


def portability(
    *project_roots: str,
    format: str = "text",
):
    """Show which agent hosts find project instructions, and how renders drift from AGENTS.md.

    One row per host (claude, codex, copilot, cursor, ...) with how it is covered:
    symlink, import (an @AGENTS.md shim), native (reads AGENTS.md itself), copy, rules,
    or none. Then every section where a render differs from AGENTS.md, and (with
    opsward[lint]) every project skill whose render drops fields. Report-only.

    :param project_roots: one or more project directories (default: current dir)
    :param format: output format — 'text' or 'json'
    """
    from opsward.portability import LOSSY, check_portability

    if format not in ("text", "json"):
        print("Error: format must be 'text' or 'json'", file=sys.stderr)
        sys.exit(2)
    out = []
    for root_str in project_roots or (".",):
        root = Path(root_str).resolve()
        if not root.is_dir():
            print(f"Error: {root_str} is not a directory", file=sys.stderr)
            sys.exit(2)
        report = check_portability(root)
        out.append({"project": root.name, **report.to_dict()})
        if format == "json":
            continue
        width = max(map(len, report.coverage), default=0)
        print(
            f"{root.name}: {len(report.covered)}/{len(report.coverage)} host(s) covered"
        )
        for host, relation in report.coverage.items():
            print(f"  {host:<{width}}  {relation}")
        lossy = [f for f in report.findings if f.kind == LOSSY]
        for title, found in (
            ("AGENTS.md drift", [f for f in report.findings if f.kind != LOSSY]),
            ("Lossy skill renders", lossy),
        ):
            if found:
                print(f"  {title} ({len(found)}):")
                for f in found:
                    print(f"    {f}")
    if format == "json":
        print(json.dumps(out, indent=2))


def _not_ignored_in_a_repo(path: Path) -> bool:
    """True when ``path`` lies in a git work tree and is not ignored (no git: False)."""
    import subprocess

    try:
        done = subprocess.run(
            ["git", "check-ignore", "-q", path.name],
            cwd=path.parent,
            capture_output=True,
        )
    except OSError:
        return False
    return done.returncode == 1  # 0: ignored, 1: not ignored, 128: not a repo


def new(
    title: str,
    write: bool = False,
    project_root: str = ".",
    status: str = "Proposed",
    evidence: str = "",
):
    """Allocate the next numbered ADR for TITLE (dry run unless --write; never overwrites).

    :param title: the decision's title; the file name is derived from it
    :param write: actually write the file (default: dry run)
    :param project_root: the project directory (default: current dir)
    :param status: initial status — Proposed (default), or Accepted when the human has accepted it
    :param evidence: the issue, discussion or PR this rests on (a URL or #N)
    """
    from opsward.decisions import clean_title, new_adr

    if not clean_title(title):
        print("Error: the title is empty", file=sys.stderr)
        sys.exit(2)
    if status not in _ADR_STATUSES:
        print(
            f"Error: status must be one of {', '.join(_ADR_STATUSES)}", file=sys.stderr
        )
        sys.exit(2)
    root, decisions_dir = _decisions_dir(project_root)
    gf = new_adr(decisions_dir, title, status=status, evidence=evidence)
    rel = _relative_path(gf.target_path, root)
    if gf.target_path.exists():
        print(f"SKIP {rel}  (already exists)")
        sys.exit(1)
    if write:
        gf.target_path.parent.mkdir(parents=True, exist_ok=True)
        with open(
            gf.target_path, "x", encoding="utf-8"
        ) as fh:  # exclusive: never over a file
            fh.write(gf.content)
        print(f"Created {rel}")
    else:
        print(f"Would create {rel}\n\nDry run — pass --write to create it.")


def note(text: str, write: bool = False, project_root: str = "."):
    """Append TEXT as a dated one-line decision (a Y-statement) to decisions/log.md (dry run unless --write).

    :param text: the decision: "In the context of …, facing …, we decided for …, because …"
    :param write: actually append (default: dry run); the log is created from its template when missing
    :param project_root: the project directory (default: current dir)
    """
    from opsward.decisions import log_append

    if not " ".join(text.split()):
        print("Error: the text is empty", file=sys.stderr)
        sys.exit(2)
    root, decisions_dir = _decisions_dir(project_root)
    try:
        path, content = log_append(decisions_dir, text)
    except (OSError, UnicodeDecodeError) as e:
        print(
            f"Error: cannot read the existing log, nothing written: {e}",
            file=sys.stderr,
        )
        sys.exit(2)
    rel = _relative_path(path, root)
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"Appended to {rel}")
    else:
        verb = "append to" if path.exists() else "create"
        print(
            f"Would {verb} {rel} a dated entry: {' '.join(text.split())}\n\nDry run — pass --write to do it."
        )


def decision_check(project_root: str = "."):
    """Check that decision records are linked soundly: pass or fail, for CI (exit 1 on a broken link).

    Fails on two records with one id, a supersession told on one side only, a link in a
    record or to a record that leads nowhere, and a path in code to a record that was here
    and is gone. A path or id that may belong to another repository is printed as a note and
    does not fail. A line marked `opsward: ignore-path` is not checked. Reads tracked files
    only, writes nothing.

    :param project_root: the repository to check (default: current dir)
    """
    from opsward.decision_check import check

    try:
        found = check(Path(project_root).resolve())
    except (OSError, ValueError) as e:
        print(
            f"Error: cannot read {project_root} as a git repository: {e}",
            file=sys.stderr,
        )
        sys.exit(2)
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    for finding in found:  # a console that cannot show a file name still gets the line
        print(str(finding).encode(encoding, "replace").decode(encoding))
    failing = sum(f.fails for f in found)
    if failing:
        print(f"\n{failing} broken link(s) in the decision records.")
        sys.exit(1)
    print("Decision records: no broken link.")


#: The statuses `decision new` will stamp. Accepting is the operator's act: pass
#: `--status Accepted` only when the human has said so (ADR 0010 §2).
_ADR_STATUSES = ("Proposed", "Accepted")


def _decisions_dir(project_root: str) -> tuple[Path, Path]:
    """(root, root/<docs>/decisions), by the same resolver `scan` uses to find ADRs."""
    from opsward.scan import docs_dir_for

    root = Path(project_root).resolve()
    if not root.is_dir():
        print(f"Error: {project_root} is not a directory", file=sys.stderr)
        sys.exit(2)
    sr = scan(root, claude_config_dir=None)
    return root, docs_dir_for(root, sr.project_type, sr.docs_guide_path) / "decisions"


def eval_(
    project_root: str,
    *,
    judge: str = "rubric",
    samples: int = 1,
    tasks: str = "",
    runs: int = 1,
    format: str = "text",
    primitive: str = "",
    min_delta: float = 0.0,
    exam_line: str = "",
    owner_team: str = "",
    trigger: str = "",
):
    """Report-only evals of a project's agent setup: an LLM judge of CLAUDE.md, and golden tasks.

    The judge scores CLAUDE.md's subjective dimensions next to the rubric's own score. The
    golden tasks (a JSON list of {name, prompt, expect, forbid}, by default
    <docs>/evals/golden_tasks.json) run with and without CLAUDE.md and report the pass-rate
    delta. --judge rubric is free and deterministic (the rubric judge and an agent that
    quotes the config: it checks the harness, not a model); --judge anthropic makes paid
    calls (pip install 'opsward[eval]'). Exits 0 whenever it ran (a report, never a gate);
    2 only on a usage error.

    --primitive NAME evaluates one skill or agent instead: the same golden tasks run with
    that primitive's text installed next to CLAUDE.md and without it, and the report gives
    both pass rates, the delta, and a FLAG when the delta is below --min-delta (the judge
    is skipped; a run in which no call completed is INCONCLUSIVE, not a flag). The arms
    measure the primitive's text as always-on context next to CLAUDE.md, not how Claude Code
    loads it. Name a skill and its twin agent as skill:NAME or agent:NAME.

    --trigger CASES --primitive NAME asks instead whether a session loads the skill when it
    should, and leaves it when it should not: each case ({"triggers": [{id, prompt,
    should_load, why}]}) goes to a fresh headless Claude Code session in PROJECT_ROOT, and a
    program reads from its events whether it loaded the skill. With --judge rubric it starts
    no session: it checks the cases and says what a run would start. With --judge anthropic
    it runs them (one paid session per case and run, through the claude command). The
    counts are given per direction.

    :param project_root: the project directory
    :param judge: 'rubric' (free) or 'anthropic' (paid model calls)
    :param samples: judge samples per dimension (the median is reported)
    :param tasks: golden-tasks JSON file (default: <docs>/evals/golden_tasks.json, if present)
    :param runs: runs per golden task and arm
    :param format: output format — 'text' or 'json'
    :param primitive: one skill or agent to evaluate (NAME, skill:NAME or agent:NAME)
    :param min_delta: with --primitive, flag a with-minus-without pass-rate delta below this
    :param exam_line: append one JSON line with the golden-task result to this file, for a
        results registry (equerry's ExamLine fields: the primitive as its roster entry or
        path, the exam, the model, pass and total of the cases or a rate over several
        trials, the without arm as baseline); nothing is written when an arm completed no
        run
    :param owner_team: with --exam-line, the team the line belongs to (equerry requires one),
        for CLAUDE.md or a primitive that declares none; a declared team is kept
    :param trigger: with --primitive, a JSON file of trigger cases to run instead of the
        golden tasks
    """
    from opsward import evals, roster

    if format not in ("text", "json"):
        print("Error: format must be 'text' or 'json'", file=sys.stderr)
        sys.exit(2)
    if judge not in ("rubric", "anthropic"):
        print("Error: judge must be 'rubric' or 'anthropic'", file=sys.stderr)
        sys.exit(2)
    if owner_team and not roster.TEAM_NAME.fullmatch(owner_team):
        print(
            "Error: owner-team must be lower-case letters, digits and hyphens, a letter first",
            file=sys.stderr,
        )
        sys.exit(2)
    if samples < 1 or runs < 1:
        print("Error: samples and runs must be at least 1", file=sys.stderr)
        sys.exit(2)
    if not -1.0 <= min_delta <= 1.0:
        print("Error: min-delta must be between -1 and 1", file=sys.stderr)
        sys.exit(2)
    if min_delta and not primitive:
        print("Error: --min-delta needs --primitive", file=sys.stderr)
        sys.exit(2)
    root = Path(project_root).resolve()
    if not root.is_dir():
        print(f"Error: {project_root} is not a directory", file=sys.stderr)
        sys.exit(2)
    if trigger:
        if tasks or min_delta:
            print(
                "Error: --trigger goes with neither --tasks nor --min-delta",
                file=sys.stderr,
            )
            sys.exit(2)
        _eval_trigger(
            root,
            trigger,
            primitive=primitive,
            paid=judge == "anthropic",
            runs=runs,
            format=format,
            exam_line=exam_line,
            team=owner_team or None,
        )
        return
    sr = scan(root, claude_config_dir=None)
    tasks_path = Path(tasks) if tasks else evals.golden_tasks_path(sr)
    if tasks and not tasks_path.is_file():
        print(f"Error: {tasks} is not a file", file=sys.stderr)
        sys.exit(2)
    try:
        golden_tasks = (
            evals.load_golden_tasks(tasks_path) if tasks_path.is_file() else None
        )
    except ValueError as e:  # JSONDecodeError is a ValueError
        print(f"Error: cannot read the golden tasks: {e}", file=sys.stderr)
        sys.exit(2)
    if judge == "anthropic":
        try:
            the_judge, agent = evals.anthropic_judge(), evals.anthropic_agent()
        except (
            Exception
        ) as e:  # no SDK (ImportError) or no API key (the SDK's own error)
            print(f"Error: cannot start the paid judge: {e}", file=sys.stderr)
            sys.exit(2)
    else:
        the_judge, agent = evals.rubric_judge, evals.echo_agent

    from opsward.portability import claude_md_as_read

    config = claude_md_as_read(sr)
    the_primitive = None
    if primitive:
        try:
            the_primitive = evals.find_primitive(sr, primitive)
        except LookupError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(2)
        if golden_tasks is None:
            print(
                "Error: --primitive needs golden tasks (add "
                f"{evals.DFLT_GOLDEN_TASKS_RELPATH} under the docs folder, or pass --tasks)",
                file=sys.stderr,
            )
            sys.exit(2)
    judged = (
        evals.judge_claude_md(config, judge=the_judge, samples=samples)
        if sr.claude_md_path and not the_primitive
        else None
    )
    try:
        if golden_tasks is None:
            golden = None
        elif the_primitive:
            golden = evals.run_primitive_eval(
                golden_tasks,
                agent=agent,
                config=config,
                primitive=the_primitive,
                runs=runs,
                min_delta=min_delta,
            )
        else:
            golden = evals.run_golden_tasks(
                golden_tasks, agent=agent, config=config, runs=runs
            )
    except ValueError as e:  # e.g. two tasks share a name
        print(f"Error: bad golden tasks: {e}", file=sys.stderr)
        sys.exit(2)
    if format == "json":
        out = {
            "project": root.name,
            "judge": judged.to_dict() if judged else None,
            "golden": golden.to_dict() if golden else None,
        }
        print(json.dumps(out, indent=2))
    else:
        _print_eval_text(root, the_primitive, judged, golden)
    if exam_line:  # after the report: a bad path never costs the run its report
        if golden is None:
            print("No result line: no golden tasks were run", file=sys.stderr)
            return
        _append_exam_line(
            exam_line,
            partial(
                evals.exam_line,
                golden.golden if the_primitive else golden,
                model=(
                    evals.DFLT_JUDGE_MODEL
                    if judge == "anthropic"
                    else "none:echo-agent"
                ),
            ),
            root=root,
            primitive=the_primitive,
            cases_path=tasks_path,
            config_files=_config_files(sr),
            team=owner_team or None,
        )


def _eval_trigger(
    root, cases_path, *, primitive, paid, runs, format, exam_line, team
) -> None:
    """``opsward eval --trigger``: run (*paid*) or only check the trigger cases of one skill."""
    from opsward import evals, triggers

    kind, _, name = primitive.rpartition(":")
    if kind == "skill" or not kind:
        skill = name
    else:  # a plugin's skill keeps its scope
        skill = primitive.removeprefix("skill:")
    if not name or kind == "agent":
        print("Error: --trigger needs --primitive NAME, a skill", file=sys.stderr)
        sys.exit(2)
    if not Path(cases_path).is_file():
        print(f"Error: {cases_path} is not a file", file=sys.stderr)
        sys.exit(2)
    try:
        cases = triggers.load_trigger_cases(cases_path)
    except ValueError as e:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        print(f"Error: cannot read the trigger cases: {e}", file=sys.stderr)
        sys.exit(2)
    sr = scan(root, claude_config_dir=None)
    skill, aliases, in_project = _skill_names(sr, skill)
    if not in_project:
        print(
            f"Warning: no skill `{skill}` in {root.name}: a session is offered it only if it "
            "is installed for the user or by a plugin",
            file=sys.stderr,
        )
    if not paid:
        _print_trigger_plan(
            root, skill, cases, runs=runs, format=format, in_project=in_project
        )
        if exam_line:
            print("No result line: no session was started", file=sys.stderr)
        return
    if not shutil.which("claude"):
        print("Error: the claude command is not on PATH", file=sys.stderr)
        sys.exit(2)
    with _terminated_as_exit():
        report = triggers.run_triggers(
            cases,
            skill=skill,
            aliases=aliases,
            runner=triggers.claude_runner(root),
            runs=runs,
        )
    if format == "json":
        print(json.dumps({"project": root.name, "trigger": report.to_dict()}, indent=2))
    else:
        print(f"{root.name}: evals (report only)")
        print(report)
    if exam_line:
        try:  # a skill of the project is named by its roster entry or its path
            the_primitive = evals.find_primitive(sr, f"skill:{skill}")
        except LookupError:  # installed elsewhere: named by its name
            the_primitive = evals.Primitive("skill", skill, "")
        _append_exam_line(
            exam_line,
            partial(triggers.exam_line, report),
            root=root,
            primitive=the_primitive,
            cases_path=cases_path,
            team=team,
        )


def _skill_names(sr, skill: str) -> tuple[str, tuple[str, ...], bool]:
    """``(name, other names, whether the project has it)`` of a skill given by its folder's
    name or the name in its frontmatter: a session calls it by either."""

    def declared(info) -> str:
        return str(info.frontmatter.get("name") or "")

    folders = {info.name: info for info in sr.skills}
    info = folders.get(skill) or next(
        (i for i in sr.skills if declared(i) == skill), None
    )
    if info is None:
        return skill, (), False
    other = declared(info)
    # a name that is another skill's folder is that skill's
    return info.name, (other,) if other and other not in folders else (), True


@contextmanager
def _terminated_as_exit():
    """SIGTERM and SIGHUP (the terminal closed) raise ``SystemExit`` here, so that what runs
    is ended on the way out; one that is ignored (``nohup``) stays ignored."""

    def leave(signum, frame):
        sys.exit(128 + signum)

    before = {}
    if (
        threading.current_thread() is threading.main_thread()
    ):  # else the caller's business
        for name in ("SIGTERM", "SIGHUP"):  # Windows has no SIGHUP
            signum = getattr(signal, name, None)
            if signum is not None and signal.getsignal(signum) is not signal.SIG_IGN:
                before[signum] = signal.signal(signum, leave)
    try:
        yield
    finally:
        for signum, handler in before.items():
            signal.signal(signum, handler or signal.SIG_DFL)


def _print_trigger_plan(root, skill, cases, *, runs, format, in_project) -> None:
    should = sum(c.should_load for c in cases)
    plan = {
        "skill": skill,
        "in_project": in_project,
        "cases": len(cases),
        "should_load": should,
        "should_not_load": len(cases) - should,
        "sessions": len(cases) * runs,
    }
    if format == "json":
        print(json.dumps({"project": root.name, "trigger_plan": plan}, indent=2))
        return
    print(f"{root.name}: evals (report only)")
    print(
        f"Trigger `{skill}`: {len(cases)} case(s) read, {should} where it should load and "
        f"{len(cases) - should} where it should not"
    )
    for direction, n in (("should", should), ("should not", len(cases) - should)):
        if not n:
            print(f"  no case where it {direction} load: that direction is not tested")
    print(
        f"  no session was started; --judge anthropic starts {plan['sessions']} "
        "(paid Claude Code sessions)"
    )


def _config_files(sr) -> list:
    """What both arms of an eval read: the CLAUDE.md the scan found, and the AGENTS.md when
    CLAUDE.md imports it."""
    from opsward.portability import HostFile, claude_md_relpath

    files = [sr.claude_md_path] if sr.claude_md_path else []
    if files and sr.agents_md_path:
        # as its host reads it: a byte-order mark before "@AGENTS.md" does not hide the import
        content = (sr.claude_md_content or "").lstrip("\ufeff")
        claude_md = HostFile(claude_md_relpath(sr), content)
        if claude_md.relation == "import":
            files.append(sr.agents_md_path)
    return files


def _print_eval_text(root, the_primitive, judged, golden) -> None:
    from opsward import evals

    print(f"{root.name}: evals (report only)")
    if not the_primitive:
        print(judged if judged else "Judge: no CLAUDE.md to judge")
    if golden is not None:
        print(golden)
    else:
        print(
            f"Golden tasks: none (add {evals.DFLT_GOLDEN_TASKS_RELPATH} under the "
            "docs folder, or pass --tasks)"
        )


def _append_exam_line(
    path, make_line, *, root, primitive, cases_path, config_files=(), team=None
) -> None:
    """Append the run's result line to *path*, or say on stderr why there is none (never an
    error: eval is a report). *make_line* builds it from the fields worked out here
    (:func:`opsward.evals.exam_line`, :func:`opsward.triggers.exam_line`).

    A primitive that declares ``metadata.equerry`` is named as its roster entry
    (``<team>/<name>``, its declared ``version``, its ``team``), so equerry links the line to
    it; any other primitive by its path, with *team* when given.
    ``subject_commit`` is the project's commit, with ``-dirty`` when the primitive or the
    file of cases has uncommitted changes.
    """
    from opsward import roster

    subject, version = "CLAUDE.md", None
    files = [Path(cases_path), *map(Path, config_files)]  # the config is in both arms
    if primitive:
        where = _project_relative(primitive.path, root) if primitive.path else None
        subject = where or f"{primitive.kind}:{primitive.name}"
        if primitive.path:
            files.append(Path(primitive.path))
        for entry in roster.entries(root)[0]:  # the entry declared in this very file
            if where and entry["where"] == where:
                subject, version = entry["id"], entry["version"]
                team = entry["id"].split("/", 1)[0]
    line = make_line(
        subject=subject,
        exam=_project_relative(cases_path, root) or Path(cases_path).name,
        subject_version=version,
        team=team,
        subject_commit=_commit(root, files),
    )
    if line is None:
        print(
            "No result line: the run is inconclusive (see the report)", file=sys.stderr
        )
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"No result line: cannot write {path}: {e}", file=sys.stderr)


def _project_relative(path, root: Path) -> str | None:
    """*path* relative to the project, as written (a symlink inside the project keeps its
    own name), or ``None`` when it lies outside: a registry line never carries a local
    absolute path."""
    path = Path(path)
    for p, base in (
        (path, root),
        (path.absolute(), root),
        (path.resolve(), root.resolve()),
    ):
        try:
            rel = p.relative_to(base)
        except ValueError:
            continue
        if ".." not in rel.parts:
            return rel.as_posix()
    return None


def _commit(root: Path, files) -> str | None:
    """The project's short commit, ``-dirty`` when what was examined may differ from it:
    one of *files* has uncommitted changes, is untracked or ignored, or lies outside the
    checkout (a symlink out of it included). ``None`` outside a git checkout."""
    import subprocess

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10
        )

    try:
        head = git("rev-parse", "--short", "HEAD")
        top = git("rev-parse", "--show-toplevel").stdout.strip()
        if head.returncode or not top:
            return None
        dirty = False
        for f in (Path(f) for f in files):
            if not f.exists():
                continue
            real = f.resolve()
            if not real.is_relative_to(Path(top).resolve()):
                dirty = True  # outside the checkout: the commit does not hold it
            elif git("ls-files", "--error-unmatch", "--", str(real)).returncode:
                dirty = True  # untracked or ignored
            elif git("status", "--porcelain", "--", str(real)).stdout.strip():
                dirty = True
            elif git("status", "--porcelain", "--", str(f.absolute())).stdout.strip():
                dirty = True  # a tracked symlink retargeted since the commit
    except (OSError, subprocess.SubprocessError):
        return None
    return head.stdout.strip() + ("-dirty" if dirty else "")


def weekly(
    days: float = 30,
    format: str = "text",
    no_save: bool = False,
):
    """Print the agent setup's five numbers over the last DAYS, and one proposed change.

    Search before write, installed skills used, package CLAUDE.md loaded before edit,
    component issues resolved, corrections that held: read from this machine's Claude
    Code transcripts, its skills folder, ``gh`` and the fix-at-source event log, compared
    with the last run (kept in ~/.local/share/opsward/weekly). Report-only: the change is
    yours to pick.

    :param days: the window, in days
    :param format: output format — 'text' (a markdown page) or 'json'
    :param no_save: do not record this run as the next one's "last time"
    """
    from opsward.weekly import render
    from opsward.weekly import weekly as look

    if format not in ("text", "json"):
        print("Error: format must be 'text' or 'json'", file=sys.stderr)
        sys.exit(2)
    result = look(days=float(days), save=not no_save)
    print(json.dumps(result, indent=2) if format == "json" else render(result), end="")


def reach(
    *projects: str,
    home: str = "~/.claude",
    days: float = 0,
    format: str = "text",
):
    """Report which user-level skills a session can get to, and which nothing names.

    A skill is within reach when it is listed with its description, or named by the home's
    CLAUDE.md, an agent, or a skill within reach. Report-only.

    :param projects: project folders whose own instructions, agents and settings count too
    :param home: the Claude home whose skills folder is read
    :param days: also say which skills no session loaded in that many days (0: not read)
    :param format: output format — 'text' (a markdown page) or 'json'
    """
    from opsward.reach import reach as look
    from opsward.reach import render

    if format not in ("text", "json"):
        print("Error: format must be 'text' or 'json'", file=sys.stderr)
        sys.exit(2)
    try:
        result = look(*projects, home=home, days=float(days) or None)
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, indent=2) if format == "json" else render(result), end="")


def roster(
    project: str,
    check: bool = False,
    out: str = "",
):
    """Write (or check) roster.yaml from the metadata.equerry of skills and agents.

    Reads .claude/skills/*/SKILL.md and .claude/agents/*.md of PROJECT; a primitive that
    declares ``metadata: equerry: {team: ..., class: ..., origin: ..., version: ...,
    status: ...}`` is one roster entry (id team/name). Exits 2, writing nothing, when a
    declaration is malformed. With --check nothing is written: exit 1 when the file on
    disk is not what the primitives declare.

    :param project: the project directory
    :param check: compare roster.yaml with the primitives instead of writing it
    :param out: the roster file (default: PROJECT/roster.yaml)
    """
    from pathlib import Path

    from opsward import roster as r

    items, problems = r.entries(project)
    if problems:
        for p in problems:
            print(f"Error: {p}", file=sys.stderr)
        sys.exit(2)
    target = Path(out) if out else Path(project) / r.ROSTER_FILE
    if check:
        ok, why = r.check(project, path=target)
        print(
            "roster.yaml is current" if ok else f"Error: {why}",
            file=None if ok else sys.stderr,
        )
        sys.exit(0 if ok else 1)
    target.write_text(r.render(items), encoding="utf-8")
    print(f"{target.name}: {len(items)} primitive(s)")


def memory_audit(
    kinds: str = "feedback",
    format: str = "text",
):
    """List auto-memories that hold fleet-wide rules, and propose who should own each.

    Reads this machine's Claude Code auto-memory (~/.claude/projects/*/memory/*.md). For
    each memory: project or fleet scope (with the reason), near-duplicates in other folders,
    for a fleet-wide one the skill or ~/.claude/CLAUDE.md that should hold it and whether it
    already does, and stubs that only point elsewhere. Report-only: nothing is changed.

    :param kinds: comma-separated memory kinds (user, feedback, project, reference)
    :param format: output format — 'text' (a markdown page) or 'json'
    """
    from opsward.memory_audit import KINDS, audit, render

    chosen = tuple(k.strip() for k in kinds.split(",") if k.strip())
    if format not in ("text", "json") or not chosen or set(chosen) - set(KINDS):
        print(
            f"Error: format must be 'text' or 'json', kinds among {', '.join(KINDS)}",
            file=sys.stderr,
        )
        sys.exit(2)
    result = audit(kinds=chosen)
    print(json.dumps(result, indent=2) if format == "json" else render(result), end="")


def _card_targets(targets) -> list:
    """Card files for CLI targets: card files, directories holding cards, or card names.

    No target means every card behind this machine's installed skills, agents and hooks.
    A target that yields no card is a usage error (exit 2), never a silent pass.
    """
    from opsward.cards import card_files, find_card, installed_roots

    if not targets:
        return list(card_files(*installed_roots()))
    paths = []
    for target in targets:
        found = list(card_files(target)) if Path(target).exists() else []
        if not found:
            try:
                found = [find_card(target)]
            except LookupError as e:
                exists = Path(target).exists()
                print(
                    f"Error: no card in {target}" if exists else f"Error: {e}",
                    file=sys.stderr,
                )
                sys.exit(2)
        paths += found
    return list(dict.fromkeys(paths))


def cards_ls(*targets: str, format: str = "text"):
    """List primitive cards: state, kind, name and file.

    A target is a card file, a directory holding cards (a repository, a skills folder),
    or a card's name; none means every card behind this machine's installed skills,
    agents and hooks.

    :param targets: card files, directories, or card names
    :param format: output format — 'text' or 'json'
    """
    from opsward.cards import load_card, statuses

    cards = [load_card(p) for p in _card_targets(targets)]
    rows = [
        {
            "name": st.name,
            "kind": str(c.get("kind", "?")),
            "state": st.state,
            "path": st.path,
            "tagline": str(c.get("tagline", "")),
        }
        for c, st in zip(cards, statuses(cards))
    ]
    if format == "json":
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        for r in rows:
            print(f"{r['state']:<14} {r['kind']:<6} {r['name']:<24} {r['path']}")


def cards_check(*targets: str, source: str = "", format: str = "text"):
    """Report cards out of step with their primitive; exit 1 if any fails.

    Failing states: stale (the primitive's description, headings or docstring changed
    since the card was acknowledged), unreviewed, unrendered (the SVG is missing or was
    drawn from other JSON), missing-source, duplicate-name, invalid. Advice only:
    re-render (an older renderer drew it), re-ack (an older fingerprint algorithm).

    :param targets: card files, directories, or card names
    :param source: only the cards that list this file among their sources
    :param format: output format — 'text' or 'json'
    """
    from opsward.cards import cards_for_source, load_card, statuses

    paths = _card_targets(targets)
    cards = [load_card(p) for p in paths]
    found = list(statuses(cards))
    if source:
        wanted = {c["_path"] for c in cards_for_source(source, *paths)}
        found = [s for s in found if s.path in wanted]
    bad = [s for s in found if s.failing]
    if format == "json":
        print(
            json.dumps(
                [dict(asdict(s), failing=s.failing) for s in found],
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        for s in found:
            if s.state != "fresh":
                print(f"{s.state:<14} {s.name:<24} {s.note}")
        print(f"{len(found) - len(bad)} of {len(found)} cards pass")
    sys.exit(1 if bad else 0)


def cards_render(*targets: str):
    """Write each card's SVG beside its JSON (card.json -> card.svg).

    :param targets: card files, directories, or card names
    """
    from opsward.cards import load_card, render_card_file

    failed = False
    for path in _card_targets(targets):
        try:
            print(render_card_file(load_card(path)))
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            failed = True
    sys.exit(2 if failed else 0)


def cards_ack(*targets: str):
    """Record that each card still holds for its primitive as it is now, and redraw it.

    Run it after reading the primitive and updating the card if it needed it; the
    fingerprint written then is what `opsward cards check` compares. An invalid card is
    refused (exit 2) and left untouched.

    :param targets: card files, directories, or card names
    """
    from opsward.cards import ack_card, load_card

    if not targets:
        print("Error: name the cards to acknowledge", file=sys.stderr)
        sys.exit(2)
    failed = False
    for path in _card_targets(targets):
        try:
            card = ack_card(load_card(path))
            print(f"{card['name']}: {card['reviewed']['fingerprint']}")
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            failed = True
    sys.exit(2 if failed else 0)


def _triage_setup(roots, settings):
    from opsward.triage import load_settings, roots_from_settings, roots_of

    conf = load_settings(settings or None)
    try:
        return conf, (roots_of(roots) if roots else roots_from_settings(conf))
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)


def rules(
    query: str,
    *roots: str,
    limit: int = 5,
    min_share: float = -1.0,
    settings: str = "",
    format: str = "text",
):
    """Do we have a rule about QUERY? The rules inside the skills and CLAUDE.md files, with owner, layer and file:line.

    :param query: the subject, in a few words
    :param roots: skill folders or instruction files, each `path` or `path:layer` (default: the settings' roots, else the user's and the project's skills and CLAUDE.md)
    :param limit: how many rules to show
    :param min_share: the share of QUERY's words a line must hold to count as a rule about it (default: the settings' rule threshold, else 0.5); a weaker hit is not a rule
    :param settings: a triage settings file (default: $OPSWARD_TRIAGE_SETTINGS, else ~/.config/opsward/triage.yaml)
    :param format: text or json
    """
    from dataclasses import asdict

    from opsward.triage import DFLT_RULE_SHARE, find_rules

    conf, rts = _triage_setup(roots, settings)
    if min_share < 0:
        min_share = (conf.get("thresholds") or {}).get("rule", DFLT_RULE_SHARE)
    hits = find_rules(query, roots=rts, limit=limit, min_share=min_share)
    if format == "json":
        print(json.dumps([asdict(h) for h in hits], indent=2))
        return
    if not hits:
        print(
            f"No rule about {query!r} in {len(rts)} roots (none holds {min_share:.0%} of its words)."
        )
        return
    for h in hits:
        rid = f" {h.rule_id}" if h.rule_id else ""
        print(f"{h.share:4.2f}  {h.owner}{rid} [{h.layer}]  {h.text[:110]}")
        print(f"      {h.source}")
        if h.overrides:
            print(f"      overrides {h.core} {', '.join(h.overrides)}")
        for o in h.overridden_by:
            print(f"      overridden by {o}")


def _triage_kwargs(conf, loaded, transcript):
    from opsward.triage import loaded_skills, read_transcript

    th = conf.get("thresholds") or {}
    kw = {
        k: th[t]
        for k, t in (("owner_share", "owner"), ("rule_share", "rule"))
        if t in th
    }
    seen = loaded_skills(read_transcript(transcript)) if transcript else None
    if loaded:
        seen = (seen or set()) | {s.strip() for s in loaded.split(",") if s.strip()}
    return {**kw, "loaded": seen}


def triage(
    note: str,
    *roots: str,
    loaded: str = "",
    transcript: str = "",
    settings: str = "",
    format: str = "text",
):
    """Which skill should have caught NOTE, was it loaded, does it hold the rule; and what to propose.

    The verdict: coverage (no skill owns it), content (the owner has no rule), routing (the rule
    exists, its skill was not loaded), adherence (loaded, not followed: a higher rung), or
    unknown-routing (no evidence of what was loaded). Suggests only: record a proposal with
    `opsward proposals add`, and a person decides.

    :param note: the problem, as noted
    :param roots: skill folders or instruction files, each `path` or `path:layer`
    :param loaded: comma-separated skills the session had loaded (routing evidence)
    :param transcript: a Claude Code transcript (.jsonl) to read the loaded skills from
    :param settings: a triage settings file
    :param format: text or json
    """
    from opsward.triage import triage as _triage

    conf, rts = _triage_setup(roots, settings)
    v = _triage(note, roots=rts, **_triage_kwargs(conf, loaded, transcript))
    if format == "json":
        print(json.dumps(v.to_dict(), indent=2, default=str))
        return
    print(f"verdict: {v.verdict}")
    if v.owner:
        print(f"owner:   {v.owner} [{v.layer}]  (share {v.owner_share})")
    if v.rule:
        print(f"rule:    {v.rule.text[:110]}")
        print(f"         {v.rule.source}")
        if v.rule.overrides:
            print(f"         overrides {v.rule.core} {', '.join(v.rule.overrides)}")
        for o in v.rule.overridden_by:
            print(f"         overridden by {o}")
    if v.loaded is not None:
        print(f"loaded:  {'yes' if v.loaded else 'no'}")
    print("next:    " + v.proposal)
    print("candidates: " + ", ".join(f"{o} {s}" for o, s in v.candidates))


def triage_notes(
    notes: str,
    *roots: str,
    text_field: str = "text",
    loaded: str = "",
    settings: str = "",
    format: str = "text",
):
    """Triage every note in NOTES (a JSON-lines file or a folder) and summarise: verdicts, owners hit, notes nothing covers.

    Prints note ids, never note text (a note may quote a client).

    :param notes: a JSON-lines file, or a folder of .jsonl / .json notes
    :param roots: skill folders or instruction files, each `path` or `path:layer`
    :param text_field: the field holding each note's text
    :param loaded: comma-separated skills loaded in every session (rarely known; leave empty)
    :param settings: a triage settings file
    :param format: text or json
    """
    from opsward.triage import coverage, read_notes

    conf, rts = _triage_setup(roots, settings)
    report = coverage(
        read_notes(notes, text_field=text_field),
        roots=rts,
        **_triage_kwargs(conf, loaded, ""),
    )
    if format == "json":
        print(json.dumps(report, indent=2, default=str))
        return
    print(
        f"{report['notes']} notes: "
        + ", ".join(f"{k} {v}" for k, v in report["verdicts"].items() if v)
    )
    for owner, n in list(report["owners"].items())[:10]:
        print(f"  {n:3d}  {owner}")
    if report["uncovered"]:
        print("No skill owns: " + ", ".join(map(str, report["uncovered"])))


def overlap(*roots: str, min_share: float = 0.35, settings: str = ""):
    """Skill pairs whose descriptions share most of their subject words: candidates for routing confusion.

    :param roots: skill folders, each `path` or `path:layer`
    :param min_share: the smallest IDF-weighted share to report
    :param settings: a triage settings file
    """
    from opsward.triage import overlap as _overlap

    _, rts = _triage_setup(roots, settings)
    pairs = _overlap(roots=rts, min_share=min_share)
    if not pairs:
        print(f"No skill pair shares {min_share:.0%} of its description words.")
    for a, b, s in pairs:
        print(f"{s:4.2f}  {a}  <->  {b}")


def _store(settings, store):
    from opsward.triage import ProposalStore, load_settings

    conf = load_settings(settings or None)
    path = store or conf.get("proposals") or "~/.local/share/opsward/proposals.jsonl"
    return ProposalStore(
        path,
        approvers=conf.get("approvers") or {},
        overriders=conf.get("overriders") or (),
    )


def proposals_ls(
    *, all: bool = False, store: str = "", settings: str = "", format: str = "text"
):
    """The proposals waiting on a person's decision (--all: every proposal).

    :param all: include decided ones
    :param store: the proposals file (default: the settings' `proposals`, else ~/.local/share/opsward/proposals.jsonl)
    :param settings: a triage settings file
    :param format: text or json
    """
    from dataclasses import asdict

    st = _store(settings, store)
    items = list(st) if all else st.pending()
    if format == "json":
        print(json.dumps([asdict(p) for p in items], indent=2))
        return
    if not items:
        print("No proposals waiting." if not all else "No proposals.")
    for p in items:
        print(
            f"{p.id}  {p.status:9}  {p.kind:9}  {p.target} [{p.layer}]  -> {p.approver or '?'}"
        )
        print(f"       {p.text[:110]}")


def proposals_add(
    kind: str,
    target: str,
    text: str,
    *,
    layer: str = "",
    evidence: str = "",
    store: str = "",
    settings: str = "",
):
    """Record a proposed change (KIND: content, routing, new-skill, rung-up, pattern) to TARGET, for a person to decide.

    :param kind: content, routing, new-skill, rung-up, or pattern (a rule kept as data)
    :param target: the skill or file to change
    :param text: the proposed rule or change (invented examples only)
    :param layer: where it belongs: core when statable without naming the client, else the client's layer (default: the layer of the root holding TARGET, else core)
    :param evidence: comma-separated note ids, transcript ids or links (never a note's text)
    :param store: the proposals file
    :param settings: a triage settings file
    """
    from opsward.triage import Proposal, layer_of

    st = _store(settings, store)
    if not layer:
        _, rts = _triage_setup((), settings)
        layer = layer_of(target, rts) or "core"
    ev = [e.strip() for e in evidence.split(",") if e.strip()]
    try:
        p = st.add(Proposal(kind, target, layer, text, evidence=ev))
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)
    print(
        f"{p.id} proposed, waiting on {p.approver or 'nobody: set an approver for this layer in the settings'}"
    )


def proposals_decide(
    pid: str,
    status: str,
    *,
    by: str = "",
    reason: str = "",
    applied_in: str = "",
    override: bool = False,
    store: str = "",
    settings: str = "",
):
    """Record a person's decision on proposal PID: approved, rejected, withdrawn; or applied (with --applied-in).

    Approving or rejecting is the recorded approver's: --by must name them, or --override with a --reason.

    :param pid: the proposal's id
    :param status: approved, rejected, withdrawn or applied
    :param by: who decided (required)
    :param reason: why, in a line
    :param applied_in: where an approved change landed (a PR, a commit, a version)
    :param override: decide in the approver's place (needs --reason; kept in the record)
    :param store: the proposals file
    :param settings: a triage settings file
    """
    st = _store(settings, store)
    try:
        p = st.decide(
            pid, status, by=by, reason=reason, applied_in=applied_in, override=override
        )
    except (KeyError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)
    print(f"{p.id} {p.status} by {p.decided_by}")


# The SSOT of the CLI surface: a name -> command mapping, with nested groups.
_dispatch_funcs = {
    "diagnose": diagnose,
    "generate": generate,
    "maintain": maintain,
    "recommend": recommend,
    "install-skills": install_skills,
    "find": find,
    "fleet": fleet,
    "lint": lint,
    "portability": portability,
    "eval": eval_,
    "weekly": weekly,
    "reach": reach,
    "memory-audit": memory_audit,
    "roster": roster,
    "rules": rules,
    "triage": triage,
    "triage-notes": triage_notes,
    "overlap": overlap,
    "proposals": {
        "ls": proposals_ls,
        "add": proposals_add,
        "decide": proposals_decide,
    },
    "decision": {"new": new, "note": note, "check": decision_check},
    "cards": {
        "ls": cards_ls,
        "check": cards_check,
        "render": cards_render,
        "ack": cards_ack,
    },
}

# Design: `recommend.py` — tech-stack to skill recommendations

`opsward/recommend.py` answers one question: *given what this project depends on, which ready-made ecosystem skills should its agent have?* It is the "pull" side of opsward: `diagnose` grades the setup a project already has, `generate` scaffolds opsward's own artifacts, and `recommend` points at third-party skills the project does not have yet. It shipped in commit `283d71a` (March 2026), as item 8 of the v1 roadmap (`roadmap.md`, "Skill Recommendation from Ecosystem Catalogs").

## Inputs and outputs

| | |
|---|---|
| Public function | `recommend_skills(scan_result: ScanResult) -> list[SkillRecommendation]`, exported from `opsward/__init__.py` |
| Input | a `ScanResult` from `scan.py`. Only two fields are used: `project_root` (to locate dependency files) and `skills` (to skip skills already installed) |
| Output | a list of `SkillRecommendation(name, reason, source)` — a frozen dataclass defined in `recommend.py` itself, not in `base.py` |
| CLI | `opsward recommend [ROOT ...] [--format text\|json]` (`def recommend` in `cli.py`): one block per root in text mode, one flat JSON list of `{name, reason, source}` across all roots in JSON mode. Exits 0 for any existing root, never 1 on content (a recommendation is advice, not a failure); 2 for a missing root, like every command |
| Side effects | none. Files are read with `read_text_safe`; nothing is written or fetched from the network |

## How it works

`recommend_skills` materialises the generator `_iter_recommendations`, which does three things:

1. **Read what the project depends on.** `dependency_names` parses the manifests at the project root (`_MANIFESTS`, one small reader per file) and yields names: the requirements in `pyproject.toml` (`[project]`, its extras, `[dependency-groups]`, and the Poetry, PDM, uv and Hatch tables), `setup.cfg` and `requirements.txt`; the strings given to `install_requires` and `extras_require` in `setup.py`, which is parsed and never run; the dependency tables of `package.json` and the programs its scripts run (`wrangler deploy`); and, for a `Dockerfile` or `docker-compose` file, the word `docker` and the images it names. A manifest that is missing or cannot be parsed declares nothing.
2. **Match the curated table.** `_RECOMMENDATIONS` is an ordered list of `(signal_keywords, SkillRecommendation)` pairs (15 entries today: Supabase, Stripe, Cloudflare Workers, Firebase, Prisma, Docker, Terraform, FastAPI, Django, Flask, Next.js, Tailwind CSS, Vercel, Netlify, Anthropic SDK). An entry fires if **any** of its keywords is a **word of a dependency's name** (`_words`, split at `-`, `_`, `.`, `/` and `@`): `supabase` is in `@supabase/supabase-js`, `flask` in `Flask-Login`, and `next` is not in `nextflow`.
3. **Deduplicate.** An entry is skipped if a skill of the same `name` is already in `sr.skills` (installed in `.claude/skills/`) or was already yielded in this run. Output order is table order.

Every current entry points `source` at the VoltAgent `awesome-agent-skills` catalog; the catalog itself is not fetched or checked.

## The heuristics, and their known limits

Names are read from where a manifest declares them, so a description, a keyword, a classifier or a comment recommends nothing. What is left:

- **A word of a name, not the exact name.** `react-dom`, `flask-cors` and `langchain-anthropic` are meant to count, so any package with such a word in its name does (`next-auth`, `docker` the Python client).
- **Declared, not used.** An optional or development dependency counts like any other.
- **`setup.py` is read, not run.** Requirements it computes, adds with `append`, assigns to a key (`kw["install_requires"] = …`) or reads from another file are not seen.
- **A script's program, through known wrappers only.** `npx`, `yarn run`, `cross-env` and the others in `_RUNNERS` are looked through, and so are the quoted commands of `concurrently`, `sh` and `bash`; behind another wrapper (`nodemon --exec "next dev"`) only the wrapper is seen. The dependency tables usually name the tool anyway.
- **Not read:** `[build-system]` requirements, Flit and Pixi tables, `npm:` aliases, local paths (`-e ./libs/x`), the name behind an archive URL (`…/x/archive/main.zip`), a `pip install` inside a Dockerfile, and image names built from a variable.
- **Root only.** Only files at `project_root` are read, and a `-r other.txt` line is not followed. A monorepo's per-package manifests (which `scan.py` does detect, as `monorepo_packages`) are not consulted, and neither are lockfiles or `requirements/*.txt` variants.
- **Name-based dedup.** "Already installed" means a skill directory with exactly the recommendation's `name`. A differently named skill covering the same tool does not suppress the recommendation.

These are acceptable for an advisory command that always exits 0.

## Relation to the scorer

`recommend` is **independent of `score.py`**. `diagnose` does not call it, and no `ComponentScore` reflects whether recommended skills are installed. That separation is intentional for now:

- the scorer is a pure, deterministic judgment of what is *present* (see `decisions/0002-hardcoded-scoring-rubric.md`), while a recommendation is a suggestion about what is *absent* and depends on a curated, opinionated, and fast-changing third-party catalog;
- a wrong match would turn into an unfair point deduction;
- a project may legitimately decline a recommended skill.

The `Skills` component in `score.py` (`def _score_skills`) only grades the skills that exist: SKILL.md present, description present, `validate_skill_spec` clean. If recommendations ever feed `diagnose`, they belong in the advisory `suggestions` list (as `_check_agents_md` does for AGENTS.md), not in a weighted score, and only with the limits above in mind.

## Extension points

- **Add a mapping.** Append a `(keywords, SkillRecommendation)` pair to `_RECOMMENDATIONS`. A keyword is one lower-case word of a package's name (a test checks it). The step-by-step recipe is the `opsward-add-recommendation` dev skill (`.claude/skills/opsward-add-recommendation/SKILL.md`).
- **Add a signal file.** Add its filename and a reader (text in, names out) to `_MANIFESTS`. A reader may raise `ValueError` or `SyntaxError` on a malformed file: it then declares nothing. If the names are wanted elsewhere too, they belong on `ScanResult` (see the `opsward-add-scan-field` dev skill).
- **Change the source.** `source` is a free string per entry; a skill that lives outside the default catalog just names its own URL.
- **Catalog as data (not built).** The table is a hardcoded module constant, like the scoring rubric. Moving it to a bundled data file under `opsward/data/` (read via `importlib.resources`) is the natural step if it grows large or is shared with other tools; it should stay bundled, not user-overridable, for the same reproducibility reasons as the rubric.

## Tests

`tests/test_recommend.py` covers what counts as a dependency in each manifest, prose that must not, and malformed files. `tests/test_new_features.py::TestRecommendSkills` covers the empty project, a FastAPI match, no duplicates, and suppression by an installed skill. The `recommend_skills` doctest covers the empty `ScanResult`. `misc/cli_cases.txt` pins `recommend tests/fixtures/python_project` (which yields no recommendations) and `recommend --help` in the CLI goldens.

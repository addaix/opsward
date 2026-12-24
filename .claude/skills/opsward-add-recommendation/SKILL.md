---
name: opsward-add-recommendation
description: Add a tech-stack→skill mapping to opsward's recommendation engine in recommend.py, so `opsward recommend` suggests an ecosystem skill when it detects a dependency or framework (e.g. Supabase, FastAPI, Tailwind). Use when extending the curated `_RECOMMENDATIONS` list, adding a new detection signal, or changing where recommended skills are sourced from.
---

# Adding a skill recommendation to opsward

`opsward recommend` inspects a project's dependency files and suggests curated
ecosystem skills for the detected stack. All logic is in `opsward/recommend.py`.

## How matching works

`recommend_skills(scan_result)` (`def recommend_skills`) →
`_iter_recommendations` (`def _iter_recommendations`):

1. `dependency_names(root)` yields the names the project's manifests declare
   (`pyproject.toml`, `setup.py`, `setup.cfg`, `requirements.txt`, `package.json`,
   `Dockerfile`, `docker-compose.yml/.yaml`; one reader each, in `_MANIFESTS`).
   Descriptions, keywords and comments are not read.
2. For each `(signals, SkillRecommendation)` entry in `_RECOMMENDATIONS`, if
   **any** signal is a word of one of those names (`_words`: `supabase` is in
   `@supabase/supabase-js`, `react` is not in `preact`), the recommendation is
   yielded.
3. Recommendations already installed as skills (`sr.skills`) or already yielded
   are skipped (dedup by `rec.name`).

## Add an entry

Append a tuple to `_RECOMMENDATIONS` (`_RECOMMENDATIONS: list[` in `recommend.py`):

```python
(
    (
        ("signal1", "signal2"),  # lower-case words of a dependency's name
        SkillRecommendation(
            name="my-skill",  # also the dedup key
            reason="Foo framework detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
)
```

Guidelines:

- **A signal is one lower-case word of a package's name**, so `"tailwindcss"`,
  not `"tailwind css"` or `"@tailwindcss/vite"` (a test checks it). Avoid words
  many packages share. Provide multiple aliases when a tool has several
  (`("react", "next", "nextjs")`).
- **`name`** doubles as the dedup/existing-skill key — make it the canonical
  skill name.
- **`reason`** is a short human phrase shown in the report ("X detected").
- **`source`** is where the user gets the skill. The existing catalog points at
  `awesome-agent-skills`; reuse it unless the skill genuinely lives elsewhere.
- Order matters only for output ordering; matching is independent per entry.

## If you need a new detection signal

To match on a file not already read, add its filename and a reader (text in,
names out) to `_MANIFESTS`. A malformed file may raise `ValueError` or
`SyntaxError` there: it then declares nothing.

## Verify

```bash
python -m opsward recommend /path/to/project-with-that-dep   # should list it
python -m opsward recommend . --format json                  # machine output
pytest
```

Add a case to `tests/test_recommend.py`: a project whose manifest declares the
dependency and assert your recommendation appears — and that it is
suppressed when an equally-named skill already exists. The doctest on
`def recommend_skills` shows the empty-project baseline.

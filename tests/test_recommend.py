"""What a project depends on, read from its manifests: names, not letters anywhere in a file."""

import json
import time

import pytest

from opsward.recommend import recommend_skills
from opsward.scan import scan


def _recommended(tmp_path, **files):
    for name, text in files.items():
        name = {"pyproject": "pyproject.toml", "setup_py": "setup.py", "setup_cfg": "setup.cfg",
                "requirements": "requirements.txt", "package": "package.json",
                "compose": "docker-compose.yml"}.get(name, name)  # fmt: skip
        text = json.dumps(text) if isinstance(text, dict) else text
        (tmp_path / name).write_text(text, encoding="utf-8")
    return [r.name for r in recommend_skills(scan(tmp_path, claude_config_dir=None))]


@pytest.mark.parametrize(
    "files",
    [
        {"pyproject": '[project]\nname = "x"\ndescription = "The next context for Claude, in a flask"\n'
                      'keywords = ["claude", "react"]\ndependencies = ["nextflow"]\n'},
        {"pyproject": '[project]\nname = "nextflow-stripe"\n# django and fastapi came before\ndependencies = []\n'},
        {"pyproject": '[project]\nname = "x"\n[project.urls]\nHome = "https://x.vercel.app"\n[tool.x]\ndjango = true\n'},
        {"setup_cfg": "[metadata]\nname = x\ndescription = next to django\n[options]\ninstall_requires =\n    numpy\n"},
        {"setup_py": "from setuptools import setup\nsetup(name='x', description='flask', keywords=['claude'],\n"
                     "      install_requires=['numpy'])\n"},
        {"requirements": "# django is gone\n-r flask.txt\nnumpy  # was stripe\npreact\n"},
        {"package": {"name": "next-thing", "description": "react to stripe", "keywords": ["vercel"],
                     "dependencies": {"preact": "1", "context": "1"},
                     "scripts": {"a": "echo Built with claude", "b": "npm publish --tag next", "c": "node next.js",
                                 "d": "git commit -m \"next release\"", "e": "npm test -- react", "f": "next 'dev"}}},
    ],
)  # fmt: skip
def test_a_word_in_the_prose_of_a_manifest_is_no_dependency(tmp_path, files):
    assert _recommended(tmp_path, **files) == []


@pytest.mark.parametrize(
    "files, names",
    [
        ({"pyproject": '[project]\nname = "x"\ndependencies = ["FastAPI[standard]>=0.1 ; python_version > \'3.9\'"]\n'},
         ["fastapi"]),
        ({"pyproject": '[project]\nname = "x"\n[project.optional-dependencies]\npay = ["stripe"]\n'
                       '[dependency-groups]\nweb = [{include-group = "pay"}, "flask_cors"]\n'}, ["stripe", "flask"]),
        ({"pyproject": '[tool.poetry.dependencies]\npython = "^3.10"\ndjango = "^5"\n'
                       '[tool.poetry.group.ai.dependencies]\nlangchain-anthropic = "*"\n'}, ["django", "anthropic-sdk"]),
        ({"setup_cfg": "[options]\ninstall_requires =\n    django>=4\n[options.extras_require]\nweb =\n    flask\n"},
         ["django", "flask"]),
        ({"setup_py": "from setuptools import setup\nNEEDS = ['django>=4']\n"
                      "setup(name='x', install_requires=NEEDS, extras_require={'pay': ['stripe']})\n"},
         ["stripe", "django"]),
        ({"requirements": "supabase==2\n  Flask-Login>=1 # sessions\nstripe @ https://x.io/s.whl\n"},
         ["supabase", "stripe", "flask"]),
        ({"package": {"dependencies": {"next": "15", "@supabase/supabase-js": "2"},
                      "devDependencies": {"@tailwindcss/vite": "4"}, "peerDependencies": {"@prisma/client": "6"}}},
         ["supabase", "prisma", "nextjs", "tailwindcss"]),
        ({"package": {"dependencies": {"react-dom": "19"}, "scripts": {"deploy": "npm run build && wrangler deploy"}}},
         ["cloudflare-workers", "nextjs"]),
        ({"Dockerfile": "FROM python:3.12\n"}, ["docker"]),
        ({"Dockerfile": "FROM node:20 AS next\nFROM next\nRUN python <<X\nfrom django.db import x\nX\n"}, ["docker"]),
        ({"Dockerfile": "FROM --platform=linux/amd64 supabase/postgres:15 AS db # flask\n"}, ["supabase", "docker"]),
        ({"package": {"scripts": {"dev": "concurrently \"next dev\" \"stripe listen\"", "up": "sh -c 'docker compose up'",
                                  "ship": "(npx wrangler@latest deploy)", "css": "npx @tailwindcss/cli -i a.css"}}},
         ["stripe", "cloudflare-workers", "docker", "nextjs", "tailwindcss"]),
        ({"setup_py": "from setuptools import setup\nkw = {'name': 'flask', 'install_requires': ['django']}\nsetup(**kw)\n"},
         ["django"]),
        ({"setup_py": "def main():\n    base: list = ['django']\n    base += ['stripe']\n"
                      "    setup(install_requires=base + ['numpy'], extras_require={'fastapi': 'flask\\nnumpy'})\n"},
         ["stripe", "django", "flask"]),
        ({"requirements": "-e git+https://x.io/o/a.git#egg=django\ngit+https://x.io/o/flask.git@v1\n"
                          "https://x.io/w/stripe-1.0-py3-none-any.whl\n"}, ["stripe", "django", "flask"]),
        ({"requirements": "git+https://x.io/django/django.git@stable/4.2.x\n"
                          "git+https://x.io/o/stripe.git#subdirectory=src/x\ngit+https://x.io/o/z.git@fix/flask # a/b\n"},
         ["stripe", "django"]),
        ({"package": {"scripts": {"a": "yarn run next dev", "b": "npm exec -- wrangler deploy",
                                  "c": "pnpm --filter web prisma generate", "d": "concurrently \"echo hi\" \"stripe listen\"",
                                  "e": "dotenv -e .env -- sudo docker build ."}}},
         ["stripe", "cloudflare-workers", "prisma", "docker", "nextjs"]),
        ({"compose": "services:\n  a:\n    image: 'reg.io:443/supabase/postgres:15' # flask\n"}, ["supabase", "docker"]),
        ({"Dockerfile": "FROM localhost:5000/supabase/x@sha256:ab AS Next\nFROM next\n"}, ["supabase", "docker"]),
        ({"setup_cfg": "[options]\ninstall-requires = django\nzip_safe = 1\nzip_safe = 1\n"}, ["django"]),
        ({"pyproject": "[tool.hatch.envs.dev]\ndependencies = ['flask']\n"}, ["flask"]),
        ({"compose": "services:\n  db:\n    image: supabase/postgres:15\n"}, ["supabase", "docker"]),
    ],
)  # fmt: skip
def test_what_a_project_depends_on_is_found_where_it_is_declared(tmp_path, files, names):
    assert _recommended(tmp_path, **files) == names


@pytest.mark.parametrize(
    "files",
    [
        {"pyproject": "[project\nfastapi"},
        {"pyproject": 'project = 3\ntool = ["django"]\n[dependency-groups]\na = "flask"\n'},
        {"package": '{"dependencies": ["next"], "scripts": 3}'},
        {"package": '["next"]'},
        {"package": '{"dependencies": '},
        {"setup_py": "setup(install_requires=['django'"},
        {"setup_cfg": "install_requires = django\n"},
        {"setup_py": "x = " + "[" * 5000 + "]" * 5000 + "\nsetup(install_requires=['django'])\n"},
        {"setup_py": "a = b\nb = a\nsetup(install_requires=a)\n"},
    ],
)
def test_a_manifest_that_cannot_be_read_recommends_nothing(tmp_path, files):
    assert _recommended(tmp_path, **files) == []


def test_every_signal_can_match():
    from opsward.recommend import _RECOMMENDATIONS, _words

    for signals, rec in _RECOMMENDATIONS:
        for signal in signals:
            assert _words(signal) == {signal}, f"{rec.name}: {signal!r} is not one lower-case word"


def test_reading_a_manifest_is_quick_and_quiet(tmp_path, recwarn):
    """20,000 blank lines, or one word as long, took seconds with a pattern that went back over them."""
    start = time.perf_counter()
    long = "FROM x\n" + "\n" * 20_000 + "FROM " + "a" * 40_000 + " b c\nFROM " + ":" * 40_000 + "/\n"
    script = {"scripts": {"a": "x" * 40_000 + " " + "@" * 40_000 + "&" * 40_000}}
    assert _recommended(tmp_path, Dockerfile=long, setup_py="p = '\\d'\n", package=script) == ["docker"]
    assert time.perf_counter() - start < 3 and not recwarn.list

# About this build

This documentation was built on **2026-12-21 14:20 UTC** from commit 4b831f5 on branch main, for **opsward 0.0.70** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.70) is behind the latest release on PyPI (0.0.71): `pip install opsward` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 4b831f53fc44a06e5868f6791e5fb12923f00cbb |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/opsward        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/opsward                                                                |
| Run          | 50820512391                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 4b831f53fc44a06e5868f6791e5fb12923f00cbb (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #8f3254                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 0.0.71, newer than the documented version (0.0.70).

## Reproduce

```bash
git clone https://github.com/addaix/opsward && cd opsward
git checkout 4b831f53fc44a06e5868f6791e5fb12923f00cbb
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).

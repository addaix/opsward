# About this build

This documentation was built on **2026-12-22 03:06 UTC** from commit 167f6af on branch main, for **opsward 0.0.72** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.72) is behind the latest release on PyPI (0.0.73): `pip install opsward` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 167f6af016b410a6e4164c49be8428749c59f5d6 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/opsward        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/opsward                                                                |
| Run          | 50959729787                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 167f6af016b410a6e4164c49be8428749c59f5d6 (in the history of the built commit) |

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

Latest release: 0.0.73, newer than the documented version (0.0.72).

## Reproduce

```bash
git clone https://github.com/addaix/opsward && cd opsward
git checkout 167f6af016b410a6e4164c49be8428749c59f5d6
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).

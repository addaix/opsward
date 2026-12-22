# About this build

This documentation was built on **2026-12-22 06:17 UTC** from commit d7a38f2 on branch main, for **opsward 0.0.74** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.74) is behind the latest release on PyPI (0.0.75): `pip install opsward` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | d7a38f2ed3bbeb663ccffc81d50b1187601878e6 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/opsward        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/opsward                                                                |
| Run          | 50988385994                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | d7a38f2ed3bbeb663ccffc81d50b1187601878e6 (in the history of the built commit) |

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

Latest release: 0.0.75, newer than the documented version (0.0.74).

## Reproduce

```bash
git clone https://github.com/addaix/opsward && cd opsward
git checkout d7a38f2ed3bbeb663ccffc81d50b1187601878e6
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).

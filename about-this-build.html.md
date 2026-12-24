# About this build

This documentation was built on **2026-12-24 19:54 UTC** from commit 161c459 on branch main, for **opsward 0.0.87** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.87) is behind the latest release on PyPI (0.0.88): `pip install opsward` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 161c459397beb9e01fba0cb3cae65536dbba3961 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/opsward        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/opsward                                                                |
| Run          | 51656457161                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 161c459397beb9e01fba0cb3cae65536dbba3961 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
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

Latest release: 0.0.88, newer than the documented version (0.0.87).

## Reproduce

```bash
git clone https://github.com/addaix/opsward && cd opsward
git checkout 161c459397beb9e01fba0cb3cae65536dbba3961
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).

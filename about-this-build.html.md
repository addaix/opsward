# About this build

This documentation was built on **2026-12-21 20:37 UTC** from commit 906247a on branch main, for **opsward 0.0.71** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.71) is behind the latest release on PyPI (0.0.72): `pip install opsward` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 906247ad50e72f0b1799e75f571caf3032316d1b |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/opsward        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/opsward                                                                |
| Run          | 50893102510                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 906247ad50e72f0b1799e75f571caf3032316d1b (in the history of the built commit) |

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

Latest release: 0.0.72, newer than the documented version (0.0.71).

## Reproduce

```bash
git clone https://github.com/addaix/opsward && cd opsward
git checkout 906247ad50e72f0b1799e75f571caf3032316d1b
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).

# About this build

This documentation was built on **2026-12-29 00:40 UTC** from commit c58524c on branch main, for **opsward 0.0.91** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.91) is behind the latest release on PyPI (0.0.92): `pip install opsward` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | c58524c649ba3842fafa3b59282e59fb0956733e |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/opsward        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/opsward                                                                |
| Run          | 52418422853                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | c58524c649ba3842fafa3b59282e59fb0956733e (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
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

Latest release: 0.0.92, newer than the documented version (0.0.91).

## Reproduce

```bash
git clone https://github.com/addaix/opsward && cd opsward
git checkout c58524c649ba3842fafa3b59282e59fb0956733e
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).

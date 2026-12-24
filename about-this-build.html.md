# About this build

This documentation was built on **2026-12-24 19:46 UTC** from commit 98de2d1 on branch main, for **opsward 0.0.85** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 98de2d104930cd71c8ffe72c038d838dff055b77 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/opsward        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/opsward                                                                |
| Run          | 51655208005                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 98de2d104930cd71c8ffe72c038d838dff055b77 (in the history of the built commit) |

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

Latest release: 0.0.85, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/addaix/opsward && cd opsward
git checkout 98de2d104930cd71c8ffe72c038d838dff055b77
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).

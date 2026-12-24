# opsward.recommend

Recommend skills from the ecosystem based on project tech stack.

Maps detected dependencies and frameworks to curated skill sources. What a project depends on
is read from where its manifests declare it ([`dependency_names()`](#opsward.recommend.dependency_names)), never from their prose.

### Functions

| [`dependency_names`](#opsward.recommend.dependency_names)(root)        | The names of what the manifests at `root` declare: packages, the programs that `package.json` scripts run, container images, and `docker` for a container file.   |
|--------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`recommend_skills`](#opsward.recommend.recommend_skills)(scan_result) | Recommend ecosystem skills based on detected tech stack.                                                                                                          |

### Classes

| [`SkillRecommendation`](#opsward.recommend.SkillRecommendation)(name, reason, source)   | A recommended skill from the ecosystem.   |
|----------------------------------------------------------------------------------------------|-------------------------------------------|

### *class* opsward.recommend.SkillRecommendation(name, reason, source)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A recommended skill from the ecosystem.

### opsward.recommend.dependency_names(root)

The names of what the manifests at `root` declare: packages, the programs that
`package.json` scripts run, container images, and `docker` for a container file. A
manifest that cannot be read declares nothing.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.recommend.recommend_skills(scan_result)

Recommend ecosystem skills based on detected tech stack.

```pycon
>>> from pathlib import Path
>>> from opsward.base import ScanResult
>>> recommend_skills(ScanResult(project_root=Path('/tmp/empty')))
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`SkillRecommendation`](#opsward.recommend.SkillRecommendation)]

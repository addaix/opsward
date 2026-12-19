# opsward.maintain

### opsward.maintain(scan_result, `*`, previous_report=None, claude_md_max_chars=10000)

Detect maintenance issues and return suggestions.

```pycon
>>> from pathlib import Path
>>> from opsward.base import ScanResult
>>> maintain(ScanResult(project_root=Path('/tmp/empty')))
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MaintenanceSuggestion`](opsward.base.html.md#opsward.base.MaintenanceSuggestion)]

# toolkit

Small helpers for building plain-text reports.

```python
from toolkit.utils import truncate, percent
from toolkit.report import format_row

truncate("A very long title", 10)   # 'A very lo…'
percent(1, 3)                       # '33.3%'
```

Run the tests with `python3 -m unittest`.

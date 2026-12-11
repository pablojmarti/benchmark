# timefmt

Parse and format short, human-readable durations such as `1h30m`, `45s` or `2h 5s`.

```python
from timefmt import parse_duration, format_duration

parse_duration("1h30m")   # 5400
format_duration(5400)     # '1h30m'
```

Run the tests with `python3 -m unittest`.

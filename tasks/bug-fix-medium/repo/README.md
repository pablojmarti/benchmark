# budget

Tracks recurring subscriptions and builds a monthly spending report.

```python
from datetime import date
from budget import Subscription, monthly_totals, format_report

subs = [Subscription("Music", 999, date(2027, 1, 15))]
print(format_report(subs, 2027))
```

Amounts are in cents. Run the tests with `python3 -m unittest`.

# notifier

Builds email messages and sends them through a pluggable transport, with retries.

```python
from notifier.config import load_config
from notifier.notify import notify

load_config("settings.json")      # optional: override the defaults in notifier.config.CONFIG
report = notify(users, "Weekly digest", "Hello!", transport=my_smtp_send)
```

A transport is any callable `transport(host, port, message, timeout)`. It raises `ConnectionError` when sending fails.

Run the tests with `python3 -m unittest`.

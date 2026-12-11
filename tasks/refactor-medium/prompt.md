The `notifier` package reads its settings from a global, mutable dict, `notifier.config.CONFIG`, which `load_config()` changes in place. Replace it with an immutable settings object that is passed in explicitly.

Target design:

1. `notifier/config.py` defines a frozen dataclass `Settings` with the same fields and defaults as the keys of today's `CONFIG`.
2. `Settings.from_file(path)` is a classmethod that returns a `Settings` built from the defaults plus the values in a JSON file. Like `load_config()` today, it raises `ValueError` for an unknown key, and it does not change any other object.
3. `CONFIG` and `load_config` are removed. No module in the package keeps settings in module-level state, and none uses `global`.
4. Every function that read `CONFIG` takes the settings as a new **first** parameter. The new signatures are:
   - `build_message(settings, to, subject, body)` in `notifier/message.py`
   - `send(settings, message, transport)` in `notifier/transport.py`
   - `notify(settings, users, subject, body, transport)` in `notifier/notify.py`
5. Apart from where the settings come from, behaviour doesn't change: same results, same retries, same errors.

Update the existing tests to the new API. They run with `python3 -m unittest`.

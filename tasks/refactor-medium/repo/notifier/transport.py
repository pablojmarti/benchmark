from __future__ import annotations

from collections.abc import Callable

from notifier.config import CONFIG

Transport = Callable[[str, int, dict, float], None]


class SendError(Exception):
    """Every attempt to send a message failed."""


def send(message: dict[str, str], transport: Transport) -> int:
    """Send message, retrying on ConnectionError. Returns the number of attempts used.

    Makes at most 1 + CONFIG["retries"] attempts. In dry-run mode nothing is sent and 0 is returned.
    """
    if CONFIG["dry_run"]:
        return 0
    attempts = 1 + CONFIG["retries"]
    for attempt in range(1, attempts + 1):
        try:
            transport(CONFIG["smtp_host"], CONFIG["smtp_port"], message, CONFIG["timeout_s"])
            return attempt
        except ConnectionError as e:
            last = e
    raise SendError(f"giving up on {message['to']} after {attempts} attempts: {last}")

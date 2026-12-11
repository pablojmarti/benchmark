from __future__ import annotations

from collections.abc import Callable

from notifier.config import Settings

Transport = Callable[[str, int, dict, float], None]


class SendError(Exception):
    """Every attempt to send a message failed."""


def send(settings: Settings, message: dict[str, str], transport: Transport) -> int:
    """Send message, retrying on ConnectionError. Returns the number of attempts used.

    Makes at most 1 + settings.retries attempts. In dry-run mode nothing is sent and 0 is returned.
    """
    if settings.dry_run:
        return 0
    attempts = 1 + settings.retries
    for attempt in range(1, attempts + 1):
        try:
            transport(settings.smtp_host, settings.smtp_port, message, settings.timeout_s)
            return attempt
        except ConnectionError as e:
            last = e
    raise SendError(f"giving up on {message['to']} after {attempts} attempts: {last}")

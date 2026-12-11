from __future__ import annotations

from notifier.config import Settings


def build_message(settings: Settings, to: str, subject: str, body: str) -> dict[str, str]:
    """Return the message dict for one recipient."""
    if "@" not in to:
        raise ValueError(f"not an email address: {to!r}")
    return {
        "from": settings.sender,
        "to": to,
        "subject": settings.subject_prefix + subject,
        "body": body,
    }

from __future__ import annotations

from notifier.config import CONFIG


def build_message(to: str, subject: str, body: str) -> dict[str, str]:
    """Return the message dict for one recipient."""
    if "@" not in to:
        raise ValueError(f"not an email address: {to!r}")
    return {
        "from": CONFIG["sender"],
        "to": to,
        "subject": CONFIG["subject_prefix"] + subject,
        "body": body,
    }

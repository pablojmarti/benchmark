from __future__ import annotations

from notifier.config import CONFIG
from notifier.message import build_message
from notifier.transport import SendError, Transport, send


def notify(users: list[str], subject: str, body: str, transport: Transport) -> dict:
    """Send one message per user. Returns a report of what happened.

    report = {"sent": [...], "failed": [...], "attempts": total attempts, "dry_run": bool}
    """
    report = {"sent": [], "failed": [], "attempts": 0, "dry_run": CONFIG["dry_run"]}
    for user in users:
        message = build_message(user, subject, body)
        try:
            report["attempts"] += send(message, transport)
            report["sent"].append(user)
        except SendError:
            report["attempts"] += 1 + CONFIG["retries"]
            report["failed"].append(user)
    return report

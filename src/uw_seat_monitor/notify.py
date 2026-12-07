import logging
import re
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Callable

from uw_seat_monitor.tls import ssl_context

NTFY_BASE_URL = "https://ntfy.sh"
NTFY_TOPIC_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
REQUEST_TIMEOUT_SECONDS = 15
MAC_SOUND = "Glass"
MAC_NOTIFICATION_SCRIPT = (
    "on run argv",
    'display notification (item 2 of argv) with title (item 1 of argv) sound name (item 3 of argv)',
    "end run",
)

log = logging.getLogger(__name__)


class NotificationError(Exception):
    pass


def validate_ntfy_topic(topic: str) -> str:
    if not NTFY_TOPIC_PATTERN.match(topic):
        raise ValueError("NTFY_TOPIC must be 16-64 characters of letters, digits, '-' or '_'")
    return topic


def notify_mac(title: str, message: str) -> None:
    script_args = [arg for line in MAC_NOTIFICATION_SCRIPT for arg in ("-e", line)]
    try:
        subprocess.run(
            ["/usr/bin/osascript", *script_args, title, message, MAC_SOUND],
            check=True, capture_output=True, timeout=REQUEST_TIMEOUT_SECONDS,
        )
        subprocess.run(["/usr/bin/say", title], check=True, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as error:
        raise NotificationError(f"macOS notification failed: {error}") from error


def notify_phone(topic: str, title: str, message: str) -> None:
    request = urllib.request.Request(
        f"{NTFY_BASE_URL}/{validate_ntfy_topic(topic)}",
        data=message.encode(),
        headers={"Title": title, "Priority": "urgent", "Tags": "rotating_light"},
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS, context=ssl_context()):
            pass
    except (urllib.error.URLError, TimeoutError) as error:
        raise NotificationError(f"ntfy push failed: {error}") from error


def make_notifier(ntfy_topic: str | None, mac: bool = sys.platform == "darwin") -> Callable[[str, str], None]:
    channels: list[tuple[str, Callable[[str, str], None]]] = [("mac", notify_mac)] if mac else []
    if ntfy_topic:
        topic = validate_ntfy_topic(ntfy_topic)
        channels.append(("phone", lambda title, message: notify_phone(topic, title, message)))

    if not channels:
        raise ValueError("no alert channels: set NTFY_TOPIC or run on macOS")

    def notify(title: str, message: str) -> None:
        errors = []
        for name, channel in channels:
            try:
                channel(title, message)
            except NotificationError as error:
                log.error("%s channel failed: %s", name, error)
                errors.append(error)
        if len(errors) == len(channels):
            raise NotificationError("; ".join(str(e) for e in errors))

    return notify

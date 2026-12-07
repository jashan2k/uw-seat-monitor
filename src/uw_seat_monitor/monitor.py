import json
import logging
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Iterable

from uw_seat_monitor.notify import NotificationError
from uw_seat_monitor.schedule import ScheduleError, Section, has_open_seat

FAILURES_BEFORE_ALERT = 3

log = logging.getLogger(__name__)

Fetch = Callable[[str], tuple[Section, ...]]
Notify = Callable[[str, str], None]


@dataclass(frozen=True)
class MonitorState:
    notified: frozenset[str] = frozenset()
    failures: dict[str, int] = field(default_factory=dict)
    error_alerted: frozenset[str] = frozenset()

    @classmethod
    def load(cls, path: Path) -> "MonitorState":
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text())
        return cls(
            notified=frozenset(raw.get("notified", [])),
            failures={str(k): int(v) for k, v in raw.get("failures", {}).items()},
            error_alerted=frozenset(raw.get("error_alerted", [])),
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "notified": sorted(self.notified),
            "failures": self.failures,
            "error_alerted": sorted(self.error_alerted),
        }
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, indent=2))
        temporary.replace(path)


def _record_failure(state: MonitorState, course: str, error: Exception, notify: Notify) -> MonitorState:
    count = state.failures.get(course, 0) + 1
    log.warning("%s: check failed (%d in a row): %s", course, count, error)
    state = replace(state, failures={**state.failures, course: count})
    if count < FAILURES_BEFORE_ALERT or course in state.error_alerted:
        return state
    try:
        notify(f"Seat monitor cannot read {course}", f"{count} checks failed in a row: {error}")
    except NotificationError as notify_error:
        log.error("%s: failure alert not delivered: %s", course, notify_error)
        return state
    return replace(state, error_alerted=state.error_alerted | {course})


def _record_success(state: MonitorState, course: str) -> MonitorState:
    failures = {k: v for k, v in state.failures.items() if k != course}
    return replace(state, failures=failures, error_alerted=state.error_alerted - {course})


def check_course(course: str, state: MonitorState, fetch: Fetch, notify: Notify) -> MonitorState:
    try:
        sections = fetch(course)
    except ScheduleError as error:
        return _record_failure(state, course, error, notify)
    state = _record_success(state, course)
    log.info("%s: %s", course, ", ".join(f"{s.name} {s.enrolled}/{s.capacity}" for s in sections))
    if not has_open_seat(sections):
        return state
    try:
        notify(f"Seat open: {course}", f"Enrol in {course} on Quest now.")
    except NotificationError as error:
        log.error("%s: seat alert not delivered, will retry next run: %s", course, error)
        return state
    log.info("%s: seat alert sent; this course is no longer monitored", course)
    return replace(state, notified=state.notified | {course})


def run_once(courses: Iterable[str], state: MonitorState, fetch: Fetch, notify: Notify) -> MonitorState:
    for course in courses:
        if course not in state.notified:
            state = check_course(course, state, fetch, notify)
    return state

import argparse
import logging
import os
import sys
from pathlib import Path

from uw_seat_monitor.monitor import MonitorState, run_once
from uw_seat_monitor.notify import NotificationError, make_notifier
from uw_seat_monitor.schedule import (
    COURSE_PATTERN,
    TERM_PATTERN,
    ScheduleError,
    collect_rows,
    fetch_html,
    fetch_sections,
)

DEFAULT_COURSES = "ECE 657D,ECE 752"
DEFAULT_TERM = "1271"
DEBUG_ROW_LIMIT = 40
DEFAULT_STATE = Path.home() / "Library/Application Support/uw-seat-monitor/state.json"

log = logging.getLogger("uw_seat_monitor")


def _config() -> tuple[tuple[str, ...], str, str, Path]:
    courses = tuple(c.strip() for c in os.environ.get("SEAT_MONITOR_COURSES", DEFAULT_COURSES).split(",") if c.strip())
    term = os.environ.get("SEAT_MONITOR_TERM", DEFAULT_TERM).strip()
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    state_path = Path(os.environ.get("SEAT_MONITOR_STATE", DEFAULT_STATE))
    bad = [c for c in courses if not COURSE_PATTERN.match(c)]
    if not courses or bad:
        raise ValueError(f"SEAT_MONITOR_COURSES has invalid entries: {bad or 'none given'}")
    if not TERM_PATTERN.match(term):
        raise ValueError(f"SEAT_MONITOR_TERM {term!r} is not a term code like 1271")
    if not topic:
        raise ValueError("NTFY_TOPIC is not set; phone alerts need it")
    return courses, term, topic, state_path


def _check(courses: tuple[str, ...], term: str) -> int:
    status = 0
    for course in courses:
        try:
            sections = fetch_sections(course, term)
        except ScheduleError as error:
            print(f"{course}: ERROR {error}")
            status = 1
            continue
        for s in sections:
            print(f"{course}: {s.name} enrolled {s.enrolled}/{s.capacity} {'OPEN' if s.has_space else 'full'}")
    return status


def _debug_rows(courses: tuple[str, ...], term: str) -> int:
    for course in courses:
        try:
            rows = collect_rows(fetch_html(course, term))
        except ScheduleError as error:
            print(f"{course}: ERROR {error}")
            return 1
        print(f"=== {course}: {len(rows)} rows ===")
        for index, row in enumerate(rows[:DEBUG_ROW_LIMIT]):
            print(f"{index:2d} [{len(row)} cells] {list(row)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Alert when a UW course section has an open seat.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="print current seat counts and exit; sends nothing")
    mode.add_argument("--debug-rows", action="store_true", help="print the parsed table rows and exit")
    mode.add_argument("--test-notify", action="store_true", help="send one test alert to the Mac and phone")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        courses, term, topic, state_path = _config()
        notify = make_notifier(topic)
    except ValueError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2

    if args.debug_rows:
        return _debug_rows(courses, term)
    if args.check:
        return _check(courses, term)
    if args.test_notify:
        try:
            notify("Seat monitor test", "If you see this, alerts work.")
        except NotificationError as error:
            print(f"test alert failed: {error}", file=sys.stderr)
            return 1
        return 0

    state = MonitorState.load(state_path)
    remaining = [c for c in courses if c not in state.notified]
    if not remaining:
        log.info("all courses already alerted; nothing left to monitor")
        return 0
    state = run_once(remaining, state, lambda course: fetch_sections(course, term), notify)
    state.save(state_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

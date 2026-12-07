from uw_seat_monitor.monitor import FAILURES_BEFORE_ALERT, MonitorState, run_once
from uw_seat_monitor.schedule import ScheduleError, Section

OPEN = (Section("LEC 001", 60, 59),)
FULL = (Section("LEC 001", 60, 60),)
COURSES = ("ECE 657D", "ECE 752")


class FakeNotifier:
    def __init__(self):
        self.messages = []

    def __call__(self, title, message):
        self.messages.append((title, message))


def fetcher(results):
    def fetch(course):
        outcome = results[course]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return fetch


def test_alerts_once_for_an_open_course_and_keeps_watching_the_other():
    notify = FakeNotifier()
    fetch = fetcher({"ECE 657D": OPEN, "ECE 752": FULL})

    state = run_once(COURSES, MonitorState(), fetch, notify)
    state = run_once(COURSES, state, fetch, notify)

    assert notify.messages == [("Seat open: ECE 657D", "Enrol in ECE 657D on Quest now.")]
    assert state.notified == frozenset({"ECE 657D"})


def test_alerts_for_both_courses_when_both_open():
    notify = FakeNotifier()

    state = run_once(COURSES, MonitorState(), fetcher({"ECE 657D": OPEN, "ECE 752": OPEN}), notify)

    assert [title for title, _ in notify.messages] == ["Seat open: ECE 657D", "Seat open: ECE 752"]
    assert state.notified == frozenset(COURSES)


def test_stops_fetching_a_course_after_it_was_notified():
    fetched = []

    def fetch(course):
        fetched.append(course)
        return FULL

    run_once(COURSES, MonitorState(notified=frozenset({"ECE 657D"})), fetch, FakeNotifier())

    assert fetched == ["ECE 752"]


def test_alerts_once_after_repeated_failures_and_resets_on_success():
    notify = FakeNotifier()
    failing = fetcher({"ECE 657D": ScheduleError("section table not found"), "ECE 752": FULL})

    state = MonitorState()
    for _ in range(FAILURES_BEFORE_ALERT + 2):
        state = run_once(COURSES, state, failing, notify)

    assert [title for title, _ in notify.messages] == ["Seat monitor cannot read ECE 657D"]

    state = run_once(COURSES, state, fetcher({"ECE 657D": FULL, "ECE 752": FULL}), notify)

    assert state.failures == {}
    assert state.error_alerted == frozenset()


def test_state_round_trips_through_json(tmp_path):
    path = tmp_path / "state.json"
    state = MonitorState(
        notified=frozenset({"ECE 752"}),
        failures={"ECE 657D": 2},
        error_alerted=frozenset({"ECE 657D"}),
    )

    state.save(path)

    assert MonitorState.load(path) == state
    assert MonitorState.load(tmp_path / "missing.json") == MonitorState()

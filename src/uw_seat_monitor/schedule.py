import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser

from uw_seat_monitor.tls import ssl_context

SCHEDULE_URL = "https://classes.uwaterloo.ca/cgi-bin/cgiwrap/infocour/salook.pl"
COURSE_PATTERN = re.compile(r"^([A-Z]{2,8}) (\d{3}[A-Z]?)$")
TERM_PATTERN = re.compile(r"^1\d{2}[159]$")
SECTION_PATTERN = re.compile(r"^[A-Z]{3} \d{3}$")
REQUIRED_COLUMNS = ("Comp Sec", "Enrl Cap", "Enrl Tot")
REQUEST_TIMEOUT_SECONDS = 30
USER_AGENT = "uw-seat-monitor/0.1"


class ScheduleError(Exception):
    pass


@dataclass(frozen=True)
class Section:
    name: str
    capacity: int
    enrolled: int

    @property
    def is_lecture(self) -> bool:
        return self.name.startswith("LEC ")

    @property
    def has_space(self) -> bool:
        return self.enrolled < self.capacity


@dataclass
class _Table:
    row: list[str] | None = None
    cell: list[str] | None = None


class _RowCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[tuple[str, ...]] = []
        self.tables: list[_Table] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "table":
            self.tables.append(_Table())
        elif not self.tables:
            return
        elif tag == "tr":
            self._finish_row()
            self.tables[-1].row = []
        elif tag in ("td", "th"):
            table = self.tables[-1]
            self._close_cell()
            if table.row is None:
                table.row = []
            table.cell = []

    def handle_endtag(self, tag: str) -> None:
        if not self.tables:
            return
        if tag in ("td", "th"):
            self._close_cell()
        elif tag == "tr":
            self._finish_row()
        elif tag == "table":
            self._finish_row()
            self.tables.pop()

    def handle_data(self, data: str) -> None:
        if self.tables and self.tables[-1].cell is not None:
            self.tables[-1].cell.append(data)

    def close(self) -> None:
        super().close()
        while self.tables:
            self._finish_row()
            self.tables.pop()

    def _close_cell(self) -> None:
        table = self.tables[-1]
        if table.cell is not None and table.row is not None:
            table.row.append(" ".join("".join(table.cell).split()))
        table.cell = None

    def _finish_row(self) -> None:
        self._close_cell()
        table = self.tables[-1]
        if table.row:
            self.rows.append(tuple(table.row))
        table.row = None


def collect_rows(html: str) -> list[tuple[str, ...]]:
    collector = _RowCollector()
    collector.feed(html)
    collector.close()
    return collector.rows


def parse_sections(html: str) -> tuple[Section, ...]:
    rows = collect_rows(html)
    header_index = next(
        (i for i, row in enumerate(rows) if all(column in row for column in REQUIRED_COLUMNS)),
        None,
    )
    if header_index is None:
        raise ScheduleError("section table not found on the schedule page")
    header = rows[header_index]
    name_col, cap_col, total_col = (header.index(column) for column in REQUIRED_COLUMNS)
    min_cells = max(name_col, cap_col, total_col) + 1
    sections = []
    for row in rows[header_index + 1 :]:
        if len(row) < min_cells:
            continue
        name, capacity, enrolled = row[name_col], row[cap_col], row[total_col]
        if SECTION_PATTERN.match(name) and capacity.isdigit() and enrolled.isdigit():
            sections.append(Section(name, int(capacity), int(enrolled)))
    if not sections:
        raise ScheduleError("no sections found in the section table")
    return tuple(sections)


def has_open_seat(sections: tuple[Section, ...]) -> bool:
    return any(section.is_lecture and section.has_space for section in sections)


def fetch_html(course: str, term: str) -> str:
    course_match = COURSE_PATTERN.match(course)
    if not course_match:
        raise ValueError(f"invalid course {course!r}; expected a form like 'ECE 657D'")
    if not TERM_PATTERN.match(term):
        raise ValueError(f"invalid term {term!r}; expected a code like '1271' for Winter 2027")
    subject, number = course_match.groups()
    body = urllib.parse.urlencode(
        {"level": "grad", "sess": term, "subject": subject, "cournum": number}
    ).encode()
    request = urllib.request.Request(SCHEDULE_URL, data=body, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS, context=ssl_context()) as response:
            return response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError) as error:
        raise ScheduleError(f"could not reach the schedule page: {error}") from error


def fetch_sections(course: str, term: str) -> tuple[Section, ...]:
    return parse_sections(fetch_html(course, term))

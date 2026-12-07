import pytest

from uw_seat_monitor.schedule import ScheduleError, Section, has_open_seat, parse_sections

PAGE = """
<html><body>
<table border=2>
<tr><th>Subject</th><th>Catalog #</th><th>Units</th><th>Title</th></tr>
<tr><td align=center>ECE </td><td align=center>657D </td><td>0.50</td><td>Deep Learning</td></tr>
<tr><td colspan=4><table border=1>
<tr><th>Class</th><th>Comp Sec</th><th>Camp Loc</th><th>Assoc Class</th><th>Rel 1</th><th>Rel 2</th>
<th>Enrl Cap</th><th>Enrl Tot</th><th>Wait Cap</th><th>Wait Tot</th><th>Time Days/Date</th>
<th>Bldg Room</th><th>Instructor</th></tr>
<tr><td>5678</td><td>LEC 001</td><td>UW U</td><td>1</td><td></td><td></td>
<td>60</td><td>60</td><td>0</td><td>0</td><td>10:00-11:20TTh</td><td>E7 4053</td><td>Creager,Elliot</td></tr>
<tr><td></td><td></td><td></td><td></td><td></td><td></td><td colspan=6>Reserve: MEng ECE students</td></tr>
<tr><td>5679</td><td>TUT 101</td><td>UW U</td><td>1</td><td></td><td></td>
<td>60</td><td>12</td><td>0</td><td>0</td><td>14:30-15:20F</td><td>E7 4053</td><td></td></tr>
</table></td></tr>
</table>
</body></html>
"""


def test_parse_sections_reads_cap_and_total_and_skips_reserve_rows():
    assert parse_sections(PAGE) == (
        Section("LEC 001", 60, 60),
        Section("TUT 101", 60, 12),
    )


LIVE_LAYOUT_PAGE = """
<table>
<tr><th>Subject</th><th>Catalog#</th><th>Units</th><th>Title</th></tr>
<tr><td>ECE</td><td>657D</td><td>0.5</td><td>Neurl Netwrks &amp; Deep Learning</td></tr>
<tr><td colspan=4><table>
<tr><th>Class</th><th>Comp Sec</th><th>Camp Loc</th><th>Assoc. Class</th><th>Rel 1</th><th>Rel 2</th>
<th>Enrl Cap</th><th>Enrl Tot</th><th>Wait Cap</th><th>Wait Tot</th><th>Time Days/Date</th>
<th>Bldg Room</th><th>Instructor</th></tr>
<tr><td>5174</td><td>LEC 001</td><td>UW U</td><td>1</td><td></td><td></td>
<td>50</td><td>49</td><td>0</td><td>0</td><td>04:00-05:20M01/25-01/25</td><td colspan=2></td></tr>
<tr><td colspan=10>Held With: ECE 457D LEC 001</td><td>04:00-05:20M02/22-02/22</td><td></td></tr>
<tr><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td>
<td>10:00-11:20MF</td><td></td></tr>
</table></td></tr>
</table>
"""


def test_parse_sections_reads_live_layout_with_one_fewer_cell_than_header():
    assert parse_sections(LIVE_LAYOUT_PAGE) == (Section("LEC 001", 50, 49),)


def test_parse_sections_tolerates_unclosed_cells_and_rows():
    page = (
        "<table><tr><th>Comp Sec<th>Enrl Cap<th>Enrl Tot"
        "<tr><td>LEC 001<td>40<td>39"
        "</table>"
    )

    assert parse_sections(page) == (Section("LEC 001", 40, 39),)


def test_parse_sections_raises_when_table_is_missing():
    with pytest.raises(ScheduleError, match="section table"):
        parse_sections("<html><body>Sorry, but your query had no matches.</body></html>")


def test_has_open_seat_only_counts_lectures():
    full_lecture_open_tutorial = (Section("LEC 001", 60, 60), Section("TUT 101", 60, 12))
    open_second_lecture = (Section("LEC 001", 60, 60), Section("LEC 002", 40, 39))

    assert has_open_seat(full_lecture_open_tutorial) is False
    assert has_open_seat(open_second_lecture) is True

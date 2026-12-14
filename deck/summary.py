"""The Test Result Summary table: one row per test item, saying what it had to meet and
whether the measurements met it. Built from the verdicts analysis.py computed, so this
file decides how the table looks and nothing about what it says."""

from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

from analysis import CRITERIA_ORDER
from metric_names import METRIC_NAMES
from slide import add_rule, add_text, blank_slide

HEADING = (0.35, 0.20, 12.6, 0.42)
TABLE_LEFT = 0.30
TABLE_TOP = 1.10
TABLE_WIDTH = 12.75
# the reasoning cell runs to three lines at this width, and PowerPoint grows a row that
# needs more - so the table is sized from its rows rather than fixed
ROW_HEIGHT = 0.62
HEADER_HEIGHT = 0.34
# Test item, Criteria, Result, Reasoning - reasoning is the widest because it is the one
# that will carry sentences once the attribution is written
COLUMN_WIDTHS = (2.55, 3.55, 1.10, 5.55)
BODY_FONT = 8.5
HEADER_FONT = 9

HEADER_FILL = RGBColor(0x1F, 0x2A, 0x38)
HEADER_TEXT = RGBColor(0xFF, 0xFF, 0xFF)
PASS_COLOUR = RGBColor(0x00, 0x80, 0x00)
FAIL_COLOUR = RGBColor(0xC0, 0x00, 0x00)
BODY_TEXT = RGBColor(0x00, 0x00, 0x00)

NO_FAILURES = "No failures recorded."


def _set_cell(cell, text, size, colour, bold=False):
    frame = cell.text_frame
    frame.word_wrap = True
    run = frame.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = colour


def _header_row(table, headers):
    for column in range(len(headers)):
        cell = table.cell(0, column)
        cell.fill.solid()
        cell.fill.fore_color.rgb = HEADER_FILL
        _set_cell(cell, headers[column], HEADER_FONT, HEADER_TEXT, bold=True)


def _result_colour(result):
    if result == "PASS":
        return PASS_COLOUR
    return FAIL_COLOUR


def _join(names):
    """A, B and C - read aloud, not printed as a list, because this is prose."""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _switch_names(switches):
    names = []
    for switch in switches:
        names.append(f"SW{switch}")
    return names


def _what_failed(item):
    """The metrics that actually failed, named as the log names them, so the row says
    which of its criteria broke rather than leaving the reader to guess from a list."""
    failed = []
    for metric in CRITERIA_ORDER:
        if metric in item.failures and item.failures[metric]:
            failed.append(METRIC_NAMES[metric])
    return _join(failed)


def _sides(counts, population):
    """One clause per side the topology actually has, DUT first. A side the topology has
    no lanes of is left out: naming a category with nothing in it is not a reading."""
    clauses = []
    for side, name in (("dut", "DUT"), ("fed", "Ref"), ("ref", "Ref-only")):
        if population[side] == 0:
            continue
        if counts[side]:
            clauses.append(f"{counts[side]} of {population[side]} {name} lanes")
        else:
            clauses.append(f"none of {population[side]} {name} lanes")
    return _join(clauses)


def _where(hit, clean):
    if not clean:
        return f"On {_join(_switch_names(hit))}"
    if len(hit) == 1:
        return f"On {_join(_switch_names(hit))} alone; {_join(_switch_names(clean))} clean"
    return f"All on {_join(_switch_names(hit))}; {_join(_switch_names(clean))} clean"


def _lane_count(count):
    if count == 1:
        return "1 lane"
    return f"{count} lanes"


def _placed(failed):
    return failed["dut"] + failed["fed"] + failed["ref"]


def _reasoning(item):
    """A passing row says so outright: an empty cell would read as a table nobody filled
    in rather than as a report with nothing to report."""
    if item.passed():
        return NO_FAILURES
    if item.attribution is None:
        return ""
    found = item.attribution
    unknown = found["failed"]["unknown"]
    metrics = _what_failed(item).capitalize()
    # with nothing placed there is no side to compare, and naming three empty ones first
    # buries the only thing the row knows
    if _placed(found["failed"]) == 0:
        return (f"{metrics} on {_lane_count(unknown)}, absent from the topology and "
                f"not placed. {_where(found['hit'], found['clean'])}.")
    text = f"{metrics} on {_sides(found['failed'], found['population'])}."
    if unknown:
        text = f"{text} {_lane_count(unknown)} more absent from the topology."
    return f"{text} {_where(found['hit'], found['clean'])}."


def add_summary_slide(presentation, report, items):
    """One slide, one row per test item, in the order the config lists them."""
    slide = blank_slide(presentation)
    add_text(slide, HEADING, f"Test Result Summary - {report}", 16, bold=True)
    add_rule(slide)

    height = HEADER_HEIGHT + ROW_HEIGHT * len(items)
    shape = slide.shapes.add_table(len(items) + 1, len(COLUMN_WIDTHS),
                                   Inches(TABLE_LEFT), Inches(TABLE_TOP),
                                   Inches(TABLE_WIDTH), Inches(height))
    table = shape.table
    for column in range(len(COLUMN_WIDTHS)):
        table.columns[column].width = Inches(COLUMN_WIDTHS[column])
    table.rows[0].height = Inches(HEADER_HEIGHT)
    for row in range(1, len(items) + 1):
        table.rows[row].height = Inches(ROW_HEIGHT)

    _header_row(table, ("Test item", "Criteria", "Result", "Reasoning"))
    for index in range(len(items)):
        item = items[index]
        row = index + 1
        _set_cell(table.cell(row, 0), item.label, BODY_FONT, BODY_TEXT)
        _set_cell(table.cell(row, 1), item.criteria, BODY_FONT, BODY_TEXT)
        _set_cell(table.cell(row, 2), item.result(), BODY_FONT,
                  _result_colour(item.result()))
        _set_cell(table.cell(row, 3), _reasoning(item), BODY_FONT, BODY_TEXT)

    return slide

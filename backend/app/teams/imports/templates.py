"""The downloadable members template: a blank one, and one with three
synthetic example rows (TEAM-MANAGEMENT-NOTES.md "Multi-Record CSV Import
and Downloadable Templates", TM-36).

Built from the target catalog (targets.py::TARGETS) and the team's own
active fields, so a new target shows in the template with no change here
and the template never drifts from what the import reads. Its first line
is the version marker csvfile.py reads; columns are matched by heading, not
position, so the marker stays "members v1" when a column is added.

UTF-8 with a byte order mark (Excel then opens it as UTF-8), and CRLF line
endings, as Python's csv module writes them.

The example rows are synthetic: names and callsigns from DOC-STYLE.md
section 6's roster (a four-letter suffix, never a real callsign), example.com
addresses and 207-555-01xx phone numbers. Every cell is a value the import
reads without a value map, except Status, which the Values step fills in
from its own suggestions.
"""
import csv
import io

from app.teams.imports import rows as R
from app.teams.imports.targets import TEMPLATE_MARKER, TEMPLATE_KIND, TEMPLATE_VERSIONS, TRAINING_PREFIX, label_for
from app.utils_csv import spreadsheet_cell

# The version a download carries: the newest the import reads.
TEMPLATE_VERSION = TEMPLATE_VERSIONS[-1]
EXAMPLE_ROWS = 3

# ========== EXAMPLE VALUES ==========
# {target key: (row 1, row 2, row 3)}. Row 1 is an active member, row 2 a
# trainee, row 3 a former member (so "Date left" and "Why they left" show).
# A target not listed here stays blank in the example (GMRS callsign: no
# example callsign can be proved unassignable under GMRS's own format).
# Dates are ISO (YYYY-MM-DD), which the import always reads. A date column
# of issued items also takes Yes (issued on a date nobody knows): row 2's
# badge shows it.
EXAMPLE_VALUES = {
    "key": ("example-001", "example-002", "example-003"),
    "first_name": ("Alex", "Priya", "Dana"),
    "last_name": ("Reed", "Nandan", "Whitfield"),
    "callsign": ("W1PINE", "KC1HILL", "K1COVE"),
    "unit_number": ("101", "102", ""),
    "email": ("alex.reed@example.com", "priya.nandan@example.com", "dana.whitfield@example.com"),
    "phone_cell": ("207-555-0101", "207-555-0102", "207-555-0103"),
    "phone_home": ("207-555-0104", "", ""),
    "ok_to_text": ("Yes", "No", ""),
    "ok_to_call": ("Yes", "Yes", ""),
    "address": ("10 Example Road", "22 Sample Street", ""),
    "town": ("Sanford", "Alfred", "Lyman"),
    "county": ("York", "York", "York"),
    "stage": ("Active", "Trainee", "Former"),
    "historical_disposition": ("", "", "Transferred"),
    "historical_on": ("", "", "2026-06-30"),
    "joined_on": ("2019-03-14", "2026-09-01", "2015-05-02"),
    "deployment": ("Willing", "Conditional", ""),
    "participation": ("Home; Mobile", "Home", ""),
    "skills": ("Packet radio, first aid", "", ""),
    "license_class": ("General", "Technician", ""),
    "winlink_address": ("W1PINE@winlink.org", "", ""),
    "packet_address": ("W1PINE@W1PINE.#AREA.ME.USA.NOAM", "", ""),
    "other_memberships": ("Example County SKYWARN", "", ""),
    "background_check": ("Approved", "Sent", ""),
    "background_check_sent_on": ("2025-01-05", "2026-11-20", ""),
    "background_check_submitted_on": ("2025-01-10", "", ""),
    "background_check_on": ("2025-01-20", "", ""),
    "title": ("EC", "", ""),
    "staff_note": ("Keeps the go kit", "", ""),
    "badge_issued": ("2019-04-01", "Yes", ""),
    "badge_number": ("1001", "", ""),
    "shirt_issued": ("2019-04-01", "", ""),
    "shirt_size": ("L", "M", ""),
    "vest_issued": ("2020-05-10", "", ""),
    "door_access": ("Yes", "", ""),
    "door_access_issued": ("2019-04-01", "", ""),
}

# The example's training columns: the first two courses on the team's list
# get synthetic dates (row 1 both, row 2 the first; yes for an unknown date
# in row 2's second), and any others stay blank.
TRAINING_EXAMPLES = (("2024-02-10", "2026-10-05", ""), ("2024-03-02", "Yes", ""))


# A team field's example, by its kind: three cells, each one the import reads
# for that kind (a choice by its own label; yes/no; ISO date; a plain number).
def _custom_example(target, row):
    if target.kind == "choice":
        labels = target.choice_labels or tuple(label_for(target, c) for c in target.choices)
        return labels[row % len(labels)] if labels else ""
    if target.kind == "yesno":
        return ("Yes", "No", "Yes")[row]
    if target.kind == "date":
        return ("2025-03-01", "2025-06-15", "2025-09-30")[row]
    if target.kind == "number":
        return str(row + 1)
    return ("Example text", "More text", "Last text")[row]


def template_targets(state) -> list:
    """The columns of a template, in order: the key first, then the catalog's
    targets in its own order (without "Do not import"), then a column per
    built-in course on the team's training list, in the list's order (none
    before the team chooses its training), then the team's active fields.
    The import reads a column for any built-in course; the template offers
    only the ones the team asks for."""
    ordered = [t for t in state.targets.values() if t.kind not in ("ignore", "key") and t.where != "training"]
    training = [state.targets[TRAINING_PREFIX + key] for key in state.adopted_courses
                if TRAINING_PREFIX + key in state.targets]
    builtin = [t for t in ordered if t.where != "custom"]
    return [state.targets["key"], *builtin, *training, *[t for t in ordered if t.where == "custom"]]


def _unit_example(state, row):
    """A unit the team has, by its path: an example unit that did not exist
    would be a row error. Blank on a team with no units."""
    paths = sorted(R.unit_path(state, unit_id) for unit_id in state.units)
    return paths[0] if paths and row < 2 else ""


def template_csv(state, example: bool) -> bytes:
    """The template as bytes: marker line, heading row, and with example the
    three synthetic rows. Every cell goes through spreadsheet_cell, as for
    every CSV this app writes (a team field's label is the team's own text)."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow([f"{TEMPLATE_MARKER} {TEMPLATE_KIND} {TEMPLATE_VERSION}"])
    targets = template_targets(state)
    writer.writerow([spreadsheet_cell(t.label) for t in targets])
    if example:
        for row in range(EXAMPLE_ROWS):
            cells = []
            for target in targets:
                if target.where == "custom":
                    cells.append(_custom_example(target, row))
                elif target.where == "training":
                    position = state.adopted_courses.index(target.key[len(TRAINING_PREFIX):])
                    cells.append(TRAINING_EXAMPLES[position][row] if position < len(TRAINING_EXAMPLES) else "")
                elif target.key == "unit":
                    cells.append(_unit_example(state, row))
                else:
                    cells.append(EXAMPLE_VALUES.get(target.key, ("",) * EXAMPLE_ROWS)[row])
            writer.writerow([spreadsheet_cell(c) for c in cells])
    return buffer.getvalue().encode("utf-8-sig")

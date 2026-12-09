"""
Every action the Teams code writes to the team history has a plain sentence
on the History tab.

The wording lives in frontend/src/utils/teamHistory.ts; an action missing from
it shows as its raw code (e.g. "membership.unit_removed"). This reads the action
names straight out of the backend source, so adding a record_team_history(...)
or record_invite_history(...) call without a label fails here. Same shape as
test_activity_log_labels.py, which does this for the site activity log.
"""
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
LABELS = BACKEND.parent / "frontend" / "src" / "utils" / "teamHistory.ts"

ACTION = re.compile(r'"([a-z_]+\.[a-z_]+)"')
# The action is the third argument of record_team_history and the fourth of
# record_invite_history; a conditional ("a.b" if x else "c.d") has no comma.
TEAM_CALL = re.compile(r"record_team_history\(\s*db,\s*[^,]+,\s*(.+?),", re.S)
INVITE_CALL = re.compile(r"record_invite_history\(\s*db,\s*[^,]+,\s*[^,]+,\s*(.+?),", re.S)
# A writer may pick the action first (team.archived or team.restored) and pass the name.
ASSIGNED = re.compile(r'\baction = "([a-z_]+\.[a-z_]+)"')


def _written_actions() -> set:
    actions = set()
    for path in (BACKEND / "app").rglob("*.py"):
        text = path.read_text()
        for call in (TEAM_CALL, INVITE_CALL):
            for match in call.finditer(text):
                argument = match.group(1)
                found = ACTION.findall(argument)
                # A bare name is allowed only where the same file assigns the literals above.
                assert found or argument.strip() == "action", f"{path.name}: unreadable action {argument!r}"
                actions.update(found)
        if "record_team_history(" in text:
            actions.update(ASSIGNED.findall(text))
    return actions


def test_every_team_history_action_has_a_label():
    labels = set(re.findall(r"^\s*'([a-z_]+\.[a-z_]+)':", LABELS.read_text(), re.M))
    written = _written_actions()
    assert len(written) > 30  # the scan itself still finds them
    assert written - labels == set()


def test_no_label_names_an_action_nothing_writes():
    labels = set(re.findall(r"^\s*'([a-z_]+\.[a-z_]+)':", LABELS.read_text(), re.M))
    assert labels - _written_actions() == set()


def test_only_record_team_history_adds_history_rows():
    """A second writer would bypass the actor label rule (teams/people.py::account_label) and the label scan above."""
    writers = [p.name for p in (BACKEND / "app").rglob("*.py") if re.search(r"(?<!class )\bTeamHistory\(", p.read_text())]
    assert writers == ["history.py"]

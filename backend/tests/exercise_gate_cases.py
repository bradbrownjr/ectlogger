"""The exercise year (routers/teams_exercises.py) for the Teams gate."""
from datetime import timedelta

from app.models import TeamExercise, TeamOpenAction, TeamTagBoard

PATH = "/api/teams/{team_id}/exercises"
ONE = PATH + "/{kind}/{target_id}"
NAME = "Exercise name marker"
# The report's words and an action's text never leave the team, whatever it shares.
REPORT, ACTION, PLACE = "exercise-report-b-secret", "exercise-action-b-secret", "exercise-place-b-secret"
SECRETS = (NAME, REPORT, ACTION, PLACE)


def cases(case, const):
    team = lambda w: {"team_id": w.B}  # noqa: E731
    section = lambda w: {"team_id": w.S}  # noqa: E731
    one = lambda w: {**team(w), "kind": "board", "target_id": w.ids["exercise_board"]}  # noqa: E731
    return {
        ("GET", PATH): case("b_member", team, teammates=True),
        ("GET", PATH + ".csv"): case("s_admin", section, whole_team=True),
        ("GET", ONE): case("b_admin", one, whole_team=True),
        ("PUT", ONE): case("b_admin", one, const({"exercise_type": "drill", "messages_passed": 4, "version": 1}), whole_team=True),
    }


async def seed(db, w, now):
    """A finished drill in team B with a written report and one thing to fix."""
    board = TeamTagBoard(team_id=w.B, name=NAME, opened_at=now - timedelta(minutes=2), closed_at=now - timedelta(minutes=1),
                         kind="drill", purposes=["exercise"], went_well=REPORT, place_text=PLACE)
    db.add(board)
    await db.flush()
    db.add_all([TeamExercise(board_id=board.id, exercise_type="functional", modes=["deployed"], message_goal=5,
                             messages_passed=3, version=1),
                TeamOpenAction(team_id=w.B, board_id=board.id, what=ACTION, created_at=now)])
    w.ids["exercise_board"] = board.id
    await db.commit()

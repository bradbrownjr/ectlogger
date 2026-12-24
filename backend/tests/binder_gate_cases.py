"""The printed binder for the Teams gate (test_teams_gate.py). Nothing in it is
private to staff: it names sections, and each member reads only their own copies."""
BINDER = "/api/teams/{team_id}/binder"


def cases(case, const):
    def team(w):
        return {"team_id": w.B}

    part = {"key": "roster", "title": "Roster", "digest": "0f"}
    return {
        ("GET", BINDER): case("b_member", team, teammates=True),
        ("PUT", BINDER): case("b_admin", team, const({"version": 0, "sections": ["roster"], "left_out": []}), whole_team=True),
        # Any teammate, for themselves.
        ("POST", BINDER + "/copies"): case("b_member", team, const({"kind": "own", "parts": [part]}), staff=False),
    }

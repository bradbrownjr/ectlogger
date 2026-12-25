"""A member's own sign-up for texts, for the Teams gate (test_teams_gate.py).

No route here takes a member id, so each probe is somebody else asking the same
address: they may see their own state, never team B's member's number, and
change nothing of that member's."""
from datetime import timedelta

import httpx

from app.models import Team, TextConsent, TextingSettings, TextNumber
from app.services import texting as X
from app.teams import texting as TX

MINE = "/api/teams/{team_id}/texting/mine"
CODE = "246810"
SECRETS = ("(207) 555-0177", "207-555-0177", "2075550177")


def cases(case, const):
    def team(w):
        return {"team_id": w.B}

    async def agree(db, w):
        # The section gate asks with no texting set up at all.
        site = await X.load_settings(db) or TextingSettings(operator_name="Pat Example")
        row = await db.get(Team, w.B)
        return {"number": "207-555-0178", "agree": True, "notice_version": TX.notice(site, row.name)[0]}

    return {
        ("GET", MINE): case("b_member", team, teammates=True),
        ("PUT", MINE): case("b_member", team, agree, teammates=True),
        # Stopping your own texts is allowed to anyone with a record, former members included.
        ("DELETE", MINE): case("b_member", team, staff=False),
        ("POST", MINE + "/code"): case("b_member", team, teammates=True),
        ("POST", MINE + "/confirm"): case("b_member", team, const({"code": CODE}), teammates=True),
    }


async def seed(db, w, now, monkeypatch):
    """Texting on for the site and team B, whose member agreed to texts at a
    number nobody else may see and has a code waiting. Twilio is a fake."""
    async def post(url, data, auth):
        return httpx.Response(201, json={"sid": "SM" + "1" * 32, "status": "queued", "num_segments": "1"})

    monkeypatch.setattr(X, "_post", post)
    monkeypatch.setattr(X, "sending_ready", lambda site: True)
    monkeypatch.setattr(TX, "CODE_GAP", timedelta(0))
    site = TextingSettings(id=1, mode="on", monthly_limit=500, account_sid="AC" + "a" * 32, api_key_sid="SK" + "b" * 32,
                           api_key_secret="key-secret", auth_token="auth-token", from_number="+12075550100",
                           operator_name="Pat Example", support_email="help@example.com")
    row = await db.get(Team, w.B)
    row.texting_enabled = True
    version, words = TX.notice(site, row.name)
    key = X.number_key("+12075550177")
    db.add_all([site, TextNumber(user_id=w.uid["b_member"], number="+12075550177", number_key=key, created_at=now,
                                 code_hash=X.code_hash(CODE, key), code_expires_at=X.now() + timedelta(minutes=10),
                                 code_tries=0),
                TextConsent(user_id=w.uid["b_member"], team_id=w.B, number_key=key, notice_version=version,
                            notice_text=words, agreed_at=now)])
    await db.commit()

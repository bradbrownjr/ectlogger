"""Fixtures and probes shared by the Teams route gate and the sweep role matrix."""
from sqlalchemy import select

from app.models import TeamAsset, TeamMaintenanceVersion, TeamSectionLink

SYSTEMS = "/api/teams/{team_id}/antenna-systems"
KIT = "/api/teams/{team_id}/assets/{kit_id}/antenna-systems"
SYSTEM = SYSTEMS + "/{system_id}"
SWEEPS = SYSTEM + "/sweeps"
SWEEP = SWEEPS + "/{sweep_id}"
READING = dict(frequency_mhz=146, swr=2.1, upper_limit=2)
EVIDENCE = dict(tested_on="2024-01-10", operator_name="Relief operator", instrument="Synthetic analyzer",
                measurement_point="Radio end", purpose="periodic", start_mhz=144, end_mhz=148,
                readings=[READING], result="pass", summary="sweep-summary-b-secret")


def cases(gate_case, params, const, attachment):
    async def setup(db, w):
        return dict(name="Backpack system", component_ids=[w.ids["owned"]], kit_id=w.ids["kit_id"])

    async def sweep(db, w):
        return {**EVIDENCE, "task_id": w.ids["task_id"]}

    def case(*keys, body=None, query=""):
        return gate_case("b_admin", params(*keys, item=False), body, query=query)

    return {
        ("GET", SYSTEMS): case(),
        ("GET", KIT): case("kit_id"),
        ("POST", SYSTEMS): case(body=setup),
        ("GET", SYSTEM): case("system_id"),
        ("PUT", SYSTEM): case("system_id", body=setup, query="?version=1"),
        ("POST", SYSTEM + "/archive"): case("system_id", body=const({"version": 1})),
        ("GET", SYSTEM + "/versions"): case("system_id"),
        ("GET", SWEEPS): case("system_id"),
        ("POST", SWEEPS): case("system_id", body=sweep),
        ("GET", SWEEP): case("system_id", "sweep_id"),
        ("GET", SWEEP + "/compare"): case("system_id", "sweep_id"),
        ("POST", SWEEP + "/review"): case("system_id", "sweep_id", body=const({"outcome_note": "Reviewed readings"})),
        ("POST", SWEEP + "/corrections"): case("system_id", "sweep_id", body=sweep),
        ("POST", SWEEP + "/attachments"): case("system_id", "sweep_id", body=attachment),
        ("GET", SWEEP + "/attachments/{document_id}"): case("system_id", "sweep_id", "document_id"),
    }


async def seed(client, db, w):
    from tests import test_teams_gate as gate
    await gate.seed_maintenance(db, w)
    # Different people hold the component and the kit. The original recorder
    # has since handed the kit to its current holder.
    users, members = {}, {}
    for role in ("equipment", "responsible", "backup", "component", "kit_holder", "recorder"):
        user = await gate._user(db, role)
        member = await gate._membership(db, w.b, user)
        users[role], members[role] = user.id, member.id
        if role == "equipment":
            gate._grant(db, member, "equipment_manager")
    kit = await db.get(TeamAsset, w.ids["kit"])
    kit.held_by_membership_id = members["recorder"]
    w.ids["kit_id"] = kit.id
    asset = await db.get(TeamAsset, w.ids["owned"])
    asset.held_by_membership_id = members["component"]
    v = await db.scalar(select(TeamMaintenanceVersion).where(TeamMaintenanceVersion.task_id == w.ids["task_id"]))
    # The recorder is the task's responsible member when recording (a sweep
    # naming a task needs the maintenance rule), then hands the task over.
    v.responsible_id, v.backup_id = members["recorder"], members["backup"]
    link = await db.get(TeamSectionLink, w.ids["link"])
    link.status = "active"
    await db.commit()
    base = f"/api/teams/{w.B}/antenna-systems"

    async def post(url, uid, data):
        r = await gate._call(client, "POST", url, uid, data)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    system = await post(base, w.uid["b_admin"], dict(name="Backpack", component_ids=[asset.id],
                        kit_id=kit.id, installation="sweep-setup-b-secret"))
    w.ids["system_id"] = system
    url = f"{base}/{system}/sweeps"
    sweep = {**EVIDENCE, "task_id": w.ids["task_id"]}
    await post(url, users["recorder"], {**sweep, "purpose": "baseline"})
    w.ids["sweep_id"] = await post(url, users["recorder"], sweep)
    w.ids["document_id"] = await post(url + f"/{w.ids['sweep_id']}/attachments", users["recorder"],
                                      gate.Multipart({"file": ("Test.s1p", b"# MHz S RI R 50\n146 0.1 0", "text/plain")}, {}))
    kit.held_by_membership_id = members["kit_holder"]
    v.responsible_id = members["responsible"]
    await db.commit()
    return users

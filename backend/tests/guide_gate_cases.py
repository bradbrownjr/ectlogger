"""Synthetic kit guide records for the Teams gate and role matrix."""
from app.models import TeamKitGuide, TeamKitGuideReport, TeamLibraryItem

GUIDES = "/api/teams/{team_id}/assets/{kit_id}/guides"
GUIDE = GUIDES + "/{guide_id}"
REPORTS = GUIDE + "/reports"


def cases(case, params, const):
    async def link(db, w):
        return {"item_id": w.ids["file_item"]}

    def probe(*keys, body=None):
        return case("b_admin", params("kit_id", *keys, item=False), body)

    version = const({"version": 1})
    return {
        ("GET", GUIDES): probe(),
        ("POST", GUIDES): probe(body=link),
        ("POST", GUIDES + "/write"): probe(body=const({"title": "Setup"})),
        ("DELETE", GUIDE): probe("guide_id", body=version),
        ("POST", GUIDE + "/review"): probe("guide_id", body=version),
        ("PUT", GUIDE + "/runtime"): probe("guide_id", body=const({"version": 1, "hours": 2.5})),
        ("GET", GUIDE + "/print"): probe("guide_id"),
        ("GET", REPORTS): probe("guide_id"),
        ("POST", REPORTS): probe("guide_id", body=const({"problem": "Cable missing"})),
        ("POST", REPORTS + "/{report_id}/resolve"): probe("guide_id", "report_id", body=const({"resolution": "Fixed"})),
    }


async def seed(db, w, now, *, members=False):
    if members:
        # The gate uses private items. The role matrix also exercises ordinary teammate reads.
        for key in ("page", "file_item"):
            item = await db.get(TeamLibraryItem, w.ids[key])
            item.visibility = "members"
    guide = TeamKitGuide(kit_id=w.ids["kit"], item_id=w.ids["page"])
    db.add(guide)
    await db.flush()
    report = TeamKitGuideReport(guide_id=guide.id, problem="guide-problem-b-secret", reported_at=now,
                                reported_by_id=w.uid["b_admin"])
    db.add(report)
    await db.commit()
    w.ids.update(kit_id=guide.kit_id, guide_id=guide.id, report_id=report.id)

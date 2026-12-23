"""The hint catalog (TEAM-MANAGEMENT-NOTES.md 5.20): what a published source
says about a setting or a setup step.

Global and read-only: a team records decisions beside a hint and never edits
one, or a local note would become a quotation credited to ARRL or FEMA. The
text says only what the source says.

A hint is information. Nothing that validates, saves, sets a default or
decides access may import this module; the two save routes use it only to
note which hint a decision was made beside (decisions.py).
tests/test_teams_setup.py walks the catalog and compares every write with and
without it.

To add one: open the source, add the entry with the date you read it, and
quote the passage in the comment above it. A source that can't be opened gets
no hint. DEVELOPMENT.md "Teams: setup, hints and decisions" has the field list.
"""
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Iterable, List, Optional, Tuple

# Change with any entry, so a decision's edition can be traced to a catalog.
CATALOG_VERSION = "2026-12-23"

# What kind of statement the source makes. Never collapse one into another.
REQUIREMENT = "requirement"        # the program says it must be so
RECOMMENDATION = "recommendation"  # the program advises it
DELEGATED = "delegated"            # the program leaves it to the team
LOCAL_EXAMPLE = "local_example"    # what one other program does
STRENGTHS = (REQUIREMENT, RECOMMENDATION, DELEGATED, LOCAL_EXAMPLE)

# A hint read longer ago than this says so.
STALE_AFTER_DAYS = 365


@dataclass(frozen=True)
class Hint:
    key: str
    attaches_to: str  # a key of policy.REGISTER, or a step of setup.SETUP_STEPS
    programs: Tuple[str, ...]  # keys of constants.PROGRAMS; shown when the team has any of them
    countries: Tuple[str, ...]  # ISO codes; empty means every country
    strength: str
    text: str
    source_title: str
    edition: str
    url: str
    reviewed: date
    conflict: Optional[str] = None  # a known disagreement between sources


_READ = date(2026, 12, 23)
_ARES_PLAN = dict(source_title="ARRL ARES Plan", edition="July 2025", reviewed=_READ,
                  url="https://www.arrl.org/files/file/ARES%20Plan%20July%202025.pdf")
_CERT_MANAGER = dict(
    source_title="FEMA CERT Program Manager course, Participant Manual", edition="May 2011", reviewed=_READ,
    url="https://webarchive.library.unt.edu/web/20201218061729/https://www.fema.gov/media-library-data/"
        "1449262990573-3dd6baf2f454bc314161016001397a96/cert_prog_mgr_pm_combined_508_112015.pdf")

CATALOG: Tuple[Hint, ...] = (
    # "The first thing a new EC must do is locate and/or recruit your
    # replacement. ... any good plan has at least one backup. ... you're out of
    # town on vacation, you're ill, ..." One state program's page, not ARRL's:
    # the ARES Plan and the EC appointment description don't mention a backup.
    Hint("backup-leader-example", "backup_leader", ("ares",), ("US",), LOCAL_EXAMPLE,
         "ARES Oklahoma tells new Emergency Coordinators to find a backup first: someone willing to step in when "
         "they're ill or on vacation.",
         "ARES Oklahoma, So You're the ARES County Emergency Coordinator", "Web page, undated",
         "https://aresok.org/training/nowwhat/", _READ),
    # "All ARRL Field appointments are made by the respective Section Manager."
    Hint("ares-appointed-by", "appointment", ("ares",), ("US",), REQUIREMENT,
         "The ARES Plan says all ARRL field appointments are made by the Section Manager.", **_ARES_PLAN),
    # "All participants shall have a valid Amateur Radio license issued by the
    # Federal Communications Commission."
    Hint("ares-license", "programs", ("ares",), ("US",), REQUIREMENT,
         "The ARES Plan says all ARES participants shall have a valid FCC amateur radio license.", **_ARES_PLAN),
    # "The optimal span of control for incident management is one supervisor to
    # five subordinates; however, effective incident management frequently
    # necessitates ratios significantly different from this. The 1:5 ratio is a
    # guideline, and incident personnel use their best judgment ..."
    Hint("nims-span-of-control", "unit_level_names", ("ares", "races", "cert", "auxcomm"), ("US",), RECOMMENDATION,
         "For managing an incident, FEMA calls one supervisor to five people optimal. It says the ratio is a "
         "guideline and often differs in practice.",
         "FEMA ICS Review Document", "March 2018",
         "https://training.fema.gov/emiweb/is/icsresource/assets/ics%20review%20document.pdf", _READ),
    # "Safeguard personal information. Get permission from each volunteer before
    # sharing information with anyone, even other volunteers." (page 6-12)
    Hint("cert-ask-before-sharing", "roster_visible_to_members", ("cert",), ("US",), RECOMMENDATION,
         "FEMA's CERT manager course says to get each volunteer's permission before sharing their information with "
         "anyone, even other volunteers.", **_CERT_MANAGER),
    # "It is incumbent upon every Emergency Coordinator (EC) to develop a
    # Standard Operating Procedure or Guide for his or her organization ..."
    # Read in full: nothing in it says who may start an activity or a record.
    Hint("ares-own-procedure", "tag_board.who_may_open", ("ares",), ("US",), DELEGATED,
         "The ARES Plan has each Emergency Coordinator write their team's operating procedure. It doesn't say who "
         "may start an activity.", **_ARES_PLAN),
    # "Develop a plan for archiving or destroying old records." (page 6-13)
    # The page gives no period.
    Hint("cert-old-records", "retention.tag_whereabouts_days", ("cert",), ("US",), RECOMMENDATION,
         "FEMA's CERT manager course says to develop a plan for archiving or destroying old records. It gives no "
         "number of days.", **_CERT_MANAGER),
    # "Recommendations for minimum proficiencies and skills per level are
    # listed. ECs, at their discretion, can add or substitute skills that they
    # consider important." The conflict: this Task Book marks IS-200 and IS-800
    # "E" (Encouraged) at Basic; the Plan's Basic training "includes FEMA
    # IS-100, IS-200, IS-700 and IS-800".
    Hint("ares-task-book-local", "training.start", ("ares",), ("US",), DELEGATED,
         "The ARES Task Book says Emergency Coordinators can add or substitute skills at their discretion.",
         "ARES Emergency Communicator Individual Task Book", "Version 3.0, July 2024",
         "https://www.arrl.org/files/file/ARES%20Taskbook%20July%202024%20%28improved%29.pdf", _READ,
         conflict="At Basic, this Task Book marks IS-200 and IS-800 as encouraged. The July 2025 ARES Plan includes "
                  "both in Basic training."),
)


def hints_for(programs: Iterable[str], country: Optional[str]) -> List[Hint]:
    """The hints for a team's programs and country, in catalog order. A team
    with no program gets none."""
    chosen = set(programs)
    return [h for h in CATALOG if chosen & set(h.programs) and (not h.countries or country in h.countries)]


def team_hints(team) -> List[Hint]:
    return hints_for(json.loads(team.programs), team.country)


def is_stale(hint: Hint, today: Optional[date] = None) -> bool:
    today = today or datetime.now(timezone.utc).date()
    return (today - hint.reviewed).days > STALE_AFTER_DAYS


def hint_response(hint: Hint) -> dict:
    return dict(
        key=hint.key, attaches_to=hint.attaches_to, strength=hint.strength, text=hint.text,
        source_title=hint.source_title, edition=hint.edition, url=hint.url, reviewed=hint.reviewed,
        stale=is_stale(hint), conflict=hint.conflict,
    )

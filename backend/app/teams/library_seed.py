"""The shared references ECTLogger ships with (Teams library, 5.18).

Run at startup (app/main.py lifespan). Each entry has a stable seed_key. A
key not in library_references is inserted; a key already there is left
alone, whatever an admin changed on it, and a retired row counts as there,
so retiring a seeded reference is permanent.

Sources: docs/concepts/TEAM-MANAGEMENT-NOTES.md section 12 ("ARES,
Preparedness, and Incident Guidance", "Greater Manchester ARES Practical
Resources", the local manuals, the FEMA ICS forms catalog) and 5.5 (Form 2
instructions), and docs/concepts/TEAM-ROSTER-DATA-POINTS.md section 8.
Title, issuer and edition are as those documents give them. A field they do
not state is None: an edition or date is never guessed. published_on is set
only where a source states a whole date. last_reviewed_on is the date the
document says it was read; None where it gives none (section 12's national
references were "reviewed during the preceding guidance discussion", with
no date). The ARES Task Book and ARES Plan were read again 2026-12-09
(Teams library research); the ARES Connect 2020 guide's address returned 404
that day, so it is seeded as link_broken.

The Task Book (v3.0) and the Plan (July 2025) disagree on whether IS-200
and IS-800 are part of the Basic level, so neither description states what
a level requires.
"""
import json
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

LOCAL = date(2026, 9, 15)     # TEAM-MANAGEMENT-NOTES 12: local and GMARES sources
ROSTER = date(2026, 12, 8)    # TEAM-ROSTER-DATA-POINTS 8: "Read 2026-12-08 unless noted"
RECHECKED = date(2026, 12, 9)  # read again for the library, 2026-12-09


def _ref(seed_key, title, organization, url, category, description, *, edition=None, published_on=None,
         last_reviewed_on=None, applies_to=(), status="current"):
    return dict(seed_key=seed_key, title=title, organization=organization, url=url, category=category,
                description=description, edition=edition, published_on=published_on,
                last_reviewed_on=last_reviewed_on, applies_to=list(applies_to), status=status)


SEED_REFERENCES = [
    # ========== ARES, PREPAREDNESS, AND INCIDENT GUIDANCE (NOTES 12) ==========
    _ref("arrl-ares-overview", "ARES overview and membership guidance", "ARRL", "https://www.arrl.org/ares",
         "plan_and_doctrine", "ARRL's page on the ARES program, who may join, and links to its current resources.",
         applies_to=("ares", "us")),
    _ref("arrl-ares-plan-2025", "ARRL ARES Plan", "ARRL",
         "https://www.arrl.org/files/file/ARES%20Plan%20July%202025.pdf", "plan_and_doctrine",
         "ARRL's plan for the ARES program: its training levels, qualification, credentialing and work with served agencies.",
         edition="July 2025", last_reviewed_on=RECHECKED, applies_to=("ares", "us")),
    _ref("arrl-ec-appointment", "Official Field Organization Appointment Description, Emergency Coordinator", "ARRL",
         "http://www.arrl.org/files/file/2024%20Director%20Workbook/9_2G%20Emergency%20Coordinator.pdf",
         "plan_and_doctrine",
         "What an Emergency Coordinator is responsible for, who appoints one, and the monthly report to the SEC.",
         edition="rev. 4.24", applies_to=("ares", "us")),
    _ref("fema-ics-review-2018", "ICS review document", "FEMA/NIMS",
         "https://training.fema.gov/emiweb/is/icsresource/assets/ics%20review%20document.pdf", "plan_and_doctrine",
         "A summary of Incident Command System principles: span of control, modular organization, transfer of "
         "command, and check-in and check-out accountability.",
         edition="March 2018", applies_to=("ics", "us")),
    _ref("aresok-ec-now-what", "So You're the ARES County Emergency Coordinator — Now What?", "ARES Oklahoma",
         "https://aresok.org/training/nowwhat/", "example_from_a_team",
         "Another state's startup checklist for a new county Emergency Coordinator.",
         applies_to=("ares", "us")),
    _ref("arrl-ares-task-book-v3", "ARES Individual Task Book", "ARRL",
         "https://www.arrl.org/files/file/ARES%20Taskbook%20July%202024%20%28improved%29.pdf", "task_book",
         "ARRL's workbook for recording the courses and tasks a member completes at each ARES level, with an "
         "evaluator's sign-off for each.",
         edition="version 3.0, July 2024", last_reviewed_on=RECHECKED, applies_to=("ares", "us")),
    _ref("arrl-field-resources-manual", "ARES Field Resources Manual", "ARRL",
         "https://www.arrl.org/files/file/Public%20Service/ARES/ARESFieldResourcesManual_rev10-2019.pdf",
         "manual_and_guide",
         "ARRL's field reference for ARES groups, with the registration form, preparation templates and the "
         "readability scale.",
         edition="rev. 10, 2019", last_reviewed_on=ROSTER, applies_to=("ares", "us")),
    _ref("ema-ares-go-kit", "Go-kit checklist", "Eastern Massachusetts ARES",
         "https://ema.arrl.org/wp-content/uploads/2018/03/Go-Kit-Checklist.pdf", "checklist",
         "Equipment, operating supplies and personal items to pack for short and extended deployments.",
         applies_to=("ares",)),
    _ref("cisa-auxfog", "Auxiliary Communications Field Operations Guide", "CISA",
         "https://www.cisa.gov/sites/default/files/publications/AUXFOG%20June%202016%20-%20508%20Reviewed%20-%20Final%20%282-16-17%29.pdf",
         "manual_and_guide",
         "A field reference for auxiliary communicators: preparation, site awareness, mobilization, deployment and "
         "demobilization.",
         applies_to=("auxcomm", "us")),
    _ref("cisa-pace-planning", "PACE planning guidance", "CISA",
         "https://www.cisa.gov/sites/default/files/2024-10/2024_NCSWICPTE_Leveraging_PACE_Plan_Emergency_Comms_Ecosystems.pdf",
         "plan_and_doctrine",
         "Planning primary, alternate, contingency and emergency communications, their dependencies, when to switch, "
         "and how to exercise the plan.",
         applies_to=("us",)),
    _ref("fema-mobilization", "Mobilization guidance", "FEMA", "https://emilms.fema.gov/_is0700b/groups/37.html",
         "training", "FEMA's lesson on requested and authorized deployment, and the trouble unrequested resources cause.",
         applies_to=("ics", "us")),
    _ref("fema-ics-221", "ICS-221 Demobilization Check-Out", "FEMA",
         "https://training.fema.gov/emiweb/is/icsresource/assets/ics%20forms/ics%20form%20221%2C%20demobilization%20check-out%20%28v3%29.pdf",
         "form", "The form that records a person's release from an incident and the check-out sign-offs it needs.",
         applies_to=("ics", "us")),
    _ref("maine-ema-response-teams", "Maine EMA response-team guidance", "Maine EMA",
         "https://www.maine.gov/mema/response-recovery/incident-management/emergency-management-response-teams",
         "plan_and_doctrine",
         "Maine EMA's page on volunteer response teams, their training and accountability.",
         applies_to=("maine", "us")),
    _ref("fema-ics-forms", "ICS forms catalog", "FEMA", "https://training.fema.gov/emiweb/is/icsresource/icsforms/",
         "form", "FEMA's list of Incident Command System forms, each with its current edition.",
         last_reviewed_on=LOCAL, applies_to=("ics", "us")),
    # NOTES 5.5: "update of 11-13-2024, read 2026-12-08".
    _ref("arrl-form-2-instructions", "Instructions for the automated Form 2", "ARRL",
         "https://ares.arrl.org/aresform2instructions.pdf", "form",
         "What each line of the Emergency Coordinator's monthly Form 2 report to the SEC counts.",
         edition="update of 11-13-2024", published_on=date(2024, 11, 13), last_reviewed_on=ROSTER,
         applies_to=("ares", "us")),

    # ========== GREATER MANCHESTER ARES PRACTICAL RESOURCES (NOTES 12) ==========
    _ref("gmares-winlink-training", "Winlink training resources", "GMARES",
         "https://gmares.org/winlink-training-resources/", "training",
         "Winlink lessons for each path: internet (Telnet), RF gateway, and peer-to-peer.",
         last_reviewed_on=LOCAL, applies_to=("ares", "new_hampshire")),
    _ref("gmares-nbems-training", "NBEMS training", "GMARES", "https://gmares.org/nbems-training/", "training",
         "Exercises for FLmsg and the ICS-213, Winlink interoperability, printing, FLamp and macros.",
         last_reviewed_on=LOCAL, applies_to=("ares", "new_hampshire")),
    _ref("gmares-checklists", "Preparation checklists", "GMARES", "https://gmares.org/checklists/", "checklist",
         "An index of task-book, hurricane and go-kit checklists; check each one's author and edition.",
         last_reviewed_on=LOCAL, applies_to=("ares", "new_hampshire")),
    _ref("gmares-hurricane-2024", "Preparing for a Hurricane and ARES Operations", "GMARES (Dave Colter, WA1ZCN)",
         "https://gmares.org/wp-content/uploads/2024/08/Preparing-for-a-Hurricane-and-ARES-Operations-2024.pdf",
         "checklist",
         "Staged storm preparation for members and leaders: station and power checks, availability, and backup staffing.",
         edition="2024", last_reviewed_on=LOCAL, applies_to=("ares", "new_hampshire")),
    _ref("gmares-go-box", "VHF/UHF Go-Box and Base Station", "GMARES (Jay Taft, K1EHZ)",
         "https://gmares.org/wp-content/uploads/2023/04/VHF-UHF-Go-Box.pdf", "manual_and_guide",
         "One member's home and portable VHF/UHF station, an example for writing a station's operating guide.",
         last_reviewed_on=LOCAL, applies_to=("ares",)),
    _ref("gmares-forms", "Forms library", "GMARES", "https://gmares.org/forms/", "form",
         "Reporting, message and activity form examples; check the edition your agency requires.",
         last_reviewed_on=LOCAL, applies_to=("ares", "new_hampshire")),
    _ref("nh-ares-timecard", "NH ARES Timecard", "NH ARES (hosted by GMARES)",
         "https://gmares.org/wp-content/uploads/2025/12/NH-ARES-Timecard-v1-6.xlsx", "form",
         "A volunteer-hours timecard by activity category, in half-hour increments.",
         edition="v1-6", last_reviewed_on=LOCAL, applies_to=("ares", "new_hampshire")),
    _ref("gmares-after-action-report", "After Action Report template", "GMARES",
         "https://gmares.org/wp-content/uploads/2023/04/aar_form.docx", "form",
         "A station's after-action report: operator, notification, power, conditions, message counts, issues and successes.",
         last_reviewed_on=LOCAL, applies_to=("ares",)),

    # ========== NEIGHBORING TEAMS' MANUALS (NOTES 1 and 12) ==========
    _ref("wssm-ect-operations-manual", "WSSM-ECT Operations Manual", "WSSM Emergency Communications Team",
         "http://www.ws1sm.com/Forms/WSSM-ECT-ARES-RACES_Ops_Manual_Simple_PDF.pdf", "example_from_a_team",
         "A county team's manual covering EMA authority, county equipment, training, nets and after-action reporting.",
         edition="version 09.25", last_reviewed_on=LOCAL, applies_to=("ares", "races", "maine")),
    _ref("ycect-operations-manual", "YCECT Operations Manual", "York County Emergency Communications Team",
         "https://k1yem.com/wp-content/uploads/2025/03/YCECT-Operations-Manual.pdf", "example_from_a_team",
         "An EMA-directed team's roles, alert levels, mobilization, checklists and staged training; some sections "
         "are unfinished.",
         edition="March 12, 2025", published_on=date(2025, 3, 12), last_reviewed_on=LOCAL, applies_to=("maine",)),

    # ========== TEAM-ROSTER-DATA-POINTS 8 ==========
    _ref("arrl-ares-connect-2020", "ARES Connect 2020 Version Summary", "ARRL (Eastern Massachusetts section)",
         "https://ema.arrl.org/wp-content/uploads/2020/03/ARES-Connect-2020-Version-Summary-Rev-A.pdf",
         "manual_and_guide", "ARRL's guide to the ARES Connect member profile and per-event hours.",
         edition="Rev A", last_reviewed_on=RECHECKED, applies_to=("ares", "us"), status="link_broken"),
    _ref("arrl-ec-annual-report", "EC Annual Report (ARES-003)", "ARRL",
         "https://www.arrl.org/files/file/Public%20Service/2017%20Forms/EC%20Annual%20Report.pdf", "form",
         "The counts an Emergency Coordinator reports for the year.",
         last_reviewed_on=ROSTER, applies_to=("ares", "us")),
    _ref("cfr-47-97-407", "47 CFR 97.407, Radio amateur civil emergency service", "US Code of Federal Regulations",
         "https://www.law.cornell.edu/cfr/text/47/97.407", "law_and_regulation",
         "The FCC rule for RACES: who may operate, and the limits on drills and tests.",
         last_reviewed_on=ROSTER, applies_to=("races", "us")),
    _ref("cisa-auxc-ptb", "CISA AUXC Position Task Book", "CISA",
         "https://cisa.gov/sites/default/files/publications/CISA%20AUXCOMM%20PTB%20-%2012162020%20-%20508.pdf",
         "task_book",
         "The position task book for an Auxiliary Communicator, whose certification is up to the Authority Having "
         "Jurisdiction.",
         edition="v1.2, October 2020", last_reviewed_on=ROSTER, applies_to=("auxcomm", "us")),
    _ref("fema-p-2321-cert", "FEMA P-2321 CERT Program Guide", "FEMA",
         "https://oregon.gov/oem/Documents/CERT-Program-Guide.pdf", "plan_and_doctrine",
         "FEMA's requirements for running a CERT program, including waivers; credentialing is left to the states.",
         edition="November 2022", last_reviewed_on=ROSTER, applies_to=("cert", "us")),
    _ref("fema-g427-cert", "G427 CERT Program Manager Participant Manual", "FEMA",
         "https://webarchive.library.unt.edu/web/20201218061729/https://www.fema.gov/media-library-data/1449262990573-3dd6baf2f454bc314161016001397a96/cert_prog_mgr_pm_combined_508_112015.pdf",
         "manual_and_guide",
         "What a CERT program manager tracks for each volunteer, and how to keep those records private.",
         edition="May 2011", last_reviewed_on=ROSTER, applies_to=("cert", "us")),
    _ref("fema-nqs-cert-team-leader", "FEMA NQS CERT Team Leader qualification sheet", "FEMA",
         "https://www.fema.gov/sites/default/files/documents/fema-nqs_cert-team-leader_job-title-position-qualifications.pdf",
         "plan_and_doctrine", "The training, fitness and two-year currency a CERT Team Leader needs.",
         edition="August 2021", last_reviewed_on=ROSTER, applies_to=("cert", "us")),
    _ref("nims-credentialing-2011", "NIMS Guideline for the Credentialing of Personnel", "FEMA",
         "https://FEMA.Gov/sites/default/files/2020-04/nims_guideline_for_the_credentialing_of_personnel_aug2011.pdf",
         "plan_and_doctrine", "How credentials are issued and held only while a person's qualifications are current.",
         edition="August 2011", last_reviewed_on=ROSTER, applies_to=("ics", "us")),
    _ref("maine-37b-784a", "37-B M.R.S. section 784-A", "Maine Revisor of Statutes",
         "https://legislature.maine.gov/statutes/37-B/title37-Bsec784-A.html", "law_and_regulation",
         "Maine law treating persons called on to assist in an emergency as state employees for immunity and "
         "workers' compensation.",
         last_reviewed_on=ROSTER, applies_to=("maine", "us")),
    _ref("maine-37b-823", "37-B M.R.S. section 823", "Maine Revisor of Statutes",
         "https://legislature.maine.gov/statutes/37-B/title37-Bsec823.html", "law_and_regulation",
         "Maine law treating persons called on to assist in an emergency as state employees for immunity and "
         "workers' compensation.",
         last_reviewed_on=ROSTER, applies_to=("maine", "us")),
    _ref("red-cross-sheltering-handbook", "American Red Cross Sheltering Handbook", "American Red Cross",
         "https://www.iavoad.org/wp-content/uploads/2023/09/American-Red-Cross-Sheltering-Handbook.pdf",
         "manual_and_guide", "How the Red Cross surveys and agrees on a building to use as a shelter.",
         edition="May 2012", last_reviewed_on=ROSTER, applies_to=("us",)),
    _ref("ohio-pod-fog", "Ohio EMA POD Field Operations Guide", "Ohio EMA",
         "https://dam.assets.ohio.gov/image/upload/ema.ohio.gov/Documents/Ohio_POD_FOG.pdf", "manual_and_guide",
         "Point of distribution types, what to look at when surveying a site, and POD communications.",
         last_reviewed_on=ROSTER, applies_to=("us",)),
    _ref("nifog-2-01", "NIFOG", "CISA",
         "https://www.cisa.gov/sites/default/files/2023-02/NIFOG%202.01%20508%20FINAL.pdf", "manual_and_guide",
         "CISA's National Interoperability Field Operations Guide, a pocket reference for interoperability channels.",
         edition="v2.01", last_reviewed_on=ROSTER, applies_to=("auxcomm", "us")),
    _ref("meshtastic-user-config", "Meshtastic user configuration", "Meshtastic",
         "https://meshtastic.org/docs/configuration/radio/user/", "manual_and_guide",
         "Meshtastic's user settings, including licensed (amateur radio) mode.",
         edition="version 2.8", last_reviewed_on=ROSTER),
    _ref("rac-acs", "RAC Auxiliary Communications Service", "Radio Amateurs of Canada", "https://www.rac.ca/acs/",
         "plan_and_doctrine", "RAC's Auxiliary Communications Service, which replaces RAC ARES in Canada.",
         last_reviewed_on=ROSTER, applies_to=("canada",)),
    _ref("ics-canada-courses", "ICS Canada courses", "ICS Canada", "https://icscanada.ca/?p=414", "training",
         "The I-100 to I-400 Incident Command System courses in Canada and the Authority Having Jurisdiction's role.",
         last_reviewed_on=ROSTER, applies_to=("ics", "canada")),
    _ref("canwarn", "CANWARN", "Environment and Climate Change Canada",
         "https://www.canada.ca/en/environment-climate-change/services/report-severe-weather/canadian-amateur-radio-network-spotting.html",
         "training", "Canada's severe weather spotter network for amateur radio operators.",
         edition="2022", last_reviewed_on=ROSTER, applies_to=("canada",)),
]


async def seed_library_references(db: AsyncSession) -> int:
    """Insert every seed reference whose seed_key is missing. Returns how
    many were added. Never updates a row that is already there."""
    from app.models import LibraryReference

    present = set((await db.scalars(select(LibraryReference.seed_key).where(
        LibraryReference.seed_key.is_not(None)))).all())
    now = datetime.now(timezone.utc)
    added = 0
    for entry in SEED_REFERENCES:
        if entry["seed_key"] in present:
            continue
        db.add(LibraryReference(**{**entry, "applies_to": json.dumps(entry["applies_to"])}, created_at=now))
        added += 1
    if added:
        try:
            await db.commit()
        except IntegrityError:
            # Another process seeded the same keys first; its rows stand.
            await db.rollback()
            return 0
    return added

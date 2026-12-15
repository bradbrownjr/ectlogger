"""The built-in training course catalog and the starting points a team can
adopt (TEAM-MANAGEMENT-NOTES.md 5.9 and 5.16; roadmap M3-2).

Code, not a table: every team reads the same list, and a change here
reaches every team at once. A team's own courses are rows
(TeamTrainingCourse); the courses a team adopted are rows too
(TeamTrainingRequirement), naming a built-in course by its key.

Source of truth for codes, titles, links and the R/E/O designations:
docs/concepts/data/training-catalog-seed-2026-12-09.md (researched
2026-12-09, with each source named there). Links and descriptions were
checked again on 2026-12-15; see each course's comment where a page could
not be confirmed.

Decided rules:
- renewal_months only where the issuer or the Task Book states one. The
  Task Book marks both SKYWARN classes "(Biennially)"; no FEMA, ARRL or
  CISA page read states a renewal period, so every other course has none.
  Never invent a universal expiration for FEMA courses (5.9).
- Seeding the catalog is not adopting a rule (5.16): a starting point fills
  the team's list, and the team lead changes it from there.
- Retired courses stay in the catalog so a member's old certificate can be
  recorded; the app sorts them last and marks them retired.
- Descriptions are ours, written from the issuer's page, never copied.

FEMA Independent Study links carry the course's edition letter
(code=IS-100.c). When FEMA revises a course (IS-100.c to IS-100.d) the old
link stops showing the current course: update the letter in `url` here, and
add the new code to the course's aliases.
"""
from dataclasses import dataclass
from typing import Optional

PROGRAMS = ("ares", "cert", "nims", "skywarn", "comms_unit")
DESIGNATIONS = ("R", "E", "O")
# An item on a training list is a course (a class with a certificate) or a
# task (something the member does and staff sign off: a Task Book line).
KINDS = ("course", "task")
# A task's category, as the Task Book groups them. Courses have none (the
# book's Education rows are the courses).
TASK_CATEGORIES = ("participation", "proficiency", "leadership")


@dataclass(frozen=True)
class Course:
    """A built-in item: a course, or (kind "task") a Task Book task, which has
    no code, issuer, link or renewal, and is never an import column."""
    key: str
    code: Optional[str]
    title: str
    issuer: Optional[str]
    description: Optional[str]
    url: Optional[str]
    programs: tuple
    renewal_months: Optional[int] = None
    retired: bool = False
    aliases: tuple = ()
    kind: str = "course"
    category: Optional[str] = None


def _fema_is(number: str, letter: str = "", ics: bool = False) -> tuple:
    """Spreadsheet headings a FEMA IS course is written under: "IS-100",
    "IS 100", "IS100", "IS-100.c", and the ICS forms for the ICS courses."""
    names = [f"IS-{number}", f"IS {number}", f"IS{number}"]
    if letter:
        names += [f"IS-{number}.{letter}", f"IS-{number}{letter}"]
    if ics:
        names += [f"ICS-{number}", f"ICS {number}", f"ICS{number}"]
    return tuple(names)


def _fema_url(code: str) -> str:
    return f"https://training.fema.gov/is/courseoverview.aspx?code={code}"


# ARRL's 2024 announcement of the Basic and Intermediate EmComm courses, which
# also says they replace EC-001 and EC-016 and that earlier certificates stay
# valid. The Learning Center course pages themselves sit behind a sign-in and
# a challenge page (seed file section 4), so this is the page we link.
ARRL_EMCOMM_NEWS = "https://www.arrl.org/news/arrl-learning-center-features-two-new-emergency-communication-training-courses"
CISA_COMMS_UNIT = "https://www.cisa.gov/safecom/communications-unit"
ICS_RESOURCE_CENTER = "https://training.fema.gov/emiweb/is/icsresource/trainingmaterials/"
NWS_SKYWARN = "https://www.weather.gov/skywarn"
# FEMA's CERT page names Train-the-Trainer and Program Manager under
# leadership training and points to the EMI catalog; no EMI course page for
# K0427 or K0428 could be found (2026-12-15), so both link here.
FEMA_CERT = "https://www.fema.gov/cert"

COURSES = (
    # ---------- FEMA Independent Study: NIMS and ICS ----------
    Course("is-100", "IS-100", "Introduction to the Incident Command System, ICS 100", "FEMA EMI",
           "The history, principles and structure of the Incident Command System, and how it fits with NIMS. "
           "The starting point for the other ICS courses.",
           _fema_url("IS-100.c"), ("ares", "cert", "nims"), aliases=_fema_is("100", "c", ics=True)),
    Course("is-200", "IS-200", "Basic Incident Command System for Initial Response, ICS-200", "FEMA EMI",
           "ICS for people who may supervise during the first response to an incident. Take IS-100 first.",
           _fema_url("IS-200.c"), ("ares", "nims"), aliases=_fema_is("200", "c", ics=True)),
    Course("is-700", "IS-700", "An Introduction to the National Incident Management System", "FEMA EMI",
           "The ideas and parts of NIMS: resource management, command structures, emergency operations "
           "centers and communications.",
           _fema_url("IS-700.b"), ("ares", "cert", "nims"), aliases=_fema_is("700", "b")),
    Course("is-800", "IS-800", "National Response Framework, An Introduction", "FEMA EMI",
           "How the nation organizes its response to disasters: roles, response capabilities and how agencies "
           "coordinate.",
           _fema_url("IS-800.d"), ("ares", "nims"), aliases=_fema_is("800", "d")),
    Course("is-120", "IS-120", "An Introduction to Exercises", "FEMA EMI",
           "The basics of planning and running emergency management exercises, before the HSEEP courses.",
           _fema_url("IS-120.c"), ("ares", "nims"), aliases=_fema_is("120", "c")),
    Course("is-230", "IS-230", "Fundamentals of Emergency Management", "FEMA EMI",
           "An introduction to emergency management for people new to it: its principles, the partners "
           "involved, planning and coordinating resources.",
           _fema_url("IS-230.e"), ("ares", "nims"), aliases=_fema_is("230", "e")),
    Course("is-235", "IS-235", "Emergency Planning", "FEMA EMI",
           "Why emergency planning matters and how to help write an all-hazards operations plan.",
           _fema_url("IS-235.c"), ("ares", "nims"), aliases=_fema_is("235", "c")),
    Course("is-240", "IS-240", "Leadership and Influence", "FEMA EMI",
           "Leading in emergency management: building trust, helping people through change and developing "
           "other leaders.",
           _fema_url("IS-240.c"), ("ares", "nims"), aliases=_fema_is("240", "c")),
    Course("is-241", "IS-241", "Decision Making and Problem Solving", "FEMA EMI",
           "Making decisions and solving problems in a group, in a crisis and when ethics are involved.",
           _fema_url("IS-241.c"), ("ares", "nims"), aliases=_fema_is("241", "c")),
    Course("is-242", "IS-242", "Effective Communication", "FEMA EMI",
           "Communication skills for emergency work: speaking to the public in an emergency, using technology "
           "and giving a presentation.",
           _fema_url("IS-242.c"), ("ares", "nims"), aliases=_fema_is("242", "c")),
    Course("is-244", "IS-244", "Developing and Managing Volunteers", "FEMA EMI",
           "Recruiting, training, supervising and keeping volunteers before, during and after a disaster, "
           "including volunteers who arrive unasked.",
           _fema_url("IS-244.b"), ("ares", "cert", "nims"), aliases=_fema_is("244", "b")),
    Course("is-288", "IS-288", "The Role of Voluntary Organizations in Emergency Management", "FEMA EMI",
           "How voluntary and nonprofit groups help communities before, during and after a disaster.",
           _fema_url("IS-288.a"), ("ares", "cert", "nims"), aliases=_fema_is("288", "a")),
    Course("is-802", "IS-802", "Emergency Support Function (ESF) #2-Communications", "FEMA EMI",
           "How government and industry restore and protect communications after a disaster, under the "
           "Emergency Support Function for communications.",
           _fema_url("IS-802.a"), ("ares", "nims", "comms_unit"), aliases=_fema_is("802", "a")),
    Course("is-2200", "IS-2200", "Basic Emergency Operations Center Functions", "FEMA EMI",
           "What an emergency operations center does, how it is set up, and how it coordinates agencies "
           "under NIMS.",
           _fema_url("IS-2200"), ("ares", "nims"), aliases=_fema_is("2200")),
    Course("is-703", "IS-703", "National Incident Management System Resource Management", "FEMA EMI",
           "How NIMS manages resources: preparing them ahead of time, ordering and tracking them during an "
           "incident, and mutual aid.",
           _fema_url("IS-703.b"), ("nims",), aliases=_fema_is("703", "b")),
    # ---------- FEMA ICS classroom courses ----------
    Course("ics-300", "ICS-300", "Intermediate ICS for Expanding Incidents", "FEMA EMI",
           "A classroom course on running ICS as an incident grows, for people who need more than ICS-100 and "
           "ICS-200. Taught by state and local training offices.",
           ICS_RESOURCE_CENTER, ("ares", "nims", "comms_unit"),
           aliases=("ICS-300", "ICS 300", "ICS300", "IS-300", "IS 300")),
    Course("ics-400", "ICS-400", "Advanced ICS", "FEMA EMI",
           "A classroom course on ICS for large and complex incidents, after ICS-300. Taught by state and local "
           "training offices.",
           ICS_RESOURCE_CENTER, ("ares", "nims"),
           aliases=("ICS-400", "ICS 400", "ICS400", "IS-400", "IS 400")),
    # ---------- ARRL ----------
    Course("arrl-basic-emcomm", "Basic EmComm", "Basic EmComm Course", "ARRL",
           "ARRL's online introduction for new emergency communications volunteers, in the ARRL Learning "
           "Center. About 10 to 20 hours; a free ARRL web account is needed.",
           ARRL_EMCOMM_NEWS, ("ares",),
           aliases=("Basic EmComm", "Basic EmComm Course", "ARRL Basic EmComm", "ARES Basic EmComm")),
    Course("arrl-intermediate-emcomm", "Intermediate EmComm", "Intermediate EmComm Course", "ARRL",
           "Follows Basic EmComm: public service communications, working with a served agency and how amateur "
           "radio fits into incident command. Online in the ARRL Learning Center.",
           ARRL_EMCOMM_NEWS, ("ares",),
           aliases=("Intermediate EmComm", "Intermediate EmComm Course", "ARRL Intermediate EmComm")),
    # No ARRL page lists or dates this course (seed file section 4), so it has no link.
    Course("arrl-advanced-emcomm", "Advanced EmComm", "ARES Advanced EmComm Course", "ARRL",
           "Listed at the Advanced level of the ARES Task Book. No ARRL course page could be found; check with "
           "ARRL whether it is offered.",
           None, ("ares",),
           aliases=("Advanced EmComm", "ARES Advanced EmComm", "ARES Advanced EmComm Course", "ARRL Advanced EmComm")),
    Course("arrl-pr-101", "PR-101", "Public Information Officer Training", "ARRL",
           "ARRL's public relations course for Public Information Officers and others who speak for amateur "
           "radio to the public and the press.",
           "https://www.arrl.org/news/pr-101-course-introduced-at-arrl-national-convention", ("ares",),
           aliases=("PR-101", "PR 101", "PR101")),
    Course("arrl-ec-001", "EC-001", "Introduction to Emergency Communications", "ARRL",
           "ARRL's earlier introductory emergency communications course. Replaced in 2024 by Basic EmComm; "
           "ARRL says certificates already earned stay valid.",
           ARRL_EMCOMM_NEWS, ("ares",), retired=True, aliases=("EC-001", "EC 001", "EC001", "EC-1")),
    Course("arrl-ec-016", "EC-016", "Public Service and Emergency Communication Management for Radio Amateurs",
           "ARRL",
           "ARRL's earlier emergency communications management course. Replaced in 2024 by the EmComm courses; "
           "ARRL says certificates already earned stay valid.",
           ARRL_EMCOMM_NEWS, ("ares",), retired=True, aliases=("EC-016", "EC 016", "EC016", "EC-16")),
    # ---------- NWS SKYWARN ----------
    # The NWS page states no renewal; the Task Book marks both classes "(Biennially)".
    Course("skywarn-basic", "SKYWARN Basic", "SKYWARN Spotter Basic Training", "NWS",
           "How storms form, what severe weather looks like, and what to report to the National Weather "
           "Service. About two hours, in a local class or online.",
           NWS_SKYWARN, ("ares", "skywarn"), renewal_months=24,
           aliases=("SKYWARN", "SKYWARN Basic", "SKYWARN Spotter", "SKYWARN Spotter Basic", "Skywarn Spotter Training")),
    Course("skywarn-advanced", "SKYWARN Advanced", "SKYWARN Advanced Training Class", "NWS",
           "A further spotter class some National Weather Service offices hold after the basic class. Ask your "
           "local office when it is offered.",
           NWS_SKYWARN, ("ares", "skywarn"), renewal_months=24,
           aliases=("SKYWARN Advanced", "Advanced SKYWARN", "SKYWARN Advanced Spotter")),
    # ---------- Communications unit (CISA, FEMA EMI) ----------
    Course("auxcomm", "AUXCOMM", "Auxiliary Communications (AUXCOMM) Training Course", "CISA",
           "For licensed amateurs who support a public safety agency's communications. Two to three days, in "
           "person or online; IS-100, 200, 700 and 800 come first.",
           CISA_COMMS_UNIT, ("ares", "comms_unit"), aliases=("AUXCOMM", "AUXCOM", "AUXC", "Auxiliary Communications")),
    Course("coml", "COML", "NIMS ICS All-Hazards Communications Unit Leader (L0969/K0969)", "CISA",
           "Trains the person who leads the communications unit at an incident. Four or five days; IS-100, "
           "200, 700, 800 and ICS-300 come first.",
           CISA_COMMS_UNIT, ("ares", "comms_unit"),
           aliases=("COML", "Communications Unit Leader", "L0969", "K0969", "E0969")),
    Course("comt", "COMT", "Communications Technician (COMT) Training Course", "CISA",
           "Trains the technician who sets up and keeps incident communications equipment working. Five days "
           "in person; IS-100, 200, 700 and 800 come first.",
           CISA_COMMS_UNIT, ("ares", "comms_unit"),
           aliases=("COMT", "Communications Technician", "Communications Unit Technician")),
    # ---------- CERT (FEMA) ----------
    Course("cert-basic", "CERT Basic", "CERT Basic Training", "FEMA",
           "The core CERT course: preparing for local hazards, fire safety, light search and rescue, disaster "
           "medical care and team organization. Taught in person by a local CERT program.",
           "https://www.fema.gov/node/community-emergency-response-team-cert-basic", ("cert",),
           aliases=("CERT Basic", "CERT Basic Training", "CERT", "Basic CERT")),
    Course("is-317", "IS-317", "Introduction to Community Emergency Response Team (CERTs)", "FEMA EMI",
           "A short online introduction to CERT: what it is, what members do and how the training works. FEMA "
           "says it can be taken before or during CERT Basic Training.",
           _fema_url("IS-317.a"), ("cert",), aliases=_fema_is("317", "a")),
    Course("is-315", "IS-315", "CERT and the Incident Command System (ICS)", "FEMA EMI",
           "How CERT teams fit into the Incident Command System, manage volunteers and work with other "
           "responders.",
           _fema_url("IS-315.a"), ("cert", "nims"), aliases=_fema_is("315", "a")),
    Course("cert-ttt", "K0428", "CERT Train-the-Trainer", "FEMA EMI",
           "Prepares instructors to teach CERT Basic Training. Offered by FEMA's Emergency Management "
           "Institute and some states.",
           FEMA_CERT, ("cert",),
           aliases=("K0428", "E0428", "G0428", "CERT Train-the-Trainer", "CERT Train the Trainer", "CERT TTT")),
    Course("cert-pm", "K0427", "CERT Program Manager", "FEMA EMI",
           "For people who run a local CERT program: planning, funding, recruiting and keeping volunteers. "
           "Offered by FEMA's Emergency Management Institute and some states.",
           FEMA_CERT, ("cert",),
           aliases=("K0427", "E0427", "G0427", "CERT Program Manager")),
)

COURSES_BY_KEY = {course.key: course for course in COURSES}


# =============================================================================
# TASK BOOK TASKS
# =============================================================================
# The Task Book's Participation, Proficiency/Skill and Leadership lines (seed
# file section 2), text exactly as the book prints it. The book numbers
# nothing, so the keys are ours and must never change: a member's sign-off
# names its task by key.
#
# A line the book repeats word for word at two levels ("Serve as Net
# Control") is one task at both levels, as IS-100 is one course at both:
# one sign-off counts at each. "Program tone into HT" (Intermediate) and
# "Program Tone into HT" (Advanced) differ only in a capital letter, so they
# are one task too, worded as the Intermediate page has it. Lines that differ
# in what they ask ("Public Service Event Participation" and the same
# "(Annually)") are separate tasks.

# The asterisks are the book's own footnote marks; a task that carries one
# gets the footnote, quoted, as its description.
SKILL_NOTE = "The Task Book: \"Skills that are very useful to know and everyone is encouraged to learn.\""
KIT_NOTE = ("The Task Book: \"The contents of a 24-hour Kit will be specified in either a separate document or as "
            "an Annex to this document.\"")


def _task(key: str, text: str, category: str, description: Optional[str] = None) -> Course:
    return Course(key, None, text, None, description, None, ("ares",), kind="task", category=category)


TASKS = (
    # Basic (p. 4)
    _task("task-obtain-task-book", "Obtain Task Book", "participation"),
    _task("task-join-ares-group", "Join an ARES group", "participation"),
    _task("task-technician-license", "Obtain Technician class or higher Amateur Radio License", "proficiency"),
    # Intermediate (p. 9)
    _task("task-net-participation", "Net Participation (Once per Quarter)", "participation"),
    _task("task-public-service-event", "Public Service Event Participation", "participation"),
    _task("task-set-annually", "Simulated Emergency Test or Exercise Participation (Annually)", "participation"),
    _task("task-net-control", "Serve as Net Control", "participation"),
    _task("task-program-tone", "Program tone into HT", "proficiency"),
    _task("task-program-frequency", "Program frequency & offset into radio", "proficiency"),
    _task("task-ics-213", "Write and send an ICS-213 message", "proficiency"),
    _task("task-vhf-digital", "Operate VHF Digital messaging station", "proficiency"),
    _task("task-unit-digital", "Operate unit specific Digital VHF or HF station", "proficiency"),
    _task("task-dipole", "Build a simple dipole antenna**", "proficiency", SKILL_NOTE),
    _task("task-powerpole", "Build Powerpole® type adapter cable**", "proficiency", SKILL_NOTE),
    _task("task-pl259", "Solder PL259 connector to coax**", "proficiency", SKILL_NOTE),
    _task("task-deployment-kit", "Assemble a 24-hour Deployment Kit*", "proficiency", KIT_NOTE),
    # Advanced (pp. 13-14)
    _task("task-public-service-annually", "Public Service Event Participation (Annually)", "participation"),
    _task("task-set-bi-annually", "Simulated Emergency Test or Exercise Participation (Bi-Annually)", "participation"),
    _task("task-present-training", "Present a training session", "leadership"),
    _task("task-leadership-position", "Hold/held a leadership position in a group", "leadership"),
    _task("task-general-license", "Hold a General Class License or higher", "leadership"),
    _task("task-pio-activities", "Participate in PIO activities (PR-101 Qualifies)", "leadership"),
    _task("task-ec-001-instructor", "EC-001 Course Instructor/Mentor", "leadership"),
    _task("task-ics-forms", "Proficient in using ICS forms", "proficiency"),
    _task("task-vhf-digital-p2p", "Operate VHF Digital messaging station in Peer-to-peer mode", "proficiency"),
    _task("task-hf-digital", "Operate HF Digital Mode Messaging Station", "proficiency"),
    # The book prints an arrow glyph between UHF and VHF that the text
    # extraction lost (seed file: "[arrow glyph]"). Its direction can't be
    # read, so the text says "and" rather than claim one.
    _task("task-cross-band-repeat", "Demonstrate cross band repeat on Mobile Radio (UHF and VHF)", "proficiency"),
)

# Every built-in item, courses then tasks. Import columns, aliases and the
# import template read COURSES only: a task is never imported.
ITEMS = COURSES + TASKS
ITEMS_BY_KEY = {item.key: item for item in ITEMS}


def course(key: str) -> Optional[Course]:
    return ITEMS_BY_KEY.get(key)


def course_response(c: Course) -> dict:
    return {
        "key": c.key, "kind": c.kind, "category": c.category, "code": c.code, "title": c.title, "issuer": c.issuer,
        "description": c.description, "url": c.url, "programs": list(c.programs), "renewal_months": c.renewal_months,
        "retired": c.retired,
    }


# =============================================================================
# STARTING POINTS
# =============================================================================
# Each row: (course key, level, source designation, required for the team).
# Levels are in display order; a course may appear at more than one level.


@dataclass(frozen=True)
class StartingPoint:
    key: str
    name: str
    description: str
    source: str
    rows: tuple
    program: Optional[str] = None  # the picker's filter chip this start opens on
    task_book_edition: Optional[str] = None
    note: Optional[str] = None


TASK_BOOK_EDITION = "ARES Emergency Communicator Individual Task Book, Ver. 3.0, July 2024"

# Task Book v3.0 pages 4, 9 and 13-14, in the book's order: each level's
# Education rows (the courses), then its task rows by category as the book
# prints them. Required for the team: the Basic level's R rows only, courses
# and tasks alike. The team lead ticks more (the Intermediate R rows, say)
# when the team adopts them.
_ARES_ROWS = (
    ("is-100", "Basic", "R", True),
    ("is-700", "Basic", "R", True),
    ("is-200", "Basic", "E", False),
    ("is-800", "Basic", "E", False),
    ("skywarn-basic", "Basic", "O", False),
    ("arrl-basic-emcomm", "Basic", "R", True),
    ("task-obtain-task-book", "Basic", "R", True),
    ("task-join-ares-group", "Basic", "R", True),
    ("task-technician-license", "Basic", "R", True),
    ("is-100", "Intermediate", "R", False),
    ("is-200", "Intermediate", "R", False),
    ("is-700", "Intermediate", "R", False),
    ("is-800", "Intermediate", "R", False),
    ("is-802", "Intermediate", "E", False),
    ("arrl-intermediate-emcomm", "Intermediate", "R", False),
    ("skywarn-basic", "Intermediate", "E", False),
    ("task-net-participation", "Intermediate", "R", False),
    ("task-public-service-event", "Intermediate", "E", False),
    ("task-set-annually", "Intermediate", "O", False),
    ("task-net-control", "Intermediate", "O", False),
    ("task-program-tone", "Intermediate", "R", False),
    ("task-program-frequency", "Intermediate", "R", False),
    ("task-ics-213", "Intermediate", "R", False),
    ("task-vhf-digital", "Intermediate", "O", False),
    ("task-unit-digital", "Intermediate", "O", False),
    ("task-dipole", "Intermediate", "E", False),
    ("task-powerpole", "Intermediate", "E", False),
    ("task-pl259", "Intermediate", "E", False),
    ("task-deployment-kit", "Intermediate", "E", False),
    ("is-120", "Advanced", "R", False),
    ("is-230", "Advanced", "R", False),
    ("is-235", "Advanced", "R", False),
    ("is-240", "Advanced", "R", False),
    ("is-241", "Advanced", "R", False),
    ("is-242", "Advanced", "R", False),
    ("is-244", "Advanced", "R", False),
    ("is-288", "Advanced", "R", False),
    ("is-2200", "Advanced", "R", False),
    ("is-802", "Advanced", "R", False),
    ("arrl-advanced-emcomm", "Advanced", "R", False),
    ("skywarn-advanced", "Advanced", "O", False),
    ("arrl-pr-101", "Advanced", "O", False),
    ("auxcomm", "Advanced", "E", False),
    ("ics-300", "Advanced", "E", False),
    ("ics-400", "Advanced", "E", False),
    ("coml", "Advanced", "O", False),
    ("comt", "Advanced", "O", False),
    ("task-net-participation", "Advanced", "R", False),
    ("task-public-service-annually", "Advanced", "R", False),
    ("task-set-bi-annually", "Advanced", "R", False),
    ("task-net-control", "Advanced", "R", False),
    ("task-present-training", "Advanced", "R", False),
    ("task-leadership-position", "Advanced", "R", False),
    ("task-general-license", "Advanced", "O", False),
    ("task-pio-activities", "Advanced", "R", False),
    ("task-ec-001-instructor", "Advanced", "O", False),
    ("task-ics-forms", "Advanced", "R", False),
    ("task-vhf-digital-p2p", "Advanced", "R", False),
    ("task-hf-digital", "Advanced", "R", False),
    ("task-program-tone", "Advanced", "R", False),
    ("task-program-frequency", "Advanced", "R", False),
    ("task-cross-band-repeat", "Advanced", "O", False),
)

STARTING_POINTS = (
    StartingPoint(
        "ares_task_book", "ARES Task Book (ARRL)",
        "The courses and tasks in ARRL's ARES Task Book at its Basic, Intermediate and Advanced levels.",
        TASK_BOOK_EDITION, _ARES_ROWS, program="ares", task_book_edition=TASK_BOOK_EDITION,
        note=("The July 2025 ARES Plan says Basic training \"includes FEMA IS-100, IS-200, IS-700 and IS-800 "
              "and the ARRL ARES Basic EmComm course\". This Task Book marks IS-200 and IS-800 Encouraged at "
              "Basic. Check with your section which your team follows, and tick Required to match."),
    ),
    StartingPoint(
        "cert", "CERT (FEMA)",
        "CERT Basic Training for members, and the instructor and program manager courses for leaders.",
        "FEMA Community Emergency Response Team program (fema.gov/cert)",
        (
            ("cert-basic", "Members", "R", True),
            # FEMA: IS-317 can be taken before or during CERT Basic Training.
            ("is-317", "Members", "O", False),
            ("is-100", "Members", "O", False),
            ("is-700", "Members", "O", False),
            ("is-315", "Leaders", "O", False),
            ("cert-ttt", "Leaders", "O", False),
            ("cert-pm", "Leaders", "O", False),
        ),
        program="cert",
    ),
    # Common county practice for RACES and government volunteer teams (Lehigh
    # County PA, Richardson TX, NC Emergency Management). No national RACES
    # training standard was found; 47 CFR 97.407 covers enrollment only.
    StartingPoint(
        "nims", "NIMS baseline",
        "IS-100 and IS-700, with IS-200 and IS-800 listed. Many counties ask this of RACES and government "
        "volunteer teams; it is not a national RACES rule, so check with your RACES officer or EMA.",
        "County practice (no national RACES training standard)",
        (
            ("is-100", None, "R", True),
            ("is-700", None, "R", True),
            ("is-200", None, None, False),
            ("is-800", None, None, False),
        ),
        program="nims",
    ),
    StartingPoint("blank", "Start blank", "No courses yet. Add the ones your team asks for.", "", ()),
)

STARTING_POINTS_BY_KEY = {s.key: s for s in STARTING_POINTS}
START_KEYS = tuple(STARTING_POINTS_BY_KEY)
# The start whose levels are the Task Book's: level completion records and
# "Add the Task Book's tasks" are offered only on a list that came from it.
TASK_BOOK_START = "ares_task_book"
TASK_BOOK_LEVELS = ("Basic", "Intermediate", "Advanced")
# The task rows of the Task Book start, for a team that applied it before
# tasks existed (routers/teams_training.py::add_task_book_tasks).
TASK_BOOK_TASK_ROWS = tuple(row for row in _ARES_ROWS if ITEMS_BY_KEY[row[0]].kind == "task")


def starting_point_response(s: StartingPoint) -> dict:
    return {
        "key": s.key, "name": s.name, "description": s.description, "source": s.source, "program": s.program,
        "task_book_edition": s.task_book_edition, "note": s.note,
        "rows": [{"course_key": key, "level": level, "source_designation": designation, "required": required}
                 for key, level, designation, required in s.rows],
    }

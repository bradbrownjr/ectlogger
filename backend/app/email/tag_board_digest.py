"""The email that tells an activity's keeper, or the team's administrators, who is overdue
(app/teams/tag_digest.py, TEAM-ACTIVATION-CALLOUTS.md 5.19)."""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import get_unsubscribe_footer, send_email

SOURCES = {
    "self": "in the app", "radio": "radio", "phone": "phone", "in_person": "in person", "paper": "paper sheet",
    "net_check_in": "net check-in", "net_recheck": "net recheck", "net_chat": "net chat",
}


# The browser's plain names (Intl "longGeneric", which is CLDR) for US and
# Canadian zones, as utils/tagBoard.ts::zoneName shows them on the board.
# Python has no CLDR, so any other zone is named by its IANA key.
ZONE_NAMES = {
    zone: name for name, zones in {
        "Eastern time": ("America/New_York", "America/Detroit", "America/Toronto", "America/Indiana/Indianapolis",
                         "America/Kentucky/Louisville"),
        "Central time": ("America/Chicago", "America/Winnipeg"),
        "Central Standard time": ("America/Regina",),
        "Mountain time": ("America/Denver", "America/Boise", "America/Edmonton"),
        "Mountain Standard time": ("America/Phoenix",),
        "Pacific time": ("America/Los_Angeles", "America/Vancouver"),
        "Yukon time": ("America/Whitehorse",),
        "Alaska time": ("America/Anchorage", "America/Juneau", "America/Sitka", "America/Nome"),
        "Hawaii-Aleutian time": ("America/Adak",),
        "Hawaii-Aleutian Standard time": ("Pacific/Honolulu",),
        "Atlantic time": ("America/Halifax", "America/Moncton"),
        "Atlantic Standard time": ("America/Puerto_Rico", "America/St_Thomas"),
        "Newfoundland time": ("America/St_Johns",),
        "Chamorro Standard time": ("Pacific/Guam", "Pacific/Saipan"),
        "American Samoa Standard time": ("Pacific/Pago_Pago",),
        "UTC": ("UTC", "Etc/UTC"),
    }.items() for zone in zones
}


def clock(value, zone):
    """"14:05" with its day, in the team's zone: a shift can cross midnight."""
    local = value.astimezone(zone)
    return f"{local.strftime('%a, %b')} {local.day}, {local.strftime('%H:%M')}"


def _reason(reason, person, zone):
    """Why someone is listed, in the words of the email."""
    if reason == "past_arrival":
        return f"past expected arrival, {clock(person.expected_in_at, zone)}"
    if reason == "past_expected":
        return f"past expected out, {clock(person.expected_out_at, zone)}"
    return {"not_heard": "not heard from", "unanswered": "no answer to the roll call"}[reason]


async def send_tag_board_digest(to_email, unsubscribe_token, url, board_name, people, zone, now, unreached=None):
    """One email for everyone overdue: names, places and times, never a note
    or a task. Raises when the send fails, so the caller can try again."""
    rows = [dict(
        label=" · ".join(part for part in (person.name, person.callsign) if part) or "No name recorded",
        place=person.place or "No place recorded",
        reasons=("still en route; " if person.en_route else "")
        + "; ".join(_reason(reason, person, zone) for reason in person.reasons),
        heard=clock(person.last_heard_at, zone), source=SOURCES.get(person.source),
    ) for person in people]
    # Names and the board's name are typed by people, so the template autoescapes.
    html = Template("""
    <html><body>
    <p>{% if not unreached %}You're the keeper of {{ board }}.
    {%- elif unreached.keeper %}{{ unreached.keeper }} is running {{ board }}, but this email can't reach them. You're getting it as a team administrator.
    {%- else %}No one is running {{ board }}. You're getting this as a team administrator.{% endif %} Check on:</p>
    <ul>
    {% for row in rows %}<li><strong>{{ row.label }}</strong>, {{ row.place }}: {{ row.reasons }}.
    Last heard {{ row.heard }}{% if row.source %} ({{ row.source }}){% endif %}.</li>
    {% endfor %}</ul>
    <p>Times are in {{ zone }}. Everyone listed is still tagged in or en route.</p>
    <p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">Open the activity</a></p>
    <p>{{ app_name }}</p>{{ footer }}
    </body></html>
    """, autoescape=True).render(
        board=board_name, rows=rows, unreached=unreached, zone=ZONE_NAMES.get(zone.key, zone.key), url=url,
        app_name=settings.app_name, footer=Markup(get_unsubscribe_footer(unsubscribe_token)))
    # The time keeps mail programs from threading one digest under the last.
    # "To check on": the list also holds people who only missed a roll call.
    subject = f"{len(rows)} to check on: {' '.join(board_name.split())} ({clock(now, zone)})"
    await send_email(to_email=to_email, subject=subject, html_content=html, unsubscribe_token=unsubscribe_token)

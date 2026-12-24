"""The emails about a team's planned activity (app/teams/planned_emails.py)."""
from zoneinfo import ZoneInfo

from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import get_team_address_footer, get_unsubscribe_footer, send_email
from app.email.tag_board_digest import ZONE_NAMES
from app.logger import logger

UNSUBSCRIBE_LIST = "team_activities"
KINDS = {"meeting": "Meeting", "work_session": "Work session", "drill": "Drill", "activation": "Activation"}


def day(value):
    return f"{value:%a, %b} {value.day}"


def clock(value):
    return f"{value:%I:%M %p}".lstrip("0")


def subject_and_lead(notice, zone):
    """The subject, and the first sentence of the email."""
    starts = notice.starts_at.astimezone(zone)
    was = notice.moved_from.astimezone(zone) if notice.moved_from else None
    when = f"{day(starts)} at {clock(starts)}"
    return {
        "asked": (f"Can you make it? {notice.name}, {when}", f"{notice.team} is asking who's coming."),
        "reminder": (f"{notice.name}, {when}", f"{notice.team} has this coming up."),
        "moved": (f"Moved: {notice.name}, now {when}",
                  f"The time changed. It was {day(was)} at {clock(was)}." if was else "The time changed."),
        "place": (f"New place: {notice.name}, {when}", "The place changed."),
        "cancelled": (f"Cancelled: {notice.name}, {when}",
                      "This is cancelled, and so are the later dates." if notice.all_cancelled else "This is cancelled."),
        "restored": (f"Back on: {notice.name}, {when}", "This was cancelled, and it is back on."),
    }[notice.what]


async def send_planned_notice(to_email, notice, unsubscribe_token=None):
    """Send one. A failed send is logged and never raised, so the others still go."""
    zone = ZoneInfo(notice.zone)
    starts, ends = notice.starts_at.astimezone(zone), notice.ends_at.astimezone(zone)
    subject, lead = subject_and_lead(notice, zone)
    until = clock(ends) if ends.date() == starts.date() else f"{day(ends)}, {clock(ends)}"
    footer = (get_unsubscribe_footer(unsubscribe_token, UNSUBSCRIBE_LIST, "planned team activity")
              if unsubscribe_token else get_team_address_footer())
    url = f"{settings.frontend_url.rstrip('/')}/teams/{notice.team_id}/activities/planned/{notice.planned_id}"
    # Names and places are typed by the team, so the template autoescapes.
    # What to bring stays on the page: it can say where the key is.
    html = Template("""
    <html><body>
    <p>{{ lead }}</p>
    <p><strong>{{ name }}</strong><br>
    {{ kind }}, {{ team }}<br>
    {{ when }}{% if place %}<br>
    {{ place }}{% endif %}</p>
    {% if again %}<p>If you already said whether you're coming, please answer again for the new time.</p>
    {% elif ask %}<p>Say whether you're coming on its page.</p>{% endif %}
    <p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">{{ 'Answer' if ask or again else 'Open it' }} in {{ app_name }}</a></p>
    {% if not linked %}<p>To stop these emails, turn off Planned team activities under Notifications in your profile.</p>{% endif %}
    <p>{{ app_name }}</p>{{ footer }}
    </body></html>
    """, autoescape=True).render(
        lead=lead, name=notice.name, kind=KINDS.get(notice.kind, "Activity"), team=notice.team, place=notice.place,
        when=f"{day(starts)}, {clock(starts)} to {until}, {ZONE_NAMES.get(notice.zone, notice.zone)}",
        url=url, app_name=settings.app_name, footer=Markup(footer), linked=bool(unsubscribe_token),
        ask=notice.ask, again=notice.answered_before)
    try:
        await send_email(to_email=to_email, subject=f"{notice.team}: {subject}", html_content=html,
                         unsubscribe_token=unsubscribe_token,
                         unsubscribe_list=UNSUBSCRIBE_LIST if unsubscribe_token else None)
    except Exception as exc:
        logger.error("EMAIL", f"Email about planned activity {notice.planned_id} failed ({type(exc).__name__})")

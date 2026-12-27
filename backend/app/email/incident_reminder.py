"""The email a few minutes before a net of an incident (app/teams/incident_reminders.py)."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import get_team_address_footer, get_unsubscribe_footer, send_email
from app.email.tag_board_digest import ZONE_NAMES
from app.email.team_callout import UNSUBSCRIBE_LIST
from app.email.team_planned import clock
from app.logger import logger


async def send_incident_reminder(to_email, unsubscribe_token, *, net_id, net, incident, exercise, starts_at, zone):
    """True when the mail server took it. A failure is logged and never raised, so the others still go."""
    left = max(1, round((starts_at - datetime.now(timezone.utc)).total_seconds() / 60))
    at = f"{clock(starts_at.astimezone(ZoneInfo(zone)))} {ZONE_NAMES.get(zone, zone)}"
    when = f"in {left} minute{'' if left == 1 else 's'}"
    footer = (get_unsubscribe_footer(unsubscribe_token, UNSUBSCRIBE_LIST, "team deployment")
              if unsubscribe_token else get_team_address_footer())
    # Both names are typed by the team, so the template autoescapes.
    html = Template("""
    <html><body>
    {% if exercise %}<p><strong>EXERCISE</strong></p>{% endif %}
    <p><strong>{{ net }}</strong> starts {{ when }}, at {{ at }}.</p>
    <p>Part of {{ incident }}.</p>
    <p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">Open the net</a></p>
    <p>You can change or stop these reminders on the incident's page.</p>
    <p>{{ app_name }}</p>{{ footer }}
    </body></html>
    """, autoescape=True).render(
        exercise=exercise, net=net, when=when, at=at, incident=incident,
        url=f"{settings.frontend_url.rstrip('/')}/nets/{net_id}", app_name=settings.app_name, footer=Markup(footer))
    try:
        return bool(await send_email(
            to_email=to_email, html_content=html, unsubscribe_token=unsubscribe_token,
            subject=f"{'EXERCISE: ' if exercise else ''}{net} {when}, {at}",
            unsubscribe_list=UNSUBSCRIBE_LIST if unsubscribe_token else None))
    except Exception as exc:
        logger.error("EMAIL", f"Reminder about net {net_id} failed ({type(exc).__name__})")
        return False

"""The email about a deployment (app/teams/callout_emails.py)."""
from zoneinfo import ZoneInfo

from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import get_team_address_footer, get_unsubscribe_footer, send_email
from app.email.tag_board_digest import ZONE_NAMES
from app.email.team_planned import clock, day
from app.logger import logger

UNSUBSCRIBE_LIST = "team_deployments"
# As frontend/src/utils/callouts.ts STAGES and EXERCISE_TEXT (tests/test_teams_callout_emails.py holds them together).
STAGES = {
    "normal": ("Normal", "Nothing is asked of you."),
    "advisory": ("Advisory", "Watch conditions and listen on the team's channels. Stay where you are."),
    "standby": ("Standby", "Say whether you are available, and wait for an assignment."),
    "activated": ("Activated", "Go only to the assignment you are given."),
    "demobilizing": ("Demobilizing", "Finish your assignment and report out."),
    "closed": ("Closed", "Nothing more is asked of you."),
}
EXERCISE_TEXT = "This deployment is for practice. It is not a real emergency."
WORDS = {
    "opened": ("Deployment", "{team} opened a deployment that includes you."),
    "changed": ("Deployment changed", "{team} changed a deployment that includes you. Please answer again."),
    "closed": ("Deployment closed", "{team} closed a deployment that included you."),
}


async def send_callout_notice(to_email, notice, unsubscribe_token=None):
    """Send one. True when the mail server took it. A failure is logged and never raised, so the others still go."""
    heading, lead = WORDS[notice.what]
    stage, asks = STAGES[notice.stage]
    answer_by = None
    if notice.answer_by is not None and notice.what != "closed":
        at = notice.answer_by.astimezone(ZoneInfo(notice.zone))
        answer_by = f"{day(at)}, {clock(at)}, {ZONE_NAMES.get(notice.zone, notice.zone)}"
    footer = (get_unsubscribe_footer(unsubscribe_token, UNSUBSCRIBE_LIST, "team deployment")
              if unsubscribe_token else get_team_address_footer())
    # The title is typed by the team, so the template autoescapes.
    html = Template("""
    <html><body>
    {% if exercise %}<p><strong>EXERCISE. {{ exercise }}</strong></p>{% endif %}
    <p>{{ lead }}</p>
    <p><strong>{{ title }}</strong><br>
    {{ stage }}. {{ asks }}{% if answer_by %}<br>
    Answer by {{ answer_by }}{% endif %}</p>
    <p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">{{ button }}</a></p>
    {% if open %}<p>The page has the instructions. Your team may also call you by phone or radio.</p>{% endif %}
    {% if not linked %}<p>To stop these emails, turn off Team deployments under Notifications in your profile.</p>{% endif %}
    <p>{{ app_name }}</p>{{ footer }}
    </body></html>
    """, autoescape=True).render(
        exercise=EXERCISE_TEXT if notice.exercise else None, lead=lead.format(team=notice.team), title=notice.title,
        stage=stage, asks=asks, answer_by=answer_by, open=notice.what != "closed",
        button=f"Open it in {settings.app_name}" if notice.what == "closed" else f"Answer in {settings.app_name}",
        url=f"{settings.frontend_url.rstrip('/')}/teams/{notice.team_id}/deployments/{notice.callout_id}",
        app_name=settings.app_name, footer=Markup(footer), linked=bool(unsubscribe_token))
    try:
        return bool(await send_email(
            to_email=to_email, html_content=html, unsubscribe_token=unsubscribe_token,
            subject=f"{'EXERCISE: ' if notice.exercise else ''}{notice.team}: {heading}: {notice.title}",
            unsubscribe_list=UNSUBSCRIBE_LIST if unsubscribe_token else None))
    except Exception as exc:
        logger.error("EMAIL", f"Email about deployment {notice.callout_id} failed ({type(exc).__name__})")
        return False

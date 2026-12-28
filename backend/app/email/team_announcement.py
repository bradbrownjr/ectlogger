"""The email that carries a team's announcement (app/teams/announcements.py)."""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import get_unsubscribe_footer, get_team_address_footer, send_email
from app.email.markdown import markdown_to_email_html
from app.logger import logger

UNSUBSCRIBE_LIST = "team_announcements"
EXERCISE_TEXT = "This announcement is part of an exercise. It is not a real emergency."


async def send_announcement(to_email, letter, page_of, unsubscribe_token=None):
    """Send one. True when the mail server took it. A failure is logged and never raised, so the others still go."""
    footer = (get_unsubscribe_footer(unsubscribe_token, UNSUBSCRIBE_LIST, "team announcement")
              if unsubscribe_token else get_team_address_footer())
    # The team typed the subject and its name, so the template autoescapes. The message is cleaned Markdown.
    html = Template("""
    <html><body>
    {% if exercise %}<p><strong>EXERCISE. {{ exercise }}</strong></p>{% endif %}
    <h2>{{ subject }}</h2>
    {{ message }}
    <p>{{ sent_by }}, {{ team }}</p>
    <p><a href="{{ url }}">Announcements in {{ app_name }}</a></p>
    {% if not linked %}<p>To stop these emails, turn off Team announcements under Notifications in your profile.</p>{% endif %}
    {{ footer }}
    </body></html>
    """, autoescape=True).render(
        exercise=EXERCISE_TEXT if letter.exercise else None, subject=letter.subject, team=letter.team,
        message=markdown_to_email_html(letter.message), sent_by=letter.sent_by, app_name=settings.app_name,
        url=f"{settings.frontend_url.rstrip('/')}/teams/{page_of}/announcements", footer=Markup(footer),
        linked=bool(unsubscribe_token))
    try:
        return bool(await send_email(
            to_email=to_email, html_content=html, unsubscribe_token=unsubscribe_token,
            subject=f"{'EXERCISE: ' if letter.exercise else ''}{letter.team}: {letter.subject}",
            unsubscribe_list=UNSUBSCRIBE_LIST if unsubscribe_token else None))
    except Exception as exc:
        logger.error("EMAIL", f"Email about an announcement failed ({type(exc).__name__})")
        return False

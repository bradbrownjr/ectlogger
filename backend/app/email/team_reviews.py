"""The reminder a member gets when their team record is overdue for review
(app/teams/review.py::send_review_reminders, TEAM-MANAGEMENT-NOTES.md 5.11)."""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import send_email, team_email_footer
from app.logger import logger
from app.utils import format_net_date


async def send_review_reminder(to_email, team_id, team_name, membership_id, due_on, unsubscribe_token=None):
    """Send one reminder. A failed send is logged and never raised, so one
    bad address does not stop the rest of the team's reminders.

    unsubscribe_token is given only when the address is one the account
    signs in with; a team-held address gets the team footer
    (email/base.py::team_email_footer), with no link that changes an
    account's settings."""
    url = f"{settings.frontend_url.rstrip('/')}/teams/{team_id}/members/{membership_id}"
    # The team's name is typed by its administrators, so the template autoescapes.
    html = Template("""
    <html><body>
    <p>Your record on {{ team }} was due for review on {{ due }}. Please check that your contact details and how you take part are still right.</p>
    <p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">Open my record</a></p>
    <p>If nothing changed, open it and choose Confirm record.</p>
    <p>{{ app_name }}</p>{{ footer }}
    </body></html>
    """, autoescape=True).render(team=team_name, due=format_net_date(due_on, long=True), url=url,
                                app_name=settings.app_name, footer=Markup(team_email_footer(unsubscribe_token)))
    try:
        await send_email(to_email=to_email, subject=f"Your {team_name} record is due for review",
                         html_content=html, unsubscribe_token=unsubscribe_token)
    except Exception as exc:
        logger.error("EMAIL", f"Review reminder for team {team_id} failed ({type(exc).__name__})")

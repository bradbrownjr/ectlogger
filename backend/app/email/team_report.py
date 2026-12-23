"""The email about a monthly report that isn't marked as submitted
(app/teams/report_reminders.py)."""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import send_email, team_email_footer
from app.logger import logger


async def send_report_reminder(to_email, team_id, team_name, month, unsubscribe_token=None):
    """Send one. A failed send is logged and never raised, so the others still go."""
    name = f"{month:%B %Y}"
    url = f"{settings.frontend_url.rstrip('/')}/teams/{team_id}/report?month={month:%Y-%m}"
    # The team's name is typed by its administrators, so the template autoescapes.
    html = Template("""
    <html><body>
    <p>The {{ month }} report for {{ team }} is ready for you to review.</p>
    <p>ECTLogger fills in ARES Form 2 from the team's nets, activities and logged time. It doesn't send the form to ARRL.</p>
    <ol>
      <li>Check the figures, and anything listed under Needs attention.</li>
      <li>Enter them in Form 2 on ARRL's site.</li>
      <li>Click Mark as submitted, and these emails stop for {{ month }}.</li>
    </ol>
    <p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">Open the report</a></p>
    <p>A team administrator can turn these emails off in the team's settings.</p>
    <p>{{ app_name }}</p>{{ footer }}
    </body></html>
    """, autoescape=True).render(team=team_name, month=name, url=url, app_name=settings.app_name,
                                footer=Markup(team_email_footer(unsubscribe_token)))
    try:
        await send_email(to_email=to_email, subject=f"{team_name}: {name} report to review", html_content=html,
                         unsubscribe_token=unsubscribe_token)
    except Exception as exc:
        logger.error("EMAIL", f"Monthly report reminder for team {team_id} failed ({type(exc).__name__})")

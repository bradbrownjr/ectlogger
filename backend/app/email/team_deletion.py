"""The notice to a team's administrators that one of them set it to be deleted
(app/teams/deletion.py), so nobody finds out after it's gone. Like a changed
sign-in address, it is sent whatever the account's email switch says, so it
carries no unsubscribe link."""
from jinja2 import Template

from app.config import settings
from app.email.base import send_email
from app.logger import logger
from app.utils import format_net_date


async def send_deletion_notice(to_email, team_id, team_name, asker, delete_after):
    """Send one. A failed send is logged and never raised, so the others still go."""
    day = format_net_date(delete_after, long=True)
    html = Template("""
    <html><body>
    <p>{{ asker }} set {{ team }} to be deleted on {{ day }}.</p>
    <p>You are an administrator of this team. Until then its members can still read its records and download their own, and you can keep the team: open its page, choose Manage, and click Restore.</p>
    <p>On {{ day }} the team's roster, records and files are deleted. Its nets and schedules stay, without the team.</p>
    <p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">Open the team page</a></p>
    <p>{{ app_name }}</p>
    </body></html>
    """, autoescape=True).render(asker=asker, team=team_name, day=day, app_name=settings.app_name,
                                url=f"{settings.frontend_url.rstrip('/')}/teams/{team_id}")
    try:
        await send_email(to_email=to_email, subject=f"{team_name} will be deleted on {day}", html_content=html)
    except Exception as exc:
        logger.error("EMAIL", f"Deletion notice for team {team_id} failed ({type(exc).__name__})")

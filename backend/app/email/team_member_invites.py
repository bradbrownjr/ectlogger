"""Email for record-bound roster invites and held claims (section 5.3)."""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import send_email, team_email_footer
from app.logger import logger
from app.utils import format_net_date


async def send_member_invite(address, team_name, inviter, token, expires_at):
    """Send the only copy of the usable token to the invited address."""
    html = Template("""
    <p>{{ inviter }} keeps your record on the {{ team }} roster. Sign in to ECTLogger and link your account to it, so you can see and update your own details.</p>
    <p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">Link my account</a></p>
    <p>This link works once and expires on {{ date }}. If you weren't expecting it, you can ignore this email.</p>
    """, autoescape=True).render(inviter=inviter, team=team_name, date=format_net_date(expires_at, long=True),
                                url=f"{settings.frontend_url.rstrip('/')}/teams/invite/{token}")
    await send_email(to_email=address, subject=f"Link your account to {team_name}", html_content=html)


async def send_held_notice(address, team, callsign, invite_email, unsubscribe_token):
    """A notification failure after commit must not prevent another administrator being told."""
    html = Template("""
    <p>{{ account }} used the invite sent to {{ email }}, but signed in with a different address. Review it before the account is linked.</p>
    <p><a href="{{ url }}">Review account link</a></p>{{ footer }}
    """, autoescape=True).render(account=callsign or "An account without a callsign", email=invite_email,
                                url=f"{settings.frontend_url.rstrip('/')}/teams/{team.id}/roster",
                                footer=Markup(team_email_footer(unsubscribe_token)))
    try:
        await send_email(to_email=address, subject=f"Account link to review on {team.name}",
                         html_content=html, unsubscribe_token=unsubscribe_token)
    except Exception as exc:
        logger.error("EMAIL", f"Account link review notice for team {team.id} failed ({type(exc).__name__})")

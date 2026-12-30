"""Email for record-bound roster invites and held claims (section 5.3)."""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import send_email, team_email_footer
from app.logger import logger
from app.utils import format_net_date


BUTTON = 'style="display:inline-block;padding:10px 20px;background:#1565c0;color:white"'


async def send_member_invite(address, team_name, sender, token, expires_at, *, name="", reply_to, teammate=True):
    """Invite the person on a roster record to create an account, or sign in,
    and link it. Holds the only copy of the usable token. sender is the lead's
    name, reply_to where their replies go. teammate: they may open their own
    record once linked, so they are asked to check it. True when it was sent."""
    html = Template("""
    <p>Hi{% if name %} {{ name }}{% endif %},</p>
    <p>{{ sender }} is inviting you to join {{ team }} on {{ app_name }}, the website that helps keep the team organized.</p>
    {% if teammate %}<p>You're already on the team's roster. With an account you can see your record and keep it up to date: how to reach you, when you can help, and the radios and skills you bring.</p>
    {% else %}<p>The team already has your name on its roster, and an account connects you to it.</p>{% endif %}
    <p><a BUTTON href="{{ url }}">Join {{ team }}</a></p>
    <p>New to {{ app_name }}? Enter this email address when it asks you to sign in, and your account is created for you.</p>
    {% if teammate %}<p>Once you're in, please check your status, availability and equipment, then choose Confirm record.</p>{% endif %}
    <p>Thank you for being part of {{ team }}! If you have a question, reply to this email and it goes to {{ sender }}.</p>
    <p>This link works once and expires on {{ date }}. If you weren't expecting it, you can ignore this email.</p>
    """.replace("BUTTON", BUTTON), autoescape=True).render(
        name=name, sender=sender, team=team_name, app_name=settings.app_name, teammate=teammate,
        date=format_net_date(expires_at, long=True), url=f"{settings.frontend_url.rstrip('/')}/teams/invite/{token}")
    return await send_email(to_email=address, subject=f"{sender} invited you to join {team_name}", html_content=html,
                            reply_to=(sender, reply_to))


async def send_update_request(address, team_id, team_name, sender, membership_id, *, name="", reply_to,
                              unsubscribe_token=None):
    """Ask a member with an account to check their record. The link holds
    nothing secret: the page asks them to sign in. True when it was sent."""
    html = Template("""
    <p>Hi{% if name %} {{ name }}{% endif %},</p>
    <p>{{ sender }} is bringing the {{ team }} roster up to date, and would like you to check your record: your status, how to reach you, when you can help, and your stations and equipment.</p>
    <p><a BUTTON href="{{ url }}">Check my record</a></p>
    <p>Change anything that's different. When it's right, choose Confirm record.</p>
    <p>Thank you for being part of {{ team }}! If you have a question, reply to this email and it goes to {{ sender }}.</p>
    {{ footer }}
    """.replace("BUTTON", BUTTON), autoescape=True).render(
        name=name, sender=sender, team=team_name, footer=Markup(team_email_footer(unsubscribe_token)),
        url=f"{settings.frontend_url.rstrip('/')}/teams/{team_id}/members/{membership_id}")
    return await send_email(to_email=address, subject=f"Please check your {team_name} record", html_content=html,
                            unsubscribe_token=unsubscribe_token, reply_to=(sender, reply_to))


async def send_held_notice(address, team, callsign, invite_email, unsubscribe_token):
    """A notification failure after commit must not prevent another administrator being told."""
    html = Template("""
    <p>{{ account }} used the invite sent to {{ email }}, but signed in with a different address. Review it before the account is linked.</p>
    <p><a href="{{ url }}">Review account link</a></p>{{ footer }}
    """, autoescape=True).render(account=callsign or "An account without a callsign", email=invite_email,
                                url=f"{settings.frontend_url.rstrip('/')}/teams/{team.id}/roster",
                                footer=Markup(team_email_footer(unsubscribe_token)))
    try:
        await send_email(to_email=address, subject=f"Account to confirm on {team.name}",
                         html_content=html, unsubscribe_token=unsubscribe_token)
    except Exception as exc:
        logger.error("EMAIL", f"Account link review notice for team {team.id} failed ({type(exc).__name__})")

"""Notices about a request for a new team administrator (app/teams/admin_requests.py).
The reason isn't in the email: it can be about somebody's health, and it is on the team's page."""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import send_email, team_email_footer
from app.logger import logger
from app.utils import format_net_date


def _words(kind, team, person, asker, until):
    """(subject, paragraphs, button or None)"""
    asked = f"{asker} asked for {person} to become an administrator of {team.name}."
    day = format_net_date(until, long=True) if until else None
    if kind == "administrators":
        return (f"{team.name}: a request for a new administrator", [
            asked, "You are an administrator of this team, so you can approve or decline it on the team's page.",
            f"If it isn't answered by {day}, a site administrator can approve it. You keep your own permissions either way."],
            "Open the team page")
    if kind == "site":
        return (f"{team.name}: a request for a new administrator", [
            asked,
            f"The team's administrators have until {day} to answer. You can approve it after that, or sooner with a reason."
            if day else "The team has no administrator who can sign in, so you can approve it now.",
            "Check with someone outside ECTLogger first, such as the section's leaders or the agency the team serves. "
            "Then open the team page in admin mode."], "Open the team page")
    if kind == "section":
        return (f"{team.name}: a request for a new administrator", [
            asked, "You lead the section this team reports to. A site administrator may ask you to confirm it."], None)
    if kind == "approved":
        return (f"{team.name} has a new administrator", [
            f"{person} is now an administrator of {team.name}. Nobody else's permissions changed."], "Open the team page")
    return (f"{team.name}: your request for a new administrator", [
        f"Your request for {person} to become an administrator of {team.name} was declined."], "Open the team page")


async def send_admin_request_notice(to_email, team, kind, *, person, asker=None, until=None, unsubscribe_token=None):
    """Send one. A failed send is logged and never raised, so the others still go."""
    subject, paragraphs, button = _words(kind, team, person, asker, until)
    html = Template("""
    <html><body>{% for text in paragraphs %}<p>{{ text }}</p>{% endfor %}
    {% if button %}<p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">{{ button }}</a></p>{% endif %}
    <p>{{ app_name }}</p>{{ footer }}</body></html>
    """, autoescape=True).render(paragraphs=paragraphs, button=button, app_name=settings.app_name,
                                url=f"{settings.frontend_url.rstrip('/')}/teams/{team.id}",
                                footer=Markup(team_email_footer(unsubscribe_token)))
    try:
        await send_email(to_email=to_email, subject=subject, html_content=html, unsubscribe_token=unsubscribe_token)
    except Exception as exc:
        logger.error("EMAIL", f"Administrator request notice ({kind}) for team {team.id} failed ({type(exc).__name__})")

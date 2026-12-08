"""Notices for team applications."""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import get_unsubscribe_footer, send_email
from app.logger import logger

# How the approval notice names the team's chosen next step.
NEXT_STEP_TEXT = {
    "meeting": "attending a team meeting",
    "coordinator_call": "a call with the coordinator",
    "orientation": "an orientation session",
    "mentor": "meeting your mentor",
    "training": "training",
    "introductory_net": "checking in to an introductory net",
}


async def send_application_notice(to_email, team, kind, *, applicant=None, next_step=None, next_step_note=None,
                                  unsubscribe_token=None):
    """Send one application notice. A failed send is logged and never raised:
    the notice goes out after the decision is saved, so an error here must not
    tell the reviewer their decision failed, or stop the other recipients."""
    base = settings.frontend_url.rstrip('/')
    if kind == "submitted":
        subject = f"New application for {team.name}"
        message = f"{applicant or 'Someone'} applied to join {team.name}."
        url, link_text = f"{base}/teams/{team.id}/roster?tab=applications", "Review applications"
    elif kind == "approved":
        subject = f"Your application to {team.name} was approved"
        # "other" is the reviewer's own wording, which may not fit "Your next step is ...".
        step = f"Your next step: {next_step_note}" if next_step == "other" else f"Your next step is {NEXT_STEP_TEXT[next_step]}."
        message = f"Welcome to {team.name}. {step}"
        url, link_text = f"{base}/teams/{team.id}", "Open the team page"
    else:
        subject = f"Your application to {team.name}"
        message = f"{team.name} did not approve your application."
        # The team page is where to find the team's contacts, but a hidden
        # team's page would answer "not found" to someone who isn't a member.
        url, link_text = (f"{base}/teams/{team.id}", "Open the team page") if team.discoverable else (None, None)
    html = Template("""
    <html><body><p>{{ message }}</p>
    {% if url %}<p><a href="{{ url }}">{{ link_text }}</a></p>{% endif %}
    <p>{{ app_name }}</p>{{ footer }}</body></html>
    """, autoescape=True).render(message=message, url=url, link_text=link_text, app_name=settings.app_name,
                               footer=Markup(get_unsubscribe_footer(unsubscribe_token)))
    try:
        await send_email(to_email=to_email, subject=subject, html_content=html, unsubscribe_token=unsubscribe_token)
    except Exception as e:
        logger.error("EMAIL", f"Team application notice ({kind}) for team {team.id} failed: {e}")

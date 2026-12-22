"""The email that tells a tag board's keeper who is overdue
(app/teams/tag_digest.py, TEAM-ACTIVATION-CALLOUTS.md 5.19)."""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import get_unsubscribe_footer, send_email

SOURCES = {
    "self": "in the app", "radio": "radio", "phone": "phone", "in_person": "in person", "paper": "paper sheet",
    "net_check_in": "net check-in", "net_recheck": "net recheck", "net_chat": "net chat",
}


def clock(value, zone):
    """"14:05" with its day, in the team's zone: a shift can cross midnight."""
    local = value.astimezone(zone)
    return f"{local.strftime('%a, %b')} {local.day}, {local.strftime('%H:%M')}"


async def send_tag_board_digest(to_email, unsubscribe_token, team_id, board_name, people, zone, now):
    """One email for everyone overdue: names, places and times, never a note
    or a task. Raises when the send fails, so the caller can try again."""
    rows = [dict(
        label=" · ".join(part for part in (person.name, person.callsign) if part) or "No name recorded",
        place=person.place or "No place recorded",
        reasons="; ".join(
            f"past expected out, {clock(person.expected_out_at, zone)}" if reason == "past_expected"
            else {"not_heard": "not heard from", "unanswered": "no answer to the roll call"}[reason]
            for reason in person.reasons),
        heard=clock(person.last_heard_at, zone), source=SOURCES.get(person.source),
    ) for person in people]
    # Names and the board's name are typed by people, so the template autoescapes.
    html = Template("""
    <html><body>
    <p>You're the keeper of {{ board }}. Check on:</p>
    <ul>
    {% for row in rows %}<li><strong>{{ row.label }}</strong>, {{ row.place }}: {{ row.reasons }}.
    Last heard {{ row.heard }}{% if row.source %} ({{ row.source }}){% endif %}.</li>
    {% endfor %}</ul>
    <p>Times are in {{ zone }}. Everyone listed is still tagged in or en route.</p>
    <p><a style="display:inline-block;padding:10px 20px;background:#1565c0;color:white" href="{{ url }}">Open the team</a></p>
    <p>{{ app_name }}</p>{{ footer }}
    </body></html>
    """, autoescape=True).render(
        board=board_name, rows=rows, zone=zone.key, url=f"{settings.frontend_url.rstrip('/')}/teams/{team_id}",
        app_name=settings.app_name, footer=Markup(get_unsubscribe_footer(unsubscribe_token)))
    # The time keeps mail programs from threading one digest under the last.
    subject = f"{len(rows)} overdue on {' '.join(board_name.split())} ({clock(now, zone)})"
    await send_email(to_email=to_email, subject=subject, html_content=html, unsubscribe_token=unsubscribe_token)

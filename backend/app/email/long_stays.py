"""Asks whoever closed a net, and its managers, about stations credited with
a long stay because nobody recorded when they left (services/long_stays.py).

Sent once for a net. One email covers one net or several.
"""
from jinja2 import Template
from markupsafe import Markup

from app.config import settings
from app.email.base import get_unsubscribe_footer, send_email
from app.logger import logger

_TEMPLATE = Template("""
<!DOCTYPE html>
<html>
<head>
    <style>
        body { font-family: Arial, sans-serif; line-height: 1.6; color: #333; }
        .container { max-width: 600px; margin: 0 auto; padding: 20px; }
        .alert { background-color: #fff8e1; border-left: 4px solid #f9a825; padding: 15px; margin: 20px 0; border-radius: 4px; }
        .stays { width: 100%; border-collapse: collapse; font-size: 14px; }
        .stays th { text-align: left; border-bottom: 2px solid #ddd; padding: 6px 8px 6px 0; }
        .stays td { border-bottom: 1px solid #eee; padding: 6px 8px 6px 0; vertical-align: top; }
        .button {
            display: inline-block;
            padding: 12px 24px;
            background-color: #1976d2;
            color: #ffffff !important;
            text-decoration: none;
            border-radius: 4px;
            font-weight: bold;
        }
        .footer { margin-top: 30px; font-size: 12px; color: #666; }
    </style>
</head>
<body>
    <div class="container">
        <h2>Check-out times to confirm</h2>

        <div class="alert">
            {% if nets|length == 1 %}
            On <strong>{{ nets[0].name }}</strong> ({{ nets[0].date }}), {{ station_count(nets[0].stations) }} more than
            {{ hours }} hours, and {{ "its check-out wasn't" if nets[0].stations == 1 else "their check-outs weren't" }} recorded.
            {% else %}
            On {{ nets|length }} nets, stations have more than {{ hours }} hours, and their check-outs weren't recorded.
            {% endif %}
        </div>

        <p>Hello {{ recipient_name }},</p>

        <p>Open {{ 'the' if nets|length == 1 else 'each' }} net to enter when each station checked out, or to confirm it was here the whole time.
        Until then, the log keeps the times below.</p>

        {% for net in nets %}
        {% if nets|length > 1 %}<h3>{{ net.name }} ({{ net.date }})</h3>{% endif %}
        <table class="stays">
            <tr><th>Station</th><th>Time on the net</th><th>Last heard</th></tr>
            {% for stay in net.stays %}
            <tr>
                <td><strong>{{ stay.callsign }}</strong>{% if stay.person %}<br>{{ stay.person }}{% endif %}</td>
                <td>{{ stay.time }}<br>from {{ stay.since }}</td>
                <td>{{ stay.last_heard }}</td>
            </tr>
            {% endfor %}
        </table>
        <p style="margin-top: 20px;"><a href="{{ net.url }}" class="button" style="color: #ffffff;">Fix check-out times</a></p>
        {% endfor %}

        <div class="footer">
            <p>{{ app_name }} sends this once for each net.</p>
        </div>

        {{ unsubscribe_footer }}
    </div>
</body>
</html>
""", autoescape=True)


def _station_count(count: int) -> str:
    return "1 station has" if count == 1 else f"{count} stations have"


async def send_long_stays_question(to_email: str, recipient_name: str, nets: list,
                                   unsubscribe_token: str = None) -> None:
    """nets: [{name, date ("Sat, Dec 19"), url, stations, stays: [{callsign,
    person, time, since, last_heard}]}], one or more, times already in the
    reader's zone."""
    from app.services.long_stays import LONG_STAY
    logger.info("EMAIL", f"Sending check-out times question to {to_email} for {len(nets)} net(s)")
    html_content = _TEMPLATE.render(
        recipient_name=recipient_name,
        nets=nets,
        hours=int(LONG_STAY.total_seconds() // 3600),
        station_count=_station_count,
        app_name=settings.app_name,
        unsubscribe_footer=Markup(get_unsubscribe_footer(unsubscribe_token)),
    )
    await send_email(
        to_email=to_email,
        subject=(f"Check-out times to confirm: {nets[0]['name']} - {nets[0]['date']}" if len(nets) == 1
                 else f"Check-out times to confirm on {len(nets)} nets"),
        html_content=html_content,
        unsubscribe_token=unsubscribe_token,
    )

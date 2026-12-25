import html
from app.logger import logger
from typing import Optional


from app.config import settings
from app.email.base import get_unsubscribe_footer, send_email, send_email_with_binary_attachment

async def send_feedback_email(
    to_email: str,
    type_label: str,
    subject: str,
    body: str,
    submitter_callsign: Optional[str],
    submitter_name: Optional[str],
    submitter_email: str,
    diagnostics: Optional[str] = None,
    screenshot: Optional[tuple] = None,
    github_issue_url: Optional[str] = None,
    github_issue_number: Optional[int] = None,
):
    """Send an in-app feedback submission to an admin user.

    ``diagnostics`` is the plain-text browser/environment snapshot the
    submitter opted to include (see frontend/src/utils/clientDiagnostics.ts) --
    rendered in its own boxed section, separate from the user's own message.
    ``screenshot``, if provided, is (bytes, filename, mime_type) and is sent
    as a real attachment rather than inlined, since it isn't text.
    ``github_issue_url`` is set when app.routers.feedback._create_github_issue
    successfully opened a public tracking issue; None if that's disabled
    (no token configured) or failed, in which case this email is the only
    record and the admin follows up directly.
    """
    from jinja2 import Template as JinjaTemplate

    color = "#d32f2f" if type_label == "Bug Report" else "#1565c0"
    emoji = "🐛" if type_label == "Bug Report" else "💡"

    display_name = submitter_callsign or submitter_name or submitter_email
    if submitter_name and submitter_callsign:
        display_name = f"{submitter_callsign} — {submitter_name}"

    html_template = JinjaTemplate("""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body { font-family: Arial, sans-serif; line-height: 1.6; color: #333; }
            .container { max-width: 600px; margin: 0 auto; padding: 20px; }
            .badge {
                display: inline-block;
                padding: 4px 12px;
                background-color: {{ color }};
                color: #fff;
                border-radius: 12px;
                font-size: 13px;
                font-weight: bold;
                margin-bottom: 16px;
            }
            .meta { background-color: #f5f5f5; border-radius: 4px; padding: 12px 16px; margin: 16px 0; }
            .meta p { margin: 4px 0; font-size: 14px; }
            .body-box {
                background-color: #fafafa;
                border-left: 4px solid {{ color }};
                padding: 12px 16px;
                margin: 16px 0;
                white-space: pre-wrap;
                font-size: 14px;
            }
            .diagnostics-box {
                background-color: #f5f5f5;
                border-left: 4px solid #999;
                padding: 12px 16px;
                margin: 16px 0;
                white-space: pre-wrap;
                font-family: monospace;
                font-size: 12px;
                color: #555;
            }
            .footer { margin-top: 30px; font-size: 12px; color: #888; }
        </style>
    </head>
    <body>
        <div class="container">
            <h2>{{ emoji }} New {{ type_label }} — {{ app_name }}</h2>
            <div class="badge">{{ type_label }}</div>
            <h3>{{ subject }}</h3>
            <div class="meta">
                <p><strong>From:</strong> {{ display_name }}</p>
                <p><strong>Email:</strong> {{ submitter_email }}</p>
            </div>
            <div class="body-box">{{ body }}</div>
            {% if diagnostics %}
            <p style="font-size: 13px; color: #666; margin-bottom: 4px;"><strong>Diagnostics (submitted by the reporter's browser):</strong></p>
            <div class="diagnostics-box">{{ diagnostics }}</div>
            {% endif %}
            {% if has_screenshot %}
            <p style="font-size: 13px; color: #666;">A screenshot is attached to this email.</p>
            {% endif %}
            {% if github_issue_url %}
            <p style="font-size: 13px; color: #666;">Tracked as public GitHub issue <a href="{{ github_issue_url }}">#{{ github_issue_number }}</a>.</p>
            {% endif %}
            <div class="footer">
                <p>Submitted via the in-app feedback form on {{ app_name }}.</p>
                <p>Reply directly to this email to follow up with the submitter.</p>
            </div>
        </div>
    </body>
    </html>
    """)

    html_content = html_template.render(
        emoji=emoji,
        type_label=type_label,
        subject=subject,
        body=body,
        display_name=display_name,
        submitter_email=submitter_email,
        color=color,
        app_name=settings.app_name,
        diagnostics=diagnostics,
        has_screenshot=screenshot is not None,
        github_issue_url=github_issue_url,
        github_issue_number=github_issue_number,
    )

    logger.info("EMAIL", f"Sending feedback notification to admin {to_email}")
    email_subject = f"{emoji} [{type_label}] {subject} — {settings.app_name}"
    if screenshot:
        screenshot_bytes, screenshot_filename, screenshot_mime = screenshot
        await send_email_with_binary_attachment(
            to_email=to_email,
            subject=email_subject,
            html_content=html_content,
            attachment_bytes=screenshot_bytes,
            attachment_filename=screenshot_filename,
            attachment_mime=screenshot_mime,
        )
        return

    await send_email(
        to_email=to_email,
        subject=email_subject,
        html_content=html_content,
    )

def major_title(entries: list) -> Optional[str]:
    """The title of a major release among these entries, such as "ECTLogger
    Version 2" (changelog.json "major"). It heads the email in place of "What's New"."""
    return next((entry["major"] for entry in entries if entry.get("major")), None)


async def send_whats_new_email(to_email: str, unsubscribe_token: Optional[str],
                                digest_date_label: str,
                                entries: list):
    """Send the daily "What's New in ECTLogger" digest email.

    ``entries`` is a list of changelog entry dicts (matching changelog.json
    shape) covering changes from a single calendar day. ``digest_date_label``
    is the human-readable date already formatted in the user's locale.
    """
    heading = major_title(entries) or f"What's New in {settings.app_name}"

    # Build sections HTML per type for visual grouping
    type_styles = {
        'feature':     {'label': 'New Features',  'color': '#2e7d32', 'emoji': '✨'},
        'improvement': {'label': 'Improvements',  'color': '#0288d1', 'emoji': '🔧'},
        'bugfix':      {'label': 'Bug Fixes',     'color': '#ed6c02', 'emoji': '🐛'},
        'fix':         {'label': 'Bug Fixes',     'color': '#ed6c02', 'emoji': '🐛'},
        'branding':    {'label': 'Branding',      'color': '#7b1fa2', 'emoji': '🎨'},
    }

    # Collect sections from all entries, merging same-type + same-title sections
    # so each category heading appears exactly once in the email.
    # Branding leads (the most visible change); same order as ChangelogNotification.tsx.
    type_priority = {'branding': 0, 'feature': 1, 'improvement': 2, 'bugfix': 3, 'fix': 3}
    section_order: list = []
    merged: dict = {}
    for entry in entries:
        for section in entry.get('sections', []):
            norm_type = 'fix' if section.get('type') == 'bugfix' else section.get('type', 'improvement')
            key = (norm_type, section.get('title', ''))
            if key in merged:
                merged[key]['items'].extend(section.get('items', []))
            else:
                merged[key] = {
                    'title': section.get('title', ''),
                    'type': section.get('type', 'improvement'),
                    'items': list(section.get('items', [])),
                }
                section_order.append(key)
    all_sections = sorted(
        [merged[k] for k in section_order],
        key=lambda s: type_priority.get(s.get('type', 'improvement'), 1),
    )

    sections_html_parts = []
    for section in all_sections:
        style = type_styles.get(section.get('type', 'improvement'),
                                type_styles['improvement'])
        items_html = ''.join(
            f'<li style="margin-bottom: 8px;">{item.get("text", "")}{_docs_link_html(item)}{_themes_html(item)}</li>'
            for item in section.get('items', [])
        )
        sections_html_parts.append(f'''
        <div style="margin-bottom: 24px;">
            <h3 style="color: {style['color']}; margin: 0 0 8px 0; font-size: 16px;">
                {style['emoji']} {section.get('title', style['label'])}
            </h3>
            <ul style="margin: 0; padding-left: 24px; color: #333;">
                {items_html}
            </ul>
        </div>
        ''')
    sections_html = ''.join(sections_html_parts)

    unsubscribe_footer = get_unsubscribe_footer(
        unsubscribe_token, list_name="whats_new", list_label="What's New"
    )

    html_content = f'''
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
            .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ background: linear-gradient(135deg, #1976d2 0%, #42a5f5 100%);
                      color: #fff; padding: 24px; border-radius: 8px 8px 0 0;
                      text-align: center; }}
            .header h1 {{ margin: 0; font-size: 22px; }}
            .header p {{ margin: 4px 0 0 0; opacity: 0.95; font-size: 14px; }}
            .body {{ background: #fff; border: 1px solid #e0e0e0; border-top: none;
                    padding: 24px; border-radius: 0 0 8px 8px; }}
            .cta {{ display: inline-block; padding: 10px 20px; background-color: #1976d2;
                   color: #fff !important; text-decoration: none; border-radius: 4px;
                   margin-top: 8px; font-weight: bold; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>✨ {heading}</h1>
                <p>Updates from {digest_date_label}</p>
            </div>
            <div class="body">
                {sections_html}
                <p style="margin-top: 24px; text-align: center;">
                    <a href="{settings.frontend_url}" class="cta" style="color: #fff;">Open {settings.app_name}</a>
                </p>
            </div>
            {unsubscribe_footer}
        </div>
    </body>
    </html>
    '''

    await send_email(
        to_email=to_email,
        subject=f"✨ {heading} — {digest_date_label}",
        html_content=html_content,
        unsubscribe_token=unsubscribe_token,
        unsubscribe_list="whats_new",
    )

def _themes_html(item: dict) -> str:
    """The parts of an item split into themes, each a heading and its points.
    An item without themes adds nothing."""
    return "".join(
        f'<div style="margin-top: 8px; color: #666;">{theme["title"]}</div>'
        '<ul style="margin: 0; padding-left: 20px;">'
        + "".join(f"<li>{point}</li>" for point in theme["points"]) + "</ul>"
        for theme in item.get("themes") or [])


# Where the documentation site lives; a changelog item's optional "docs" field
# is a permalink on it ("/docs/net-control/closing-the-net/"). Same base as
# ChangelogNotification.tsx::DOCS_SITE.
DOCS_SITE = "https://ectlogger.us"


def _docs_link_html(item: dict) -> str:
    """ "Learn more" link for an item that names the docs page for its feature.
    Only a site-relative path is accepted, so the JSON can never point the
    email at another host."""
    path = item.get("docs") or ""
    if not path.startswith("/docs/"):
        return ""
    return (f' <a href="{DOCS_SITE}{html.escape(path, quote=True)}" '
            f'style="color: #0288d1;">Learn more</a>')


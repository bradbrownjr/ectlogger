import re
from email import encoders
from email.mime.base import MIMEBase
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid
from fnmatch import fnmatchcase
from html.parser import HTMLParser
from typing import Optional

import aiosmtplib
import css_inline

from app.config import settings
from app.email import blocks
from app.logger import logger

def _send_suppressed(to_email: str, subject: str, what: str = "email") -> bool:
    """Return True when outbound mail is switched off for this deployment.

    Every send path calls this first. When EMAIL_ENABLED is false the send
    becomes a no-op: the intended recipient and subject are logged and the
    caller returns normally, exactly as if delivery had succeeded. Callers
    therefore continue their work (closing a net, creating a user) instead of
    hitting an exception, which is what makes this safe to leave off on
    alpha/beta.

    This is deliberately independent of the SMTP settings. Pointing SMTP_HOST
    at an unreachable address also stops delivery, but only by failing at the
    TCP layer after the message is fully composed and the real recipient list
    resolved. This switch stops the send before any connection is attempted,
    so a mistaken SMTP_HOST edit on a test instance cannot mail real users.
    """
    if not settings.email_enabled:
        reason = "EMAIL_ENABLED=false"
    elif _reserved_domain(to_email):
        reason = "reserved example domain"
    elif not _recipient_allowed(to_email):
        reason = "not in EMAIL_RECIPIENT_ALLOWLIST"
    else:
        return False
    logger.info(
        "EMAIL",
        f"Suppressed {what} to {to_email} ({reason}): {subject}",
    )
    return True

# Names no real mailbox can live under: the example second-level domains and
# the test, example, invalid and localhost TLDs (RFC 2606 sections 2 and 3,
# RFC 6761 section 6). Fixtures, the demo instance and docs use them, and a
# send there only earns a 550 from the mail server.
_RESERVED_DOMAINS = ("example.com", "example.net", "example.org")
_RESERVED_TLDS = ("test", "example", "invalid", "localhost")


def _reserved_domain(to_email: str) -> bool:
    """True when the address is at a reserved example or test domain."""
    domain = (to_email or "").strip().lower().rpartition("@")[2].rstrip(".")
    if not domain:
        return False
    if any(domain == name or domain.endswith("." + name) for name in _RESERVED_DOMAINS):
        return True
    return domain.rpartition(".")[2] in _RESERVED_TLDS


def _recipient_allowed(to_email: str) -> bool:
    """Check ``to_email`` against EMAIL_RECIPIENT_ALLOWLIST.

    An empty allowlist allows everyone. Otherwise the address must match at
    least one comma-separated fnmatch pattern, compared lower-cased. This is
    what lets a test instance run with EMAIL_ENABLED=true (the Teams instance,
    where invitations and sign-in links have to really arrive) while a stray
    fixture or copied address still cannot mail a real operator.
    """
    patterns = [p.strip().lower() for p in settings.email_recipient_allowlist.split(",") if p.strip()]
    if not patterns:
        return True
    address = (to_email or "").strip().lower()
    return any(fnmatchcase(address, pattern) for pattern in patterns)

def get_unsubscribe_url(unsubscribe_token: str, list_name: Optional[str] = None) -> str:
    """Generate the unsubscribe URL for a user.

    When ``list_name`` is provided the URL targets a per-list opt-out
    (e.g. ``?list=whats_new``) instead of the master switch.
    """
    base = f"{settings.frontend_url}/unsubscribe?token={unsubscribe_token}"
    if list_name:
        base += f"&list={list_name}"
    return base

def get_distribution_list_footer() -> str:
    """Footer for a copy sent to a net's distribution list (a group address,
    not an account), in place of get_unsubscribe_footer: there is no
    personal unsubscribe link to give a whole group."""
    return f'''
    <div style="margin-top: 40px; padding-top: 20px; border-top: 1px solid #ddd; font-size: 12px; color: #666; text-align: center;">
        <p>This email went to this group from {settings.app_name}. To stop these emails, ask the net's manager to remove this address from the net's settings.</p>
    </div>
    '''


def get_team_address_footer() -> str:
    """Footer for a team email sent to the address on someone's team record
    rather than an address their account signs in with, in place of
    get_unsubscribe_footer: that mailbox may be shared, so it gets no link
    that changes the account's settings (teams/administrators.py)."""
    return f'''
    <div style="margin-top: 40px; padding-top: 20px; border-top: 1px solid #ddd; font-size: 12px; color: #666; text-align: center;">
        <p>This email went to the address on your team record in {settings.app_name}. To get it at another address, change the email on your team record.</p>
    </div>
    '''


def team_email_footer(unsubscribe_token: Optional[str]) -> str:
    """The personal unsubscribe footer when the address is the account's own
    (a token was given), else the team-address footer."""
    return get_unsubscribe_footer(unsubscribe_token) if unsubscribe_token else get_team_address_footer()


def get_unsubscribe_footer(unsubscribe_token: str, list_name: Optional[str] = None,
                            list_label: Optional[str] = None) -> str:
    """Generate HTML footer with unsubscribe link for email compliance.

    ``list_name`` / ``list_label`` together render a per-list unsubscribe
    link (e.g. "Unsubscribe from What's New emails") in addition to the
    regular profile-settings link. Falls back to the master unsubscribe
    when ``list_name`` is None.
    """
    if not unsubscribe_token:
        return ""
    if list_name:
        unsubscribe_url = get_unsubscribe_url(unsubscribe_token, list_name)
        label = list_label or list_name
        link_text = f"Unsubscribe from {label} emails"
    else:
        unsubscribe_url = get_unsubscribe_url(unsubscribe_token)
        link_text = "Unsubscribe from all email notifications"
    return f'''
    <div style="margin-top: 40px; padding-top: 20px; border-top: 1px solid #ddd; font-size: 12px; color: #666; text-align: center;">
        <p>You received this email because you have an account on {settings.app_name}.</p>
        <p><a href="{unsubscribe_url}" style="color: #666;">{link_text}</a></p>
        <p>To manage your notification preferences, visit your <a href="{settings.frontend_url}/profile" style="color: #666;">profile settings</a>.</p>
    </div>
    '''
# ========== PLAIN-TEXT PART ==========
# Every email carries a text/plain copy of its HTML, made here from the HTML
# itself so it never drifts from what the HTML says. Stdlib html.parser
# only: the emails are our own simple Jinja templates, so a small walker is
# enough and adds no dependency.

# Elements whose start or end begins a new line of text.
_BLOCK_TAGS = {
    "address", "article", "blockquote", "br", "dd", "div", "dl", "dt", "footer",
    "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "ol", "p", "pre",
    "section", "table", "tbody", "thead", "tfoot", "tr", "ul",
}
# Elements whose content is never text a reader sees.
_SKIP_TAGS = {"head", "script", "style", "svg", "title"}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list = []
        self._skip = 0
        self._href: list = []
        self._link_start = 0
        self._cells_in_row = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self._skip += 1
            return
        if self._skip:
            return
        attrs = dict(attrs)
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "tr":
            self._cells_in_row = 0
        elif tag in ("td", "th"):
            # A layout spacer (the ICS-309 header's grid gaps) is not a
            # column of the table.
            if attrs.get("aria-hidden") == "true":
                return
            # A cell whose content ended in a block (the ICS-309 header's
            # label and value) already ends its line, so the next cell
            # starts a line of its own rather than after a " | ".
            if self._cells_in_row and not self._at_line_start():
                if self.parts:
                    self.parts[-1] = self.parts[-1].rstrip()
                self.parts.append(" | ")
            self._cells_in_row += 1
        elif tag == "li":
            self.parts.append("- ")
        elif tag == "img" and attrs.get("alt"):
            self.parts.append(attrs["alt"])
        elif tag == "a":
            self._href.append(attrs.get("href") or "")
            self._link_start = len(self.parts)

    def _at_line_start(self) -> bool:
        """True when nothing but spaces follows the last line break."""
        for part in reversed(self.parts):
            stripped = part.rstrip(" ")
            if stripped:
                return stripped.endswith("\n")
        return False

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
            return
        if self._skip:
            return
        if tag == "a" and self._href:
            href = self._href.pop()
            text = "".join(self.parts[self._link_start:]).strip()
            if href.startswith(("http://", "https://", "mailto:")) and href not in text:
                self.parts.append(f" ({href.removeprefix('mailto:')})" if text else href)
        # A table row ends at the next row's start, so rows sit on
        # consecutive lines instead of a blank line apart.
        if tag in _BLOCK_TAGS and tag != "tr":
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(re.sub(r"\s+", " ", data))


def html_to_text(html: str) -> str:
    """A readable plain-text copy of *html*: paragraphs and table rows on
    their own lines, cells split by " | ", each link's address after its
    words, styles and the inline logo left out."""
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    lines = [line.strip() for line in "".join(parser.parts).splitlines()]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


# ========== CSS INLINING ==========
# Many mail apps drop a <style> block in <head> when a message is forwarded,
# and some ignore it altogether (https://www.caniemail.com/features/html-style/).
# Each rule is therefore copied into the style attribute of every element it
# matches, once, here, so every email gets it. The <style> block stays (with
# its @media rules) for the apps that honour it. css-inline
# (https://pypi.org/project/css-inline/) parses with Servo's html5ever.
# Remote stylesheets are never fetched: our emails have none, and an inliner
# that dials out from a send path is a risk with no use.
_INLINER = css_inline.CSSInliner(
    keep_uninlined_css="all",
    link_tags="remove",
    minify_css=True,
)


def inline_css(html: str) -> str:
    """*html* with its <style> rules copied into style attributes. Never
    fails a send: on any error the HTML goes out as it was."""
    try:
        return _INLINER.inline(html)
    except Exception as exc:
        logger.error("EMAIL", f"CSS inlining failed, sending the email without it: {exc!r}")
        return html


# ========== MESSAGE ASSEMBLY ==========

def _from_domain() -> str:
    """The domain of the From address, for Message-ID. A Message-ID in the
    sender's own domain, not the relay's, is what a receiver expects from a
    message that says it is from that domain."""
    return settings.smtp_from_email.rpartition("@")[2] or "localhost"


def _build_message(to_email: str, subject: str, html_content: str,
                   unsubscribe_token: Optional[str] = None,
                   unsubscribe_list: Optional[str] = None,
                   attachments: Optional[list] = None,
                   reply_to: Optional[tuple] = None) -> MIMEMultipart:
    """One email, as every send path builds it.

    Body: multipart/alternative of a text/plain copy (html_to_text) and the
    HTML with its CSS inlined (inline_css), plainest first as RFC 2046
    section 5.1.4 orders them. The text copy is made from the HTML as the
    template wrote it, so inlining can never change what it says. With
    attachments (MIME parts) the alternative goes first inside a
    multipart/mixed, so a mail app shows the body and lists the files.

    Headers: a Message-ID unique to this message in the From domain
    (email.utils.make_msgid), a Date (email.utils.formatdate, UTC), and
    List-Unsubscribe. Until 2026-12 there was no Date, and the Message-ID was
    a hash of address and subject in the SMTP host's domain: every send of
    the same subject to the same person had one ID (GitHub #22).
    """
    unsubscribe_url = get_unsubscribe_url(unsubscribe_token, unsubscribe_list) if unsubscribe_token else None

    plain_text = html_to_text(html_content)
    if unsubscribe_url and unsubscribe_url not in plain_text:
        plain_text += f"\nTo unsubscribe: {unsubscribe_url}\n"
    body = MIMEMultipart("alternative")
    body.attach(MIMEText(plain_text, "plain"))
    body.attach(MIMEText(inline_css(html_content), "html"))

    if attachments:
        message = MIMEMultipart("mixed")
        message.attach(body)
        for part in attachments:
            message.attach(part)
    else:
        message = body

    # One line whatever a net, schedule or team is called: a line break in a
    # header starts another header (RFC 5322, 2.2).
    message["Subject"] = " ".join(subject.split())
    message["From"] = f"{settings.smtp_from_name} <{settings.smtp_from_email}>"
    message["To"] = to_email
    # (name, address) of a person the email is from in all but its sending address.
    message["Reply-To"] = (formataddr((" ".join(reply_to[0].split()), reply_to[1])) if reply_to
                           else settings.smtp_from_email)
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid(domain=_from_domain())
    message["X-Mailer"] = "ECTLogger"
    if unsubscribe_url:
        message["List-Unsubscribe"] = f"<{unsubscribe_url}>"
        message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    else:
        message["List-Unsubscribe"] = f"<mailto:{settings.smtp_from_email}?subject=unsubscribe>"
    return message


def _file_part(data: bytes, filename: str, mime_type: str = "application/octet-stream") -> MIMEBase:
    """An attachment part. image/* goes in a MIMEImage so mail apps can
    preview it; anything else is a base64 blob of *mime_type*."""
    maintype, _, subtype = mime_type.partition("/")
    if maintype == "image":
        part = MIMEImage(data, _subtype=subtype or "octet-stream")
    else:
        part = MIMEBase(maintype or "application", subtype or "octet-stream")
        part.set_payload(data)
        encoders.encode_base64(part)
    part.add_header("Content-Disposition", f"attachment; filename={filename}")
    return part


class BlockedAddress(Exception):
    """Internal: the address is blocked, so the send was skipped."""


async def _deliver(message: MIMEMultipart, always_send: bool = False) -> None:
    """Hand *message* to the SMTP relay. Port 465 uses TLS, 587 STARTTLS.

    Skips an address its mail server refused outright before (raising
    BlockedAddress, which each send function turns into a normal return),
    and blocks one refused now. always_send is for a send the person asked
    for; see app/email/blocks.py."""
    to_email, subject = message["To"], message["Subject"]
    if not always_send and await blocks.skip_if_blocked(to_email, subject):
        raise BlockedAddress(to_email)
    use_tls = settings.smtp_port == 465
    ssl_mode = 'TLS (port 465)' if use_tls else 'STARTTLS (port 587)' if settings.smtp_port == 587 else 'Plain'
    logger.debug("SMTP", f"Connecting with {ssl_mode}...")
    try:
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user,
            password=settings.smtp_password,
            use_tls=use_tls,
            start_tls=(settings.smtp_port == 587),
            timeout=30,
        )
    except (aiosmtplib.SMTPRecipientRefused, aiosmtplib.SMTPRecipientsRefused) as e:
        await blocks.record_refusals(e)
        raise
    if always_send:
        await blocks.lift_after_accepted(to_email)


async def send_email(to_email: str, subject: str, html_content: str,
                     unsubscribe_token: str = None,
                     unsubscribe_list: Optional[str] = None,
                     always_send: bool = False,
                     reply_to: Optional[tuple] = None):
    """Send an email using SMTP.

    ``reply_to`` (optional) is the (name, address) replies go to, in place of
    the site's own address.

    ``unsubscribe_list`` (optional) routes the List-Unsubscribe header and
    plain-text unsubscribe link to a per-list opt-out (e.g. ``"whats_new"``)
    instead of the master unsubscribe.

    ``always_send`` is for an email the person asked for (a sign-in link, an
    address confirmation): it goes even to a blocked address, and lifts the
    block when the mail server accepts it (app/email/blocks.py).

    Returns True when the mail server took it, False when it was held back.
    """
    if _send_suppressed(to_email, subject):
        return False

    logger.info("EMAIL", f"Sending email to {to_email}")
    logger.debug("EMAIL", f"Subject: {subject}")
    logger.debug("EMAIL", f"From: {settings.smtp_from_name} <{settings.smtp_from_email}>")
    logger.debug("SMTP", f"Host: {settings.smtp_host}:{settings.smtp_port}")
    logger.debug("SMTP", f"Username: {settings.smtp_user}")

    message = _build_message(to_email, subject, html_content, unsubscribe_token, unsubscribe_list, reply_to=reply_to)
    try:
        await _deliver(message, always_send)
        logger.info("EMAIL", f"Email sent successfully to {to_email}")
        return True
    except BlockedAddress:
        return False
    except aiosmtplib.SMTPException as e:
        logger.error("SMTP", f"SMTP error: {type(e).__name__}: {str(e)}")
        logger.info("SMTP", "Check SMTP credentials in .env file")
        logger.info("SMTP", f"Verify SMTP_HOST ({settings.smtp_host}) and SMTP_PORT ({settings.smtp_port})")
        raise
    except Exception as e:
        logger.error("EMAIL", f"Unexpected error: {type(e).__name__}: {str(e)}")
        logger.debug("EMAIL", f"Check network connectivity to {settings.smtp_host}")
        raise

async def send_email_with_attachment(to_email: str, subject: str, html_content: str, attachment_data: str, attachment_filename: str, attachment_type: str = "text/csv", unsubscribe_token: str = None):
    """Send an email with one text attachment (a CSV export).

    Sent as application/octet-stream whatever attachment_type says, as it
    always has been."""
    if _send_suppressed(to_email, subject, "email with attachment"):
        return

    logger.info("EMAIL", f"Sending email with attachment to {to_email}")
    message = _build_message(to_email, subject, html_content, unsubscribe_token,
                             attachments=[_file_part(attachment_data.encode(), attachment_filename)])
    try:
        await _deliver(message)
        logger.info("EMAIL", f"Email with attachment sent successfully to {to_email}")
    except BlockedAddress:
        return
    except Exception as e:
        logger.error("EMAIL", f"Failed to send email with attachment: {str(e)}")
        raise

async def send_email_with_binary_attachment(to_email: str, subject: str, html_content: str,
                                             attachment_bytes: bytes, attachment_filename: str,
                                             attachment_mime: str = "application/octet-stream",
                                             unsubscribe_token: str = None):
    """Send an email with a single binary attachment (e.g. a screenshot).

    send_email_with_attachment/s above take a str and call .encode() on it
    before base64-wrapping -- correct for text payloads (CSV exports) but it
    would corrupt real binary data by forcing it through UTF-8 decoding first.
    This takes raw bytes directly and, for image/* mime types, uses MIMEImage
    so mail clients can preview it rather than treating it as an opaque blob.
    """
    if _send_suppressed(to_email, subject, "email with attachment"):
        return

    logger.info("EMAIL", f"Sending email with binary attachment to {to_email}")
    message = _build_message(to_email, subject, html_content, unsubscribe_token,
                             attachments=[_file_part(attachment_bytes, attachment_filename, attachment_mime)])
    try:
        await _deliver(message)
        logger.info("EMAIL", f"Email with binary attachment sent successfully to {to_email}")
    except BlockedAddress:
        return
    except Exception as e:
        logger.error("EMAIL", f"Failed to send email with binary attachment: {str(e)}")
        raise

async def send_email_with_attachments(to_email: str, subject: str, html_content: str, attachments: list, unsubscribe_token: str = None):
    """Send an email with multiple text attachments.
    attachments: list of tuples (data, filename, mime_type); each is sent as
    application/octet-stream, as it always has been.
    """
    if _send_suppressed(to_email, subject, f"email with {len(attachments)} attachments"):
        return

    logger.info("EMAIL", f"Sending email with {len(attachments)} attachments to {to_email}")
    message = _build_message(to_email, subject, html_content, unsubscribe_token,
                             attachments=[_file_part(data.encode(), filename) for data, filename, _ in attachments])
    try:
        await _deliver(message)
        logger.info("EMAIL", f"Email with attachments sent successfully to {to_email}")
    except BlockedAddress:
        return
    except Exception as e:
        logger.error("EMAIL", f"Failed to send email with attachments: {str(e)}")
        raise

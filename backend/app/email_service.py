"""
EmailService facade — assembles the email sub-modules into a single class
so all existing callers continue to work without change.

Implementation lives in:
  email/base.py          — send_email, send_email_with_attachment/s/binary_attachment, unsubscribe helpers
  email/auth.py          — send_magic_link, send_password_changed, send_email_change_notice, send_email_change_link,
                            send_backup_email_link, send_sign_in_address_notice, send_test_email
  email/net_lifecycle.py — send_net_notification, send_net_invitation, send_net_cancellation
  email/reminders.py     — send_ncs_reminder, send_subscriber_reminder, send_list_reminder, send_staff_reminder,
                            send_ncs_duty_correction
  email/net_logs.py      — send_net_log, send_ics309_log
  email/digest.py        — send_feedback_email, send_whats_new_email
  email/schedule_access.py — send_early_access_request, send_early_access_granted
  email/frequency_requests.py — send_frequency_change_request
  email/team_invites.py  — send_team_invite, send_callsign_claimed, send_callsign_claim_held
  email/security_alerts.py — send_failed_sign_in_alert, send_muted_often_alert,
                             send_callsign_taken_alert
  email/dependency_audit.py — send_dependency_audit
  email/traffic.py       — send_traffic_reminder, send_traffic_hxb_final_notice,
                            send_traffic_stale_digest
"""
from app.email.auth import (
    send_backup_email_link, send_email_change_link, send_email_change_notice, send_magic_link,
    send_password_changed, send_sign_in_address_notice, send_test_email,
)
from app.email.backups import send_backup_downloaded, send_backup_failed, send_backup_overdue
from app.email.dependency_audit import send_dependency_audit
from app.email.base import (
    get_unsubscribe_footer,
    get_unsubscribe_url,
    send_email,
    send_email_with_attachment,
    send_email_with_attachments,
    send_email_with_binary_attachment,
)
from app.email.digest import send_feedback_email, send_whats_new_email
from app.email.security_alerts import send_failed_sign_in_alert, send_muted_often_alert, send_callsign_taken_alert
from app.email.schedule_access import send_early_access_granted, send_early_access_request
from app.email.frequency_requests import send_frequency_change_request
from app.email.team_invites import send_callsign_claim_held, send_callsign_claimed, send_team_invite
from app.email.net_lifecycle import (
    send_net_cancellation,
    send_net_invitation,
    send_net_notification,
)
from app.email.long_stays import send_long_stays_question
from app.email.net_log_hold import send_log_hold_reminder
from app.email.net_logs import send_ics309_log, send_net_log
from app.email.reminders import (
    send_ncs_duty_correction,
    send_ncs_reminder,
    send_staff_reminder,
    send_list_reminder,
    send_subscriber_reminder,
)
from app.email.traffic import (
    send_traffic_hxb_final_notice,
    send_traffic_reminder,
    send_traffic_stale_digest,
)


class EmailService:
    """Namespace class — all methods are module-level functions imported as class attributes."""

    get_unsubscribe_url = staticmethod(get_unsubscribe_url)
    get_unsubscribe_footer = staticmethod(get_unsubscribe_footer)
    send_email = staticmethod(send_email)
    send_email_with_attachment = staticmethod(send_email_with_attachment)
    send_email_with_attachments = staticmethod(send_email_with_attachments)
    send_email_with_binary_attachment = staticmethod(send_email_with_binary_attachment)
    send_magic_link = staticmethod(send_magic_link)
    send_password_changed = staticmethod(send_password_changed)
    send_email_change_notice = staticmethod(send_email_change_notice)
    send_backup_email_link = staticmethod(send_backup_email_link)
    send_test_email = staticmethod(send_test_email)
    send_sign_in_address_notice = staticmethod(send_sign_in_address_notice)
    send_email_change_link = staticmethod(send_email_change_link)
    send_failed_sign_in_alert = staticmethod(send_failed_sign_in_alert)
    send_muted_often_alert = staticmethod(send_muted_often_alert)
    send_callsign_taken_alert = staticmethod(send_callsign_taken_alert)
    send_net_notification = staticmethod(send_net_notification)
    send_net_invitation = staticmethod(send_net_invitation)
    send_net_cancellation = staticmethod(send_net_cancellation)
    send_ncs_reminder = staticmethod(send_ncs_reminder)
    send_subscriber_reminder = staticmethod(send_subscriber_reminder)
    send_list_reminder = staticmethod(send_list_reminder)
    send_staff_reminder = staticmethod(send_staff_reminder)
    send_ncs_duty_correction = staticmethod(send_ncs_duty_correction)
    send_net_log = staticmethod(send_net_log)
    send_ics309_log = staticmethod(send_ics309_log)
    send_log_hold_reminder = staticmethod(send_log_hold_reminder)
    send_long_stays_question = staticmethod(send_long_stays_question)
    send_feedback_email = staticmethod(send_feedback_email)
    send_whats_new_email = staticmethod(send_whats_new_email)
    send_early_access_request = staticmethod(send_early_access_request)
    send_early_access_granted = staticmethod(send_early_access_granted)
    send_frequency_change_request = staticmethod(send_frequency_change_request)
    send_team_invite = staticmethod(send_team_invite)
    send_callsign_claimed = staticmethod(send_callsign_claimed)
    send_callsign_claim_held = staticmethod(send_callsign_claim_held)
    send_traffic_reminder = staticmethod(send_traffic_reminder)
    send_traffic_hxb_final_notice = staticmethod(send_traffic_hxb_final_notice)
    send_traffic_stale_digest = staticmethod(send_traffic_stale_digest)
    send_backup_failed = staticmethod(send_backup_failed)
    send_backup_overdue = staticmethod(send_backup_overdue)
    send_backup_downloaded = staticmethod(send_backup_downloaded)
    send_dependency_audit = staticmethod(send_dependency_audit)

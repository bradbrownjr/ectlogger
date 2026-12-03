"""Demo nets: throwaway nets for trying the app out.

People tested the app by creating nets named "z..." (11 on production in
December 2026), and every one of them stayed in the net history and the
statistics. A schedule whose schedule_type is 'demo' makes nets with
Net.is_demo set instead:

- They are listed, opened and checked into like any net, and their own
  report and statistics page work.
- They are kept out of the club's record: global, user and schedule
  statistics, the participation count behind schedule-creation limits, the
  calendar and RSS feed, subscriptions, reminders, start notifications,
  held-log reminders and the distribution list.
- The closing email goes only to whoever closed the net.
- They delete themselves (services/net_purge.py): 24 hours after they close,
  or 24 hours after creation if they never run. The scheduler's expiry job
  (ncs_reminder_service.py::_check_and_purge_demo_nets) does the deleting.

A demo schedule can become a real one by changing its type; a real schedule
can't become a demo (DEMO_CONVERSION_REFUSED).
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import or_, select

from app.models import Form, Net, TrafficLogEntry

DEMO_SCHEDULE_TYPE = "demo"
# Schedule types started by hand, with no recurrence to compute: the
# scheduler never creates, opens or reminds about their nets.
MANUAL_START_SCHEDULE_TYPES = ("ad_hoc", DEMO_SCHEDULE_TYPE)
# How long a demo net lives after it closes (or after creation, if it never
# runs), and how long an open demo net may sit with no activity.
DEMO_LIFETIME = timedelta(hours=24)

DEMO_CONVERSION_REFUSED = "A schedule can't be changed to Demo. Create a new Demo schedule instead."
DEMO_SUBSCRIBE_REFUSED = "You can't subscribe to a Demo schedule."
DELETE_DEMO_ONLY = "Only a demo net can be deleted when it closes."


def is_manual_start(schedule_type: Optional[str]) -> bool:
    return schedule_type in MANUAL_START_SCHEDULE_TYPES


def is_demo_schedule(template) -> bool:
    return template is not None and template.schedule_type == DEMO_SCHEDULE_TYPE


def delete_after_from(moment: Optional[datetime] = None) -> datetime:
    """When a demo net created or closed at *moment* is deleted. Naive UTC,
    like the rest of the stored timestamps."""
    moment = moment or datetime.utcnow()
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
    return moment + DEMO_LIFETIME


# ========== QUERY FILTERS ==========
# Every statistic, count and listing that is part of the club's record uses
# these, so a demo net is left out the same way everywhere.

def real_nets():
    """WHERE clause on Net: not a demo net."""
    return Net.is_demo == False  # noqa: E712


def demo_net_ids():
    """Subquery of every demo net's id."""
    return select(Net.id).where(Net.is_demo == True)  # noqa: E712


def not_on_demo_net(net_id_column):
    """WHERE clause for a row tied to a net by *net_id_column*: the net is
    not a demo. A null net_id passes (a standalone form or log entry)."""
    return or_(net_id_column.is_(None), net_id_column.notin_(demo_net_ids()))


def real_traffic_log_entries():
    """WHERE clause on TrafficLogEntry: neither the hop's net nor its form's
    net is a demo net."""
    demo_forms = select(Form.id).where(Form.net_id.in_(demo_net_ids()))
    return (not_on_demo_net(TrafficLogEntry.net_id)) & TrafficLogEntry.form_id.notin_(demo_forms)

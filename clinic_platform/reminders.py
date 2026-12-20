"""Follow-up reminders: scheduling, due queue, Arabic message templates."""
from datetime import datetime, timedelta

from .db import audit
from .i18n import format_date_ar, format_time

TEMPLATES = {
    "appointment": "تذكير: موعدك في {clinic} يوم {date} الساعة {time}.",
    "follow_up": "نتمنى لك الشفاء. موعد المتابعة المقترح: {date}.",
    "lab_results": "نتائج التحاليل أصبحت جاهزة، يمكنك استلامها من الاستقبال.",
    "payment": "تذكير بالمبلغ المتبقي على فاتورتك. شكرًا لتعاونك.",
    "vaccination": "تذكير بموعد التطعيم القادم يوم {date}.",
}


class ReminderError(Exception):
    pass


def render_template(kind, **values):
    if kind not in TEMPLATES:
        raise ReminderError(f"unknown reminder kind {kind}")
    return TEMPLATES[kind].format(**values)


def schedule(conn, patient_id, kind, due_at, message=None, actor="reception",
             now=None):
    due = due_at if isinstance(due_at, datetime) else datetime.fromisoformat(due_at)
    if message is None:
        message = render_template(
            kind, clinic="العيادة", date=format_date_ar(due), time=format_time(due))
    cur = conn.execute(
        "INSERT INTO reminders(patient_id,kind,message,due_at) VALUES(?,?,?,?)",
        (patient_id, kind, message, due.isoformat(timespec="seconds")))
    audit(conn, actor, "schedule_reminder", "reminder", cur.lastrowid, kind,
          now=now)
    conn.commit()
    return cur.lastrowid


def schedule_follow_up(conn, patient_id, days=7, now=None, **kw):
    now = now or datetime.now()
    return schedule(conn, patient_id, "follow_up", now + timedelta(days=days),
                    now=now, **kw)


def due_reminders(conn, now=None):
    now = now or datetime.now()
    return [dict(r) for r in conn.execute(
        "SELECT r.*,p.full_name patient_name,p.phone FROM reminders r"
        " JOIN patients p ON p.id=r.patient_id"
        " WHERE r.status='pending' AND r.due_at<=? ORDER BY r.due_at",
        (now.isoformat(timespec="seconds"),))]


def mark_sent(conn, reminder_id, now=None):
    now = now or datetime.now()
    cur = conn.execute(
        "UPDATE reminders SET status='sent',sent_at=? WHERE id=? AND status='pending'",
        (now.isoformat(timespec="seconds"), reminder_id))
    if cur.rowcount == 0:
        raise ReminderError("reminder not pending")
    conn.commit()


def cancel(conn, reminder_id):
    cur = conn.execute(
        "UPDATE reminders SET status='cancelled' WHERE id=? AND status='pending'",
        (reminder_id,))
    if cur.rowcount == 0:
        raise ReminderError("reminder not pending")
    conn.commit()


def pending_count(conn):
    return conn.execute(
        "SELECT COUNT(*) FROM reminders WHERE status='pending'").fetchone()[0]

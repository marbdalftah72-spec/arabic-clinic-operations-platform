"""Live waiting-room queue with priority + fairness promotion.

Ordering rule (the heart of the platform):
  1. urgent cases first,
  2. then patients who need assistance,
  3. then normal tickets — except that any normal ticket waiting at least
     FAIRNESS_MINUTES is promoted ahead of needs-help tickets that arrived
     later, so nobody waits forever behind a stream of higher priorities.
Within a tier, first checked in, first called.
"""
from datetime import datetime

from .db import audit

FAIRNESS_MINUTES = 45
PRIORITY_RANK = {"urgent": 0, "needs_help": 1, "normal": 2}
DEFAULT_VISIT_MINUTES = 12.0


class QueueError(Exception):
    pass


def _parse(value):
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def _next_code(conn, doctor_id, now):
    count = conn.execute(
        "SELECT COUNT(*) FROM queue_tickets WHERE doctor_id=? AND date(checked_in_at)=?",
        (doctor_id, now.date().isoformat())).fetchone()[0]
    return f"D{doctor_id}-{count + 1:03d}"


def check_in(conn, patient_id, doctor_id, priority="normal", appointment_id=None,
             actor="reception", now=None):
    now = now or datetime.now()
    if priority not in PRIORITY_RANK:
        raise QueueError(f"invalid priority {priority}")
    duplicate = conn.execute(
        "SELECT id FROM queue_tickets WHERE patient_id=? AND doctor_id=?"
        " AND status IN ('waiting','called','in_visit')",
        (patient_id, doctor_id)).fetchone()
    if duplicate:
        raise QueueError("patient already has an active ticket for this doctor")
    code = _next_code(conn, doctor_id, now)
    cur = conn.execute(
        "INSERT INTO queue_tickets(code,patient_id,doctor_id,appointment_id,"
        "priority,status,checked_in_at) VALUES(?,?,?,?,?,'waiting',?)",
        (code, patient_id, doctor_id, appointment_id, priority,
         now.isoformat(timespec="seconds")))
    if appointment_id:
        conn.execute("UPDATE appointments SET status='checked_in' WHERE id=?",
                     (appointment_id,))
    audit(conn, actor, "check_in", "queue_ticket", cur.lastrowid, code, now=now)
    conn.commit()
    return {"id": cur.lastrowid, "code": code}


def _effective_rank(ticket, now):
    rank = PRIORITY_RANK[ticket["priority"]]
    waited = (now - _parse(ticket["checked_in_at"])).total_seconds() / 60
    if ticket["priority"] == "normal" and waited >= FAIRNESS_MINUTES:
        return 1, True          # promoted into the needs-help tier
    return rank, False


def waiting_list(conn, doctor_id, now=None):
    now = now or datetime.now()
    rows = conn.execute(
        "SELECT q.*,p.full_name patient_name FROM queue_tickets q"
        " JOIN patients p ON p.id=q.patient_id"
        " WHERE q.doctor_id=? AND q.status='waiting'", (doctor_id,)).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        rank, promoted = _effective_rank(item, now)
        item["effective_rank"] = rank
        item["promoted_by_fairness"] = promoted
        item["waited_minutes"] = round(
            (now - _parse(item["checked_in_at"])).total_seconds() / 60, 1)
        items.append(item)
    items.sort(key=lambda t: (t["effective_rank"], t["checked_in_at"]))
    for position, item in enumerate(items, 1):
        item["position"] = position
    return items


def average_visit_minutes(conn, doctor_id):
    row = conn.execute(
        "SELECT AVG(visit_minutes) avg_m, COUNT(*) n FROM queue_tickets"
        " WHERE doctor_id=? AND status='completed' AND visit_minutes IS NOT NULL",
        (doctor_id,)).fetchone()
    if row["n"] == 0 or row["avg_m"] is None:
        return DEFAULT_VISIT_MINUTES, 0
    return float(row["avg_m"]), row["n"]


def estimate_wait(conn, doctor_id, ticket_id, now=None):
    """Honest estimate: position x measured average visit length."""
    now = now or datetime.now()
    queue = waiting_list(conn, doctor_id, now)
    match = [t for t in queue if t["id"] == ticket_id]
    if not match:
        raise QueueError("ticket is not waiting")
    avg, samples = average_visit_minutes(conn, doctor_id)
    ahead = match[0]["position"] - 1
    in_visit = conn.execute(
        "SELECT COUNT(*) FROM queue_tickets WHERE doctor_id=? AND status='in_visit'",
        (doctor_id,)).fetchone()[0]
    return {"position": match[0]["position"], "people_ahead": ahead,
            "estimated_minutes": round((ahead + in_visit) * avg, 1),
            "based_on_completed_visits": samples,
            "average_visit_minutes": round(avg, 1)}


def call_next(conn, doctor_id, actor="doctor", now=None):
    """Transactionally call the head of the queue; None when empty."""
    now = now or datetime.now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        queue = waiting_list(conn, doctor_id, now)
        if not queue:
            conn.execute("COMMIT")
            return None
        head = queue[0]
        conn.execute(
            "UPDATE queue_tickets SET status='called',called_at=? WHERE id=?"
            " AND status='waiting'",
            (now.isoformat(timespec="seconds"), head["id"]))
        audit(conn, actor, "call_next", "queue_ticket", head["id"],
              head["code"], now=now)
        conn.execute("COMMIT")
        head["status"] = "called"
        return head
    except Exception:
        conn.execute("ROLLBACK")
        raise


def start_visit(conn, ticket_id, now=None):
    now = now or datetime.now()
    cur = conn.execute(
        "UPDATE queue_tickets SET status='in_visit',started_at=? WHERE id=?"
        " AND status IN ('called','waiting')",
        (now.isoformat(timespec="seconds"), ticket_id))
    if cur.rowcount == 0:
        raise QueueError("ticket cannot start a visit now")
    conn.commit()


def complete_visit(conn, ticket_id, actor="doctor", now=None):
    now = now or datetime.now()
    row = conn.execute("SELECT * FROM queue_tickets WHERE id=?",
                       (ticket_id,)).fetchone()
    if row is None or row["status"] != "in_visit":
        raise QueueError("ticket is not in a visit")
    minutes = (now - _parse(row["started_at"])).total_seconds() / 60
    conn.execute(
        "UPDATE queue_tickets SET status='completed',completed_at=?,"
        "visit_minutes=? WHERE id=?",
        (now.isoformat(timespec="seconds"), round(minutes, 2), ticket_id))
    if row["appointment_id"]:
        conn.execute("UPDATE appointments SET status='completed' WHERE id=?",
                     (row["appointment_id"],))
    audit(conn, actor, "complete_visit", "queue_ticket", ticket_id,
          f"{minutes:.1f} min", now=now)
    conn.commit()
    return round(minutes, 2)


def cancel_ticket(conn, ticket_id, actor="reception", now=None):
    cur = conn.execute(
        "UPDATE queue_tickets SET status='cancelled' WHERE id=?"
        " AND status IN ('waiting','called')", (ticket_id,))
    if cur.rowcount == 0:
        raise QueueError("ticket cannot be cancelled now")
    audit(conn, actor, "cancel", "queue_ticket", ticket_id, now=now)
    conn.commit()

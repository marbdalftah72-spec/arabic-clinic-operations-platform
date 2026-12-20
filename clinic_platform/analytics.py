"""Operational analytics computed from the platform's own records."""
from datetime import date, timedelta


def _day(value):
    if value is None:
        return date.today().isoformat()
    return value.isoformat()[:10] if not isinstance(value, str) else value[:10]


def daily_summary(conn, day=None):
    day = _day(day)
    appts = conn.execute(
        "SELECT status,COUNT(*) n FROM appointments WHERE date(starts_at)=?"
        " GROUP BY status", (day,)).fetchall()
    by_status = {r["status"]: r["n"] for r in appts}
    visits = conn.execute(
        "SELECT COUNT(*) n, AVG(visit_minutes) avg_m FROM queue_tickets"
        " WHERE date(completed_at)=? AND status='completed'", (day,)).fetchone()
    revenue = conn.execute(
        "SELECT COALESCE(SUM(amount),0) s FROM payments WHERE date(paid_at)=?",
        (day,)).fetchone()["s"]
    invoiced = conn.execute(
        "SELECT COALESCE(SUM(total),0) s FROM invoices WHERE date(created_at)=?"
        " AND status!='void'", (day,)).fetchone()["s"]
    total_appts = sum(by_status.values())
    return {
        "day": day,
        "appointments": total_appts,
        "by_status": by_status,
        "completed_visits": visits["n"],
        "average_visit_minutes": round(visits["avg_m"], 1) if visits["avg_m"] else None,
        "no_show_rate": round(by_status.get("no_show", 0) / total_appts, 3)
        if total_appts else 0.0,
        "revenue_collected": round(revenue, 2),
        "invoiced": round(invoiced, 2),
    }


def doctor_utilization(conn, day=None):
    day = _day(day)
    rows = conn.execute(
        "SELECT d.id,d.name,d.specialty,d.work_start,d.work_end,d.slot_minutes,"
        " COUNT(a.id) booked FROM doctors d"
        " LEFT JOIN appointments a ON a.doctor_id=d.id AND date(a.starts_at)=?"
        " AND a.status IN ('booked','confirmed','checked_in','completed')"
        " WHERE d.active=1 GROUP BY d.id ORDER BY booked DESC", (day,)).fetchall()
    result = []
    for row in rows:
        start_h, start_m = map(int, row["work_start"].split(":"))
        end_h, end_m = map(int, row["work_end"].split(":"))
        capacity = ((end_h * 60 + end_m) - (start_h * 60 + start_m)) // row["slot_minutes"]
        result.append({"doctor_id": row["id"], "name": row["name"],
                       "specialty": row["specialty"], "booked": row["booked"],
                       "capacity": capacity,
                       "utilization": round(row["booked"] / capacity, 3)
                       if capacity else 0.0})
    return result


def revenue_by_clinic(conn, days=30, today=None):
    today = today or date.today()
    since = (today - timedelta(days=days)).isoformat()
    return [dict(r) for r in conn.execute(
        "SELECT c.name clinic, COALESCE(SUM(p.amount),0) revenue"
        " FROM clinics c LEFT JOIN invoices i ON i.clinic_id=c.id"
        " LEFT JOIN payments p ON p.invoice_id=i.id AND date(p.paid_at)>=?"
        " GROUP BY c.id ORDER BY revenue DESC", (since,))]


def outstanding_balances(conn, limit=20):
    return [dict(r) for r in conn.execute(
        "SELECT p.full_name patient, i.number, i.total,"
        " i.total-COALESCE((SELECT SUM(amount) FROM payments"
        "                   WHERE invoice_id=i.id),0) balance"
        " FROM invoices i JOIN patients p ON p.id=i.patient_id"
        " WHERE i.status IN ('open','partially_paid')"
        " ORDER BY balance DESC LIMIT ?", (limit,))]


def wait_statistics(conn, doctor_id=None):
    sql = ("SELECT priority,COUNT(*) n,"
           " AVG((julianday(called_at)-julianday(checked_in_at))*1440) avg_wait"
           " FROM queue_tickets WHERE called_at IS NOT NULL")
    params = []
    if doctor_id:
        sql += " AND doctor_id=?"
        params.append(doctor_id)
    sql += " GROUP BY priority"
    return [{"priority": r["priority"], "tickets": r["n"],
             "average_wait_minutes": round(r["avg_wait"], 1)
             if r["avg_wait"] is not None else None}
            for r in conn.execute(sql, params)]


def dashboard(conn, day=None):
    from .inventory import low_stock
    from .reminders import pending_count
    summary = daily_summary(conn, day)
    summary["waiting_now"] = conn.execute(
        "SELECT COUNT(*) FROM queue_tickets WHERE status='waiting'").fetchone()[0]
    summary["in_visit_now"] = conn.execute(
        "SELECT COUNT(*) FROM queue_tickets WHERE status='in_visit'").fetchone()[0]
    summary["low_stock_items"] = len(low_stock(conn))
    summary["pending_reminders"] = pending_count(conn)
    summary["doctors"] = doctor_utilization(conn, day)
    return summary

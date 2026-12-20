"""Appointment booking with doctor/room conflict detection and schedules."""
from datetime import datetime, timedelta

from .db import audit

ACTIVE = ("booked", "confirmed", "checked_in")


class BookingError(Exception):
    pass


def _parse(value):
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def add_patient(conn, full_name, phone, birth_year=None, notes="", now=None):
    if not full_name.strip() or not phone.strip():
        raise BookingError("patient name and phone are required")
    cur = conn.execute(
        "INSERT INTO patients(full_name,phone,birth_year,notes,created_at)"
        " VALUES(?,?,?,?,?)",
        (full_name.strip(), phone.strip(), birth_year, notes,
         (now or datetime.now()).isoformat(timespec="seconds")))
    conn.commit()
    return cur.lastrowid


def find_patient_by_phone(conn, phone):
    row = conn.execute("SELECT * FROM patients WHERE phone=?", (phone,)).fetchone()
    return dict(row) if row else None


def doctor_schedule(conn, doctor_id, day):
    """Free and busy slots for one doctor on one day (date or ISO string)."""
    doc = conn.execute("SELECT * FROM doctors WHERE id=? AND active=1",
                       (doctor_id,)).fetchone()
    if doc is None:
        raise BookingError("doctor not found")
    day = _parse(day).date() if isinstance(day, str) and "T" in day else (
        day.date() if isinstance(day, datetime) else day)
    start = datetime.combine(day, datetime.strptime(doc["work_start"], "%H:%M").time())
    end = datetime.combine(day, datetime.strptime(doc["work_end"], "%H:%M").time())
    busy = conn.execute(
        "SELECT starts_at,ends_at FROM appointments WHERE doctor_id=?"
        " AND date(starts_at)=? AND status IN (?,?,?)",
        (doctor_id, day.isoformat(), *ACTIVE)).fetchall()
    slots, cursor = [], start
    while cursor + timedelta(minutes=doc["slot_minutes"]) <= end:
        slot_end = cursor + timedelta(minutes=doc["slot_minutes"])
        taken = any(_parse(b["starts_at"]) < slot_end and
                    cursor < _parse(b["ends_at"]) for b in busy)
        slots.append({"starts_at": cursor.isoformat(timespec="minutes"),
                      "ends_at": slot_end.isoformat(timespec="minutes"),
                      "available": not taken})
        cursor = slot_end
    return slots


def _conflict(conn, doctor_id, start, end, exclude_id=None):
    rows = conn.execute(
        "SELECT a.id FROM appointments a JOIN doctors d ON d.id=a.doctor_id"
        " WHERE a.status IN (?,?,?) AND a.starts_at<? AND ?<a.ends_at"
        " AND (a.doctor_id=? OR d.room=(SELECT room FROM doctors WHERE id=?))",
        (*ACTIVE, end.isoformat(timespec="minutes"),
         start.isoformat(timespec="minutes"), doctor_id, doctor_id)).fetchall()
    return [r["id"] for r in rows if r["id"] != exclude_id]


def book(conn, patient_id, doctor_id, starts_at, minutes=None, reason="",
         actor="reception", now=None):
    start = _parse(starts_at)
    doc = conn.execute("SELECT * FROM doctors WHERE id=? AND active=1",
                       (doctor_id,)).fetchone()
    if doc is None:
        raise BookingError("doctor not found")
    if conn.execute("SELECT 1 FROM patients WHERE id=?", (patient_id,)).fetchone() is None:
        raise BookingError("patient not found")
    end = start + timedelta(minutes=minutes or doc["slot_minutes"])
    work_start = datetime.combine(start.date(),
                                  datetime.strptime(doc["work_start"], "%H:%M").time())
    work_end = datetime.combine(start.date(),
                                datetime.strptime(doc["work_end"], "%H:%M").time())
    if start < work_start or end > work_end:
        raise BookingError("outside doctor working hours")
    if _conflict(conn, doctor_id, start, end):
        raise BookingError("slot conflicts with an existing appointment")
    cur = conn.execute(
        "INSERT INTO appointments(patient_id,doctor_id,starts_at,ends_at,reason,"
        "status,created_at) VALUES(?,?,?,?,?,'booked',?)",
        (patient_id, doctor_id, start.isoformat(timespec="minutes"),
         end.isoformat(timespec="minutes"), reason,
         (now or datetime.now()).isoformat(timespec="seconds")))
    audit(conn, actor, "book", "appointment", cur.lastrowid, now=now)
    conn.commit()
    return cur.lastrowid


def set_status(conn, appointment_id, status, actor="reception", now=None):
    allowed = {"booked", "confirmed", "checked_in", "completed",
               "cancelled", "no_show"}
    if status not in allowed:
        raise BookingError(f"invalid status {status}")
    cur = conn.execute("UPDATE appointments SET status=? WHERE id=?",
                       (status, appointment_id))
    if cur.rowcount == 0:
        raise BookingError("appointment not found")
    audit(conn, actor, f"status:{status}", "appointment", appointment_id, now=now)
    conn.commit()


def reschedule(conn, appointment_id, new_start, actor="reception", now=None):
    row = conn.execute("SELECT * FROM appointments WHERE id=?",
                       (appointment_id,)).fetchone()
    if row is None:
        raise BookingError("appointment not found")
    duration = _parse(row["ends_at"]) - _parse(row["starts_at"])
    start = _parse(new_start)
    if _conflict(conn, row["doctor_id"], start, start + duration,
                 exclude_id=appointment_id):
        raise BookingError("slot conflicts with an existing appointment")
    conn.execute("UPDATE appointments SET starts_at=?,ends_at=?,status='booked'"
                 " WHERE id=?",
                 (start.isoformat(timespec="minutes"),
                  (start + duration).isoformat(timespec="minutes"), appointment_id))
    audit(conn, actor, "reschedule", "appointment", appointment_id, now=now)
    conn.commit()


def list_day(conn, day, doctor_id=None):
    day_str = day.isoformat()[:10] if not isinstance(day, str) else day[:10]
    sql = ("SELECT a.*,p.full_name patient_name,d.name doctor_name,d.room"
           " FROM appointments a JOIN patients p ON p.id=a.patient_id"
           " JOIN doctors d ON d.id=a.doctor_id WHERE date(a.starts_at)=?")
    params = [day_str]
    if doctor_id:
        sql += " AND a.doctor_id=?"
        params.append(doctor_id)
    sql += " ORDER BY a.starts_at"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]

"""SQLite persistence layer: schema, connection helpers, demo seed data.

All demo rows are explicitly labelled demo data. The platform itself stores
whatever a clinic enters; nothing here pretends to be real patient data.
"""
import sqlite3
from datetime import datetime, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
  salt TEXT NOT NULL, role TEXT NOT NULL, display_name TEXT NOT NULL, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions(
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS clinics(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, phone TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS doctors(
  id INTEGER PRIMARY KEY, clinic_id INTEGER NOT NULL REFERENCES clinics(id),
  name TEXT NOT NULL, specialty TEXT NOT NULL, room TEXT NOT NULL,
  work_start TEXT DEFAULT '09:00', work_end TEXT DEFAULT '17:00',
  slot_minutes INTEGER DEFAULT 20, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS patients(
  id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, phone TEXT NOT NULL,
  birth_year INTEGER, notes TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS appointments(
  id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
  doctor_id INTEGER NOT NULL REFERENCES doctors(id), starts_at TEXT NOT NULL,
  ends_at TEXT NOT NULL, reason TEXT DEFAULT '', status TEXT DEFAULT 'booked',
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS queue_tickets(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL,
  patient_id INTEGER NOT NULL REFERENCES patients(id),
  doctor_id INTEGER NOT NULL REFERENCES doctors(id),
  appointment_id INTEGER REFERENCES appointments(id),
  priority TEXT DEFAULT 'normal', status TEXT DEFAULT 'waiting',
  checked_in_at TEXT NOT NULL, called_at TEXT, started_at TEXT, completed_at TEXT,
  visit_minutes REAL);
CREATE TABLE IF NOT EXISTS invoices(
  id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL,
  patient_id INTEGER NOT NULL REFERENCES patients(id),
  clinic_id INTEGER NOT NULL REFERENCES clinics(id),
  subtotal REAL NOT NULL, discount REAL DEFAULT 0, tax_rate REAL DEFAULT 0,
  tax REAL DEFAULT 0, total REAL NOT NULL, status TEXT DEFAULT 'open',
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invoice_items(
  id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  description TEXT NOT NULL, qty REAL NOT NULL, unit_price REAL NOT NULL,
  line_total REAL NOT NULL);
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  amount REAL NOT NULL, method TEXT DEFAULT 'cash', paid_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inventory_items(
  id INTEGER PRIMARY KEY, clinic_id INTEGER NOT NULL REFERENCES clinics(id),
  name TEXT NOT NULL, sku TEXT UNIQUE NOT NULL, unit TEXT DEFAULT 'piece',
  quantity REAL DEFAULT 0, reorder_level REAL DEFAULT 5,
  unit_cost REAL DEFAULT 0, expires_on TEXT);
CREATE TABLE IF NOT EXISTS stock_moves(
  id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES inventory_items(id),
  delta REAL NOT NULL, reason TEXT NOT NULL, moved_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reminders(
  id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
  kind TEXT NOT NULL, message TEXT NOT NULL, due_at TEXT NOT NULL,
  status TEXT DEFAULT 'pending', sent_at TEXT);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
  entity TEXT NOT NULL, entity_id INTEGER, detail TEXT DEFAULT '',
  created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_appt_doctor_time ON appointments(doctor_id, starts_at);
CREATE INDEX IF NOT EXISTS idx_queue_doctor_status ON queue_tickets(doctor_id, status);
CREATE INDEX IF NOT EXISTS idx_invoice_patient ON invoices(patient_id);
CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(status, due_at);
"""


def connect(path=":memory:"):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(conn):
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def audit(conn, actor, action, entity, entity_id=None, detail="", now=None):
    conn.execute(
        "INSERT INTO audit_log(actor,action,entity,entity_id,detail,created_at)"
        " VALUES(?,?,?,?,?,?)",
        (actor, action, entity, entity_id, detail,
         (now or datetime.now()).isoformat(timespec="seconds")))


def seed_demo(conn, now=None):
    """Insert clearly-labelled demo data so the UI/API can be explored."""
    now = now or datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    cur = conn.cursor()
    if cur.execute("SELECT COUNT(*) FROM clinics").fetchone()[0]:
        return {"seeded": False}
    clinics = [("عيادة النيل التخصصية (تجريبي)", "القاهرة"),
               ("عيادة الدلتا لطب الأسرة (تجريبي)", "المنصورة"),
               ("عيادة البحر الأحمر (تجريبي)", "الغردقة"),
               ("عيادة الصعيد الطبية (تجريبي)", "أسيوط")]
    clinic_ids = []
    for name, city in clinics:
        clinic_ids.append(cur.execute(
            "INSERT INTO clinics(name,city) VALUES(?,?)", (name, city)).lastrowid)
    doctors = []
    specs = [("د. سارة محمود", "باطنة"), ("د. عمر خالد", "أطفال"),
             ("د. منى عادل", "جلدية"), ("د. كريم سامي", "عظام"),
             ("د. هبة ناصر", "نساء وتوليد"), ("د. طارق وليد", "أسنان")]
    for i, (name, spec) in enumerate(specs):
        doctors.append(cur.execute(
            "INSERT INTO doctors(clinic_id,name,specialty,room,slot_minutes)"
            " VALUES(?,?,?,?,?)",
            (clinic_ids[i % len(clinic_ids)], name, spec, f"غرفة {i+1}", 20)).lastrowid)
    patients = []
    for i in range(1, 25):
        patients.append(cur.execute(
            "INSERT INTO patients(full_name,phone,birth_year,created_at)"
            " VALUES(?,?,?,?)",
            (f"مريض تجريبي {i}", f"010000000{i:02d}", 1960 + i,
             now.isoformat(timespec="seconds"))).lastrowid)
    for i, pid in enumerate(patients[:16]):
        start = now + timedelta(minutes=20 * (i % 8), hours=i // 8)
        cur.execute(
            "INSERT INTO appointments(patient_id,doctor_id,starts_at,ends_at,"
            "reason,status,created_at) VALUES(?,?,?,?,?,?,?)",
            (pid, doctors[i % len(doctors)], start.isoformat(timespec="minutes"),
             (start + timedelta(minutes=20)).isoformat(timespec="minutes"),
             "كشف متابعة (تجريبي)", "booked", now.isoformat(timespec="seconds")))
    items = [("قفازات طبية", "GLV-001", 420, 100), ("كمامات", "MSK-002", 180, 200),
             ("محاليل وريدية", "IV-003", 64, 20), ("سرنجات ٥ مل", "SYR-004", 900, 300),
             ("شاش معقم", "GAU-005", 35, 50), ("كحول مطهر", "ALC-006", 48, 12)]
    for name, sku, qty, reorder in items:
        cur.execute(
            "INSERT INTO inventory_items(clinic_id,name,sku,quantity,reorder_level)"
            " VALUES(?,?,?,?,?)", (clinic_ids[0], name, sku, qty, reorder))
    conn.commit()
    return {"seeded": True, "clinics": len(clinic_ids), "doctors": len(doctors),
            "patients": len(patients)}

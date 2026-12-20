"""Invoices, line items, partial payments, balances and receipts."""
from datetime import datetime

from .db import audit
from .i18n import format_money


class BillingError(Exception):
    pass


def _next_number(conn, now):
    count = conn.execute("SELECT COUNT(*) FROM invoices WHERE date(created_at)=?",
                         (now.date().isoformat(),)).fetchone()[0]
    return f"INV-{now:%Y%m%d}-{count + 1:04d}"


def create_invoice(conn, patient_id, clinic_id, items, discount=0.0,
                   tax_rate=0.0, actor="accountant", now=None):
    """items: list of dicts {description, qty, unit_price}."""
    now = now or datetime.now()
    if not items:
        raise BillingError("invoice needs at least one item")
    lines = []
    for item in items:
        qty, price = float(item["qty"]), float(item["unit_price"])
        if qty <= 0 or price < 0:
            raise BillingError("qty must be positive and price non-negative")
        lines.append((item["description"], qty, price, round(qty * price, 2)))
    subtotal = round(sum(line[3] for line in lines), 2)
    if discount < 0 or discount > subtotal:
        raise BillingError("discount must be between 0 and subtotal")
    taxable = subtotal - discount
    tax = round(taxable * tax_rate, 2)
    total = round(taxable + tax, 2)
    number = _next_number(conn, now)
    cur = conn.execute(
        "INSERT INTO invoices(number,patient_id,clinic_id,subtotal,discount,"
        "tax_rate,tax,total,status,created_at) VALUES(?,?,?,?,?,?,?,?,'open',?)",
        (number, patient_id, clinic_id, subtotal, discount, tax_rate, tax,
         total, now.isoformat(timespec="seconds")))
    invoice_id = cur.lastrowid
    conn.executemany(
        "INSERT INTO invoice_items(invoice_id,description,qty,unit_price,"
        "line_total) VALUES(?,?,?,?,?)",
        [(invoice_id, *line) for line in lines])
    audit(conn, actor, "create_invoice", "invoice", invoice_id, number, now=now)
    conn.commit()
    return invoice_id


def get_invoice(conn, invoice_id):
    row = conn.execute(
        "SELECT i.*,p.full_name patient_name,c.name clinic_name FROM invoices i"
        " JOIN patients p ON p.id=i.patient_id JOIN clinics c ON c.id=i.clinic_id"
        " WHERE i.id=?", (invoice_id,)).fetchone()
    if row is None:
        raise BillingError("invoice not found")
    invoice = dict(row)
    invoice["items"] = [dict(r) for r in conn.execute(
        "SELECT * FROM invoice_items WHERE invoice_id=?", (invoice_id,))]
    invoice["payments"] = [dict(r) for r in conn.execute(
        "SELECT * FROM payments WHERE invoice_id=? ORDER BY paid_at", (invoice_id,))]
    invoice["paid"] = round(sum(p["amount"] for p in invoice["payments"]), 2)
    invoice["balance"] = round(invoice["total"] - invoice["paid"], 2)
    return invoice


def record_payment(conn, invoice_id, amount, method="cash",
                   actor="accountant", now=None):
    now = now or datetime.now()
    invoice = get_invoice(conn, invoice_id)
    if invoice["status"] == "void":
        raise BillingError("cannot pay a void invoice")
    if amount <= 0:
        raise BillingError("payment amount must be positive")
    if amount > invoice["balance"] + 0.005:
        raise BillingError("payment exceeds outstanding balance")
    conn.execute("INSERT INTO payments(invoice_id,amount,method,paid_at)"
                 " VALUES(?,?,?,?)",
                 (invoice_id, amount, method, now.isoformat(timespec="seconds")))
    new_balance = round(invoice["balance"] - amount, 2)
    status = "paid" if new_balance == 0 else "partially_paid"
    conn.execute("UPDATE invoices SET status=? WHERE id=?", (status, invoice_id))
    audit(conn, actor, "payment", "invoice", invoice_id,
          f"{amount} {method}", now=now)
    conn.commit()
    return {"status": status, "balance": new_balance}


def void_invoice(conn, invoice_id, actor="accountant", now=None):
    invoice = get_invoice(conn, invoice_id)
    if invoice["paid"] > 0:
        raise BillingError("cannot void an invoice with payments")
    conn.execute("UPDATE invoices SET status='void' WHERE id=?", (invoice_id,))
    audit(conn, actor, "void_invoice", "invoice", invoice_id, now=now)
    conn.commit()


def patient_balance(conn, patient_id):
    rows = conn.execute(
        "SELECT total FROM invoices WHERE patient_id=? AND status!='void'",
        (patient_id,)).fetchall()
    paid = conn.execute(
        "SELECT COALESCE(SUM(p.amount),0) s FROM payments p"
        " JOIN invoices i ON i.id=p.invoice_id WHERE i.patient_id=?",
        (patient_id,)).fetchone()["s"]
    return round(sum(r["total"] for r in rows) - paid, 2)


def receipt_text(conn, invoice_id):
    inv = get_invoice(conn, invoice_id)
    lines = [f"فاتورة {inv['number']}", f"العيادة: {inv['clinic_name']}",
             f"المريض: {inv['patient_name']}", "-" * 32]
    for item in inv["items"]:
        lines.append(f"{item['description']} × {item['qty']:g} = "
                     f"{format_money(item['line_total'])}")
    lines += ["-" * 32, f"المجموع: {format_money(inv['subtotal'])}"]
    if inv["discount"]:
        lines.append(f"الخصم: {format_money(inv['discount'])}")
    if inv["tax"]:
        lines.append(f"الضريبة: {format_money(inv['tax'])}")
    lines += [f"الإجمالي: {format_money(inv['total'])}",
              f"المدفوع: {format_money(inv['paid'])}",
              f"المتبقي: {format_money(inv['balance'])}"]
    return "\n".join(lines)

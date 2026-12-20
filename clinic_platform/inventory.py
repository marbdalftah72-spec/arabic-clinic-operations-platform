"""Medical-supplies inventory: stock moves, low-stock and expiry alerts."""
from datetime import date, datetime, timedelta

from .db import audit


class InventoryError(Exception):
    pass


def add_item(conn, clinic_id, name, sku, quantity=0, reorder_level=5,
             unit="piece", unit_cost=0, expires_on=None):
    cur = conn.execute(
        "INSERT INTO inventory_items(clinic_id,name,sku,unit,quantity,"
        "reorder_level,unit_cost,expires_on) VALUES(?,?,?,?,?,?,?,?)",
        (clinic_id, name, sku, unit, quantity, reorder_level, unit_cost,
         expires_on))
    conn.commit()
    return cur.lastrowid


def adjust_stock(conn, item_id, delta, reason, actor="nurse", now=None):
    now = now or datetime.now()
    row = conn.execute("SELECT * FROM inventory_items WHERE id=?",
                       (item_id,)).fetchone()
    if row is None:
        raise InventoryError("item not found")
    new_qty = row["quantity"] + delta
    if new_qty < 0:
        raise InventoryError("stock cannot go negative")
    conn.execute("UPDATE inventory_items SET quantity=? WHERE id=?",
                 (new_qty, item_id))
    conn.execute("INSERT INTO stock_moves(item_id,delta,reason,moved_at)"
                 " VALUES(?,?,?,?)",
                 (item_id, delta, reason, now.isoformat(timespec="seconds")))
    audit(conn, actor, "stock_adjust", "inventory_item", item_id,
          f"{delta:+g} {reason}", now=now)
    conn.commit()
    return new_qty


def consume(conn, item_id, qty, reason="visit consumption", **kw):
    if qty <= 0:
        raise InventoryError("consume qty must be positive")
    return adjust_stock(conn, item_id, -qty, reason, **kw)


def restock(conn, item_id, qty, reason="supplier delivery", **kw):
    if qty <= 0:
        raise InventoryError("restock qty must be positive")
    return adjust_stock(conn, item_id, qty, reason, **kw)


def list_items(conn, clinic_id=None):
    sql = "SELECT * FROM inventory_items"
    params = []
    if clinic_id:
        sql += " WHERE clinic_id=?"
        params.append(clinic_id)
    sql += " ORDER BY name"
    return [dict(r) for r in conn.execute(sql, params)]


def low_stock(conn, clinic_id=None):
    return [i for i in list_items(conn, clinic_id)
            if i["quantity"] <= i["reorder_level"]]


def expiring_soon(conn, days=30, today=None):
    today = today or date.today()
    horizon = (today + timedelta(days=days)).isoformat()
    return [dict(r) for r in conn.execute(
        "SELECT * FROM inventory_items WHERE expires_on IS NOT NULL"
        " AND expires_on<=? ORDER BY expires_on", (horizon,))]


def stock_value(conn, clinic_id=None):
    return round(sum(i["quantity"] * i["unit_cost"]
                     for i in list_items(conn, clinic_id)), 2)


def move_history(conn, item_id):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM stock_moves WHERE item_id=? ORDER BY moved_at, id",
        (item_id,))]

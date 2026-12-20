"""Automated tests for the clinic platform (stdlib unittest)."""
import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clinic_platform import (analytics, api, appointments, auth, billing,
                             inventory, queueing, reminders)
from clinic_platform.db import connect, init_db, seed_demo
from clinic_platform.i18n import (format_date_ar, format_money, format_time,
                                  minutes_label, to_arabic_digits,
                                  to_western_digits)

DAY = date(2026, 12, 20)
NOW = datetime(2026, 12, 20, 9, 0)


class PlatformTest(unittest.TestCase):
    def setUp(self):
        self.conn = init_db(connect())
        seed_demo(self.conn, now=NOW)
        self.doctor = self.conn.execute(
            "SELECT id FROM doctors ORDER BY id LIMIT 1").fetchone()["id"]
        self.clinic = self.conn.execute(
            "SELECT id FROM clinics ORDER BY id LIMIT 1").fetchone()["id"]
        self.patient = appointments.add_patient(
            self.conn, "مريض اختبار", "01111111111", 1990, now=NOW)

    def tearDown(self):
        self.conn.close()

    # --- seed / i18n -----------------------------------------------------
    def test_seed_creates_four_clinics(self):
        n = self.conn.execute("SELECT COUNT(*) FROM clinics").fetchone()[0]
        self.assertEqual(n, 4)

    def test_seed_is_idempotent(self):
        self.assertFalse(seed_demo(self.conn, now=NOW)["seeded"])

    def test_arabic_digits(self):
        self.assertEqual(to_arabic_digits(2026), "٢٠٢٦")
        self.assertEqual(to_western_digits("٢٠٢٦"), "2026")

    def test_format_money(self):
        self.assertIn("ج.م", format_money(1500))
        self.assertIn("١", format_money(1500))

    def test_format_time_morning_and_evening(self):
        self.assertIn("صباحًا", format_time(datetime(2026, 1, 1, 9, 30)))
        self.assertIn("مساءً", format_time(datetime(2026, 1, 1, 18, 5)))

    def test_format_date_ar(self):
        self.assertIn("٢٠٢٦", format_date_ar(datetime(2026, 12, 20)))

    def test_minutes_label(self):
        self.assertIn("دقيقة", minutes_label(25))
        self.assertIn("ساعة", minutes_label(95))

    # --- auth ------------------------------------------------------------
    def test_create_and_login(self):
        auth.create_user(self.conn, "admin1", "password-123", "admin", "مدير")
        session = auth.login(self.conn, "admin1", "password-123", now=NOW)
        self.assertEqual(session["role"], "admin")
        user = auth.user_for_token(self.conn, session["token"], now=NOW)
        self.assertEqual(user["username"], "admin1")

    def test_login_wrong_password(self):
        auth.create_user(self.conn, "admin2", "password-123", "admin", "مدير")
        with self.assertRaises(auth.AuthError):
            auth.login(self.conn, "admin2", "wrong-password", now=NOW)

    def test_short_password_rejected(self):
        with self.assertRaises(auth.AuthError):
            auth.create_user(self.conn, "x", "short", "admin", "x")

    def test_unknown_role_rejected(self):
        with self.assertRaises(auth.AuthError):
            auth.create_user(self.conn, "x", "password-123", "superuser", "x")

    def test_role_permissions(self):
        self.assertTrue(auth.can("admin", "billing:manage"))
        self.assertTrue(auth.can("reception", "queue:manage"))
        self.assertFalse(auth.can("reception", "billing:manage"))
        self.assertTrue(auth.can("accountant", "inventory:read"))
        self.assertFalse(auth.can("nurse", "billing:manage"))

    def test_expired_session_rejected(self):
        auth.create_user(self.conn, "admin3", "password-123", "admin", "مدير")
        session = auth.login(self.conn, "admin3", "password-123", now=NOW,
                             ttl_hours=1)
        with self.assertRaises(auth.AuthError):
            auth.user_for_token(self.conn, session["token"],
                                now=NOW + timedelta(hours=2))

    def test_logout_invalidates(self):
        auth.create_user(self.conn, "admin4", "password-123", "admin", "مدير")
        session = auth.login(self.conn, "admin4", "password-123", now=NOW)
        auth.logout(self.conn, session["token"])
        with self.assertRaises(auth.AuthError):
            auth.user_for_token(self.conn, session["token"], now=NOW)

    # --- appointments ------------------------------------------------------
    def test_book_appointment(self):
        aid = appointments.book(self.conn, self.patient, self.doctor,
                                datetime(2026, 12, 21, 10, 0), now=NOW)
        self.assertGreater(aid, 0)

    def test_double_booking_same_doctor_rejected(self):
        when = datetime(2026, 12, 21, 10, 0)
        appointments.book(self.conn, self.patient, self.doctor, when, now=NOW)
        other = appointments.add_patient(self.conn, "آخر", "01222222222", now=NOW)
        with self.assertRaises(appointments.BookingError):
            appointments.book(self.conn, other, self.doctor,
                              when + timedelta(minutes=10), now=NOW)

    def test_booking_outside_hours_rejected(self):
        with self.assertRaises(appointments.BookingError):
            appointments.book(self.conn, self.patient, self.doctor,
                              datetime(2026, 12, 21, 7, 0), now=NOW)

    def test_adjacent_slots_allowed(self):
        appointments.book(self.conn, self.patient, self.doctor,
                          datetime(2026, 12, 21, 10, 0), now=NOW)
        other = appointments.add_patient(self.conn, "آخر", "01222222222", now=NOW)
        aid = appointments.book(self.conn, other, self.doctor,
                                datetime(2026, 12, 21, 10, 20), now=NOW)
        self.assertGreater(aid, 0)

    def test_schedule_slots(self):
        slots = appointments.doctor_schedule(self.conn, self.doctor, DAY)
        self.assertEqual(len(slots), 24)  # 09:00-17:00, 20-minute slots

    def test_cancel_frees_slot(self):
        when = datetime(2026, 12, 21, 11, 0)
        aid = appointments.book(self.conn, self.patient, self.doctor, when, now=NOW)
        appointments.set_status(self.conn, aid, "cancelled")
        other = appointments.add_patient(self.conn, "آخر", "01222222222", now=NOW)
        self.assertGreater(appointments.book(
            self.conn, other, self.doctor, when, now=NOW), 0)

    def test_reschedule(self):
        aid = appointments.book(self.conn, self.patient, self.doctor,
                                datetime(2026, 12, 21, 12, 0), now=NOW)
        appointments.reschedule(self.conn, aid, datetime(2026, 12, 21, 13, 0))
        row = self.conn.execute("SELECT starts_at FROM appointments WHERE id=?",
                                (aid,)).fetchone()
        self.assertIn("13:00", row["starts_at"])

    def test_invalid_status_rejected(self):
        aid = appointments.book(self.conn, self.patient, self.doctor,
                                datetime(2026, 12, 21, 14, 0), now=NOW)
        with self.assertRaises(appointments.BookingError):
            appointments.set_status(self.conn, aid, "flying")

    def test_patient_requires_phone(self):
        with self.assertRaises(appointments.BookingError):
            appointments.add_patient(self.conn, "بدون هاتف", "", now=NOW)

    # --- queue -------------------------------------------------------------
    def _check(self, phone, priority="normal", at=NOW):
        pid = appointments.add_patient(self.conn, f"مريض {phone}", phone, now=NOW)
        return queueing.check_in(self.conn, pid, self.doctor, priority, now=at)

    def test_check_in_code(self):
        ticket = self._check("01300000001")
        self.assertTrue(ticket["code"].startswith(f"D{self.doctor}-"))

    def test_duplicate_check_in_rejected(self):
        queueing.check_in(self.conn, self.patient, self.doctor, now=NOW)
        with self.assertRaises(queueing.QueueError):
            queueing.check_in(self.conn, self.patient, self.doctor, now=NOW)

    def test_urgent_first(self):
        self._check("01300000002", "normal", NOW)
        self._check("01300000003", "urgent", NOW + timedelta(minutes=5))
        queue = queueing.waiting_list(self.conn, self.doctor,
                                      NOW + timedelta(minutes=6))
        self.assertEqual(queue[0]["priority"], "urgent")

    def test_fairness_promotion_after_45_minutes(self):
        old_normal = self._check("01300000004", "normal", NOW)
        self._check("01300000005", "needs_help", NOW + timedelta(minutes=50))
        queue = queueing.waiting_list(self.conn, self.doctor,
                                      NOW + timedelta(minutes=51))
        self.assertEqual(queue[0]["id"], old_normal["id"])
        self.assertTrue(queue[0]["promoted_by_fairness"])

    def test_no_promotion_before_45_minutes(self):
        self._check("01300000006", "normal", NOW)
        self._check("01300000007", "needs_help", NOW + timedelta(minutes=10))
        queue = queueing.waiting_list(self.conn, self.doctor,
                                      NOW + timedelta(minutes=11))
        self.assertEqual(queue[0]["priority"], "needs_help")

    def test_call_next_and_complete_visit(self):
        ticket = self._check("01300000008")
        called = queueing.call_next(self.conn, self.doctor, now=NOW)
        self.assertEqual(called["id"], ticket["id"])
        queueing.start_visit(self.conn, ticket["id"], now=NOW)
        minutes = queueing.complete_visit(
            self.conn, ticket["id"], now=NOW + timedelta(minutes=15))
        self.assertEqual(minutes, 15.0)

    def test_call_next_empty_queue(self):
        self.assertIsNone(queueing.call_next(self.conn, self.doctor, now=NOW))

    def test_wait_estimate_uses_measured_average(self):
        for i in range(2):
            t = self._check(f"013000001{i}")
            queueing.call_next(self.conn, self.doctor, now=NOW)
            queueing.start_visit(self.conn, t["id"], now=NOW)
            queueing.complete_visit(self.conn, t["id"],
                                    now=NOW + timedelta(minutes=10))
        self._check("0130000015")
        last = self._check("0130000016")
        estimate = queueing.estimate_wait(self.conn, self.doctor, last["id"],
                                          now=NOW)
        self.assertEqual(estimate["people_ahead"], 1)
        self.assertEqual(estimate["estimated_minutes"], 10.0)
        self.assertEqual(estimate["based_on_completed_visits"], 2)

    def test_cancel_ticket(self):
        ticket = self._check("0130000020")
        queueing.cancel_ticket(self.conn, ticket["id"])
        self.assertEqual(queueing.waiting_list(self.conn, self.doctor, NOW), [])

    # --- billing -----------------------------------------------------------
    def _invoice(self, **kw):
        return billing.create_invoice(
            self.conn, self.patient, self.clinic,
            [{"description": "كشف", "qty": 1, "unit_price": 300},
             {"description": "تحليل", "qty": 2, "unit_price": 75}],
            now=NOW, **kw)

    def test_invoice_totals(self):
        inv = billing.get_invoice(self.conn, self._invoice())
        self.assertEqual(inv["subtotal"], 450)
        self.assertEqual(inv["total"], 450)
        self.assertEqual(inv["balance"], 450)

    def test_invoice_discount_and_tax(self):
        inv = billing.get_invoice(self.conn, self._invoice(discount=50,
                                                           tax_rate=0.14))
        self.assertEqual(inv["tax"], 56.0)
        self.assertEqual(inv["total"], 456.0)

    def test_partial_then_full_payment(self):
        iid = self._invoice()
        first = billing.record_payment(self.conn, iid, 200, now=NOW)
        self.assertEqual(first["status"], "partially_paid")
        self.assertEqual(first["balance"], 250)
        second = billing.record_payment(self.conn, iid, 250, now=NOW)
        self.assertEqual(second["status"], "paid")

    def test_overpayment_rejected(self):
        iid = self._invoice()
        with self.assertRaises(billing.BillingError):
            billing.record_payment(self.conn, iid, 9999, now=NOW)

    def test_void_invoice_without_payments(self):
        iid = self._invoice()
        billing.void_invoice(self.conn, iid)
        self.assertEqual(billing.get_invoice(self.conn, iid)["status"], "void")

    def test_void_paid_invoice_rejected(self):
        iid = self._invoice()
        billing.record_payment(self.conn, iid, 100, now=NOW)
        with self.assertRaises(billing.BillingError):
            billing.void_invoice(self.conn, iid)

    def test_patient_balance(self):
        self._invoice()
        iid = self._invoice()
        billing.record_payment(self.conn, iid, 450, now=NOW)
        self.assertEqual(billing.patient_balance(self.conn, self.patient), 450)

    def test_receipt_text_arabic(self):
        text = billing.receipt_text(self.conn, self._invoice())
        self.assertIn("فاتورة", text)
        self.assertIn("الإجمالي", text)

    def test_empty_invoice_rejected(self):
        with self.assertRaises(billing.BillingError):
            billing.create_invoice(self.conn, self.patient, self.clinic, [],
                                   now=NOW)

    # --- inventory -----------------------------------------------------------
    def test_low_stock_detected(self):
        names = [i["name"] for i in inventory.low_stock(self.conn)]
        self.assertIn("كمامات", names)  # 180 <= reorder 200 in demo seed

    def test_consume_and_restock(self):
        item = inventory.list_items(self.conn)[0]
        before = item["quantity"]
        inventory.consume(self.conn, item["id"], 10)
        inventory.restock(self.conn, item["id"], 25)
        after = [i for i in inventory.list_items(self.conn)
                 if i["id"] == item["id"]][0]["quantity"]
        self.assertEqual(after, before + 15)
        self.assertEqual(len(inventory.move_history(self.conn, item["id"])), 2)

    def test_stock_cannot_go_negative(self):
        item = inventory.list_items(self.conn)[0]
        with self.assertRaises(inventory.InventoryError):
            inventory.consume(self.conn, item["id"], 10 ** 9)

    def test_expiring_soon(self):
        inventory.add_item(self.conn, self.clinic, "دواء", "MED-999", 10,
                           expires_on=(DAY + timedelta(days=5)).isoformat())
        found = inventory.expiring_soon(self.conn, days=30, today=DAY)
        self.assertTrue(any(i["sku"] == "MED-999" for i in found))

    # --- reminders -----------------------------------------------------------
    def test_schedule_and_due(self):
        rid = reminders.schedule(self.conn, self.patient, "follow_up",
                                 NOW - timedelta(hours=1), now=NOW)
        due = reminders.due_reminders(self.conn, now=NOW)
        self.assertTrue(any(r["id"] == rid for r in due))
        reminders.mark_sent(self.conn, rid, now=NOW)
        self.assertFalse(any(r["id"] == rid
                             for r in reminders.due_reminders(self.conn, now=NOW)))

    def test_follow_up_default_message(self):
        rid = reminders.schedule_follow_up(self.conn, self.patient, days=7,
                                           now=NOW)
        row = self.conn.execute("SELECT message FROM reminders WHERE id=?",
                                (rid,)).fetchone()
        self.assertIn("المتابعة", row["message"])

    def test_unknown_template_rejected(self):
        with self.assertRaises(reminders.ReminderError):
            reminders.render_template("nope")

    # --- analytics -----------------------------------------------------------
    def test_daily_summary(self):
        summary = analytics.daily_summary(self.conn, DAY)
        self.assertGreater(summary["appointments"], 0)
        self.assertIn("no_show_rate", summary)

    def test_doctor_utilization(self):
        rows = analytics.doctor_utilization(self.conn, DAY)
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(0 <= r["utilization"] <= 1 for r in rows))

    def test_dashboard_shape(self):
        dash = analytics.dashboard(self.conn, DAY)
        for key in ("waiting_now", "low_stock_items", "pending_reminders",
                    "doctors"):
            self.assertIn(key, dash)

    def test_outstanding_balances(self):
        self._invoice()
        rows = analytics.outstanding_balances(self.conn)
        self.assertTrue(any(r["balance"] == 450 for r in rows))

    # --- API -------------------------------------------------------------------
    def _admin_headers(self):
        auth.create_user(self.conn, "apiadmin", "password-123", "admin", "مدير")
        status, session = api.dispatch(
            self.conn, "POST", "/api/login",
            {"username": "apiadmin", "password": "password-123"})
        self.assertEqual(status, 200)
        return {"authorization": f"Bearer {session['token']}"}

    def test_api_health(self):
        status, payload = api.dispatch(self.conn, "GET", "/api/health")
        self.assertEqual((status, payload["status"]), (200, "ok"))

    def test_api_requires_token(self):
        with self.assertRaises(api.ApiError) as ctx:
            api.dispatch(self.conn, "GET", "/api/clinics")
        self.assertEqual(ctx.exception.status, 401)

    def test_api_clinics_and_dashboard(self):
        headers = self._admin_headers()
        status, clinics = api.dispatch(self.conn, "GET", "/api/clinics",
                                       headers=headers)
        self.assertEqual((status, len(clinics)), (200, 4))
        status, dash = api.dispatch(self.conn, "GET",
                                    "/api/analytics/dashboard", headers=headers)
        self.assertEqual(status, 200)
        self.assertIn("appointments", dash)

    def test_api_forbidden_for_reception_billing(self):
        auth.create_user(self.conn, "rec1", "password-123", "reception", "استقبال")
        _, session = api.dispatch(self.conn, "POST", "/api/login",
                                  {"username": "rec1", "password": "password-123"})
        headers = {"authorization": f"Bearer {session['token']}"}
        with self.assertRaises(api.ApiError) as ctx:
            api.dispatch(self.conn, "POST", "/api/invoices",
                         {"patient_id": self.patient, "clinic_id": self.clinic,
                          "items": [{"description": "كشف", "qty": 1,
                                     "unit_price": 100}]}, headers=headers)
        self.assertEqual(ctx.exception.status, 403)

    def test_api_book_and_check_in_flow(self):
        headers = self._admin_headers()
        status, created = api.dispatch(
            self.conn, "POST", "/api/appointments",
            {"patient_id": self.patient, "doctor_id": self.doctor,
             "starts_at": "2026-12-21T09:00"}, headers=headers)
        self.assertEqual(status, 201)
        status, ticket = api.dispatch(
            self.conn, "POST", "/api/queue/check-in",
            {"patient_id": self.patient, "doctor_id": self.doctor,
             "appointment_id": created["id"]}, headers=headers)
        self.assertEqual(status, 201)
        self.assertIn("code", ticket)

    def test_api_unknown_route_404(self):
        with self.assertRaises(api.ApiError) as ctx:
            api.dispatch(self.conn, "GET", "/api/nope")
        self.assertEqual(ctx.exception.status, 404)


if __name__ == "__main__":
    unittest.main()

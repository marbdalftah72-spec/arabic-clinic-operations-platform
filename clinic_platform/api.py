"""REST-style JSON API layer (framework-free) + stdlib HTTP server.

dispatch() is transport-independent so it can be unit-tested directly;
serve() wraps it in http.server for real use.
"""
import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from . import analytics, appointments, auth, billing, inventory, queueing, reminders

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _require_user(conn, headers, permission=None):
    token = (headers or {}).get("authorization", "").removeprefix("Bearer ").strip()
    if not token:
        raise ApiError(401, "missing bearer token")
    try:
        user = auth.user_for_token(conn, token)
    except auth.AuthError as exc:
        raise ApiError(401, str(exc))
    if permission:
        try:
            auth.require(user["role"], permission)
        except auth.AuthError as exc:
            raise ApiError(403, str(exc))
    return user


def dispatch(conn, method, path, body=None, headers=None, query=None):
    body = body or {}
    query = query or {}
    try:
        if method == "GET" and path == "/api/health":
            return 200, {"status": "ok", "service": "clinic-platform"}
        if method == "POST" and path == "/api/login":
            return 200, auth.login(conn, body["username"], body["password"])
        if method == "GET" and path == "/api/clinics":
            _require_user(conn, headers)
            return 200, [dict(r) for r in conn.execute(
                "SELECT * FROM clinics ORDER BY id")]
        if method == "GET" and path == "/api/doctors":
            _require_user(conn, headers)
            return 200, [dict(r) for r in conn.execute(
                "SELECT * FROM doctors WHERE active=1 ORDER BY id")]
        if method == "POST" and path == "/api/patients":
            user = _require_user(conn, headers, "patients:manage")
            pid = appointments.add_patient(
                conn, body["full_name"], body["phone"], body.get("birth_year"),
                body.get("notes", ""))
            return 201, {"id": pid, "created_by": user["username"]}
        if method == "GET" and path == "/api/appointments":
            _require_user(conn, headers, "appointments:read")
            return 200, appointments.list_day(
                conn, query.get("day", ""), query.get("doctor_id"))
        if method == "POST" and path == "/api/appointments":
            user = _require_user(conn, headers, "appointments:manage")
            aid = appointments.book(
                conn, body["patient_id"], body["doctor_id"], body["starts_at"],
                body.get("minutes"), body.get("reason", ""), actor=user["username"])
            return 201, {"id": aid}
        match = re.fullmatch(r"/api/queue/(\d+)", path)
        if method == "GET" and match:
            _require_user(conn, headers, "queue:read")
            return 200, queueing.waiting_list(conn, int(match.group(1)))
        if method == "POST" and path == "/api/queue/check-in":
            user = _require_user(conn, headers, "queue:manage")
            return 201, queueing.check_in(
                conn, body["patient_id"], body["doctor_id"],
                body.get("priority", "normal"), body.get("appointment_id"),
                actor=user["username"])
        match = re.fullmatch(r"/api/queue/(\d+)/call-next", path)
        if method == "POST" and match:
            user = _require_user(conn, headers, "queue:manage")
            ticket = queueing.call_next(conn, int(match.group(1)),
                                        actor=user["username"])
            return 200, ticket or {"called": None}
        if method == "POST" and path == "/api/invoices":
            user = _require_user(conn, headers, "billing:manage")
            iid = billing.create_invoice(
                conn, body["patient_id"], body["clinic_id"], body["items"],
                body.get("discount", 0), body.get("tax_rate", 0),
                actor=user["username"])
            return 201, billing.get_invoice(conn, iid)
        match = re.fullmatch(r"/api/invoices/(\d+)/pay", path)
        if method == "POST" and match:
            user = _require_user(conn, headers, "billing:manage")
            return 200, billing.record_payment(
                conn, int(match.group(1)), body["amount"],
                body.get("method", "cash"), actor=user["username"])
        if method == "GET" and path == "/api/inventory":
            _require_user(conn, headers, "inventory:read")
            return 200, inventory.list_items(conn, query.get("clinic_id"))
        if method == "GET" and path == "/api/inventory/low-stock":
            _require_user(conn, headers, "inventory:read")
            return 200, inventory.low_stock(conn, query.get("clinic_id"))
        if method == "GET" and path == "/api/reminders/due":
            _require_user(conn, headers, "reminders:manage")
            return 200, reminders.due_reminders(conn)
        if method == "GET" and path == "/api/analytics/dashboard":
            _require_user(conn, headers, "analytics:read")
            return 200, analytics.dashboard(conn, query.get("day"))
        raise ApiError(404, f"no route for {method} {path}")
    except ApiError:
        raise
    except (KeyError, ValueError) as exc:
        raise ApiError(400, f"bad request: {exc}")
    except Exception as exc:  # domain errors -> 422
        raise ApiError(422, str(exc))


def make_handler(conn):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status, payload, content_type="application/json"):
            data = payload if isinstance(payload, bytes) else \
                json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _handle(self, method):
            from urllib.parse import parse_qs, urlparse
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                return self._send(200, (WEB_DIR / "index.html").read_bytes(),
                                  "text/html")
            if parsed.path == "/styles.css":
                return self._send(200, (WEB_DIR / "styles.css").read_bytes(),
                                  "text/css")
            if parsed.path == "/app.js":
                return self._send(200, (WEB_DIR / "app.js").read_bytes(),
                                  "text/javascript")
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}") if length else {}
            query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            headers = {k.lower(): v for k, v in self.headers.items()}
            try:
                status, payload = dispatch(conn, method, parsed.path, body,
                                           headers, query)
                self._send(status, payload)
            except ApiError as exc:
                self._send(exc.status, {"error": str(exc)})

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

    return Handler


def serve(conn, host="127.0.0.1", port=8765):
    server = HTTPServer((host, port), make_handler(conn))
    print(f"Clinic platform on http://{host}:{port}")
    server.serve_forever()

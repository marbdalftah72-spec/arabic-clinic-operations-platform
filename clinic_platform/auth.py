"""Role-based access control with PBKDF2 password hashing and sessions."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

ROLES = ("admin", "doctor", "reception", "accountant", "nurse")
PERMISSIONS = {
    "admin": {"*"},
    "doctor": {"appointments:read", "queue:manage", "patients:read",
               "reminders:create", "analytics:read"},
    "reception": {"appointments:manage", "queue:manage", "patients:manage",
                  "reminders:manage"},
    "accountant": {"billing:manage", "analytics:read", "inventory:read"},
    "nurse": {"queue:read", "patients:read", "inventory:manage",
              "reminders:manage"},
}


class AuthError(Exception):
    pass


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
    return digest.hex(), salt


def create_user(conn, username, password, role, display_name):
    if role not in ROLES:
        raise AuthError(f"unknown role: {role}")
    if len(password) < 8:
        raise AuthError("password must be at least 8 characters")
    digest, salt = hash_password(password)
    cur = conn.execute(
        "INSERT INTO users(username,password_hash,salt,role,display_name)"
        " VALUES(?,?,?,?,?)", (username, digest, salt, role, display_name))
    conn.commit()
    return cur.lastrowid


def can(role, permission):
    granted = PERMISSIONS.get(role, set())
    if "*" in granted or permission in granted:
        return True
    resource = permission.split(":")[0]
    return f"{resource}:manage" in granted and permission.endswith(":read")


def require(role, permission):
    if not can(role, permission):
        raise AuthError(f"role {role} lacks permission {permission}")


def login(conn, username, password, now=None, ttl_hours=12):
    now = now or datetime.now()
    row = conn.execute("SELECT * FROM users WHERE username=? AND active=1",
                       (username,)).fetchone()
    if row is None:
        raise AuthError("invalid credentials")
    digest, _ = hash_password(password, row["salt"])
    if not hmac.compare_digest(digest, row["password_hash"]):
        raise AuthError("invalid credentials")
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions(token,user_id,created_at,expires_at)"
                 " VALUES(?,?,?,?)",
                 (token, row["id"], now.isoformat(timespec="seconds"),
                  (now + timedelta(hours=ttl_hours)).isoformat(timespec="seconds")))
    conn.commit()
    return {"token": token, "user_id": row["id"], "role": row["role"],
            "display_name": row["display_name"]}


def user_for_token(conn, token, now=None):
    now = now or datetime.now()
    row = conn.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id"
        " WHERE s.token=? AND s.expires_at>? AND u.active=1",
        (token, now.isoformat(timespec="seconds"))).fetchone()
    if row is None:
        raise AuthError("invalid or expired session")
    return dict(row)


def logout(conn, token):
    conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    conn.commit()

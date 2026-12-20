#!/usr/bin/env python3
"""Run the clinic platform locally with labelled demo data.

Usage: python3 run.py [port]
Demo login (created only for local demo): admin / demo-admin-123
"""
import sys

from clinic_platform import api, auth
from clinic_platform.db import connect, init_db, seed_demo


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    conn = init_db(connect("clinic_platform.db"))
    seed_demo(conn)
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        auth.create_user(conn, "admin", "demo-admin-123", "admin", "مدير النظام")
        auth.create_user(conn, "reception", "demo-reception-123", "reception",
                         "موظف الاستقبال")
    api.serve(conn, port=port)


if __name__ == "__main__":
    main()

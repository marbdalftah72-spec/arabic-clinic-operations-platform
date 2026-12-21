# Arabic RTL Multi-Clinic Operations Platform

منصة إدارة عيادات متعددة بالعربية (RTL) — built from scratch in Python
standard library only: no external dependencies, SQLite persistence, a
REST-style JSON API, and an Arabic RTL web UI.

## What it does

- **Appointments** — booking with doctor *and* room conflict detection,
  working-hours rules, per-doctor slot schedules, cancel / reschedule /
  no-show lifecycle.
- **Live queue with fairness** — urgent / needs-help / normal priority
  tiers, plus a fairness rule: any normal ticket waiting 45+ minutes is
  promoted ahead of later needs-help tickets, so nobody waits forever.
  Wait estimates use the *measured* average visit length from completed
  visits. Calling the next patient is transactional; duplicate active
  tickets are rejected.
- **Billing** — invoices with line items, discount and tax, partial
  payments, outstanding balances, void rules, Arabic receipt text with
  Eastern Arabic numerals.
- **Inventory** — stock moves with an audit trail, low-stock alerts,
  expiry tracking, stock valuation; stock can never go negative.
- **Reminders** — follow-up scheduling, a due-reminders queue, and Arabic
  message templates (appointment, follow-up, lab results, payment,
  vaccination).
- **Analytics** — daily summary, no-show rate, doctor utilization,
  revenue by clinic, outstanding balances, wait statistics by priority.
- **Access control** — five roles (admin, doctor, reception, accountant,
  nurse) with a permission matrix, PBKDF2 password hashing, and expiring
  bearer-token sessions.
- **Audit log** — bookings, queue events, payments, and stock changes are
  recorded with actor and timestamp.

## Run it

```bash
python3 run.py            # http://127.0.0.1:8765
```

The first run seeds clearly-labelled **demo data** (4 clinics, 6 doctors,
24 demo patients) and two demo logins for local exploration only:
`admin / demo-admin-123` and `reception / demo-reception-123`.
Change or remove them before any real use. Demo data is not real patient
data.

## Tests

```bash
python3 -m unittest discover -s tests
# Ran 58 tests — OK
```

58 automated tests cover appointments, queue fairness, billing, auth,
inventory, reminders, analytics, Arabic formatting, and the API layer —
against real SQLite, with no mocks of the domain logic.

## Layout

```
clinic_platform/   db, auth, appointments, queueing, billing,
                   inventory, reminders, analytics, api, i18n
web/               Arabic RTL UI (HTML/CSS/JS, no build step)
tests/             58 unittest tests
run.py             local server entry point
make_images.py     regenerates the project images
```

## Honest scope

This is a complete, working operations core. It is not a certified medical
records system: no e-prescribing, no insurance claims, no HL7/FHIR, and
reminders are queued in-app rather than sent over SMS/WhatsApp. Those are
the natural next layers on top of this core.


## 🖼️ Project Snapshot

<p align="center"><img src="https://capsule-render.vercel.app/api?type=waving&color=0:11998e,100:38ef7d&height=160&section=header&text=Arabic%20Clinic%20Operations&fontSize=36&fontColor=ffffff&animation=fadeIn" alt="Arabic Clinic Operations cover" width="100%"/></p>

<p align="center"><a href="https://github.com/marbdalftah72-spec/arabic-clinic-operations-platform"><img src="https://github-readme-stats.vercel.app/api/pin/?username=marbdalftah72-spec&repo=arabic-clinic-operations-platform&theme=tokyonight&hide_border=true" alt="Arabic Clinic Operations card"/></a></p>

<p align="center"><a href="https://marbdalftah72-spec.github.io/portfolio/">🌐 Portfolio</a> · <a href="https://github.com/marbdalftah72-spec">GitHub Profile</a></p>

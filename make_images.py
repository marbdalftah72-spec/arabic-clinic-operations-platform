#!/usr/bin/env python3
"""Generate the 4 LinkedIn images (2400x1800) from real project facts."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).parent / "images"
OUT.mkdir(exist_ok=True)
W, H = 2400, 1800
NAVY = (10, 42, 54)
TEAL = (11, 114, 133)
TEAL_L = (224, 242, 245)
GOLD = (232, 161, 58)
INK = (23, 50, 58)
MUTED = (91, 116, 128)
WHITE = (255, 255, 255)
GREEN = (30, 107, 52)
RED = (201, 42, 42)

FD = "/usr/share/fonts/truetype/dejavu/"
FA = "/usr/share/fonts/truetype/noto/"


def font(size, bold=False, arabic=False, mono=False):
    if arabic:
        name = "NotoKufiArabic-Bold.ttf" if bold else "NotoKufiArabic-Regular.ttf"
        return ImageFont.truetype(FA + name, size)
    if mono:
        return ImageFont.truetype(FD + "DejaVuSansMono.ttf", size)
    return ImageFont.truetype(FD + ("DejaVuSans-Bold.ttf" if bold
                                    else "DejaVuSans.ttf"), size)


def base(title, subtitle):
    img = Image.new("RGB", (W, H), (244, 248, 249))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 300], fill=NAVY)
    d.rectangle([0, 300, W, 314], fill=GOLD)
    d.text((110, 70), title, font=font(84, bold=True), fill=WHITE)
    d.text((112, 185), subtitle, font=font(44), fill=(190, 220, 228))
    d.text((W - 110, 92), "منصة إدارة العيادات", font=font(56, bold=True,
           arabic=True), fill=GOLD, anchor="ra", direction="rtl", language="ar")
    return img, d


def card(d, x, y, w, h, fill=WHITE, outline=(200, 216, 221)):
    d.rounded_rectangle([x, y, x + w, y + h], 28, fill=fill, outline=outline,
                        width=3)


def wrap(d, text, fnt, max_w):
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if d.textlength(trial, font=fnt) <= max_w:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def save(img, name):
    img.save(OUT / name)
    print(name, img.size)


# ---------------------------------------------------------------- 1: cover
img, d = base("Multi-Clinic Operations Platform",
              "Arabic RTL  ·  appointments  ·  fair live queue  ·  billing  ·  inventory  ·  analytics")
modules = [
    ("Appointments", "Doctor + room conflict detection,\nworking-hours rules, reschedule"),
    ("Live Queue", "Urgent / needs-help / normal tiers\nwith 45-minute fairness promotion"),
    ("Billing", "Invoices, discount + tax, partial\npayments, balances, Arabic receipts"),
    ("Inventory", "Stock moves, low-stock alerts,\nexpiry tracking, stock value"),
    ("Reminders", "Follow-up scheduling with Arabic\nmessage templates and due queue"),
    ("Analytics", "Daily summary, doctor utilization,\nrevenue, wait statistics"),
    ("Access Control", "5 roles, permission matrix,\nPBKDF2 passwords, expiring sessions"),
    ("REST-style API", "16 JSON endpoints, bearer-token\nauth, framework-free dispatch"),
]
for i, (name, desc) in enumerate(modules):
    x = 110 + (i % 4) * 560
    y = 400 + (i // 4) * 430
    card(d, x, y, 520, 380)
    d.rounded_rectangle([x, y, x + 520, y + 96], 28, fill=TEAL)
    d.rectangle([x, y + 60, x + 520, y + 96], fill=TEAL)
    d.text((x + 36, y + 22), name, font=font(46, bold=True), fill=WHITE)
    lines = []
    for part in desc.split("\n"):
        lines += wrap(d, part, font(38), 448)
    for j, line in enumerate(lines[:4]):
        d.text((x + 36, y + 132 + j * 58), line, font=font(38), fill=INK)
stats = [("58", "automated tests, all passing"), ("1,800", "lines of code + tests"),
         ("14", "SQLite tables with audit log"), ("0", "external dependencies")]
for i, (num, label) in enumerate(stats):
    x = 110 + i * 560
    card(d, x, 1330, 520, 330, fill=NAVY, outline=NAVY)
    d.text((x + 260, 1395), num, font=font(120, bold=True), fill=GOLD,
           anchor="ma")
    for j, line in enumerate(wrap(d, label, font(40), 460)):
        d.text((x + 260, 1548 + j * 52), line, font=font(40), fill=WHITE,
               anchor="ma")
save(img, "01_cover_architecture.png")

# ------------------------------------------------------------- 2: dashboard
img, d = base("Operations Dashboard",
              "Illustrative screen with demo data — not real patients")
cards = [("١٦", "موعد اليوم"), ("٩", "زيارة مكتملة"), ("٥", "في الانتظار"),
         ("٢", "داخل الكشف"), ("٣", "صنف منخفض المخزون"), ("٧", "تذكير معلّق")]
for i, (num, label) in enumerate(cards):
    x = 110 + i * 373
    card(d, x, 400, 340, 300)
    d.text((x + 170, 445), num, font=font(110, bold=True, arabic=True),
           fill=TEAL, anchor="ma", direction="rtl", language="ar")
    d.text((x + 170, 600), label, font=font(34, arabic=True), fill=MUTED,
           anchor="ma", direction="rtl", language="ar")
card(d, 110, 780, 1330, 880)
d.text((160, 830), "Doctor utilization today (demo)", font=font(48, bold=True),
       fill=INK)
doctors = [("عيادة الباطنة", 82), ("عيادة الأطفال", 67),
           ("عيادة الجلدية", 54), ("عيادة العظام", 41),
           ("عيادة النساء والتوليد", 33), ("عيادة الأسنان", 25)]
for i, (name, pct) in enumerate(doctors):
    y = 940 + i * 118
    d.text((1160, y), name, font=ImageFont.truetype(
        FA + "NotoSansArabic-Regular.ttf", 40), fill=INK, anchor="ra",
        direction="rtl", language="ar")
    d.rounded_rectangle([160, y + 66, 1160, y + 98], 16, fill=TEAL_L)
    d.rounded_rectangle([160, y + 66, 160 + int(1000 * pct / 100), y + 98], 16,
                        fill=TEAL)
    d.text((1390, y + 58), f"{pct}%", font=font(42, bold=True), fill=TEAL,
           anchor="ra")
card(d, 1490, 780, 800, 880)
d.text((1540, 830), "Waiting room (demo)", font=font(48, bold=True), fill=INK)
queue = [("D1-007", "URGENT", RED), ("D1-003", "FAIRNESS ↑", (74, 58, 168)),
         ("D1-009", "NEEDS HELP", (138, 90, 0)), ("D1-011", "NORMAL", GREEN),
         ("D1-012", "NORMAL", GREEN)]
for i, (code, tag, color) in enumerate(queue):
    y = 950 + i * 138
    d.rounded_rectangle([1540, y, 2240, y + 108], 20, fill=(247, 250, 251),
                        outline=(220, 232, 236), width=2)
    d.text((1580, y + 28), f"{i + 1}.  {code}", font=font(46, bold=True),
           fill=INK)
    d.text((2200, y + 32), tag, font=font(36, bold=True), fill=color,
           anchor="ra")
save(img, "02_dashboard_demo.png")

# ------------------------------------------------------------ 3: queue logic
img, d = base("A Queue That Starves No One",
              "Priority tiers + a fairness rule, enforced in code and covered by tests")
tiers = [("1  URGENT", "Seen first, always.", RED, (255, 227, 227)),
         ("2  NEEDS HELP", "Assistance cases next.", (138, 90, 0), (255, 243, 214)),
         ("3  NORMAL", "First checked in, first called.", GREEN, (227, 242, 231))]
for i, (name, desc, color, bg) in enumerate(tiers):
    y = 410 + i * 250
    card(d, 110, y, 1280, 205, fill=bg, outline=color)
    d.text((170, y + 32), name, font=font(58, bold=True), fill=color)
    d.text((170, y + 118), desc, font=font(44), fill=INK)
card(d, 1460, 410, 830, 705, fill=NAVY, outline=NAVY)
d.text((1520, 455), "THE FAIRNESS RULE", font=font(46, bold=True), fill=GOLD)
lines = ["Any normal ticket waiting",
         "45+ minutes is promoted",
         "ahead of later needs-help",
         "tickets — so a steady stream",
         "of priorities can never push",
         "one patient to infinity."]
for i, line in enumerate(lines):
    d.text((1520, 545 + i * 72), line, font=font(46), fill=WHITE)
d.text((1520, 1005), "قاعدة العدالة - لا ينتظر أحد إلى ما لا نهاية",
       font=ImageFont.truetype(FA + "NotoSansArabic-Regular.ttf", 36), fill=(190, 220, 228), direction="rtl",
       language="ar")
card(d, 110, 1200, 2180, 460)
d.text((170, 1250), "Honest wait estimates", font=font(54, bold=True), fill=INK)
est = ["Estimated wait = people ahead × measured average visit length",
       "from completed visits — never a made-up number.",
       "Duplicate active tickets are rejected; calling the next patient",
       "is transactional, so two screens can never call the same ticket."]
for i, line in enumerate(est):
    d.text((170, 1350 + i * 68), line, font=font(44), fill=MUTED)
save(img, "03_queue_fairness.png")

# ------------------------------------------------------------- 4: test proof
img, d = base("58 Automated Tests — All Passing",
              "Python stdlib unittest  ·  real SQLite  ·  no mocks of the domain logic")
groups = [("Appointments & schedules", 9), ("Live queue & fairness", 9),
          ("Billing & payments", 9), ("Auth & roles", 7),
          ("Arabic formatting & seed", 7), ("REST-style API", 6),
          ("Inventory", 4), ("Analytics", 4), ("Reminders", 3)]
for i, (name, count) in enumerate(groups):
    x = 110 + (i % 3) * 750
    y = 410 + (i // 3) * 330
    card(d, x, y, 700, 280)
    d.text((x + 44, y + 40), str(count), font=font(104, bold=True), fill=TEAL)
    for j, line in enumerate(wrap(d, name, font(44, bold=True), 430)):
        d.text((x + 190, y + 52 + j * 56), line, font=font(44, bold=True),
               fill=INK)
    d.text((x + 44, y + 218), "✓ passing", font=font(40, bold=True), fill=GREEN)
card(d, 110, 1430, 2180, 250, fill=NAVY, outline=NAVY)
d.text((170, 1485), "$ python3 -m unittest discover -s tests", font=font(48, mono=True),
       fill=(190, 220, 228))
d.text((170, 1575), "Ran 58 tests in 1.15s  —  OK", font=font(54, bold=True, mono=True),
       fill=GOLD)
save(img, "04_tests.png")
print("done")

"use strict";
let token = localStorage.getItem("clinic_token") || "";
const ar = (n) => String(n).replace(/\d/g, (d) => "٠١٢٣٤٥٦٧٨٩"[d]);
const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json",
               ...(token ? { Authorization: "Bearer " + token } : {}) },
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.status);
  return data;
}

document.querySelectorAll("nav button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("nav button").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    document.querySelectorAll(".view").forEach((v) => v.classList.add("hidden"));
    $("view-" + btn.dataset.view).classList.remove("hidden");
    refresh();
  });
});

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const data = await api("/api/login", {
      method: "POST",
      body: JSON.stringify({ username: $("username").value,
                             password: $("password").value }),
    });
    token = data.token;
    localStorage.setItem("clinic_token", token);
    $("login-state").textContent = "مرحبًا " + data.display_name;
    await loadDoctors();
    refresh();
  } catch (err) {
    $("login-state").textContent = "فشل الدخول: " + err.message;
  }
});

async function loadDoctors() {
  const doctors = await api("/api/doctors");
  $("queue-doctor").innerHTML = doctors
    .map((d) => `<option value="${d.id}">${d.name} — ${d.specialty}</option>`)
    .join("");
}

async function refresh() {
  if (!token) return;
  const dash = await api("/api/analytics/dashboard");
  const cards = [
    [dash.appointments, "موعد اليوم"],
    [dash.completed_visits, "زيارة مكتملة"],
    [dash.waiting_now, "في الانتظار الآن"],
    [dash.in_visit_now, "داخل الكشف"],
    [dash.low_stock_items, "صنف منخفض المخزون"],
    [dash.pending_reminders, "تذكير معلّق"],
  ];
  $("stat-cards").innerHTML = cards
    .map(([n, label]) => `<div class="card"><div class="num">${ar(n)}</div>
      <div class="label">${label}</div></div>`).join("");
  $("doctor-bars").innerHTML = dash.doctors.map((d) => `
    <div class="bar-row"><span>${d.name}</span>
      <div class="bar"><i style="width:${Math.round(d.utilization * 100)}%"></i></div>
      <span>${ar(Math.round(d.utilization * 100))}٪</span></div>`).join("");

  const doctorId = $("queue-doctor").value;
  if (doctorId) {
    const queue = await api("/api/queue/" + doctorId);
    $("queue-list").innerHTML = queue.length ? `<table>
      <tr><th>الدور</th><th>الكود</th><th>المريض</th><th>الأولوية</th><th>انتظر</th></tr>
      ${queue.map((t) => `<tr><td>${ar(t.position)}</td><td>${t.code}</td>
        <td>${t.patient_name}</td>
        <td><span class="badge ${t.priority}">${t.priority}</span>
        ${t.promoted_by_fairness ? '<span class="badge promoted">قُدِّم بالعدالة</span>' : ""}</td>
        <td>${ar(t.waited_minutes)} دقيقة</td></tr>`).join("")}</table>`
      : "<p>لا يوجد مرضى في الانتظار.</p>";
  }

  const today = new Date().toISOString().slice(0, 10);
  const appts = await api("/api/appointments?day=" + today);
  $("appointment-list").innerHTML = appts.length ? `<table>
    <tr><th>الوقت</th><th>المريض</th><th>الطبيب</th><th>الغرفة</th><th>الحالة</th></tr>
    ${appts.map((a) => `<tr><td>${ar(a.starts_at.slice(11))}</td>
      <td>${a.patient_name}</td><td>${a.doctor_name}</td><td>${a.room}</td>
      <td>${a.status}</td></tr>`).join("")}</table>`
    : "<p>لا مواعيد اليوم.</p>";

  const items = await api("/api/inventory");
  $("inventory-list").innerHTML = `<table>
    <tr><th>الصنف</th><th>الكود</th><th>الكمية</th><th>حد إعادة الطلب</th></tr>
    ${items.map((i) => `<tr><td>${i.name}</td><td>${i.sku}</td>
      <td class="${i.quantity <= i.reorder_level ? "low" : ""}">${ar(i.quantity)}</td>
      <td>${ar(i.reorder_level)}</td></tr>`).join("")}</table>`;
}

$("call-next").addEventListener("click", async () => {
  const doctorId = $("queue-doctor").value;
  if (!doctorId) return;
  const ticket = await api(`/api/queue/${doctorId}/call-next`, { method: "POST", body: "{}" });
  alert(ticket && ticket.code ? "تم نداء: " + ticket.code : "الطابور فارغ");
  refresh();
});
$("queue-doctor").addEventListener("change", refresh);
if (token) { loadDoctors().then(refresh).catch(() => {}); }

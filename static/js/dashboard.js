/* UTDI Academic Assistant — Dashboard logic (vanilla JS, tanpa dependency eksternal) */
(() => {
  "use strict";

  const API_BASE = "/api/v1";
  const TZ = "Asia/Jakarta";

  const state = {
    view: "overview",
    summary: null,
    overviewDeadlines: [],
    deadlines: [],
    deadlinesTotal: 0,
    deadlinesRequestId: 0,
    courses: [],
    submissions: [],
    notifications: { horizon: 7, includeOverdue: true, total: 0, items: [], timezone: TZ },
    syncHistory: [],
    logs: [],
    monitoringSummary: null,
    detail: null,
    currentAssignmentId: null,
    analysisNotice: null,
    reportType: "daily",
    report: null,
    auth: null,
    theme: "light",
    lastFocus: null,
    refreshing: false,
  };

  const VIEWS = {
    overview: {
      eyebrow: "Dashboard",
      title: "Ringkasan Akademik",
      subtitle: "Pantau tugas, deadline, dan aktivitas E-Learning dari satu tempat.",
    },
    deadlines: {
      eyebrow: "Deadline Intelligence",
      title: "Deadline & Tugas",
      subtitle: "Daftar tugas terurut berdasarkan deadline, lengkap dengan urgensi, analisis instruksi, checklist, dan workflow pengumpulan.",
    },
    reports: {
      eyebrow: "Notification & Report",
      title: "Laporan & Notifikasi",
      subtitle: "Preview notifikasi deadline, kirim ke kanal konsol, dan lihat laporan akademik harian/mingguan.",
    },
    sync: {
      eyebrow: "Academic Monitor",
      title: "Sinkronisasi & Log",
      subtitle: "Kelola sesi E-Learning, jalankan sync read-only, dan pantau riwayat serta log aktivitas.",
    },
  };

  const URGENCY = {
    overdue: { label: "Terlambat", cls: "badge-danger" },
    due_today: { label: "Hari ini", cls: "badge-orange" },
    due_soon: { label: "Segera", cls: "badge-warn" },
    upcoming: { label: "Akan datang", cls: "badge-info" },
    later: { label: "Nanti", cls: "badge-slate" },
    no_deadline: { label: "Tanpa deadline", cls: "badge-muted" },
    completed: { label: "Selesai", cls: "badge-success" },
  };

  const ASSIGNMENT_STATUS = {
    not_started: { label: "Belum mulai", cls: "badge-muted" },
    in_progress: { label: "Sedang dikerjakan", cls: "badge-info" },
    completed: { label: "Selesai", cls: "badge-success" },
    overdue: { label: "Terlambat", cls: "badge-danger" },
  };

  const SYNC_STATUS = {
    completed: { label: "Selesai", cls: "badge-success" },
    failed: { label: "Gagal", cls: "badge-danger" },
    running: { label: "Berjalan", cls: "badge-warn" },
  };

  const SUBMISSION_STATUS = {
    not_submitted: { label: "Belum dikumpulkan", cls: "badge-muted" },
    submitted: { label: "Terkirim", cls: "badge-info" },
    verified: { label: "Terverifikasi", cls: "badge-success" },
    failed: { label: "Gagal", cls: "badge-danger" },
  };

  const VERIFICATION_STATUS = {
    unverified: { label: "Belum diverifikasi", cls: "badge-slate" },
    pending_approval: { label: "Menunggu persetujuan", cls: "badge-warn" },
    approved: { label: "Disetujui", cls: "badge-success" },
    rejected: { label: "Ditolak", cls: "badge-danger" },
    verified: { label: "Terverifikasi", cls: "badge-success" },
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[ch]));
  }

  function icon(name, extra = "") {
    return `<svg class="icon ${extra}" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
  }

  function urgencyMeta(value) {
    return URGENCY[value] || { label: value || "—", cls: "badge-muted" };
  }

  function assignmentStatusMeta(value) {
    return ASSIGNMENT_STATUS[value] || { label: value || "—", cls: "badge-muted" };
  }

  function syncStatusMeta(value) {
    return SYNC_STATUS[value] || { label: value || "—", cls: "badge-muted" };
  }

  function submissionStatusMeta(value) {
    return SUBMISSION_STATUS[value] || { label: value || "—", cls: "badge-muted" };
  }

  function verificationStatusMeta(value) {
    return VERIFICATION_STATUS[value] || { label: value || "—", cls: "badge-muted" };
  }

  function badge(meta) {
    return `<span class="badge ${meta.cls}">${esc(meta.label)}</span>`;
  }

  // ============ Date & time helpers ============
  function parseDate(value) {
    if (!value) return null;
    if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
    const text = String(value).trim();
    const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(text);
    const date = new Date(hasZone ? text : `${text}Z`);
    return Number.isNaN(date.getTime()) ? null : date;
  }

  const dateTimeFormatter = new Intl.DateTimeFormat("id-ID", {
    timeZone: TZ,
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });

  const timeFormatter = new Intl.DateTimeFormat("id-ID", {
    timeZone: TZ,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });

  function fmtDateTime(value) {
    const date = parseDate(value);
    if (!date) return "—";
    return `${dateTimeFormatter.format(date).replace(/\./g, ":")} WIB`;
  }

  function fmtTime(value) {
    const date = parseDate(value);
    if (!date) return "—";
    return timeFormatter.format(date).replace(/\./g, ":");
  }

  function formatHours(hours) {
    if (hours === null || hours === undefined || Number.isNaN(Number(hours))) {
      return "Tanpa deadline";
    }
    const numeric = Number(hours);
    const absolute = Math.abs(numeric);
    let text;
    if (absolute < 1) text = `${Math.max(1, Math.round(absolute * 60))} menit`;
    else if (absolute < 48) text = `${Math.round(absolute)} jam`;
    else text = `${(absolute / 24).toFixed(1)} hari`;
    return numeric < 0 ? `Terlambat ${text}` : `Sisa ${text}`;
  }

  // ============ API & feedback ============
  async function api(path, options = {}) {
    const { method = "GET", body, timeout = 30000 } = options;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    try {
      const response = await fetch(`${API_BASE}${path}`, {
        method,
        headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
        body: body !== undefined ? JSON.stringify(body) : undefined,
        signal: controller.signal,
      });
      const text = await response.text();
      let data = null;
      if (text) {
        try { data = JSON.parse(text); } catch { data = text; }
      }
      if (!response.ok) {
        let detail = `HTTP ${response.status}`;
        if (data && typeof data === "object" && data.detail !== undefined) {
          if (Array.isArray(data.detail)) {
            detail = data.detail
              .map((item) => (item && typeof item === "object" ? (item.msg || JSON.stringify(item)) : String(item)))
              .join("; ");
          } else {
            detail = String(data.detail);
          }
        }
        const error = new Error(detail);
        error.status = response.status;
        throw error;
      }
      return data;
    } catch (error) {
      if (error && error.name === "AbortError") {
        throw new Error("Permintaan time-out.");
      }
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }

  function toast(message, type = "info") {
    const container = $("#toast-container");
    if (!container) return;
    const item = document.createElement("div");
    item.className = `toast toast-${type}`;
    item.textContent = String(message);
    item.addEventListener("click", () => item.remove());
    container.appendChild(item);
    setTimeout(() => item.remove(), 5000);
  }

  function showGlobalAlert(message, type = "danger") {
    const alert = $("#global-alert");
    alert.className = `alert alert-${type}`;
    alert.textContent = message;
  }

  function clearGlobalAlert() {
    const alert = $("#global-alert");
    alert.className = "alert hidden";
    alert.textContent = "";
  }

  function setLoading(active) {
    $("#loading-bar").classList.toggle("hidden", !active);
    const refreshButton = $("#refresh-btn");
    if (refreshButton) refreshButton.disabled = active;
  }

  function setApiStatus(ok) {
    const pill = $("#api-status");
    pill.className = `status-pill ${ok ? "ok" : "bad"}`;
    pill.innerHTML = `<span class="dot"></span>${ok ? "API terhubung" : "API tidak terjangkau"}`;
  }

  function updateLastUpdated() {
    const target = $("#last-updated");
    if (target) target.textContent = `Diperbarui ${fmtTime(new Date())} WIB`;
  }

  // ============ Theme ============
  function applyTheme(theme) {
    const resolved = theme === "dark" ? "dark" : "light";
    state.theme = resolved;
    document.documentElement.dataset.theme = resolved;
    const label = $("#theme-label");
    if (label) label.textContent = resolved === "dark" ? "Mode terang" : "Mode gelap";
    const use = $("#theme-toggle use");
    if (use) use.setAttribute("href", resolved === "dark" ? "#i-sun" : "#i-moon");
  }

  function initTheme() {
    let saved = null;
    try { saved = localStorage.getItem("utdi-theme"); } catch { /* ignore */ }
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    applyTheme(saved || (prefersDark ? "dark" : "light"));
  }

  function toggleTheme() {
    const next = state.theme === "dark" ? "light" : "dark";
    applyTheme(next);
    try { localStorage.setItem("utdi-theme", next); } catch { /* ignore */ }
  }

  // ============ Routing / views ============
  function switchView(name, updateHash = true) {
    const target = VIEWS[name] ? name : "overview";
    state.view = target;
    $$(".nav-item").forEach((button) => {
      const active = button.dataset.view === target;
      button.classList.toggle("active", active);
      button.setAttribute("aria-current", active ? "page" : "false");
    });
    $$("[data-view-panel]").forEach((panel) => {
      panel.classList.toggle("hidden", panel.dataset.viewPanel !== target);
    });
    const meta = VIEWS[target];
    $("#page-eyebrow").textContent = meta.eyebrow;
    $("#page-title").textContent = meta.title;
    $("#page-subtitle").textContent = meta.subtitle;
    if (updateHash) {
      try { history.replaceState(null, "", `#${target}`); } catch { /* ignore */ }
    }

    if (target === "overview") renderOverview();
    if (target === "deadlines") renderDeadlinesTable();
    if (target === "reports") {
      renderNotificationsList();
      if (!state.report) loadReport(state.reportType, false);
      else renderReport();
    }
    if (target === "sync") {
      renderSyncHistory();
      renderLogs();
      renderAuthStatus();
      loadAuthStatus(false);
    }
  }

  // ============ Loading all data ============
  function getNotifParams() {
    const horizonInput = $("#notif-horizon");
    const overdueInput = $("#notif-overdue");
    let horizon = Number(horizonInput ? horizonInput.value : 7);
    if (!Number.isFinite(horizon) || horizon < 1 || horizon > 365) horizon = 7;
    const includeOverdue = overdueInput ? overdueInput.checked : true;
    return { horizon: Math.round(horizon), includeOverdue };
  }

  async function refreshAll(showToast = false) {
    if (state.refreshing) return;
    state.refreshing = true;
    setLoading(true);
    clearGlobalAlert();
    const { horizon, includeOverdue } = getNotifParams();
    const notificationQuery = `horizon_days=${horizon}&include_overdue=${includeOverdue ? "true" : "false"}`;

    const results = await Promise.allSettled([
      api("/intelligence/summary"),
      api("/intelligence/deadlines?limit=6"),
      api("/courses?limit=200"),
      api(`/notifications/deadlines?${notificationQuery}`),
      api("/submissions?limit=500"),
      api("/monitoring/history?limit=20"),
      api("/logs?limit=50"),
      api("/monitoring/summary"),
    ]);

    const errors = [];
    const settle = (index, label, apply) => {
      const result = results[index];
      if (result.status === "fulfilled") {
        apply(result.value);
      } else {
        errors.push(`${label}: ${result.reason && result.reason.message ? result.reason.message : "gagal"}`);
      }
    };

    settle(0, "ringkasan", (value) => { state.summary = value; });
    settle(1, "deadline", (value) => { state.overviewDeadlines = value.items || []; });
    settle(2, "kursus", (value) => { state.courses = Array.isArray(value) ? value : []; });
    settle(3, "notifikasi", (value) => {
      state.notifications = {
        horizon,
        includeOverdue,
        total: value.total || 0,
        items: value.notifications || [],
        timezone: value.timezone || TZ,
      };
    });
    settle(4, "submission", (value) => { state.submissions = Array.isArray(value) ? value : []; });
    settle(5, "riwayat sync", (value) => { state.syncHistory = Array.isArray(value) ? value : []; });
    settle(6, "log", (value) => { state.logs = Array.isArray(value) ? value : []; });
    settle(7, "monitoring", (value) => { state.monitoringSummary = value; });

    const anySuccess = results.some((result) => result.status === "fulfilled");
    setApiStatus(anySuccess);
    if (errors.length) {
      showGlobalAlert(`Sebagian data gagal dimuat — ${errors.slice(0, 3).join(" · ")}`);
    }

    populateCourseFilter();
    renderOverview();
    renderSyncHistory();
    renderLogs();
    renderNotificationsList();
    updateNavBadges();
    await loadDeadlines({ silent: true });
    renderDeadlinesTable();

    if (state.report) {
      await loadReport(state.reportType, false);
    }

    updateLastUpdated();
    setLoading(false);
    state.refreshing = false;
    loadAuthStatus(false);
    if (showToast) toast("Data berhasil dimuat ulang.", "success");
  }

  // ============ Course filter ============
  function populateCourseFilter() {
    const select = $("#filter-course");
    if (!select) return;
    const previous = select.value;
    const courses = [...state.courses].sort((a, b) => String(a.course_code).localeCompare(String(b.course_code)));
    select.innerHTML = `<option value="">Semua mata kuliah</option>` + courses.map((course) =>
      `<option value="${course.id}">${esc(course.course_code)} — ${esc(course.course_name)}</option>`
    ).join("");
    if (previous && courses.some((course) => String(course.id) === previous)) {
      select.value = previous;
    }
  }

  async function loadDeadlines({ silent = false } = {}) {
    const requestId = ++state.deadlinesRequestId;
    const courseId = $("#filter-course") ? $("#filter-course").value : "";
    const limit = $("#filter-limit") ? $("#filter-limit").value : "50";
    const includeCompleted = $("#filter-completed") ? $("#filter-completed").checked : false;
    const params = new URLSearchParams({
      limit,
      include_completed: includeCompleted ? "true" : "false",
    });
    if (courseId) params.set("course_id", courseId);

    const meta = $("#deadlines-meta");
    if (meta && !silent) meta.textContent = "Memuat daftar tugas…";
    try {
      const data = await api(`/intelligence/deadlines?${params.toString()}`);
      if (requestId !== state.deadlinesRequestId) return;
      state.deadlines = data.items || [];
      state.deadlinesTotal = data.total || 0;
      renderDeadlinesTable();
    } catch (error) {
      if (requestId !== state.deadlinesRequestId) return;
      const wrap = $("#deadlines-table-wrap");
      if (wrap) wrap.innerHTML = `<p class="empty">Gagal memuat daftar tugas: ${esc(error.message)}</p>`;
      if (meta) meta.textContent = "Gagal memuat data.";
      if (!silent) toast(`Gagal memuat deadline: ${error.message}`, "error");
    }
  }

  function updateNavBadges() {
    const badgeEl = $("#nav-deadline-count");
    if (!badgeEl) return;
    const active = state.summary ? Number(state.summary.active_assignments || 0) : 0;
    badgeEl.hidden = active <= 0;
    badgeEl.textContent = String(active);
    badgeEl.title = `${active} tugas aktif`;
  }

  // ============ Overview ============
  function renderOverview() {
    renderSummaryCards();
    renderNextDeadline();
    renderOverviewDeadlines();
    renderOverviewNotifications();
    renderOverviewCourses();
    renderOverviewSync();
  }

  function renderSummaryCards() {
    const container = $("#summary-cards");
    const summary = state.summary;
    if (!summary) {
      container.innerHTML = `<p class="empty" style="grid-column:1/-1">Ringkasan belum tersedia.</p>`;
      return;
    }
    const cards = [
      {
        label: "Total tugas",
        value: summary.total_assignments,
        note: `${summary.active_assignments} aktif · ${summary.completed_assignments} selesai`,
        icon: "book",
        tone: "primary",
      },
      {
        label: "Tugas aktif",
        value: summary.active_assignments,
        note: `${summary.due_within_7d} jatuh tempo ≤7 hari`,
        icon: "clock",
        tone: "primary",
      },
      {
        label: "Terlambat",
        value: summary.overdue,
        note: "Perlu perhatian segera",
        icon: "alert",
        tone: "danger",
      },
      {
        label: "Hari ini",
        value: summary.due_today,
        note: "Deadline hari ini (WIB)",
        icon: "calendar",
        tone: "warn",
      },
      {
        label: "Segera",
        value: summary.due_soon,
        note: "≤ 3 hari lagi",
        icon: "bell",
        tone: "info",
      },
      {
        label: "Selesai",
        value: summary.completed_assignments,
        note: `dari ${summary.total_assignments} tugas`,
        icon: "check",
        tone: "success",
      },
    ];
    container.innerHTML = cards.map((card) => `
      <article class="stat-card tone-${card.tone}">
        <div class="stat-icon">${icon(card.icon)}</div>
        <div>
          <p class="stat-label">${esc(card.label)}</p>
          <p class="stat-value">${esc(card.value)}</p>
          <p class="stat-note">${esc(card.note)}</p>
        </div>
      </article>
    `).join("");
  }

  function renderNextDeadline() {
    const container = $("#next-deadline-body");
    const urgencyEl = $("#next-deadline-urgency");
    const summary = state.summary;
    if (!summary) {
      urgencyEl.className = "badge badge-muted";
      urgencyEl.textContent = "—";
      container.innerHTML = `<p class="empty">Memuat ringkasan…</p>`;
      return;
    }
    const next = summary.next_deadline;
    if (!next) {
      urgencyEl.className = "badge badge-muted";
      urgencyEl.textContent = "Aman";
      container.innerHTML = `<p class="empty">Tidak ada deadline aktif yang akan datang. Semua tugas aktif tidak memiliki deadline atau sudah lewat.</p>`;
      return;
    }
    const urgency = urgencyMeta(next.urgency);
    urgencyEl.className = `badge ${urgency.cls}`;
    urgencyEl.textContent = urgency.label;
    container.innerHTML = `
      <h3 class="next-card-title">${esc(next.title)}</h3>
      <p class="next-card-course">${esc(next.course_code)} · ${esc(next.course_name)}</p>
      <div class="next-card-meta">
        <span class="meta-chip">${icon("calendar", "icon-sm")}${esc(fmtDateTime(next.deadline))}</span>
        <span class="meta-chip">${icon("clock", "icon-sm")}${esc(formatHours(next.hours_remaining))}</span>
        <span class="meta-chip">Saran prioritas: ${esc(next.suggested_priority || "-")}</span>
      </div>
      <div class="next-card-actions">
        <button class="btn btn-light btn-sm" type="button" data-open-assignment="${next.assignment_id}">Buka detail ${icon("chevr", "icon-sm")}</button>
        <button class="btn btn-ghost btn-sm" type="button" data-goto="deadlines">Semua deadline</button>
      </div>
    `;
  }

  function renderOverviewDeadlines() {
    const container = $("#overview-deadlines");
    const items = state.overviewDeadlines || [];
    if (!items.length) {
      container.innerHTML = `<p class="empty">Tidak ada tugas aktif dengan deadline terdekat.</p>`;
      return;
    }
    container.innerHTML = items.slice(0, 6).map((item) => {
      const urgency = urgencyMeta(item.urgency);
      return `
        <button class="list-item" type="button" data-open-assignment="${item.assignment_id}">
          <span class="list-main">
            <span class="list-title">${esc(item.title)}</span>
            <span class="list-meta"><span>${esc(item.course_code)}</span><span>·</span><span>${esc(item.course_name)}</span></span>
          </span>
          <span class="list-side">
            <span class="badge ${urgency.cls}">${esc(urgency.label)}</span>
            <span class="list-time">${esc(fmtDateTime(item.deadline))}</span>
          </span>
        </button>
      `;
    }).join("");
  }

  function renderOverviewNotifications() {
    const container = $("#overview-notifications");
    const items = (state.notifications.items || []).slice(0, 5);
    if (!items.length) {
      container.innerHTML = `<p class="empty">Tidak ada notifikasi deadline dalam horizon ini.</p>`;
      return;
    }
    container.innerHTML = items.map((item) => {
      const urgency = urgencyMeta(item.urgency);
      return `
        <button class="list-item" type="button" data-open-assignment="${item.assignment_id}">
          <span class="list-main">
            <span class="list-title">${esc(item.title)}</span>
            <span class="list-meta"><span>${esc(item.course_code)}</span><span>·</span><span>${esc(fmtDateTime(item.deadline))}</span></span>
          </span>
          <span class="list-side"><span class="badge ${urgency.cls}">${esc(urgency.label)}</span></span>
        </button>
      `;
    }).join("");
  }

  function renderOverviewCourses() {
    const container = $("#overview-courses");
    const countEl = $("#overview-course-count");
    const courses = [...state.courses].sort((a, b) => String(a.course_code).localeCompare(String(b.course_code)));
    if (!courses.length) {
      countEl.textContent = "";
      container.innerHTML = `<p class="empty">Belum ada data mata kuliah. Jalankan sinkronisasi terlebih dahulu.</p>`;
      return;
    }
    countEl.textContent = `${courses.length} mata kuliah`;
    const visible = courses.slice(0, 8);
    container.innerHTML = visible.map((course) => `
      <div class="course-row">
        <span class="course-code">${esc(course.course_code)}</span>
        <span class="course-name" title="${esc(course.course_name)}">${esc(course.course_name)}</span>
      </div>
    `).join("") + (courses.length > visible.length
      ? `<p class="course-more">+${courses.length - visible.length} mata kuliah lainnya — lihat lewat filter di halaman Deadline &amp; Tugas.</p>`
      : "");
  }

  function renderOverviewSync() {
    const container = $("#overview-sync");
    const ms = state.monitoringSummary;
    const last = state.syncHistory[0];
    const summaryGrid = ms ? `
      <div class="sync-summary-grid">
        <div class="mini-stat"><strong>${esc(ms.total_courses)}</strong><span>Kursus</span></div>
        <div class="mini-stat"><strong>${esc(ms.total_assignments)}</strong><span>Tugas</span></div>
        <div class="mini-stat"><strong>${esc(ms.total_submissions)}</strong><span>Submission</span></div>
      </div>
    ` : "";
    if (!last) {
      container.innerHTML = `<div class="sync-summary">${summaryGrid}<p class="empty">Belum ada riwayat sinkronisasi. Buka menu Sinkronisasi untuk memulai.</p></div>`;
      return;
    }
    const status = syncStatusMeta(last.status);
    container.innerHTML = `
      <div class="sync-summary">
        ${summaryGrid}
        <div class="sync-last">
          <div>
            <strong>Sync terakhir #${esc(last.id)}</strong>
            <div class="muted small">${esc(last.sync_type)} · ${esc(fmtDateTime(last.completed_at || last.started_at))} · ${esc(last.records_processed)} record</div>
          </div>
          ${badge(status)}
        </div>
      </div>
    `;
  }

  // ============ Deadlines table ============
  function renderDeadlinesTable() {
    const wrap = $("#deadlines-table-wrap");
    const meta = $("#deadlines-meta");
    if (!wrap) return;
    const searchInput = $("#filter-search");
    const urgencyInput = $("#filter-urgency");
    const search = searchInput ? searchInput.value.trim().toLowerCase() : "";
    const urgencyFilter = urgencyInput ? urgencyInput.value : "";

    const items = (state.deadlines || []).filter((item) => {
      if (urgencyFilter && item.urgency !== urgencyFilter) return false;
      if (!search) return true;
      const haystack = `${item.title || ""} ${item.course_code || ""} ${item.course_name || ""}`.toLowerCase();
      return haystack.includes(search);
    });

    if (meta) {
      const loaded = (state.deadlines || []).length;
      const total = state.deadlinesTotal || loaded;
      const suffix = total > loaded ? ` · batas tampil ${loaded}` : "";
      meta.textContent = `Menampilkan ${items.length} dari ${loaded} tugas dimuat (total ${total} sesuai filter${suffix})`;
    }

    if (!items.length) {
      const hasLoaded = (state.deadlines || []).length > 0;
      wrap.innerHTML = `<p class="empty">${hasLoaded ? "Tidak ada tugas yang cocok dengan filter pencarian/urgensi." : "Tidak ada tugas untuk filter ini."}</p>`;
      return;
    }

    const rows = items.map((item) => {
      const urgency = urgencyMeta(item.urgency);
      const status = assignmentStatusMeta(item.status);
      return `
        <tr>
          <td>
            <div class="cell-title">${esc(item.title)}</div>
            <div class="cell-sub">${esc(item.course_code)} · ${esc(item.course_name)}</div>
          </td>
          <td>
            <div class="cell-time">${esc(fmtDateTime(item.deadline))}</div>
            <div class="cell-sub">${esc(formatHours(item.hours_remaining))}</div>
          </td>
          <td>${badge(urgency)}</td>
          <td>${badge(status)}</td>
          <td>
            <div class="cell-title" style="font-size:.8rem">${esc(item.suggested_priority || "-")}</div>
            <div class="cell-sub">prioritas Anda: ${esc(item.priority || "normal")}</div>
          </td>
          <td class="col-actions">
            <button class="btn btn-secondary btn-sm" type="button" data-open-assignment="${item.assignment_id}">Detail ${icon("chevr", "icon-sm")}</button>
          </td>
        </tr>
      `;
    }).join("");

    wrap.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Tugas</th>
            <th>Deadline (WIB)</th>
            <th>Urgensi</th>
            <th>Status</th>
            <th>Saran prioritas</th>
            <th></th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    `;
  }

  // ============ Notifications & reports ============
  function renderNotificationsList() {
    const container = $("#notifications-list");
    const meta = $("#notif-meta");
    if (!container) return;
    const data = state.notifications;
    if (meta) {
      meta.textContent = `${data.total || 0} notifikasi · horizon ${data.horizon || 7} hari · ${data.timezone || TZ}`;
    }
    const items = data.items || [];
    if (!items.length) {
      container.innerHTML = `<p class="empty">Tidak ada deadline aktif dalam horizon ini.</p>`;
      renderOverviewNotifications();
      return;
    }
    container.innerHTML = items.map((item) => {
      const urgency = urgencyMeta(item.urgency);
      return `
        <button class="list-item" type="button" data-open-assignment="${item.assignment_id}">
          <span class="list-main">
            <span class="list-title">${esc(item.title)}</span>
            <span class="list-meta"><span>${esc(item.course_code)}</span><span>·</span><span>${esc(fmtDateTime(item.deadline))}</span></span>
            <span class="notification-text">${esc(item.message)}</span>
          </span>
          <span class="list-side"><span class="badge ${urgency.cls}">${esc(urgency.label)}</span></span>
        </button>
      `;
    }).join("");
    renderOverviewNotifications();
  }

  async function loadNotificationsPreview(horizon, includeOverdue, showToast = false) {
    const list = $("#notifications-list");
    if (list) list.innerHTML = `<p class="empty">Memuat preview notifikasi…</p>`;
    try {
      const data = await api(`/notifications/deadlines?horizon_days=${horizon}&include_overdue=${includeOverdue ? "true" : "false"}`);
      state.notifications = {
        horizon,
        includeOverdue,
        total: data.total || 0,
        items: data.notifications || [],
        timezone: data.timezone || TZ,
      };
      renderNotificationsList();
      if (showToast) toast(`Preview dimuat: ${state.notifications.total} notifikasi.`, "success");
    } catch (error) {
      if (list) list.innerHTML = `<p class="empty">Gagal memuat preview: ${esc(error.message)}</p>`;
      if (showToast) toast(`Gagal memuat notifikasi: ${error.message}`, "error");
    }
  }

  async function dispatchNotifications() {
    const button = $("#dispatch-btn");
    const resultEl = $("#dispatch-result");
    const { horizon, includeOverdue } = getNotifParams();
    const dryRun = $("#dispatch-dry-run") ? $("#dispatch-dry-run").checked : true;
    const original = button.textContent;
    button.disabled = true;
    button.textContent = dryRun ? "Menyiapkan preview…" : "Mengirim…";
    try {
      const response = await api("/notifications/dispatch", {
        method: "POST",
        body: { horizon_days: horizon, include_overdue: includeOverdue, dry_run: dryRun },
        timeout: 60000,
      });
      const message = response.dry_run
        ? `Dry-run selesai: ${response.total} notifikasi dalam preview, tidak ada yang dikirim/dicatat.`
        : `Terkirim ${response.dispatched_count} notifikasi ke kanal konsol (total ${response.total}).`;
      resultEl.textContent = message;
      resultEl.className = "hint";
      toast(message, "success");
      if (!response.dry_run) await loadLogs();
    } catch (error) {
      const message = `Gagal mengirim notifikasi: ${error.message}`;
      resultEl.textContent = message;
      resultEl.className = "hint";
      toast(message, "error");
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
  }

  async function loadReport(type, showToast = true) {
    state.reportType = type;
    $$("#report-tabs [data-report]").forEach((button) => {
      button.classList.toggle("active", button.dataset.report === type);
      button.setAttribute("aria-selected", button.dataset.report === type ? "true" : "false");
    });
    const meta = $("#report-meta");
    const pre = $("#report-text");
    if (meta) meta.textContent = "Memuat laporan…";
    if (pre) pre.textContent = "Memuat laporan…";
    try {
      const data = await api(`/reports/${type}`);
      if (state.reportType !== type) return;
      state.report = data;
      renderReport();
    } catch (error) {
      state.report = null;
      if (pre) pre.textContent = `Gagal memuat laporan: ${error.message}`;
      if (meta) meta.textContent = "Laporan tidak tersedia.";
      if (showToast) toast(`Gagal memuat laporan: ${error.message}`, "error");
    }
  }

  function renderReport() {
    const report = state.report;
    if (!report) return;
    const meta = $("#report-meta");
    const pre = $("#report-text");
    const typeLabel = report.report_type === "weekly" ? "Mingguan" : "Harian";
    if (meta) {
      meta.textContent = `Laporan ${typeLabel} · periode ${fmtDateTime(report.period_start)} s/d ${fmtDateTime(report.period_end)} · ${report.items.length} tugas terkait`;
    }
    if (pre) pre.textContent = report.text;
  }

  async function copyReport() {
    if (!state.report || !state.report.text) {
      toast("Belum ada laporan untuk disalin.", "warning");
      return;
    }
    try {
      await navigator.clipboard.writeText(state.report.text);
      toast("Laporan disalin ke clipboard.", "success");
    } catch {
      toast("Gagal menyalin laporan ke clipboard.", "error");
    }
  }

  // ============ Sync / auth / logs ============
  function renderSyncHistory() {
    const wrap = $("#sync-history-wrap");
    if (!wrap) return;
    const history = state.syncHistory || [];
    if (!history.length) {
      wrap.innerHTML = `<p class="empty">Belum ada riwayat sinkronisasi.</p>`;
      return;
    }
    wrap.innerHTML = `
      <table class="data-table table-mini">
        <thead>
          <tr><th>ID</th><th>Tipe</th><th>Mulai (WIB)</th><th>Selesai (WIB)</th><th>Status</th><th>Records</th></tr>
        </thead>
        <tbody>
          ${history.map((item) => {
            const status = syncStatusMeta(item.status);
            return `
              <tr>
                <td><strong>#${esc(item.id)}</strong></td>
                <td>${esc(item.sync_type)}</td>
                <td class="cell-muted">${esc(fmtDateTime(item.started_at))}</td>
                <td class="cell-muted">${esc(fmtDateTime(item.completed_at))}</td>
                <td>
                  ${badge(status)}
                  ${item.error_message ? `<div class="cell-sub cell-desc">${esc(item.error_message)}</div>` : ""}
                </td>
                <td>${esc(item.records_processed)}</td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    `;
  }

  function renderLogs() {
    const wrap = $("#logs-wrap");
    if (!wrap) return;
    const logs = state.logs || [];
    if (!logs.length) {
      wrap.innerHTML = `<p class="empty">Belum ada log aktivitas.</p>`;
      return;
    }
    wrap.innerHTML = `
      <table class="data-table table-mini">
        <thead>
          <tr><th>Waktu (WIB)</th><th>Modul</th><th>Aksi</th><th>Deskripsi</th><th>Status</th></tr>
        </thead>
        <tbody>
          ${logs.map((log) => {
            const isError = String(log.status || "").toLowerCase() === "failed" || String(log.status || "").toLowerCase() === "error";
            const statusCls = isError ? "badge-danger" : "badge-success";
            return `
              <tr>
                <td class="cell-muted" style="white-space:nowrap">${esc(fmtDateTime(log.timestamp))}</td>
                <td>${esc(log.module)}</td>
                <td>${esc(log.action)}</td>
                <td class="cell-desc">${esc(log.description || "—")}</td>
                <td><span class="badge ${statusCls}">${esc(log.status || "-")}</span></td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    `;
  }

  async function loadLogs() {
    try {
      const logs = await api("/logs?limit=50");
      state.logs = Array.isArray(logs) ? logs : [];
      renderLogs();
    } catch (error) {
      toast(`Gagal memuat log: ${error.message}`, "error");
    }
  }

  function authMeta(auth) {
    if (!auth) return { tone: "muted", label: "Belum dicek", cls: "badge-muted" };
    const status = auth.status || "unknown";
    if (status === "authenticated") return { tone: "ok", label: "Tersambung", cls: "badge-success" };
    if (status === "waiting_for_manual_login" || status === "browser_ready") {
      return { tone: "warn", label: "Menunggu login", cls: "badge-warn" };
    }
    if (status === "session_expired") return { tone: "bad", label: "Sesi berakhir", cls: "badge-danger" };
    if (status === "browser_error") return { tone: "bad", label: "Browser belum terhubung", cls: "badge-danger" };
    if (status === "authentication_failed") return { tone: "bad", label: "Autentikasi gagal", cls: "badge-danger" };
    return { tone: "muted", label: status, cls: "badge-muted" };
  }

  function renderAuthStatus() {
    const meta = authMeta(state.auth);
    const sidebar = $("#auth-status-badge");
    if (sidebar) {
      sidebar.className = `status-pill ${meta.tone === "ok" ? "ok" : meta.tone === "warn" ? "warn" : meta.tone === "bad" ? "bad" : ""}`;
      sidebar.innerHTML = `<span class="dot"></span>${esc(`Sesi: ${meta.label}`)}`;
    }
    const badgeEl = $("#sync-auth-badge");
    if (badgeEl) {
      badgeEl.className = `badge ${meta.cls}`;
      badgeEl.textContent = meta.label;
    }
    const detail = $("#sync-auth-detail");
    if (detail) {
      if (!state.auth) {
        detail.textContent = "Status sesi Chrome CDP akan tampil di sini.";
      } else {
        const parts = [`Status: ${state.auth.status || "unknown"}`];
        if (state.auth.url) parts.push(`URL: ${state.auth.url}`);
        if (state.auth.message) parts.push(state.auth.message);
        detail.textContent = parts.join(" · ");
      }
    }
  }

  async function loadAuthStatus(showToast = false) {
    try {
      const data = await api("/authentication/status", { timeout: 60000 });
      state.auth = data;
      renderAuthStatus();
      if (showToast) {
        const meta = authMeta(data);
        toast(`Status sesi: ${meta.label}.`, meta.tone === "ok" ? "success" : "warning");
      }
    } catch (error) {
      state.auth = { status: "error", authenticated: false, url: "", message: error.message };
      renderAuthStatus();
      if (showToast) toast(`Gagal mengecek sesi: ${error.message}`, "error");
    }
  }

  async function attachBrowser() {
    const button = $("#auth-attach-btn");
    const original = button.textContent;
    button.disabled = true;
    button.textContent = "Menghubungkan…";
    try {
      const data = await api("/authentication/start", { method: "POST", body: {}, timeout: 120000 });
      state.auth = data;
      renderAuthStatus();
      if (data.authenticated) {
        toast("Sesi E-Learning terautentikasi.", "success");
      } else {
        toast("Browser terbuka. Selesaikan login/Cloudflare manual di jendela Chrome, lalu klik Cek status sesi.", "warning");
      }
    } catch (error) {
      toast(`Gagal attach browser: ${error.message}`, "error");
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
  }

  async function runSync(event) {
    event.preventDefault();
    const maxCoursesRaw = $("#sync-max-courses").value.trim();
    const maxAssignmentsRaw = $("#sync-max-assignments").value.trim();
    const button = $("#sync-btn");
    const resultEl = $("#sync-result");
    const body = {
      include_materials: $("#sync-materials").checked,
      sync_type: $("#sync-type").value,
    };

    if (maxCoursesRaw) {
      const value = Number(maxCoursesRaw);
      if (!Number.isInteger(value) || value < 1 || value > 100) {
        toast("Max kursus harus bilangan bulat 1–100.", "error");
        return;
      }
      body.max_courses = value;
    }
    if (maxAssignmentsRaw) {
      const value = Number(maxAssignmentsRaw);
      if (!Number.isInteger(value) || value < 1 || value > 200) {
        toast("Max tugas per kursus harus bilangan bulat 1–200.", "error");
        return;
      }
      body.max_assignments_per_course = value;
    }

    const confirmed = window.confirm(
      "Mulai sync Academic Monitor (read-only)?\n\nSync penuh dapat memakan waktu beberapa menit. Pastikan Chrome tetap terbuka dan jangan tutup halaman ini."
    );
    if (!confirmed) return;

    const original = button.textContent;
    button.disabled = true;
    button.textContent = "Sync berjalan…";
    resultEl.className = "alert alert-info";
    resultEl.textContent = "Sync sedang berjalan. Mohon tunggu dan jangan tutup Chrome…";
    resultEl.classList.remove("hidden");
    try {
      const response = await api("/monitor/sync", { method: "POST", body, timeout: 900000 });
      const errorText = response.errors && response.errors.length
        ? ` · ${response.errors.length} error`
        : "";
      resultEl.className = "alert alert-success";
      resultEl.innerHTML = `
        <strong>Sync #${esc(response.sync_id)} ${esc(response.status)}</strong><br>
        ${esc(response.courses_synced)} kursus · ${esc(response.assignments_synced)} tugas · ${esc(response.materials_synced)} materi · ${esc(response.records_processed)} record${esc(errorText)}
      `;
      toast("Sinkronisasi selesai.", "success");
      await refreshAll(false);
    } catch (error) {
      resultEl.className = "alert alert-danger";
      resultEl.textContent = `Sync gagal: ${error.message}`;
      toast(`Sync gagal: ${error.message}`, "error");
      try {
        const [history, logs] = await Promise.all([
          api("/monitoring/history?limit=20"),
          api("/logs?limit=50"),
        ]);
        state.syncHistory = Array.isArray(history) ? history : [];
        state.logs = Array.isArray(logs) ? logs : [];
        renderSyncHistory();
        renderLogs();
      } catch { /* ignore follow-up errors */ }
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
  }

  // ============ Detail drawer ============
  function openDrawer() {
    const drawer = $("#detail-drawer");
    const backdrop = $("#drawer-backdrop");
    state.lastFocus = document.activeElement;
    backdrop.classList.remove("hidden");
    drawer.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    drawer.focus();
  }

  function closeDrawer() {
    const drawer = $("#detail-drawer");
    const backdrop = $("#drawer-backdrop");
    drawer.classList.add("hidden");
    backdrop.classList.add("hidden");
    document.body.style.overflow = "";
    state.currentAssignmentId = null;
    state.detail = null;
    state.analysisNotice = null;
    if (state.lastFocus && typeof state.lastFocus.focus === "function") {
      try { state.lastFocus.focus(); } catch { /* ignore */ }
    }
  }

  async function openAssignment(assignmentId) {
    const id = Number(assignmentId);
    if (!Number.isFinite(id)) return;
    state.currentAssignmentId = id;
    state.detail = null;
    state.analysisNotice = null;
    $("#drawer-course").textContent = "Detail tugas";
    $("#drawer-title").textContent = "Memuat tugas…";
    $("#drawer-body").innerHTML = `<p class="empty">Memuat detail tugas…</p>`;
    openDrawer();
    try {
      const [detail, submissions] = await Promise.all([
        api(`/intelligence/assignments/${id}`),
        api("/submissions?limit=500").catch(() => state.submissions),
      ]);
      if (state.currentAssignmentId !== id) return;
      state.detail = detail;
      if (Array.isArray(submissions)) state.submissions = submissions;
      renderDrawer();
    } catch (error) {
      if (state.currentAssignmentId !== id) return;
      $("#drawer-body").innerHTML = `<p class="empty">Gagal memuat detail tugas: ${esc(error.message)}</p>`;
      toast(`Gagal memuat detail tugas: ${error.message}`, "error");
    }
  }

  function renderDrawer() {
    const detail = state.detail;
    if (!detail) return;
    const { assignment, course } = detail;
    $("#drawer-course").textContent = `${course.course_code} · ${course.course_name}`;
    $("#drawer-title").textContent = assignment.title;
    $("#drawer-body").innerHTML = `
      <div id="drawer-summary"></div>

      <div class="drawer-section">
        <h3>Analisis instruksi</h3>
        <p class="section-sub">Ringkasan dan checklist dari instruksi tugas.</p>
        <div class="analysis-controls">
          <label class="check-field"><input type="checkbox" id="analyze-use-ai"><span>Gunakan AI</span></label>
          <label class="check-field"><input type="checkbox" id="analyze-force"><span>Paksa ulang (force)</span></label>
          <button class="btn btn-primary btn-sm" type="button" data-action="analyze" id="analyze-btn">Analisis Instruksi</button>
        </div>
        <p class="hint" style="margin-top:0">Hanya judul, deskripsi tersanitasi, nama kursus, dan deadline yang dikirim ke AI. Cookie/session/credential tidak pernah dikirim.</p>
        <div id="analysis-content"></div>
      </div>

      <div class="drawer-section">
        <div class="checklist-head">
          <h3>Checklist pengerjaan</h3>
          <span class="checklist-progress" id="checklist-progress"></span>
        </div>
        <div id="checklist-content"></div>
      </div>

      <div class="drawer-section">
        <h3>Submission &amp; pengumpulan</h3>
        <p class="section-sub">Workflow dengan persetujuan manusia: siapkan file di <code>workspace/submissions</code>, setujui, unggah manual di E-Learning, lalu konfirmasi. Tidak ada upload otomatis ke Moodle.</p>
        <div id="submissions-content"></div>
      </div>
    `;
    renderDrawerSummary();
    renderAnalysisContent();
    renderChecklistSection();
    renderSubmissionsSection();
  }

  function renderDrawerSummary() {
    const container = $("#drawer-summary");
    const detail = state.detail;
    if (!container || !detail) return;
    const { assignment, course, deadline_info: info } = detail;
    const urgency = urgencyMeta(info.urgency);
    const status = assignmentStatusMeta(info.status);
    const deadlineText = info.deadline ? fmtDateTime(info.deadline) : "Tanpa deadline";
    const safeUrl = assignment.assignment_url && /^https?:\/\//i.test(assignment.assignment_url)
      ? assignment.assignment_url
      : null;
    container.innerHTML = `
      <div class="detail-badge-row">
        ${badge(urgency)}
        ${badge(status)}
        <span class="meta-chip">Prioritas Anda: ${esc(info.priority || "normal")}</span>
        <span class="meta-chip">Saran: ${esc(info.suggested_priority || "-")}</span>
      </div>
      <div class="detail-grid">
        <div class="detail-meta">
          <p class="detail-meta-label">Deadline</p>
          <p class="detail-meta-value">${esc(deadlineText)}</p>
          <p class="detail-meta-sub">${esc(formatHours(info.hours_remaining))}</p>
        </div>
        <div class="detail-meta">
          <p class="detail-meta-label">Mata kuliah</p>
          <p class="detail-meta-value">${esc(course.course_name)}</p>
          <p class="detail-meta-sub">${esc(course.course_code)}</p>
        </div>
        <div class="detail-meta">
          <p class="detail-meta-label">Status tugas</p>
          <p class="detail-meta-value">${esc(status.label)}</p>
          <p class="detail-meta-sub">ID tugas #${esc(assignment.id)}</p>
        </div>
        <div class="detail-meta">
          <p class="detail-meta-label">Saran prioritas</p>
          <p class="detail-meta-value">${esc(info.suggested_priority || "-")}</p>
          <p class="detail-meta-sub">Prioritas manual tidak diubah sistem</p>
        </div>
      </div>
      <div class="description-box">${assignment.description ? esc(assignment.description) : '<span class="muted">Tidak ada deskripsi tugas.</span>'}</div>
      ${safeUrl ? `<p class="hint"><a href="${esc(safeUrl)}" target="_blank" rel="noopener noreferrer">Buka halaman tugas di E-Learning ${icon("external", "icon-sm")}</a></p>` : ""}
    `;
  }

  function renderAnalysisContent() {
    const container = $("#analysis-content");
    const detail = state.detail;
    if (!container || !detail) return;
    const analysis = detail.analysis;
    if (!analysis) {
      container.innerHTML = `<p class="empty">Belum ada analisis instruksi. Klik “Analisis Instruksi” — mode lokal dipakai jika “Gunakan AI” tidak dicentang.</p>`;
      return;
    }
    const points = Array.isArray(analysis.key_points) ? analysis.key_points : [];
    const notice = state.analysisNotice || {};
    const noticeText = notice.warning
      ? `<div class="analysis-warning">${esc(notice.warning)}${notice.fromCache ? " (hasil cache)" : ""}</div>`
      : "";
    container.innerHTML = `
      <div class="summary-box">${esc(analysis.summary)}</div>
      ${points.length ? `<ul class="key-points">${points.map((point) => `<li>${esc(point)}</li>`).join("")}</ul>` : ""}
      <p class="analysis-meta">Sumber: ${esc(analysis.provider)}${analysis.model ? ` · ${esc(analysis.model)}` : ""} · diperbarui ${esc(fmtDateTime(analysis.updated_at))}</p>
      ${noticeText}
    `;
  }

  function renderChecklistSection() {
    const detail = state.detail;
    const container = $("#checklist-content");
    const progress = $("#checklist-progress");
    if (!container || !detail) return;
    const items = detail.checklist || [];
    const done = items.filter((item) => item.completed).length;
    if (progress) progress.textContent = `${done}/${items.length} selesai`;
    if (!items.length) {
      container.innerHTML = `<p class="empty">Checklist belum dibuat. Jalankan analisis instruksi terlebih dahulu.</p>`;
      return;
    }
    container.innerHTML = `<div class="checklist">${items.map((item) => `
      <label class="check-item">
        <input type="checkbox" data-checklist-id="${item.id}" ${item.completed ? "checked" : ""}>
        <span class="check-text">${esc(item.text)}</span>
        <span class="source-badge">${esc(item.source || "heuristic")}</span>
      </label>
    `).join("")}</div>`;
  }

  function submissionCardHtml(submission) {
    const status = submissionStatusMeta(submission.submission_status);
    const verification = verificationStatusMeta(submission.verification_status);
    const id = submission.id;
    let actions = "";
    if (["submitted", "verified"].includes(submission.submission_status)) {
      actions = `<p class="submission-done">✓ Sudah dikonfirmasi terunggah. Tugas terkait ditandai selesai.</p>`;
    } else if (submission.verification_status === "pending_approval") {
      actions = `
        <p class="submission-note">Periksa kesiapan file. Setujui untuk membuka langkah konfirmasi upload manual.</p>
        <div class="submission-buttons">
          <button class="btn btn-success btn-sm" type="button" data-action="approve-submission" data-submission-id="${id}">Setujui</button>
          <button class="btn btn-danger btn-sm" type="button" data-action="reject-submission" data-submission-id="${id}">Tolak</button>
        </div>
      `;
    } else if (submission.verification_status === "approved") {
      actions = `
        <p class="submission-note">Disetujui. Unggah file secara manual di E-Learning, lalu konfirmasi di sini agar tugas ditandai selesai.</p>
        <div class="submission-actions">
          <div class="field-row">
            <label class="field">
              <span>URL submission (opsional)</span>
              <input type="text" data-role="confirm-url" placeholder="https://…">
            </label>
            <button class="btn btn-primary btn-sm" type="button" data-action="confirm-submission" data-submission-id="${id}">Konfirmasi Sudah Diunggah</button>
          </div>
        </div>
      `;
    } else {
      const rejectedNote = submission.verification_status === "rejected"
        ? `<p class="submission-note" style="color:var(--danger)">Submission ditolak. Perbaiki file/URL lalu siapkan ulang untuk persetujuan.</p>`
        : `<p class="submission-note">Siapkan file dari folder <code>workspace/submissions</code> untuk diajukan ke persetujuan.</p>`;
      const buttonLabel = submission.verification_status === "rejected" ? "Siapkan Ulang" : "Siapkan (Prepare)";
      actions = `
        ${rejectedNote}
        <div class="submission-actions">
          <div class="field-row">
            <label class="field">
              <span>File (relatif terhadap workspace/submissions)</span>
              <input type="text" data-role="file-path" placeholder="contoh: laporan.pdf">
            </label>
            <label class="field">
              <span>URL submission (opsional)</span>
              <input type="text" data-role="submission-url" placeholder="https://…">
            </label>
            <button class="btn btn-primary btn-sm" type="button" data-action="prepare-submission" data-submission-id="${id}">${buttonLabel}</button>
          </div>
        </div>
      `;
    }
    return `
      <div class="submission-card" data-submission-card="${id}">
        <div class="submission-top">
          <span class="submission-id">Submission #${id}</span>
          <span>${badge(status)} ${badge(verification)}</span>
        </div>
        <div class="submission-info">
          <span>File: ${esc(submission.submitted_file || "—")}</span>
          <span>URL: ${esc(submission.submission_url || "—")}</span>
          ${submission.submitted_at ? `<span>Dikonfirmasi: ${esc(fmtDateTime(submission.submitted_at))}</span>` : ""}
        </div>
        ${actions}
      </div>
    `;
  }

  function renderSubmissionsSection() {
    const container = $("#submissions-content");
    const detail = state.detail;
    if (!container || !detail) return;
    const assignmentId = detail.assignment.id;
    const submissions = (state.submissions || []).filter((item) => item.assignment_id === assignmentId);
    if (!submissions.length) {
      container.innerHTML = `
        <p class="empty">Belum ada draft submission untuk tugas ini.</p>
        <div class="submission-actions">
          <div class="submission-buttons">
            <button class="btn btn-secondary btn-sm" type="button" data-action="create-submission">Buat Draft Submission</button>
          </div>
        </div>
      `;
      return;
    }
    container.innerHTML = `<div class="submission-list">${submissions.map(submissionCardHtml).join("")}</div>`;
  }

  async function toggleChecklist(checkbox) {
    const itemId = Number(checkbox.dataset.checklistId);
    const completed = checkbox.checked;
    if (!Number.isFinite(itemId)) return;
    checkbox.disabled = true;
    try {
      const updated = await api(`/intelligence/checklist/${itemId}`, {
        method: "PATCH",
        body: { completed },
      });
      if (state.detail && Array.isArray(state.detail.checklist)) {
        const index = state.detail.checklist.findIndex((item) => item.id === itemId);
        if (index >= 0) state.detail.checklist[index] = updated;
        renderChecklistSection();
      }
    } catch (error) {
      checkbox.checked = !completed;
      checkbox.disabled = false;
      toast(`Gagal memperbarui checklist: ${error.message}`, "error");
    }
  }

  async function analyzeCurrent(button) {
    const id = state.currentAssignmentId;
    if (!id) return;
    const useAiCheckbox = $("#analyze-use-ai");
    const forceCheckbox = $("#analyze-force");
    const useAi = useAiCheckbox ? useAiCheckbox.checked : false;
    const force = forceCheckbox ? forceCheckbox.checked : false;
    const original = button.textContent;
    button.disabled = true;
    button.textContent = "Menganalisis…";
    try {
      const result = await api(`/intelligence/assignments/${id}/analyze`, {
        method: "POST",
        body: { use_ai: useAi, force },
        timeout: 120000,
      });
      if (state.currentAssignmentId !== id) return;
      state.detail = result;
      state.analysisNotice = { warning: result.warning || null, fromCache: Boolean(result.from_cache) };
      renderAnalysisContent();
      renderChecklistSection();
      if (result.warning) {
        toast(result.warning, "warning");
      } else if (result.from_cache) {
        toast("Menampilkan analisis tersimpan (cache). Centang “Paksa ulang” untuk menganalisis ulang.", "info");
      } else {
        toast(`Analisis selesai (${result.analysis ? result.analysis.provider : "lokal"}).`, "success");
      }
    } catch (error) {
      toast(`Analisis gagal: ${error.message}`, "error");
    } finally {
      if (button.isConnected) {
        button.disabled = false;
        button.textContent = original;
      }
    }
  }

  async function reloadDetailAndSubmissions({ refreshLists = false } = {}) {
    const id = state.currentAssignmentId;
    if (!id) return;
    try {
      const [detail, submissions] = await Promise.all([
        api(`/intelligence/assignments/${id}`),
        api("/submissions?limit=500"),
      ]);
      if (state.currentAssignmentId !== id) return;
      state.detail = detail;
      if (Array.isArray(submissions)) state.submissions = submissions;
      renderDrawerSummary();
      renderSubmissionsSection();
      if (refreshLists) await refreshAssignmentLists();
    } catch (error) {
      toast(`Gagal memuat ulang data submission: ${error.message}`, "error");
    }
  }

  async function refreshAssignmentLists() {
    const { horizon, includeOverdue } = getNotifParams();
    const results = await Promise.allSettled([
      api("/intelligence/summary"),
      api("/intelligence/deadlines?limit=6"),
      api(`/notifications/deadlines?horizon_days=${horizon}&include_overdue=${includeOverdue ? "true" : "false"}`),
    ]);
    if (results[0].status === "fulfilled") state.summary = results[0].value;
    if (results[1].status === "fulfilled") state.overviewDeadlines = results[1].value.items || [];
    if (results[2].status === "fulfilled") {
      const value = results[2].value;
      state.notifications = {
        horizon,
        includeOverdue,
        total: value.total || 0,
        items: value.notifications || [],
        timezone: value.timezone || TZ,
      };
    }
    renderOverview();
    renderNotificationsList();
    updateNavBadges();
    await loadDeadlines({ silent: true });
  }

  async function handleDrawerAction(button) {
    const action = button.dataset.action;
    if (action === "analyze") {
      await analyzeCurrent(button);
      return;
    }
    if (action === "create-submission") {
      if (!state.detail) return;
      button.disabled = true;
      try {
        await api("/submissions", {
          method: "POST",
          body: { assignment_id: state.detail.assignment.id },
        });
        toast("Draft submission berhasil dibuat.", "success");
        await reloadDetailAndSubmissions();
      } catch (error) {
        toast(`Gagal membuat draft submission: ${error.message}`, "error");
      } finally {
        if (button.isConnected) button.disabled = false;
      }
      return;
    }

    const submissionId = Number(button.dataset.submissionId);
    if (!Number.isFinite(submissionId)) return;
    const card = button.closest("[data-submission-card]");
    let path = "";
    let body = {};
    let successMessage = "";
    let refreshLists = false;

    if (action === "prepare-submission") {
      const fileInput = card ? card.querySelector('[data-role="file-path"]') : null;
      const urlInput = card ? card.querySelector('[data-role="submission-url"]') : null;
      const filePath = fileInput ? fileInput.value.trim() : "";
      const url = urlInput ? urlInput.value.trim() : "";
      if (!filePath && !url) {
        toast("Isi file_path atau URL submission terlebih dahulu.", "error");
        return;
      }
      if (filePath) body.file_path = filePath;
      if (url) body.submission_url = url;
      path = `/submissions/${submissionId}/prepare`;
      successMessage = "Submission siap diajukan untuk persetujuan.";
    } else if (action === "approve-submission") {
      path = `/submissions/${submissionId}/approve`;
      successMessage = "Submission disetujui. Lanjutkan upload manual di E-Learning lalu konfirmasi.";
    } else if (action === "reject-submission") {
      path = `/submissions/${submissionId}/reject`;
      successMessage = "Submission ditolak.";
    } else if (action === "confirm-submission") {
      const urlInput = card ? card.querySelector('[data-role="confirm-url"]') : null;
      const url = urlInput ? urlInput.value.trim() : "";
      if (url) body.submission_url = url;
      path = `/submissions/${submissionId}/confirm-uploaded`;
      successMessage = "Upload dikonfirmasi. Tugas ditandai selesai.";
      refreshLists = true;
    } else {
      return;
    }

    button.disabled = true;
    try {
      await api(path, { method: "POST", body });
      toast(successMessage, "success");
      await reloadDetailAndSubmissions({ refreshLists });
    } catch (error) {
      toast(`Aksi submission gagal: ${error.message}`, "error");
      if (button.isConnected) button.disabled = false;
    }
  }

  // ============ Event binding & init ============
  function bindEvents() {
    $$(".nav-item").forEach((button) => {
      button.addEventListener("click", () => switchView(button.dataset.view));
    });

    document.addEventListener("click", (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;

      const goto = target.closest("[data-goto]");
      if (goto) {
        switchView(goto.dataset.goto);
        return;
      }
      const openBtn = target.closest("[data-open-assignment]");
      if (openBtn) {
        openAssignment(openBtn.dataset.openAssignment);
        return;
      }
      if (target.closest("#refresh-btn")) {
        refreshAll(true);
        return;
      }
      if (target.closest("#theme-toggle")) {
        toggleTheme();
        return;
      }
      if (target.closest("#drawer-close") || target.closest("#drawer-backdrop")) {
        closeDrawer();
        return;
      }
      const reportBtn = target.closest("[data-report]");
      if (reportBtn) {
        if (state.reportType !== reportBtn.dataset.report || !state.report) {
          loadReport(reportBtn.dataset.report);
        } else {
          renderReport();
        }
        return;
      }
      if (target.closest("#copy-report-btn")) {
        copyReport();
        return;
      }
      if (target.closest("#dispatch-btn")) {
        dispatchNotifications();
        return;
      }
      if (target.closest("#auth-check-btn")) {
        loadAuthStatus(true);
        return;
      }
      if (target.closest("#auth-attach-btn")) {
        attachBrowser();
        return;
      }
      const actionBtn = target.closest("[data-action]");
      if (actionBtn) {
        handleDrawerAction(actionBtn);
      }
    });

    $("#notification-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const { horizon, includeOverdue } = getNotifParams();
      await loadNotificationsPreview(horizon, includeOverdue, true);
    });

    $("#sync-form").addEventListener("submit", runSync);

    const searchInput = $("#filter-search");
    const urgencyInput = $("#filter-urgency");
    if (searchInput) searchInput.addEventListener("input", renderDeadlinesTable);
    if (urgencyInput) urgencyInput.addEventListener("change", renderDeadlinesTable);
    ["filter-course", "filter-completed", "filter-limit"].forEach((id) => {
      const element = $(`#${id}`);
      if (element) element.addEventListener("change", () => loadDeadlines());
    });

    $("#drawer-body").addEventListener("change", (event) => {
      const target = event.target;
      if (target instanceof HTMLInputElement && target.dataset.checklistId) {
        toggleChecklist(target);
      }
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        const drawer = $("#detail-drawer");
        if (drawer && !drawer.classList.contains("hidden")) closeDrawer();
      }
    });

    window.addEventListener("hashchange", () => {
      const name = window.location.hash.replace("#", "");
      if (VIEWS[name] && name !== state.view) switchView(name, false);
    });
  }

  async function init() {
    initTheme();
    bindEvents();
    const initial = window.location.hash.replace("#", "");
    switchView(VIEWS[initial] ? initial : "overview", false);
    await refreshAll(false);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();

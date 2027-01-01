# UTDI Academic Assistant

Personal AI agent untuk memantau, mengelola, dan membantu pengerjaan tugas akademik di E-Learning Universitas Teknologi Digital Indonesia (UTDI).

## 🟢 Status Proyek

### Fase 1–5 Selesai ✅

- **Fase 1** — Reconnaissance & Design: selesai.
- **Fase 2** — Core & Database + Dashboard: FastAPI, SQLAlchemy models, CRUD API, security manager, logging, dan test sudah berfungsi. **Dashboard lokal** tersedia di `/dashboard` (Ringkasan, Deadline & Tugas + detail tugas/checklist/submission, Laporan & Notifikasi, Sinkronisasi & Log) dengan CSS/JS lokal tanpa CDN dan default analisis AI nonaktif.
- **Fase 3** — Browser Automation & Monitoring: BrowserManager/AuthenticationManager/SessionManager memakai `async_playwright` + mode CDP. Login aktual terverifikasi (Cloudflare + login manual oleh user). Academic Monitor read-only sudah meng-scrape kursus, tugas (deadline/status), dan materi ke SQLite lewat `POST /api/v1/monitor/sync`.
- **Fase 4** — Deadline & Assignment Intelligence: Deadline Intelligence (`/api/v1/intelligence/deadlines`, `/summary`), detail tugas + analisis instruksi AI/fallback lokal, dan checklist persisten (`/assignments/{id}/analyze`, `/checklist/{item_id}`). Terverifikasi live dengan 112 tugas unik hasil sync penuh dan Gemini `gemini-3.5-flash-lite`.
- **Fase 5** — Submission & Notification: workflow submission dengan persetujuan manusia (`prepare → approve/reject → confirm-uploaded`, tanpa upload otomatis), notifikasi deadline kanal konsol (`/api/v1/notifications/deadlines`, `/dispatch` dengan `dry_run`), dan laporan harian/mingguan (`/api/v1/reports/daily`, `/weekly`). Terverifikasi live read-only pada DB asli (34 notifikasi dalam 7 hari, laporan harian/mingguan, `dry_run` tanpa mutasi).

**Total: 81 test lulus** (`pytest tests -q`).

## 📋 Fitur Utama

### Dashboard Lokal (`/dashboard`)

- **Ringkasan** — 6 kartu statistik (total tugas, aktif, terlambat, hari ini, segera, selesai), deadline terdekat, notifikasi 7 hari, daftar mata kuliah, status sinkronisasi, tombol Refresh, toggle tema terang/gelap.
- **Deadline & Tugas** — filter pencarian judul/kode/nama kursus, filter urgensi (`overdue`, `due_today`, `due_soon`, `upcoming`, `later`, `no_deadline`, `completed`), batas data 20–200, opsi "Sertakan selesai". Drawer detail tugas lengkap dengan:
  - Info tugas, kursus, deadline, status, prioritas manual vs saran prioritas, deskripsi.
  - Tautan ke halaman tugas E-Learning hanya jika URL diawali `http://` atau `https://`.
  - **Analisis instruksi** — tombol `POST /api/v1/intelligence/assignments/{id}/analyze`. Checkbox **Gunakan AI tidak dicentang secara default** (mode lokal, tanpa panggilan API berbayar); "Paksa ulang (force)" juga default mati sehingga hasil tersimpan ditampilkan dari cache. Hanya judul/deskripsi tersanitasi/nama kursus/deadline yang dikirim ke AI; cookie/session/credential tidak pernah dikirim.
  - **Checklist pengerjaan** — toggle item via `PATCH /api/v1/intelligence/checklist/{item_id}` dengan progres `selesai/total`.
  - **Submission & pengumpulan** — daftar draft submission untuk tugas, buat draft (`POST /api/v1/submissions`), lalu alur manusiawi: `prepare` → `approve` / `reject` → `confirm-uploaded` (konfirmasi setelah upload manual di E-Learning). **Tidak ada upload/submit otomatis ke Moodle** dari dashboard.
- **Laporan & Notifikasi** — preview notifikasi deadline `GET /api/v1/notifications/deadlines?horizon_days=N&include_overdue=...` (horizon 1–365). **Dry-run aktif secara default** sehingga klik pertama hanya preview dan tidak mengirim/mencatat apa pun. Laporan akademik: tab Harian dan Mingguan dengan periode WIB, jumlah tugas terkait, teks laporan, dan tombol salin ke clipboard.
- **Sinkronisasi & Log** — status sesi E-Learning + tombol **Attach Browser** / **Cek status sesi**. Form **Sync Academic Monitor (read-only)**: `max_courses` (1–100), `max_assignments_per_course` (1–200), `include_materials`, `sync_type` (`manual`/`full`/`incremental`), dengan dialog konfirmasi sebelum `POST /api/v1/monitor/sync`. Monitor tidak menimpa `status`/`priority` manual pengguna. Tabel riwayat sinkronisasi dan log aktivitas terbaru.

### API Endpoints (FastAPI)

- `GET /` — JSON `{"message": ..., "docs": "/docs", "dashboard": "/dashboard"}` (root tetap respons API lama).
- `GET /dashboard` — halaman dashboard HTML.
- `GET /api/v1/...` — lengkap di `/api/v1/docs` (Swagger UI).
- Intelligence: summary, deadlines, assignments `{id}`, analyze, checklist `{item_id}`.
- Submission: prepare/approve/reject/confirm-uploaded.
- Notifications: deadlines, dispatch (dry_run).
- Reports: daily, weekly.
- Monitoring: history, summary.
- Logs: semua aktivitas.
- Authentication: status, start, confirm.

### Keamanan & Privasi

- **Anti-XSS**: semua data dari API di-escape melalui `esc()` sebelum masuk template HTML; teks laporan/toast/status memakai `textContent`; URL eksternal hanya ditampilkan jika skemanya `http(s)`.
- **Tanpa aset eksternal**: tidak ada CDN, font remote, analytics, atau request ke host selain `127.0.0.1:8000`. Tema disimpan di `localStorage` (`utdi-theme`).
- **Tidak ada data sensitif**: dashboard hanya memanggil endpoint data akademik/agregat; tidak pernah meminta/menampilkan password, cookie, `sesskey`, `MoodleSession`, `cf_clearance`, atau API key.
- **Default aman**: analisis AI nonaktif, notifikasi `dry_run` aktif, submission tidak pernah mengunggah otomatis, sinkronisasi butuh konfirmasi dan hanya read-only.
- **`.env` tidak committed** — berisi `GEMINI_API_KEY` aktif; jangan pernah Commit/.env ke repo.
- **`data/browser-profile/`**, **`logs/`**, **`cache/`**, **`*.db`** — sudah terdaftar di `.gitignore`, tidak akan di-push ke GitHub.

### Struktur Direktori

```
UTDI-Academic-Assistant/
├── main.py                   # Entry point FastAPI + lifespan (init DB), mount /static, route /dashboard
├── static/                   # Dashboard lokal: index.html, css/dashboard.css, js/dashboard.js, favicon.svg
├── core/                     # Config, security, logging, database, schemas, services, API v1
│   ├── api/v1/               # routes.py (CRUD + monitoring/logs), browser/monitor/intelligence/workflow routes
│   ├── database/             # db.py (engine absolut), models.py (9 tabel ORM)
│   └── services/             # CRUD, monitoring, intelligence, workflow submission, notifikasi, laporan
├── browser/                  # BrowserManager, AuthenticationManager, SessionManager, parser & monitor Moodle
├── agent/                    # AIAssignmentWorker (analisis instruksi Claude/Gemini + fallback lokal)
├── tests/                    # 81 test (unit, database, API, monitor, intelligence, workflow/notifikasi/laporan, dashboard) — semuanya lulus
├── docs/                     # Dokumentasi teknis (PROJECT_OVERVIEW.md, SYSTEM_ARCHITECTURE.md, dst.)
├── data/browser-profile/     # Profil Chromium persisten (gitignored, berisi sesi login)
├── database/                 # SQLite (gitignored)
├── cache/ & logs/            # Artefak runtime (gitignored)
├── .env.example              # Template variabel lingkungan (jangan commit!)
├── .gitignore                # Aset yang tidak dipush ke GitHub
├── requirements.txt          # Dependency Python (versi dipin sesuai .venv)
└── README.md                 # File ini
```

## 🚀 Cara Menjalankan Secara Lokal

```bash
# 1. Aktual virtual environment
.venv\Scripts\activate

# 2. Install dependensi (jika belum)
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. (Opsional) Salin .env.example menjadi .env jika perlu mengubah konfigurasi
#    JANGAN commit file .env ke GitHub!

# 4. Jalankan server (hanya bind ke localhost)
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
# atau
.venv\Scripts\python.exe main.py

# 5. Buka browser di http://127.0.0.1:8000/dashboard
#    Root API: http://127.0.0.1:8000/
#    Swagger UI: http://127.0.0.1:8000/docs
```

### Dengan Konfigurasi Browser CDP (untuk fitur Sinkronisasi & Auth)

```powershell
$env:BROWSER_HEADLESS='false'
$env:BROWSER_TIMEOUT='60000'
$env:BROWSER_ENGINE='chromium'
$env:BROWSER_CHANNEL='chrome'
$env:BROWSER_CDP_URL='http://127.0.0.1:9222'
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Chrome dengan profil `data/browser-profile/` harus tetap terbuka selama sesi dipakai (`MoodleSession` session-only). Login/verifikasi Cloudflare tetap manual di jendela Chrome.

### Menjalankan Test

```bash
.venv\Scripts\python.exe -m pytest tests -q
# 81 passed, 1 warning
```

## 📦 Aset yang tidak dipush ke GitHub (via .gitignore)

- `.env`, `.env.local`, `.env.*.local` — rahasia lingkungan
- `.playwright-mcp/`, `playwright-report/`, `test-results/`, `trace/` — artefak automasi browser
- `data/browser-profile/` — profil Chromium persisten (sesi login)
- `database/*.db`, `*.sqlite`, `*.sqlite3` — database lokal
- `cache/`, `logs/` — artefak runtime
- `workspace/assignments/*`, `workspace/materials/*`, `workspace/submissions/*` — konten hasil user
- `.vscode/`, `.idea/`, `Thumbs.db`, `.DS_Store` — setting IDE

## 🛡️ Keingatan

- Jangan mencoba bypass CAPTCHA/Cloudflare. Jika autentikasi diperlukan, berikan username/password secara manual di jendela browser yang terbuka (jangan melalui chat AI).
- API key disimpan di `.env` dan hanya diakses oleh backend FastAPI; frontend dashboard tidak pernah melihat/kirmanya API key.
- Submission tidak boleh submit/upload otomatis ke Moodle; wajib persetujuan manusia.
- Academic Monitor bersifat read-only dan tidak mengubah prioritas/status manual user saat sync.

## 📄 Lisensi

Proyek ini dibuat untuk kepentingan pribadi di lingkungan UTDI. Untuk detail lisensi, lihat `LICENSE` jika ada, atau hubungi pemeliharaan proyek.

## 🙏 Terima Kasih

Terima kasih kepada seluruh kontributor, uji coba, dan komunitas open-source yang membuat proyek ini possibile.
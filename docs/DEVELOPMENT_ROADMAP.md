# DEVELOPMENT_ROADMAP.md

## Tahapan Pengembangan

### Fase 1: Reconnaissance & Design (Selesai)

**Target:**
- Audit environment dan Playwright MCP.
- Observasi E-Learning UTDI (terbatas oleh Cloudflare).
- Rancangan arsitektur sistem dan keamanan.
- Struktur direktori project dan dokumentasi awal.

**Kriteria keberhasilan:**
- Dokumen teknis lengkap ada di folder `docs/`.
- Struktur direktori profesional dibuat.
- Playwright MCP terverifikasi berfungsi.

### Fase 2: Core & Database + Dashboard (Selesai)

**Target:**
- Implementasi Core Engine dengan FastAPI.
- Database Manager dengan SQLite.
- Dashboard Interface lokal (HTML + CSS + JavaScript, tanpa CDN eksternal).
- Security Manager (enkripsi lokal, environment variables).

**Status:**
- ✅ FastAPI app + 9 ORM model (courses, assignments, assignment_analyses, checklist_items, submissions, materials, sync_history, generated_files, activity_logs) aktif; tabel dibuat lewat `init_db()`.
- ✅ CRUD API + monitoring/logs + intelligence dengan validasi enum/relasi dan error handling 404/409/422.
- ✅ Security Manager (path validation, log sanitization).
- ✅ Dashboard Interface di `/dashboard` (aset lokal `/static`, tanpa CDN): tab Ringkasan, Deadline & Tugas (filter + detail + checklist + workflow submission), Laporan & Notifikasi, Sinkronisasi & Log; tema terang/gelap; escape output (anti-XSS); analisis AI default nonaktif.
- ✅ 81 test lulus (unit browser/auth, database/service, API, parser/monitor, intelligence, workflow/notifikasi/laporan, dashboard).

**Dependency:** Fase 1

**Kriteria keberhasilan:**
- ✅ Aplikasi FastAPI dapat dijalankan secara lokal (`uvicorn main:app --host 127.0.0.1 --port 8000`).
- ✅ Database SQLite dapat menyimpan dan membaca data.
- ✅ Dashboard dapat diakses melalui browser lokal di `http://127.0.0.1:8000/dashboard`.

### Fase 3: Browser Automation & Monitoring (Selesai — read-only)

**Target:**
- Integrasi Playwright untuk navigasi E-Learning UTDI.
- Authentication Manager untuk login (memerlukan kredensial pengguna).
- Academic Monitor untuk membaca aktivitas dan tugas.
- Course Manager untuk data mata kuliah.

**Status:**
- ✅ BrowserManager, AuthenticationManager, SessionManager ditulis dengan `async_playwright`.
- ✅ 7 endpoint browser/auth/monitor terhubung ke FastAPI.
- ✅ Deteksi halaman Cloudflare Turnstile berbasis title/URL tetap menunggu intervensi manual (tanpa bypass).
- ✅ Login aktual terverifikasi lewat Chrome normal + CDP attach (`BROWSER_CDP_URL`), dengan deteksi auth berbasis DOM.
- ✅ Observasi read-only dashboard/kursus/detail tugas selesai (lihat `docs/OBSERVATION_NOTES.md`).
- ✅ Academic Monitor read-only (`POST /api/v1/monitor/sync`) menyimpan kursus, tugas (deadline/status/deskripsi), dan materi ke database; idempotent dan menyimpan status/priority yang diubah pengguna.
- ✅ Live sync terverifikasi: uji terbatas (1 kursus, 1 tugas, 17 materi) dan sync penuh (10 kursus, 121 aktivitas tugas diproses → 112 record unik, 97 materi, 0 error); 81 test lulus.

**Kriteria keberhasilan:**
- ✅ Browser dapat login ke E-Learning UTDI (Cloudflare + login diselesaikan manual oleh user).
- ✅ Data tugas dan mata kuliah tersimpan ke database.

**Catatan:** `MoodleSession` session-only; Chrome harus tetap terbuka selama sesi dipakai. Memerlukan intervensi manual untuk verifikasi Cloudflare atau kredensial login.

### Fase 4: Deadline & Assignment Intelligence (Selesai)

**Target:**
- Deadline Intelligence untuk pengurutan dan deteksi tugas.
- Assignment Manager untuk detail tugas dan instruksi.
- AI Assignment Worker untuk analisis instruksi (Claude API / Gemini API).
- Checklist pengerjaan tugas.

**Status:**
- ✅ Deadline Intelligence (`GET /api/v1/intelligence/deadlines`, `/summary`) mengklasifikasikan `overdue`, `due_today`, `due_soon`, `upcoming`, `later`, `no_deadline`, `completed`, mengurutkan berdasarkan deadline (WIB/UTC), dan memberi `suggested_priority` tanpa mengubah prioritas pengguna.
- ✅ Assignment Intelligence (`GET /api/v1/intelligence/assignments/{id}`) menampilkan detail tugas, deadline, analisis, dan checklist.
- ✅ AI Assignment Worker (`agent/ai_assignment_worker.py`) mendukung Claude API, Gemini API, dan fallback heuristik lokal; hanya mengirim judul/deskripsi/kursus/deadline dengan redaksi data sensitif.
- ✅ Checklist persisten (`assignment_analyses`, `checklist_items`) dengan toggle status dan preservasi status selesai saat re-analisis.
- ✅ 17 test Fase 4 lulus (total 65 test); live terverifikasi pada 112 tugas unik dan analisis Gemini `gemini-3.5-flash-lite` (lihat `docs/DEADLINE_ASSIGNMENT_INTELLIGENCE.md`).

**Dependency:** Fase 3

**Kriteria keberhasilan:**
- ✅ Tugas diurutkan berdasarkan deadline.
- ✅ Instruksi tugas dapat dianalisis oleh AI (dengan fallback offline).

### Fase 5: Submission & Notification (Selesai)

**Target:**
- Submission Manager untuk halaman pengumpulan dan unggah file.
- Human approval sebelum final submission.
- Notification Manager (notifikasi konsol; Telegram di tahap lanjutan).
- Laporan akademik harian dan mingguan.

**Status:**
- ✅ Submission workflow (`core/services/submission_workflow_service.py`, `/api/v1/submissions/{id}/prepare|approve|reject|confirm-uploaded`) dengan validasi file di `workspace/submissions/`, guard persetujuan manusia, dan **tanpa upload/submit otomatis** ke Moodle.
- ✅ Notification Manager (`GET /api/v1/notifications/deadlines`, `POST /api/v1/notifications/dispatch`) untuk kanal konsol dengan preview, `dry_run`, sanitasi pesan, dan audit log aman.
- ✅ Laporan harian/mingguan (`GET /api/v1/reports/daily`, `/weekly`) berbasis Deadline Intelligence dengan periode WIB.
- ✅ 11 test Fase 5 lulus (total 76 test saat penutupan Fase 5); verifikasi live read-only pada DB asli (34 notifikasi dalam 7 hari, laporan harian/mingguan, `dry_run` tanpa mutasi) — lihat `docs/SUBMISSION_NOTIFICATION_REPORTS.md`.
- ✅ 5 test dashboard ditambahkan (total 81 test); UI live diverifikasi read-only via browser headless (0 console error, 0 request gagal) — lihat `docs/DASHBOARD.md`.

**Dependency:** Fase 4

**Kriteria keberhasilan:**
- ✅ Pengguna dapat menyetujui pengumpulan tugas dan sistem menandai tugas selesai setelah upload manual dikonfirmasi. (Upload file otomatis ke Moodle belum dibuat; tetap manual di browser.)
- ✅ Notifikasi deadline dapat di-preview dan dikirim via kanal konsol (Telegram/penjadwal otomatis menyusul).

## Dependency Antar Fitur

```
Fase 1 → Fase 2 → Fase 3 → Fase 4 → Fase 5
```

## Kriteria Keberhasilan Akhir

1. Sistem dapat memantau tugas dan deadline E-Learning UTDI.
2. Pengguna dapat meninjau dan menyetujui pengumpulan tugas.
3. Tidak ada credential yang bocor atau dikirim ke API AI.
4. Semua aktivitas agen tercatat dalam audit log.
5. Sistem berjalan stabil di lingkungan lokal Windows 11.

# DASHBOARD.md

Dashboard lokal UTDI Academic Assistant adalah antarmuka HTML/CSS/JavaScript vanilla yang disajikan langsung oleh FastAPI — **tanpa CDN eksternal, tanpa build tooling, dan tanpa dependency frontend tambahan**.

## Cara mengakses

Jalankan server dari root project:

```bash
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

- Dashboard: `http://127.0.0.1:8000/dashboard` (alias `/dashboard/`)
- Root `/` tetap mengembalikan JSON (`message`, `docs`, `dashboard`) agar kompatibel dengan test/API lama.
- Swagger UI: `http://127.0.0.1:8000/docs`

Untuk fitur sesi E-Learning dan sinkronisasi, jalankan uvicorn dengan konfigurasi CDP yang sama seperti mode browser lain:

```powershell
$env:BROWSER_HEADLESS='false'
$env:BROWSER_TIMEOUT='60000'
$env:BROWSER_ENGINE='chromium'
$env:BROWSER_CHANNEL='chrome'
$env:BROWSER_CDP_URL='http://127.0.0.1:9222'
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Chrome dengan profil `data/browser-profile/` harus tetap terbuka selama sesi dipakai (`MoodleSession` session-only). Panel Sinkronisasi menyediakan tombol **Attach Browser** (`POST /api/v1/authentication/start`) dan **Cek status sesi** (`GET /api/v1/authentication/status`). Login/verifikasi Cloudflare tetap manual di jendela Chrome.

## Struktur aset

| File | Fungsi |
|------|--------|
| `main.py` | Mount `/static` (`StaticFiles`) dan route `GET /dashboard` + `/dashboard/` (`FileResponse`, `text/html`) |
| `static/index.html` | Kerangka SPA satu halaman: sidebar, 4 view, drawer detail tugas, toast, sprite ikon inline |
| `static/css/dashboard.css` | Design system lokal (variabel CSS, tema terang/gelap, responsif, komponen tabel/kartu/drawer) |
| `static/js/dashboard.js` | Fetch API, rendering aman, filter, drawer, workflow submission, notifikasi, laporan, sync, tema |
| `static/favicon.svg` | Favicon lokal |

Semua aset direferensikan relatif terhadap `/static/...`; tidak ada `src`/`href` ke CDN atau `@import` eksternal (dijaga oleh test).

## Fitur per tab

### 1. Ringkasan
- Kartu deadline terdekat (judul, kursus, deadline WIB, sisa waktu, urgensi, saran prioritas) + tombol buka detail.
- 6 kartu statistik: total tugas, tugas aktif, terlambat, hari ini, segera (≤3 hari), selesai.
- Daftar deadline terdekat, preview notifikasi 7 hari, daftar mata kuliah, ringkasan sinkronisasi terakhir.
- Status API, status sesi E-Learning, dan tombol Refresh di topbar.

### 2. Deadline & Tugas
- Filter: pencarian judul/kode/nama kursus (client-side), mata kuliah, urgensi (`overdue`, `due_today`, `due_soon`, `upcoming`, `later`, `no_deadline`, `completed`), batas data 20–200, serta opsi "Sertakan selesai".
- Data diambil dari `GET /api/v1/intelligence/deadlines` (default `limit=50`, `include_completed=false`).
- Drawer detail tugas (klik baris/tombol Detail/Enter):
  - Info tugas, kursus, deadline, status, prioritas manual vs saran prioritas, deskripsi.
  - Tautan ke halaman tugas E-Learning hanya jika URL diawali `http://` atau `https://`.
  - **Analisis instruksi**: tombol `POST /api/v1/intelligence/assignments/{id}/analyze`. Checkbox **Gunakan AI tidak dicentang secara default** (mode lokal, tanpa panggilan API berbayar); "Paksa ulang (force)" juga default mati sehingga hasil tersimpan ditampilkan dari cache. Hanya judul/deskripsi tersanitasi/nama kursus/deadline yang dikirim ke AI; cookie/session/credential tidak pernah dikirim.
  - **Checklist pengerjaan**: toggle item via `PATCH /api/v1/intelligence/checklist/{item_id}` dengan progres `selesai/total`.
  - **Submission & pengumpulan**: daftar draft submission untuk tugas, buat draft (`POST /api/v1/submissions`), lalu alur manusiawi:
    1. `prepare` — mengisi `file_path` (relatif terhadap `workspace/submissions/`) atau URL submission (`POST /api/v1/submissions/{id}/prepare`).
    2. `approve` / `reject` — persetujuan eksplisit pengguna.
    3. `confirm-uploaded` — konfirmasi setelah pengguna mengunggah manual di E-Learning (`POST /api/v1/submissions/{id}/confirm-uploaded`), yang juga menandai tugas selesai.
  - Tidak ada upload/submit otomatis ke Moodle dari dashboard.

### 3. Laporan & Notifikasi
- **Notifikasi deadline**: preview `GET /api/v1/notifications/deadlines?horizon_days=N&include_overdue=...` (horizon 1–365).
- **Kirim notifikasi**: `POST /api/v1/notifications/dispatch` ke kanal konsol. Checkbox **Dry-run aktif secara default** sehingga klik pertama hanya preview dan tidak mengirim/mencatat apa pun.
- **Laporan akademik**: tab Harian (`GET /api/v1/reports/daily`) dan Mingguan (`GET /api/v1/reports/weekly`) dengan periode WIB, jumlah tugas terkait, teks laporan, dan tombol salin ke clipboard.

### 4. Sinkronisasi & Log
- Status sesi E-Learning + tombol **Attach Browser** / **Cek status sesi**.
- Form **Sync Academic Monitor (read-only)**: `max_courses` (1–100), `max_assignments_per_course` (1–200), `include_materials`, `sync_type` (`manual`/`full`/`incremental`), dengan dialog konfirmasi sebelum `POST /api/v1/monitor/sync`. Monitor tidak menimpa `status`/`priority` manual pengguna.
- Tabel riwayat sinkronisasi (`GET /api/v1/monitoring/history?limit=20`) dan log aktivitas terbaru (`GET /api/v1/logs?limit=50`).

## Keamanan & privasi frontend

- **Anti-XSS**: semua data dari API di-escape melalui `esc()` sebelum masuk template HTML; teks laporan/toast/status memakai `textContent`; URL eksternal hanya ditampilkan jika skemanya `http(s)`.
- **Tanpa aset eksternal**: tidak ada CDN, font remote, analytics, atau request ke host selain `127.0.0.1:8000`. Tema disimpan di `localStorage` (`utdi-theme`).
- **Tidak ada data sensitif**: dashboard hanya memanggil endpoint data akademik/agregat; tidak pernah meminta/menampilkan password, cookie, `sesskey`, `MoodleSession`, `cf_clearance`, atau API key.
- **Default aman**: analisis AI nonaktif, notifikasi `dry_run` aktif, submission tidak pernah mengunggah otomatis, sinkronisasi butuh konfirmasi dan hanya read-only.

## Endpoint yang dipakai

- `GET /api/v1/intelligence/summary`, `/deadlines`, `/assignments/{id}`, `POST /assignments/{id}/analyze`, `PATCH /checklist/{item_id}`
- `GET/POST /api/v1/submissions`, `POST /api/v1/submissions/{id}/prepare|approve|reject|confirm-uploaded`
- `GET /api/v1/courses?limit=200`, `GET /api/v1/notifications/deadlines`, `POST /api/v1/notifications/dispatch`, `GET /api/v1/reports/daily|weekly`
- `GET /api/v1/monitoring/summary|history`, `GET /api/v1/logs`, `POST /api/v1/monitor/sync`
- `GET /api/v1/authentication/status`, `POST /api/v1/authentication/start`

## Testing

Test dashboard ada di `tests/test_dashboard.py` (5 test):

1. `/dashboard` dan `/dashboard/` mengembalikan HTML dengan branding dan keempat view.
2. Tidak ada referensi aset eksternal/CDN di HTML, CSS, maupun JS.
3. Aset lokal (`dashboard.css`, `dashboard.js`, `favicon.svg`) tersaji dengan content-type benar; aset hilang → 404.
4. `/` tetap JSON, memuat "UTDI" dan tautan `/dashboard`.
5. Analisis AI default nonaktif (`analyze-use-ai` tidak `checked`) dan helper `esc()` tersedia.

Jalankan seluruh suite:

```bash
.venv\Scripts\python.exe -m pytest tests -q
# 81 passed
```

## Verifikasi live (read-only)

Diverifikasi pada server lokal dengan DB asli dan Chrome CDP (`authenticated`, `https://elearning.utdi.ac.id/my/`) menggunakan browser headless terpisah:

- `/dashboard`: 200, 0 console error, 0 request gagal.
- Ringkasan: 6 kartu statistik, badge 36 tugas aktif, deadline terdekat `KLIK PENGUMPULAN MATERI PRESENTASI`, status sesi "Tersambung".
- Deadline: 36 baris aktif; pencarian, filter urgensi (30 terlambat), `include_completed=true` + limit 100 (112 total), dan reset filter berfungsi.
- Detail tugas #105: analisis Gemini `gemini-3.5-flash-lite` tampil, 3 key points, checklist 0/3, checkbox AI/force tidak tercentang, belum ada draft submission.
- Laporan & Notifikasi: laporan harian 30 tugas, mingguan 34 tugas, preview 7 hari = 34 notifikasi, horizon 14 hari = 36 notifikasi, dispatch `dry_run` → "Dry-run selesai: 36 notifikasi ... tidak ada yang dikirim/dicatat".
- Sinkronisasi: sesi `authenticated`, riwayat 2 baris, log 6 baris, tombol sync tersedia.
- Tema terang → gelap berfungsi.
- Tidak ada mutasi data: `activity_logs` tetap 6, `submissions` tetap 0, checklist tugas #105 tetap 0/3, total tugas tetap 112 (36 aktif, 76 selesai, 30 terlambat).

## Keterbatasan

- Dashboard hanya untuk bind localhost (`127.0.0.1`), belum ada autentikasi/halaman login dashboard.
- Filter teks/urgensi pada tabel deadline bekerja di sisi klien atas data yang dimuat (maksimal 200 sesuai batas API); belum ada pagination server-side.
- Sinkronisasi penuh berjalan sinkron dalam satu request HTTP; jangan tutup tab/Chrome selama proses.
- Analisis AI memerlukan API key aktif dan kuota; default UI sengaja lokal untuk menghindari biaya tak sengaja.
- Notifikasi masih kanal konsol; belum ada penjadwal otomatis atau Telegram.
- Upload file ke Moodle tetap manual; dashboard hanya mencatat workflow persetujuan dan konfirmasi.

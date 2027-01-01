# SUBMISSION_NOTIFICATION_REPORTS.md

Fase 5 menambahkan **Submission Workflow dengan persetujuan manusia**, **Notification Manager** (kanal konsol), dan **Laporan Akademik Harian/Mingguan**.

## Komponen

| File | Fungsi |
|---|---|
| `core/services/submission_workflow_service.py` | Workflow `prepare → approve/reject → confirm-uploaded`, validasi path/URL file, audit log |
| `core/services/notification_service.py` | Preview & dispatch notifikasi deadline (konsol) dengan dukungan `dry_run` |
| `core/services/report_service.py` | Laporan harian dan mingguan dari Deadline Intelligence |
| `core/api/v1/workflow_routes.py` | Endpoint workflow submission, notifikasi, dan laporan |
| `core/schemas.py` | Schema request/response Fase 5 |
| `tests/test_phase5.py` | 11 test Fase 5 (isolated DB, file sementara, API) |

Tidak ada tabel baru pada Fase 5; total tabel database tetap **9**. Semua status disimpan pada `submissions` dan `activity_logs` yang sudah ada.

## Submission Workflow

Prinsip utama: **tidak ada submit/upload otomatis ke E-Learning**. Pengguna tetap mengunggah file secara manual di browser; sistem hanya mencatat status dan menyediakan guard persetujuan.

```
submission (unverified, not_submitted)
   │
   ├─ POST /submissions/{id}/prepare   → file divalidasi, status → pending_approval
   │
   ├─ POST /submissions/{id}/approve   → approved
   ├─ POST /submissions/{id}/reject    → rejected
   │
   └─ (setelah approved + upload manual oleh user)
        POST /submissions/{id}/confirm-uploaded
          → submission_status=submitted, verification_status=verified,
            submitted_at diisi, assignment → completed
```

Aturan:

- `prepare` menerima `file_path` relatif terhadap `workspace/submissions/` atau path absolut yang berada di dalamnya. Path traversal (`../`), file di luar folder, dan file yang tidak ada ditolak `422`.
- `file_path` boleh dikosongkan bila submission sudah punya `submitted_file` sebelumnya (mis. hanya memperbarui URL).
- `submission_url` harus `http://` atau `https://`, maksimal 500 karakter; jika kosong memakai `assignment_url` dari tugas.
- `approve`/`reject` hanya bisa dilakukan saat `verification_status=pending_approval`; selain itu `409`.
- `confirm-uploaded` hanya bisa dilakukan saat `verification_status=approved`; belum approved atau sudah dikonfirmasi → `409`.
- `confirm-uploaded` menandai tugas terkait `completed` (idempoten: bila sudah completed tidak diubah lagi).
- Semua aksi dicatat di `activity_logs` dengan ID submission, nama file, dan status — tidak menyimpan isi file, cookie, atau credential.

### Endpoint workflow

| Method | Path | Body | Hasil |
|---|---|---|---|
| `POST` | `/api/v1/submissions/{id}/prepare` | `{"file_path": "tugas.pdf", "submission_url": null}` (opsional) | `SubmissionResponse` (`pending_approval`) |
| `POST` | `/api/v1/submissions/{id}/approve` | – | `SubmissionResponse` (`approved`) |
| `POST` | `/api/v1/submissions/{id}/reject` | – | `SubmissionResponse` (`rejected`) |
| `POST` | `/api/v1/submissions/{id}/confirm-uploaded` | `{"submission_url": "..."}` (opsional) | `SubmissionResponse` (`submitted`, `verified`) |

Error yang mungkin: `404` (submission tidak ada), `409` (transisi status tidak valid/sudah selesai), `422` (path/URL/file tidak valid).

## Notification Manager

- `GET /api/v1/notifications/deadlines?horizon_days=7&include_overdue=true`
  - Preview notifikasi untuk tugas aktif dalam horizon (default 7 hari, 1–365). Tugas selesai, `no_deadline`, dan deadline di luar horizon tidak disertakan.
  - `include_overdue=false` mengecualikan tugas terlambat.
  - Setiap item: `assignment_id`, `title`, `course_code`, `course_name`, `deadline`, `urgency`, `suggested_priority`, `message`.
  - Format pesan: `[LABEL] Judul — KODE — deadline DD-MM-YYYY HH:MM WIB (sisa/terlambat ...)`, disanitasi dengan `SecurityManager.sanitize_log`.
- `POST /api/v1/notifications/dispatch`
  - Body: `{"horizon_days": 7, "include_overdue": true, "dry_run": false}` (opsional).
  - `dry_run=true`: hanya mengembalikan preview (`dispatched_count=0`), tidak menulis log/aktivitas.
  - `dry_run=false`: mengirim ke kanal `console` (log INFO tersanitasi) dan mencatat satu `activity_logs` (`module=NotificationManager`, `action=notify_deadline`) berisi jumlah notifikasi dan horizon — **tanpa judul/isi tugas**.
  - Kanal Telegram belum diimplementasikan (menunggu konfigurasi token dan persetujuan user).

## Laporan Akademik

- `GET /api/v1/reports/daily` — periode hari berjalan (00:00–24:00 WIB), berisi ringkasan deadline dan tugas `overdue`/`due_today`.
- `GET /api/v1/reports/weekly` — periode 7 hari mulai hari berjalan (WIB), berisi `overdue` dan tugas dengan deadline ≤ akhir periode.
- Response: `report_type`, `generated_at`, `period_start`, `period_end` (UTC aware), `timezone`, `summary` (format sama dengan `/intelligence/summary`), `items[]`, dan `text` (laporan teks siap tampil, maksimal 4000 karakter).

## Keamanan

- Tidak ada request ke Moodle/E-Learning dari layanan Fase 5; submission tidak pernah mengunggah file otomatis.
- Path file dibatasi ke `workspace/submissions/` melalui `SecurityManager.validate_path`.
- Pesan notifikasi dan log disanitasi dari pola `password=`, `api_key=`, `token=`, `secret=`.
- Activity log notifikasi tidak memuat judul atau isi instruksi tugas.
- `dry_run` tidak mengubah database.

## Test & Verifikasi Live (2027-01-02)

### Automated test

- `tests/test_phase5.py`: **11 test** — workflow service (happy path, reject, path traversal, file hilang, URL tidak valid, guard 409/404, cascade status tugas), notifikasi (filter horizon/overdue, format pesan, sanitasi, `dry_run`, audit log aman), laporan harian/mingguan dan DB kosong, API workflow/notifikasi/laporan.
- Total suite: **76 passed**, `compileall` OK.

### Live read-only pada DB asli

Database hasil sync penuh: 10 kursus, 112 tugas, 97 materi.

- `GET /api/v1/submissions` → 0 submission (belum ada data submission di DB asli).
- `POST /api/v1/submissions/999999/prepare` → `404` (error path, tanpa mutasi).
- `GET /api/v1/notifications/deadlines?horizon_days=7&include_overdue=true` → total **34** (overdue 30, due_soon 3, upcoming 1).
- `POST /api/v1/notifications/dispatch` dengan `{"dry_run": true}` → `channel=console`, `total=34`, `dispatched_count=0`.
- `GET /api/v1/reports/daily` → 30 item (overdue), teks 1916 karakter; periode 2027-01-01T17:00Z–2027-01-02T17:00Z (02-01-2027 WIB).
- `GET /api/v1/reports/weekly` → 34 item, teks 1924 karakter; periode 2027-01-01T17:00Z–2027-01-08T17:00Z.
- Jumlah `activity_logs` sebelum dan sesudah `dry_run` tetap 6 (tidak ada mutasi).

## Keterbatasan

- Upload file ke Moodle tetap manual oleh pengguna di browser; belum ada otomatisasi upload (menunggu observasi halaman `editsubmission` dan persetujuan).
- Notifikasi hanya kanal konsol; Telegram/email belum dibuat.
- Belum ada penjadwal otomatis (cron) untuk dispatch notifikasi/laporan; endpoint dapat dipanggil manual atau dijadwalkan kemudian.
- Workflow submission, notifikasi (`dry_run` default di UI), dan laporan sudah tersedia di dashboard `/dashboard` (tab Laporan & Notifikasi dan drawer detail tugas; lihat `docs/DASHBOARD.md`).

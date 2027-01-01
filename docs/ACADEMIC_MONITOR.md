# ACADEMIC_MONITOR.md

Academic Monitor membaca data E-Learning UTDI secara **read-only** dan menyimpannya ke database lokal.

## Komponen

| File | Fungsi |
|---|---|
| `browser/moodle_parser.py` | Parser HTML murni (BeautifulSoup) — dapat diuji dengan fixture tanpa browser |
| `browser/academic_monitor.py` | Orkestrasi sync: navigasi read-only via Playwright, upsert DB, sync history, activity log |
| `core/api/v1/monitor_routes.py` | Endpoint `POST /api/v1/monitor/sync` |
| `tests/test_monitor.py` + `tests/fixtures/` | Test parser, sync service, dan API dengan HTML tersanitasi |

## Alur Sync

1. Validasi `sync_type` (`manual`, `full`, `incremental`).
2. Cek browser berjalan dan sesi `AUTHENTICATED` (jika tidak → HTTP 409).
3. Buka `https://elearning.utdi.ac.id/my/`, kumpulkan link kursus `course/view.php?id=...`.
4. Untuk tiap kursus (dibatasi `max_courses` bila diisi):
   - Buka halaman kursus, ambil nama kursus dari `h1` dan aktivitas dari `li.activity`.
   - Upsert `courses` dengan `course_code = MOODLE-<course_id>`.
   - Aktivitas `resource`/`url` → upsert `materials` (dedupe berdasarkan `source_url`), tipe disimpulkan dari ikon Moodle (`pdf`, `slides`, `docx`, `link`, `other`).
   - Aktivitas `assign` → buka halaman detail tugas (dibatasi `max_assignments_per_course`), parse judul (breadcrumb), deskripsi (`#intro .no-overflow`), `Opened:`/`Due:` dari `[data-region="activity-dates"]` (dikonversi WIB → UTC), status pengumpulan dari tabel status.
   - Upsert `assignments` berdasarkan `(course_id, title)`.
5. Kembali ke dashboard, tutup `sync_history` (`completed`/`failed`), tulis `activity_logs`.

## Perilaku Sync

- **Idempotent**: menjalankan ulang tidak menggandakan kursus/tugas/materi.
- **Preserve user state**: pada tugas yang sudah ada, `status` dan `priority` yang diubah pengguna tidak ditimpa; hanya metadata sumber (`description`, `deadline`, `assignment_url`, `created_at_source`, `last_synced_at`) yang diperbarui.
- Status awal tugas baru: `completed` bila status pengumpulan mengandung "submitted"/"graded"/"complete", `overdue` bila deadline sudah lewat, selain itu `not_started`.
- **Error parsial**: kegagalan satu kursus/tugas dicatat di `errors` dan `sync_history.error_message`; item lain tetap diproses.
- **Read-only ketat**: hanya navigasi GET ke dashboard/kursus/tugas; tidak klik submit, tidak mengisi form, tidak logout.
- Cookie/sesskey/password/data pribadi tidak pernah ditulis ke log, dokumen, atau database.

## Endpoint

`POST /api/v1/monitor/sync`

Body opsional (JSON):

```json
{
  "max_courses": 1,
  "max_assignments_per_course": 1,
  "include_materials": true,
  "sync_type": "manual"
}
```

- `max_courses`: 1–100 (kosong = semua kursus di dashboard).
- `max_assignments_per_course`: 1–200 (kosong = semua tugas).
- Response `MonitorSyncResponse`: `sync_id`, `status`, `courses_synced`, `assignments_synced`, `materials_synced`, `records_processed`, `errors`.

Contoh PowerShell (server + Chrome CDP harus aktif & login):

```powershell
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/v1/monitor/sync' `
  -ContentType 'application/json' -Body '{"max_courses":1,"max_assignments_per_course":1}'
```

Error yang mungkin:
- `409` — browser belum jalan / belum authenticated / dashboard tidak memuat kursus.
- `422` — `sync_type` atau batas tidak valid.
- `502` — kegagalan navigasi/parse fatal (sync history dicatat `failed`).

## Hasil Verifikasi Live (2027-01-01)

- Request `{"max_courses":1,"max_assignments_per_course":1}` dengan sesi Chrome CDP:
  `status: completed`, `courses_synced: 1`, `assignments_synced: 1`, `materials_synced: 17`, `errors: []`.
- Sync penuh tanpa batas: `status: completed`, 10 kursus, 121 aktivitas tugas diproses → **112 record tugas unik** (judul duplikat dalam kursus yang sama di-upsert), 97 materi, 0 error (333 detik).
- Data tersimpan di `database/academic_assistant.db` dan dapat dibaca lewat `GET /api/v1/courses`, `/assignments`, `/materials`, `/monitoring/history`.
- Deadline tugas ter-parse dan terkonversi dengan benar (contoh: `Due 10 October 2026 23:59 WIB` → `2026-10-10T16:59:00Z`).
- `logs/app.log` tetap bersih dari sesskey/cookie/nama/NIM.
- Test suite: **76 passed** (48 test lama + 17 test Fase 4 intelligence + 11 test Fase 5 workflow/notifikasi/laporan).

## Keterbatasan

- `lecturer`, `semester`, `academic_year` belum diisi (belum ada parser terverifikasi; nama dosen masih menyatu di `course_name`).
- Halaman `editsubmission` belum diobservasi; monitor tidak membuat/mengubah baris `submissions`.
- Perubahan struktur HTML Moodle dapat membuat parser perlu disesuaikan (fixture test membantu mendeteksi regresi).
- Sinkronisasi penuh semua kursus memerlukan waktu karena membuka halaman detail tiap tugas satu per satu; gunakan batas parameter bila perlu.

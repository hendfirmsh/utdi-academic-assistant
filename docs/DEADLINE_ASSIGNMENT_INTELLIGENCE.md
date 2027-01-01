# DEADLINE_ASSIGNMENT_INTELLIGENCE.md

Fase 4 menambahkan **Deadline Intelligence** dan **Assignment Intelligence** di atas data hasil Academic Monitor.

## Komponen

| File | Fungsi |
|---|---|
| `core/services/deadline_service.py` | Klasifikasi urgensi, pengurutan deadline, ringkasan (timezone Asia/Jakarta) |
| `agent/ai_assignment_worker.py` | Analisis instruksi via Claude/Gemini API + fallback heuristik lokal, redaksi data sensitif |
| `core/services/assignment_intelligence_service.py` | Detail tugas, persistensi analisis + checklist, toggle checklist |
| `core/api/v1/intelligence_routes.py` | Endpoint `/api/v1/intelligence/*` |
| `tests/test_intelligence.py` | 17 test: deadline, AI worker (mock HTTP), service, API |
| `core/database/models.py` | Tabel baru `assignment_analyses` dan `checklist_items` |

Total tabel database kini **9**; `init_db()` (`create_all`) otomatis menambahkan dua tabel baru tanpa menghapus data lama.

## Deadline Intelligence

Urgensi dihitung relatif terhadap waktu sekarang (UTC) dan tanggal lokal `Asia/Jakarta`:

| Urgensi | Kondisi (tugas belum selesai) | Saran prioritas (`suggested_priority`) |
|---|---|---|
| `overdue` | deadline sudah lewat | `critical` |
| `due_today` | deadline hari ini (WIB), belum lewat | `critical` |
| `due_soon` | sisa waktu <= 3 hari | `high` (atau `critical` bila <= 24 jam) |
| `upcoming` | sisa waktu <= 7 hari | `medium` |
| `later` | sisa waktu > 7 hari | `low` |
| `no_deadline` | tidak punya deadline | `normal` |
| `completed` | status tugas `completed` | `low` |

- `priority` milik pengguna **tidak diubah**; `suggested_priority` hanya rekomendasi terhitung.
- Daftar default mengecualikan tugas selesai dan mengurutkan tugas aktif berdasarkan deadline terdekat (tanpa deadline di akhir).
- `include_completed=true` menempatkan tugas selesai setelah tugas aktif.
- `hours_remaining` bernilai negatif untuk tugas overdue.
- `deadline` dikembalikan dalam UTC aware (`Z` / `+00:00`).

## Assignment Intelligence & Checklist

- Analisis instruksi menghasilkan `summary`, `key_points`, dan `checklist` (3–10 langkah).
- Checklist disimpan di `checklist_items` dengan status `completed`, urutan, dan sumber (`ai` / `heuristic`).
- Re-analisis (`force=true`) mengganti checklist tetapi **mempertahankan status selesai** item dengan teks yang sama.
- Analisis pertama di-cache; panggilan berikutnya mengembalikan `from_cache: true` kecuali `force=true`.
- Aktivitas `analyze` dan `checklist_update` dicatat di `activity_logs` hanya berisi ID tugas, provider, dan jumlah item — tanpa isi instruksi atau data sensitif.

## AI Assignment Worker & Keamanan

- Provider dipilih via `AI_PROVIDER` (`auto`, `anthropic`, `gemini`, `local`) atau `AI_MODEL` untuk override model.
- `auto` memilih Anthropic bila `CLAUDE_API_KEY` valid, lalu Gemini bila `GEMINI_API_KEY` valid, else `local`.
- Default model: Anthropic `claude-3-5-haiku-latest`, Gemini `gemini-3.5-flash-lite` (model `gemini-2.0-flash` dan `gemini-2.5-flash` sudah tidak tersedia untuk akun baru saat verifikasi).
- Bila tidak ada key, `use_ai=false`, atau panggilan AI gagal, sistem memakai **fallback heuristik lokal** dan mengembalikan `warning` yang aman (tanpa detail rahasia).
- Yang dikirim ke AI API hanya: judul tugas, deskripsi (maks. 6000 karakter), nama kursus, dan deadline. **Cookie, session, password, API key, dan data browser tidak pernah dikirim.**
- Redaksi otomatis sebelum mengirim prompt: `sesskey=...`, `password=...`, `token=...`, `api_key=...`, `secret=...`, `cookie=...`, `sessionid=...`, `MoodleSession=...`, `cf_clearance=...`, dan `Bearer ...`.
- API key hanya dikirim lewat header (`x-api-key` / `x-goog-api-key`), tidak lewat URL, prompt, log, atau response.
- Log kegagalan AI hanya mencatat nama provider dan tipe exception.

## Endpoint

### `GET /api/v1/intelligence/deadlines`
Query opsional: `include_completed` (default `false`), `course_id`, `horizon_days` (1–365), `limit` (1–200, default 50).
Response: `{generated_at, timezone, total, items[]}` dengan field item: `assignment_id`, `title`, `course_id`, `course_code`, `course_name`, `deadline`, `status`, `priority`, `suggested_priority`, `urgency`, `is_overdue`, `hours_remaining`, `description_preview`.

### `GET /api/v1/intelligence/summary`
Response: `total_assignments`, `active_assignments`, `completed_assignments`, `overdue`, `due_today`, `due_soon`, `upcoming`, `later`, `no_deadline`, `due_within_24h`, `due_within_7d`, `next_deadline` (tugas aktif terdekat yang belum lewat, atau `null`).

### `GET /api/v1/intelligence/assignments/{assignment_id}`
Response: `assignment`, `course`, `deadline_info`, `analysis` (atau `null`), `checklist[]`. `404` bila tugas tidak ada.

### `POST /api/v1/intelligence/assignments/{assignment_id}/analyze`
Body opsional:
```json
{"use_ai": true, "force": false}
```
Response: detail tugas + `analysis`, `checklist`, `from_cache`, `warning`.

### `PATCH /api/v1/intelligence/checklist/{item_id}`
Body: `{"completed": true}`. Response: item checklist terbaru. `404` bila item tidak ada.

## Hasil Verifikasi

### Sync penuh (live, 2027-01-01)
- `POST /api/v1/monitor/sync` tanpa batas: `status=completed`, 10 kursus, 121 aktivitas tugas diproses, **112 record tugas unik** tersimpan (9 judul duplikat dalam kursus yang sama di-upsert), 97 materi, 0 error.
- Snapshot `GET /api/v1/intelligence/summary` (23:58 WIB): total 112, aktif 36, selesai 76, overdue 30, due_today 0, due_soon 1, upcoming 3, later 2, due_within_24h 0, due_within_7d 4, `next_deadline` tugas 105 (deadline 2027-01-04T03:30Z).
- `GET /api/v1/intelligence/deadlines?limit=5` mengembalikan tugas overdue terurut dengan benar.

### Analisis & checklist (live)
- Analisis lokal (`use_ai=false`) tugas 105: provider `local`, 5 checklist; toggle item on/off berhasil.
- Analisis AI end-to-end (`use_ai=true, force=true`) tugas 105: provider `gemini`, model `gemini-3.5-flash-lite`, `warning=null`, 3 checklist tersimpan dengan `source=ai`; ringkasan dan key points terbentuk.
- Uji konektivitas AI dengan prompt sintetis juga berhasil (`used_ai=true`, provider `gemini`).
- Database: `assignment_analyses=1`, `checklist_items=3`, data kursus/tugas/materi tetap utuh.
- Audit: `logs/app.log` dan `activity_logs` tidak memuat API key, `sesskey`, `MoodleSession`, `cf_clearance`, password, atau isi instruksi tugas.

### Automated test
- **65 passed** (17 test Fase 4 + 48 test sebelumnya), `compileall` OK.
- Test AI memakai `httpx.MockTransport` sehingga tidak melakukan panggilan jaringan nyata; test database memakai DB sementara.

## Keterbatasan

- Kualitas analisis AI bergantung pada model/kuota API; fallback lokal hanya heuristik berbasis kata kunci dan daftar langkah umum.
- Deadline yang tidak ada di halaman Moodle tetap `no_deadline` (tidak ditebak).
- Frontend dashboard untuk menampilkan deadline/checklist sudah tersedia di `/dashboard` (lihat `docs/DASHBOARD.md`); analisis AI default nonaktif dan harus dicentang manual.
- `lecturer`, `semester`, `academic_year` masih kosong; belum ada parser terverifikasi.

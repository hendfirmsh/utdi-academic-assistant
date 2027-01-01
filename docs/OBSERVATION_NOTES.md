# OBSERVATION_NOTES.md

Catatan observasi read-only E-Learning UTDI setelah login terverifikasi (2027-01-01). **Tanpa data pribadi, cookie, atau sesskey.** Screenshot/HTML mentah ada di `cache/obs/` (lokal, gitignored).

## Pola URL

| Halaman | Pola | Catatan |
|---|---|---|
| Site root | `https://elearning.utdi.ac.id/` | Saat login redirect ke `/my/`; saat tamu menampilkan "You are not logged in. (Log in)" |
| Dashboard | `/my/` | Title: `Dashboard`; h1: `E-Learning UTDI: Dashboard` |
| Login | `/login/index.php` | Form login Moodle |
| Logout | `/login/logout.php?sesskey=...` | **Jangan pernah log/simpan URL ini** (mengandung sesskey) |
| Kursus | `/course/view.php?id=<courseid>` | Contoh id 4 digit |
| Tugas | `/mod/assign/view.php?id=<cmid>` | Link pengumpulan: `...&action=editsubmission` |
| Materi/file | `/mod/resource/view.php?id=<cmid>` | Resource Moodle |
| Forum / presensi | `/mod/forum/view.php?id=...`, `/mod/attendance/view.php?id=...` | Terlihat di halaman kursus |

## Indikator Login (untuk `AuthenticationManager`)

Terverifikasi dari DOM nyata:

- **Login**: ada `a[href*="login/logout.php"]`; tidak ada `form#login` / `input[name="username"]` / `input[name="password"]`; tidak ada link teks "Log in"; teks "you are not logged in" tidak ada.
- **Tamu (logged out)**: teks `You are not logged in. (Log in)` dan link `a[href*="login/index.php"]` dengan teks `Log in`; tidak ada link logout.
- **Cloudflare challenge**: title `Just a moment...` / `Performing security verification`; URL `challenges.cloudflare.com` / `/cdn-cgi/challenge-platform`.

## Dashboard (`/my/`)

- Link kursus: `a[href*="course/view.php"]` — muncul di blok "Course overview" dan sidebar "My courses".
- Link tugas langsung: `a[href*="mod/assign/view.php"]` (mis. "Add submission" → `&action=editsubmission`).
- Info kursus di card: nama kursus, kategori, progress (`NN% complete`).
- Data pribadi (nama/NIM) muncul di top bar — jangan disimpan ke log/dokumen.

## Halaman Kursus (`/course/view.php?id=...`)

- Section: `li.section` (contoh teramati: 17 section).
- Aktivitas: `a[href*="/mod/"]`; ekstraksi modtype+id dengan regex `/mod/([a-z]+)/view\.php\?id=(\d+)`.
- Mod type teramati: `forum`, `attendance`, `resource`, `assign`.
- Teks link biasanya berisi nama aktivitas + label tipe (mis. "Assignment", "File", "Attendance").
- Tanggal aktivitas **tidak** muncul konsisten di halaman kursus (`[data-region="activity-dates"]` kosong di halaman kursus) — ambil dari halaman detail tugas.

## Halaman Detail Tugas (`/mod/assign/view.php?id=...`)

- `document.title`: `<shortname>: <judul tugas>`.
- `h1`: nama lengkap kursus.
- `#intro`: deskripsi tugas + daftar lampiran/instruksi.
- `[data-region="activity-dates"]`: berisi `Opened: <hari>, <tgl> <bln> <thn>, <jam> <AM/PM>` dan `Due: ...`.
  Contoh format: `Due: Tuesday, 5 January 2027, 12:00 AM` (format locale Inggris; konversi ke zona waktu situs perlu diverifikasi).
- `[data-region="activity-information"]`: berisi tanggal yang sama + tombol "Mark as done".
- Status pengumpulan tampil sebagai baris tabel di konten:
  - `Submission status` → `No attempt` (contoh teramati)
  - `Grading status` → `Not graded`
  - `Time remaining` → mis. `3 days`
- Tombol/link pengumpulan: `a[href*="action=editsubmission"]` atau tombol submit pada form; keberadaan dan labelnya tergantung status/izin pengumpulan.
- `form#mform1` / `input[type="file"]` **tidak** ada di halaman view biasa; form upload baru muncul di halaman `action=editsubmission` (belum diobservasi karena read-only).

## Catatan Keamanan Observasi

- Jangan menyimpan username/password/sesskey/cookie ke database, log, dokumen, atau respons API.
- Sesi login berada di profil Chrome `data/browser-profile/` (gitignored).
- Chrome harus tetap terbuka selama sesi dipakai (MoodleSession session-only).

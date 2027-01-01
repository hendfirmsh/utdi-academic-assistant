# PHASE_B_VERIFICATION_REPORT.md

Verifikasi login nyata & observasi read-only E-Learning UTDI — 2027-01-01.

## Ringkasan

Login ke E-Learning UTDI **berhasil diverifikasi** dengan sesi manual pengguna. Tidak ada bypass Cloudflare/CAPTCHA: verifikasi Turnstile dan login diselesaikan sendiri oleh pengguna di jendela browser biasa.

## Kendala yang ditemukan & solusinya

1. **Cloudflare Turnstile loop pada browser otomatis.** Bundled Chromium, Chrome (Playwright launch), dan Firefox (belum terpasang untuk versi Playwright ini) kesulitan melewati halaman "Performing security verification".
   - Solusi: buka **Chrome normal tanpa flag otomasi** dengan profil aplikasi (`scripts/launch_chrome_debug.py`), pengguna menyelesaikan verifikasi + login manual.
2. **`MoodleSession` adalah session cookie** (`expires_utc = 0`), hilang saat Chrome ditutup. `cf_clearance` persisten, tetapi sesi Moodle tidak.
   - Solusi: Chrome dibiarkan tetap terbuka dengan remote debugging (`--remote-debugging-port=9222`, bind `127.0.0.1`); backend attach lewat **CDP** (`BROWSER_CDP_URL=http://127.0.0.1:9222`). `POST /api/v1/browser/stop` hanya **disconnect** dan tidak menutup Chrome.
3. **False positive deteksi auth.** Heuristic lama (host + bukan path login) menganggap halaman root "You are not logged in" sebagai `authenticated`.
   - Solusi: `AuthenticationManager` kini membaca bukti DOM (link logout `login/logout.php`, tidak ada form/link login, tidak ada teks "you are not logged in"). Diuji dengan regression test.

## Alur yang terbukti berjalan

1. `python scripts/launch_chrome_debug.py` → Chrome normal + profil `data/browser-profile/` + remote debugging `127.0.0.1:9222`.
2. Pengguna menyelesaikan Cloudflare + login manual di jendela tersebut dan **membiarkan jendela tetap terbuka**.
3. Server dijalankan dengan `BROWSER_CDP_URL=http://127.0.0.1:9222`.
4. `POST /api/v1/authentication/start` → attach via CDP, navigasi ke `https://elearning.utdi.ac.id/`, deteksi DOM → `authenticated: true`, URL akhir `https://elearning.utdi.ac.id/my/`.
5. `POST /api/v1/browser/stop` → disconnect; Chrome tetap hidup di `/my/`; `start` berikutnya attach lagi dan tetap `authenticated`.

## Hasil verifikasi

| Pemeriksaan | Hasil |
|---|---|
| `GET /api/v1/health` | `status: ok`, `database: connected` |
| `POST /api/v1/authentication/start` | `status: authenticated`, `authenticated: true`, `url: https://elearning.utdi.ac.id/my/` |
| Bukti DOM login | `a[href*="login/logout.php"]` ada; tidak ada form/link login; tidak ada teks "You are not logged in"; root redirect ke `/my/` |
| Persistensi disconnect/reconnect CDP | ✅ stop → Chrome alive (`Chrome/159`) → start → `authenticated: true` |
| Observasi dashboard | Course overview berisi 10+ kursus; link `course/view.php?id=...`; daftar tugas `mod/assign/view.php?id=...` |
| Observasi halaman kursus | Section (`li.section`) ada; mod types terlihat: `forum`, `attendance`, `resource`, `assign`; pola `/mod/<type>/view.php?id=<id>` |
| Observasi detail tugas | `#intro`, `[data-region="activity-dates"]` ("Opened: ... / Due: ..."), `[data-region="activity-information"]`, baris status "Submission status / No attempt", "Grading status / Not graded", "Time remaining" |
| Audit log | `logs/app.log` bersih dari `sesskey`, `MoodleSession`, `cf_clearance`, password, nama/NIM |
| Test suite | 32 passed (Python: `.venv\Scripts\python.exe -m pytest tests -q`) |

Detail selector & pola URL ada di `docs/OBSERVATION_NOTES.md` (tanpa data pribadi/kredensial).

## Keterbatasan

- Sesi login bergantung pada Chrome yang tetap terbuka karena `MoodleSession` session-only. Jika Chrome ditutup, sesi bisa hilang (Chrome sempat memulihkan tab+sesi, tetapi tidak dijamin).
- Deteksi `authenticated` masih berbasis sinyal DOM umum Moodle; belum diuji untuk kasus sesi kedaluwarsa di tengah jalan.
- `BROWSER_CDP_URL` hanya untuk Chromium/Chrome/Edge (CDP); Firefox/WebKit tidak mendukung CDP.
- Screenshot & HTML mentah hasil observasi disimpan lokal di `cache/obs/` (gitignored). File tersebut dapat memuat data pribadi/session token — **jangan di-commit atau dibagikan**.
- Cloudflare Turnstile tetap butuh intervensi manual (tanpa bypass).

## Langkah berikutnya

1. Implementasikan Academic Monitor read-only (scrape kursus & tugas) menggunakan selector yang sudah teramati, dengan fixture HTML tersanitasi untuk test.
2. Simpan hasil sinkronisasi ke tabel `courses`/`assignments`/`materials` yang sudah ada.
3. Lanjut ke Fase 4 (Deadline & Assignment Intelligence).

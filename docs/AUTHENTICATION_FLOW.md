# AUTHENTICATION_FLOW.md

## Authentication Workflow

1. User membuka Chrome normal dengan profil aplikasi dan remote debugging:
   `python scripts/launch_chrome_debug.py`
2. Di jendela Chrome tersebut, user menyelesaikan Cloudflare Turnstile dan login manual ke `https://elearning.utdi.ac.id/`. **Jendela jangan ditutup** (`MoodleSession` adalah session cookie).
3. Server dijalankan dengan `BROWSER_CDP_URL=http://127.0.0.1:9222`.
4. User memanggil `POST /api/v1/authentication/start`; backend attach via CDP, memeriksa DOM halaman, dan melaporkan status.
5. `POST /api/v1/browser/stop` hanya **disconnect** dari Chrome (Chrome tetap terbuka dan login tetap aktif).
6. Status `AUTHENTICATED` hanya jika ada bukti DOM positif: link logout (`login/logout.php`) ada, tidak ada form/link login, dan tidak ada teks "You are not logged in".

Alternatif tanpa CDP: `POST /api/v1/authentication/start` membuka browser Playwright sendiri (persistent profile). Ini bisa memicu loop Cloudflare pada browser otomasi; verifikasi tetap manual.

## Auth States (AuthStatus)

| Status | Arti |
|--------|------|
| NOT_INITIALIZED | Belum diinisialisasi / sudah di-stop |
| BROWSER_READY | Browser siap |
| WAITING_FOR_MANUAL_LOGIN | Menunggu login / verifikasi Cloudflare manual, atau halaman belum menunjukkan bukti login |
| AUTHENTICATED | Login terverifikasi lewat bukti DOM |
| SESSION_EXPIRED | Sesi kedaluwarsa (belum diimplementasikan penuh) |
| AUTHENTICATION_FAILED | Login gagal (belum diimplementasikan penuh) |
| BROWSER_ERROR | Error browser / halaman tidak tersedia |

## Deteksi

- **Cloudflare**: title `Just a moment...`, `Performing security verification`, `Attention Required`, `Cloudflare`, atau URL `challenges.cloudflare.com` / `/cdn-cgi/challenge-platform` → `WAITING_FOR_MANUAL_LOGIN`.
- **Login page**: URL/title mengandung `login`/`masuk` → `WAITING_FOR_MANUAL_LOGIN`.
- **Authenticated**: host `elearning.utdi.ac.id` + sinyal DOM positif (lihat `docs/OBSERVATION_NOTES.md`).
- **Tamu**: halaman root menampilkan "You are not logged in" → tetap `WAITING_FOR_MANUAL_LOGIN` (bukan false positive).

## Login Rules (wajib dipatuhi)

- Jangan minta password melalui chat/prompt.
- Jangan simpan password di source code.
- Jangan kirim password/cookie/sesskey ke API AI.
- Jangan otomatis selesaikan CAPTCHA / bypass Cloudflare.
- Jangan mengasumsikan login berhasil hanya karena URL/host cocok; gunakan bukti DOM.

## API Endpoints

- `POST /api/v1/authentication/start`
- `GET /api/v1/authentication/status`
- `POST /api/v1/authentication/confirm`
- `POST /api/v1/browser/stop`

# BROWSER_AUTOMATION.md

## Architecture

Browser Automation memakai **Playwright Python async API** (`async_playwright`) sebagai runtime terpisah dari Playwright MCP (MCP tetap dipakai untuk automation eksternal, tidak diubah).

```
BrowserManager (async)
  - start_browser() / close_browser()      (idempotent, state selalu di-reset)
  - navigate() / take_screenshot() / get_page()
  - get_title() / get_url() / get_browser_status()  (async)
  - mode launch biasa (BROWSER_ENGINE/BROWSER_CHANNEL) atau CDP attach (BROWSER_CDP_URL)
```

### Dua mode koneksi

1. **Launch** (default): Playwright membuka browser sendiri.
   - `BROWSER_ENGINE=chromium|firefox|webkit`
   - `BROWSER_CHANNEL=chromium|chrome|msedge` (untuk chromium)
2. **CDP attach** (`BROWSER_CDP_URL=http://127.0.0.1:9222`): menempel ke Chrome normal yang sudah dibuka pengguna lewat `scripts/launch_chrome_debug.py`. `close_browser()` hanya disconnect; Chrome dan sesi login tidak ditutup. Direkomendasikan untuk Cloudflare + Moodle (session cookie).

## Installation

```bash
cd "C:\Users\User\project\UTDI-Academic-Assistant"
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium
```

## Menjalankan mode CDP (login manual)

```powershell
# 1) Buka Chrome normal + remote debugging (profil data/browser-profile)
.venv\Scripts\python.exe scripts\launch_chrome_debug.py
# 2) Login manual di jendela Chrome, biarkan tetap terbuka
# 3) Jalankan server dengan CDP
$env:BROWSER_CDP_URL='http://127.0.0.1:9222'
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
# 4) Attach & cek
curl.exe -X POST http://127.0.0.1:8000/api/v1/authentication/start
```

Jika port debugging sudah aktif, `launch_chrome_debug.py` tidak membuka jendela baru.

## Configuration (env vars)

- `BROWSER_HEADLESS` — default `false` (headed untuk login manual)
- `BROWSER_TIMEOUT` — default `30000` ms (disarankan 60000 untuk halaman Cloudflare)
- `BROWSER_CHANNEL` — default `chromium`; `chrome` / `msedge` memakai browser terpasang
- `BROWSER_ENGINE` — default `chromium`; `firefox` / `webkit` butuh browser Playwright terpasang
- `BROWSER_CDP_URL` — kosong = launch; isi `http://127.0.0.1:9222` = attach ke Chrome yang sedang berjalan
- `BROWSER_DEBUG_PORT` — dipakai `scripts/launch_chrome_debug.py` (default 9222)

## Endpoints (FastAPI, async)

- `GET /api/v1/browser/status`
- `POST /api/v1/browser/start`
- `POST /api/v1/browser/stop`
- `POST /api/v1/authentication/start`
- `GET /api/v1/authentication/status`
- `POST /api/v1/authentication/confirm`

## Notes

- Playwright MCP tidak diubah; MCP dan Playwright Python adalah dua integrasi berbeda.
- Browser profile tersimpan di `data/browser-profile/` (gitignored).
- Semua method browser adalah `async`; endpoint FastAPI `async def` meng-`await`-nya.
- Test tidak menjalankan browser nyata; test memakai fake page dan profile sementara.
- Cookie `MoodleSession` bersifat session-only: Chrome harus tetap terbuka agar sesi login bertahan.
- Log console di-reconfigure ke UTF-8 agar error Playwright berisi karakter Unicode tidak memicu `UnicodeEncodeError`.

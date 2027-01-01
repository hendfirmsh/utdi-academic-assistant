# SESSION_SECURITY.md

## Session Persistence

- Persistent Chromium profile: `data/browser-profile/` (cookie & storage lokal).
- Di E-Learning UTDI, cookie `cf_clearance` persisten, tetapi `MoodleSession` adalah **session-only** (`expires_utc = 0`): hilang jika Chrome ditutup.
- Karena itu, mode yang direkomendasikan adalah **Chrome normal terbuka + CDP attach** (`scripts/launch_chrome_debug.py`, `BROWSER_CDP_URL`). Selama Chrome tetap terbuka, sesi login bertahan; `POST /api/v1/browser/stop` hanya disconnect.
- Jika Chrome ditutup, user mungkin perlu login manual ulang.
- `SessionManager(profile_dir=...)` dapat di-inject untuk test; test memakai direktori sementara sehingga tidak pernah menyentuh profile asli.

## Security Protections

1. `data/browser-profile/` di `.gitignore`.
2. `cache/` dan `logs/` di `.gitignore` (screenshot/HTML observasi bisa memuat data pribadi).
3. Cookie, sesskey, password tidak dicetak ke log (diverifikasi dengan audit `logs/app.log`).
4. Password tidak disimpan/dikirim ke API AI.
5. Session profile tidak diunggah ke backup publik.
6. Jangan mengekspor session storage.
7. Browser ditutup aman via `POST /api/v1/browser/stop` (mode CDP: disconnect saja).
8. API terikat localhost only (`--host 127.0.0.1`); remote debugging Chrome di-bind ke `127.0.0.1`.
9. `SessionManager.clear_session_with_confirmation` menolak menghapus profile default saat `PYTEST_CURRENT_TEST` aktif (guard keras terhadap test).

## Clearing Session

```python
# via API: POST /api/v1/browser/stop (mode CDP: hanya disconnect, bukan menghapus profil)
# hapus profil (butuh konfirmasi eksplisit; tolak otomatis saat pytest):
# SessionManager().clear_session_with_confirmation(confirm=True)
```

Jangan menghapus profile secara otomatis.

# TECHNICAL_RECONNAISSANCE.md

## A. Environment Audit

| Tool | Versi | Status |
|------|-------|--------|
| Python | 3.13.16 (venv), 3.14.5 tersedia | ✅ Tersedia |
| Node.js | v24.16.0 | ✅ Tersedia |
| npm | 11.17.0 | ✅ Tersedia |
| Git | 2.56.0.windows.1 | ✅ Tersedia |
| Claude Code | 2.1.358 | ✅ Tersedia |
| python-docx | 1.2.0 | ✅ Tersedia |
| lxml | 6.2.1 | ✅ Tersedia |
| playwright (Python) | 1.66.1 | ✅ Terpasang di `.venv` |
| pytest / fastapi | pytest 9.2.0 / fastapi 0.169.0 | ✅ Terpasang di `.venv` |
| Chromium browsers | chromium-1228, 1248, 1260 | ✅ Tersedia |
| Playwright MCP | — | ✅ Connected |

## B. Playwright MCP Status

Playwright MCP sudah terdaftar dan **Connected**. Browser Chromium tersedia dan dapat dijalankan. Tidak perlu instalasi ulang Playwright MCP.

## C. Observasi Website E-Learning UTDI

URL: `https://elearning.utdi.ac.id/`

### Hasil Observasi (Tanpa Login)

1. **Struktur halaman utama**: Tidak dapat diakses. Halaman menampilkan "Just a moment..." / "Performing security verification" dengan HTTP status 403.
2. **Sistem navigasi**: Tidak dapat diamati karena dibatasi Cloudflare.
3. **Halaman login**: Tidak tercapai karena diblokir sebelum halaman utama dapat dimuat.
4. **Sistem LMS**: Belum dapat dikonfirmasi karena halaman utama tidak dapat diakses.
5. **Elemen autentikasi**: Tidak terdeteksi.
6. **Dashboard mahasiswa**: Tidak dapat diakses tanpa autentikasi.
7. **Informasi publik**: Tidak ada informasi publik yang terdeteksi.
8. **Mekanisme keamanan**: **Cloudflare Turnstile** terdeteksi (challenges.cloudflare.com/turnstile). Ray ID: `a706d17afb81853b`.

### Kondisi Akhir Observasi

Browser berhenti pada halaman security verification Cloudflare (lihat `cache/pw_utdi_headed.png`). Tidak ada elemen login atau dashboard yang dapat diamati. **Perlu intervensi manual untuk menyelesaikan verifikasi Cloudflare atau login.**

### Tindak Lanjut (Tahap B — 2027-01-01)

Login manual berhasil di Chrome normal dengan profil aplikasi, lalu backend attach via CDP (`BROWSER_CDP_URL`). Dashboard mahasiswa, daftar kursus, halaman kursus, dan halaman detail tugas berhasil diamati secara read-only; ringkasan selector ada di `docs/OBSERVATION_NOTES.md`, laporan verifikasi di `docs/PHASE_B_VERIFICATION_REPORT.md`. Cloudflare tetap tidak di-bypass.

## D. Batasan Teknis

1. Cloudflare Turnstile mencegah otomatisasi browser tanpa intervensi manual.
2. Tidak ada endpoint API yang dapat dikonfirmasi tanpa akses ke halaman utama.
3. Struktur HTML, selector, dan URL internal belum diketahui.
4. Semua fitur yang membutuhkan akses ke dashboard mahasiswa belum dapat diverifikasi saat ini.

## E. Rekomendasi

Jika perlu melanjutkan observasi:
1. Selesaikan verifikasi Cloudflare secara manual di browser headed yang dibuka backend.
2. Login memakai kredensial secara manual di browser tersebut (jangan lewat chat AI).
3. Lakukan observasi read-only setelah login terverifikasi untuk memetakan selector LMS.

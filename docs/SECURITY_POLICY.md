# SECURITY_POLICY.md

## Strategi Keamanan

Keamanan adalah prioritas utama dalam UTDI Academic Assistant. Semua data sensitif dilindungi dengan lapisan berikut:

### 1. Penyimpanan Credential Lokal

- Username dan password E-Learning UTDI **tidak disimpan dalam source code**.
- Credential disimpan di file `.env` (lokal, tidak di-commit ke Git).
- File `.env` tercantum dalam `.gitignore`.
- `.env.example` disediakan sebagai template tanpa nilai asli.

### 2. Tidak Mengirim Password ke API AI

- Password dan session cookie **tidak dikirim** ke Claude API maupun Gemini API.
- AI hanya menerima instruksi tugas dan konten akademik (tanpa credential).
- Browser session dikelola secara lokal oleh Playwright, bukan melalui API AI.

### 3. Proteksi Browser Authentication State

- File estado autentikasi browser (storage state, cookies) disimpan secara lokal.
- File tersebut tidak diunggah ke mana pun dan tercantum dalam `.gitignore`.
- Akses ke file browser state dibatasi hanya untuk proses agen lokal.

### 4. Environment Variables

- Konfigurasi rahasia (API keys, database URL, secret key) menggunakan environment variables.
- File `.env.example` berisi kunci konfigurasi tanpa nilai asli.

### 5. Gitignore untuk File Sensitif

- `.env`, `*.db`, `*.sqlite`, `*.log`, `.playwright-mcp/`, dan workspace user-generated content diabaikan Git.

### 6. Pembatasan Akses Dashboard

- Dashboard melibatkan secret key untuk proteksi akses.
- Cloudflare Access dapat digunakan untuk melindungi dashboard jika diakses dari internet (tidak untuk domain kampus).

### 7. Audit Log Aktivitas Agen

- Semua aktivitas agen (navigasi, baca, unduh, unggah) dicatat ke log lokal.
- Log tidak mencakup password atau session cookie.

### 8. Human Approval Sebelum Final Submission

- Pengumpulan tugas **tidak dilakukan otomatis**.
- Pengguna harus menyetujui file yang akan diunggah sebelum final submission.
- Sistem memastikan status pengumpulan benar-benar berhasil setelah persetujuan pengguna.

### 9. CAPTCHA / Cloudflare Challenge

- Jika website UTDI menggunakan CAPTCHA atau Cloudflare challenge, intervensi manual diperlukan.
- Agen tidak mencoba melewati mekanisme keamanan apa pun.

## Risiko dan Mitigasi

| Risiko | Mitigasi |
|--------|----------|
| Credential bocor melalui source code | Tidak menyimpan credential di kode; gunakan `.env` |
| Session cookie dicuri | Simpan lokal, batasi akses file, tidak kirim ke AI API |
| Pengumpulan otomatis tanpa persetujuan | Wajib human approval sebelum submit |
| API key bocor | Gunakan environment variables, tidak commit ke Git |
| Cloudflare menghalangi otomatisasi | Intervensi manual, tidak bypass |
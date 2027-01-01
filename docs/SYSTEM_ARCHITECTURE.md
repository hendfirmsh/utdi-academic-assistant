# SYSTEM_ARCHITECTURE.md

## Arsitektur Sistem

UTDI Academic Assistant menggunakan modular architecture dengan 13 modul utama:

```
[ Dashboard Interface ]
         |
[ Notification Manager ]
         |
[ Core Engine ] <--+---> [ Authentication Manager ]
         |                    |
[ Academic Monitor ]         |
         |                    |
[ Course Manager ]           |
         |                    |
[ Assignment Manager ] <-----+
         |
[ Deadline Intelligence ]
         |
[ AI Assignment Worker ]
         |
[ Submission Manager ] <----> [ Security Manager ]
         |
[ Database Manager ] <----> [ SQLite ]
         |
[ Browser Automation (Playwright) ]
```

## Komunikasi Antar Modul

| Modul | Bertanggung Jawab atas | Berkomunikasi dengan |
|-------|------------------------|---------------------|
| Core Engine | Orkesrasi alur kerja agen | Semua modul |
| Browser Automation | Kontrol browser via Playwright | Core Engine, Academic Monitor |
| Authentication Manager | Manajemen login dan session | Core Engine, Browser Automation |
| Academic Monitor | Pemantauan aktivitas dan tugas | Browser Automation, Course Manager |
| Course Manager | Data mata kuliah | Database Manager, Assignment Manager |
| Assignment Manager | Detail tugas dan instruksi | Database Manager, AI Assignment Worker |
| Deadline Intelligence | Pengurutan dan deteksi deadline | Database Manager, Notification Manager |
| AI Assignment Worker | Analisis instruksi dan bantu pengerjaan | Claude API / Gemini API |
| Submission Manager | Halaman pengumpulan dan unggah file | Browser Automation, Security Manager |
| Notification Manager | Notifikasi dan laporan | Core Engine, Database Manager |
| Database Manager | Penyimpanan data SQLite | Semua modul yang membutuhkan data |
| Dashboard Interface | Antarmuka pengguna | Core Engine, Database Manager |
| Security Manager | Proteksi credential dan session | Semua modul yang menangani data sensitif |

## Aliran Data

1. Browser Automation membuka halaman E-Learning UTDI dan membaca DOM.
2. Data aktivitas dan tugas dikirim ke Academic Monitor.
3. Academic Monitor menyimpan ke Database Manager (SQLite).
4. Deadline Intelligence membaca data tugas dan mengurutkan berdasarkan deadline.
5. AI Assignment Worker menganalisis instruksi tugas melalui AI API (tidak mengirim credential).
6. Submission Manager membuka halaman pengumpulan dan menunggu persetujuan pengguna sebelum submit.
7. Notification Manager mengirim notifikasi melalui konsol / Telegram (tahap lanjutan).
8. Dashboard Interface menampilkan data dari Database Manager kepada pengguna.

## Teknologi yang Direkomendasikan per Modul

| Modul | Teknologi |
|-------|-----------|
| Core Engine | Python (FastAPI) |
| Browser Automation | Playwright (Python + Chromium) |
| Authentication Manager | Python + encrypted local storage |
| Academic Monitor | Playwright + DOM parsing |
| Course Manager | Python + SQLite |
| Assignment Manager | Python + SQLite |
| Deadline Intelligence | Python (datetime, sorting) |
| AI Assignment Worker | Claude API / Gemini API + fallback heuristik lokal (`httpx`) |
| Submission Manager | Playwright + human approval flow |
| Notification Manager | Python + Telegram Bot API (lanjutan) |
| Database Manager | SQLite |
| Dashboard Interface | HTML + CSS + JavaScript lokal (vanilla, tanpa CDN), disajikan FastAPI di `/dashboard` + `/static` |
| Security Manager | Python + environment variables + file permission |
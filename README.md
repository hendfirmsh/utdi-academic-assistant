# UTDI Academic Assistant

Asisten akademik lokal untuk membantu mahasiswa **Universitas Teknologi Digital Indonesia (UTDI)** memantau kursus, materi, tugas, deadline, dan aktivitas pengumpulan melalui E-Learning UTDI.

Proyek ini menggunakan **FastAPI**, **SQLAlchemy + SQLite**, **Playwright**, **BeautifulSoup**, dan dashboard web vanilla. Sinkronisasi data dilakukan secara read-only, sedangkan pengumpulan tugas tetap membutuhkan konfirmasi dan tindakan manual pengguna.

## Fitur Utama

- **Dashboard akademik lokal** dengan ringkasan tugas, deadline, laporan, notifikasi, sinkronisasi, dan log aktivitas.
- **Sinkronisasi Moodle/E-Learning UTDI** untuk mata kuliah, aktivitas, tugas, dan materi.
- **Deadline Intelligence** untuk mengklasifikasikan urgensi dan menyarankan prioritas.
- **Assignment Intelligence** untuk menganalisis instruksi tugas dan menghasilkan checklist pengerjaan.
- **Dukungan AI** melalui Claude atau Gemini, dengan fallback analisis heuristik lokal.
- **Workflow submission** yang mencatat persiapan, persetujuan, dan konfirmasi unggah tanpa submit otomatis.
- **Notifikasi dan laporan** harian/mingguan dalam timezone Asia/Jakarta.
- **Riwayat sinkronisasi dan activity log** untuk memantau proses sinkronisasi.

## Aplikasi dan API

Setelah server dijalankan:

| Alamat | Kegunaan |
|---|---|
| `http://127.0.0.1:8000/dashboard` | Dashboard web |
| `http://127.0.0.1:8000/docs` | Swagger UI / dokumentasi API |
| `http://127.0.0.1:8000/redoc` | ReDoc |
| `http://127.0.0.1:8000/api/v1/health` | Pemeriksaan kesehatan aplikasi dan database |

Kelompok endpoint utama meliputi `/api/v1/courses`, `/assignments`, `/submissions`, `/materials`, `/monitor/sync`, `/intelligence`, `/notifications`, `/reports`, `/authentication`, `/monitoring`, dan `/logs`.

## Teknologi

- Python 3.13
- FastAPI dan Uvicorn
- Pydantic Settings
- SQLAlchemy dan SQLite
- Alembic
- Playwright
- BeautifulSoup
- HTTPX
- HTML, CSS, dan JavaScript vanilla
- pytest

## Persyaratan

- Python 3.13 direkomendasikan
- Google Chrome atau Microsoft Edge untuk sesi E-Learning
- Koneksi internet ke `https://elearning.utdi.ac.id/`
- API key Claude atau Gemini bersifat opsional untuk analisis AI

## Instalasi

Linux/macOS:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m playwright install chromium
cp .env.example .env
```

Windows PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m playwright install chromium
Copy-Item .env.example .env
```

Konfigurasi database, AI, timezone, browser, dan dashboard dapat disesuaikan melalui `.env`. Jangan meng-commit file `.env` atau menyimpan credential di source code.

## Menjalankan Aplikasi

```bash
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Buka `http://127.0.0.1:8000/dashboard`.

## Autentikasi dan Sinkronisasi

1. Jalankan Chrome atau Edge normal dengan remote debugging:

   ```bash
   python scripts/launch_chrome_debug.py
   ```

2. Selesaikan login dan verifikasi Cloudflare secara manual di jendela browser yang terbuka.
3. Jalankan server dengan `BROWSER_CDP_URL=http://127.0.0.1:9222`.
4. Panggil `POST /api/v1/authentication/start` atau gunakan tombol **Attach Browser** pada dashboard.
5. Jalankan sinkronisasi melalui `POST /api/v1/monitor/sync` atau panel dashboard.

Contoh sinkronisasi terbatas:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/monitor/sync \
  -H "Content-Type: application/json" \
  -d '{"max_courses": 5, "max_assignments_per_course": 20, "include_materials": true}'
```

Sinkronisasi bersifat read-only dan idempotent. Status serta prioritas yang diubah pengguna tidak ditimpa ketika data sinkron diperbarui.

## Konfigurasi Penting

```dotenv
DATABASE_URL=sqlite:///./database/academic_assistant.db
TZ=Asia/Jakarta
APP_TIMEZONE=Asia/Jakarta

BROWSER_HEADLESS=false
BROWSER_TIMEOUT=30000
BROWSER_ENGINE=chromium
BROWSER_CHANNEL=chromium
BROWSER_CDP_URL=http://127.0.0.1:9222

AI_PROVIDER=auto
CLAUDE_API_KEY=
GEMINI_API_KEY=
AI_MODEL=
AI_TIMEOUT=30

DASHBOARD_SECRET_KEY=change_this_to_a_strong_secret
```

`AI_PROVIDER` mendukung `auto`, `anthropic`, `gemini`, atau `local`. Tanpa API key atau ketika panggilan AI gagal, sistem memakai analisis heuristik lokal.

## Pengujian

```bash
python -m pytest tests -q
```

Database pengujian dibuat secara terisolasi dan test AI memakai transport mock, sehingga tidak memerlukan panggilan provider eksternal.

## Struktur Direktori

```text
utdi-academic-assistant/
├── agent/             # Worker analisis tugas berbasis AI/heuristik
├── browser/           # Browser, autentikasi, parser, dan academic monitor
├── core/
│   ├── api/v1/        # Route FastAPI
│   ├── database/      # SQLAlchemy models dan koneksi database
│   └── services/      # Logika kursus, tugas, deadline, laporan, dan workflow
├── data/              # Profil browser lokal dan file runtime
├── docs/              # Dokumentasi arsitektur dan fitur
├── scripts/           # Utilitas peluncuran Chrome/Edge
├── static/            # Dashboard HTML, CSS, JavaScript, dan favicon
├── tests/             # Test unit dan integrasi
├── .env.example       # Template konfigurasi
├── main.py            # Entry point FastAPI
└── requirements.txt   # Dependensi Python
```

## Keamanan dan Privasi

- Password tidak diminta atau disimpan oleh aplikasi.
- Login dan verifikasi Cloudflare diselesaikan secara manual.
- Cookie, session, `sesskey`, password, dan API key tidak dikirim ke provider AI.
- Data yang dikirim ke AI dibatasi pada judul tugas, deskripsi, nama kursus, dan deadline.
- API key hanya digunakan melalui konfigurasi environment.
- Dashboard bind ke localhost dan tidak menggunakan aset CDN eksternal.
- Sistem tidak mengunggah atau mengirim tugas ke Moodle secara otomatis.
- Submission memerlukan persiapan, persetujuan pengguna, lalu konfirmasi unggah manual.

## Dokumentasi Tambahan

- [Ringkasan proyek](docs/PROJECT_OVERVIEW.md)
- [Arsitektur sistem](docs/SYSTEM_ARCHITECTURE.md)
- [Alur autentikasi](docs/AUTHENTICATION_FLOW.md)
- [Automasi browser](docs/BROWSER_AUTOMATION.md)
- [Academic monitor](docs/ACADEMIC_MONITOR.md)
- [Deadline dan assignment intelligence](docs/DEADLINE_ASSIGNMENT_INTELLIGENCE.md)
- [Dashboard](docs/DASHBOARD.md)
- [Kebijakan keamanan](docs/SECURITY_POLICY.md)
- [Roadmap pengembangan](docs/DEVELOPMENT_ROADMAP.md)

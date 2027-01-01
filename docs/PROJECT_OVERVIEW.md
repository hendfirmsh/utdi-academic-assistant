# PROJECT_OVERVIEW.md

## Tujuan Project

UTDI Academic Assistant adalah asisten akademik pribadi yang membantu mahasiswa Universitas Teknologi Digital Indonesia (UTDI) memantau dan mengelola tugas perkuliahan melalui E-Learning UTDI (`https://elearning.utdi.ac.id/`).

## Permasalahan yang Ingin Diselesaikan

1. Mahasiswa kesulitan memantau banyak tugas dari berbagai mata kuliah.
2. Deadline tugas sering terlewat karena tidak ada pengingat terpusat.
3. Instruksi tugas tersebar di berbagai halaman dan sulit dianalisis secara menyeluruh.
4. Tidak ada sistem notifikasi terpadu untuk tugas baru dan deadline mendekat.

## Target Pengguna

Mahasiswa UTDI yang mengikuti perkuliahan melalui E-Learning UTDI.

## Fitur Utama (Fase 1 hingga Lanjutan)

- **Dashboard Lokal**: Ringkasan akademik, daftar deadline, detail tugas/checklist, workflow submission, laporan, notifikasi, dan panel sinkronisasi di `/dashboard`.
- **Academic Monitoring**: Memantau dashboard, mata kuliah, aktivitas, dan tugas.
- **Deadline Intelligence**: Mengurutkan dan mendeteksi tugas berdasarkan deadline.
- **Assignment Intelligence**: Membaca instruksi, membuat checklist, membantu hasil tugas.
- **Assignment Submission**: Membuka halaman pengumpulan, mengunggah file, meminta konfirmasi sebelum submit final.
- **Notification**: Notifikasi deadline dan laporan tugas (Telegram di tahap berikutnya).

## Batasan Fase Pertama

Fase pertama fokus pada reconnaissance, arsitektur, dan desain keamanan. Tidak ada implementasi login, scraping data, atau pengumpulan tugas otomatis di fase ini.
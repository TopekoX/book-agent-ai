# 📚 Sistem Multi-Agen Penulisan Buku dengan Ollama

> Pipeline 5 agen AI yang bekerja secara berurutan untuk menghasilkan buku lengkap dalam format Markdown — berjalan sepenuhnya offline di laptop Anda, dengan opsi riset data real-time dari internet via **Brave Search API**.

Dioptimalkan untuk **Axioo Hype 7 AMD X7-2** (Ryzen 7 5825U · Radeon RX Vega 8 · 16GB RAM), kompatibel dengan semua laptop RAM 8GB ke atas.

---

## Daftar Isi

- [Fitur](#fitur)
- [Alur Pipeline](#alur-pipeline)
- [Spesifikasi yang Direkomendasikan](#spesifikasi-yang-direkomendasikan)
- [Instalasi](#instalasi)
- [Brave Search API — Riset dari Internet](#brave-search-api--riset-dari-internet)
- [Cara Penggunaan](#cara-penggunaan)
- [Konfigurasi Model](#konfigurasi-model)
- [Manajemen RAM](#manajemen-ram)
- [Struktur Output](#struktur-output)
- [Troubleshooting](#troubleshooting)

---

## Fitur

- **5 agen AI khusus** — setiap agen punya peran, model, dan temperature tersendiri
- **Jumlah bab bebas ditentukan** — input manual di terminal, dari 3 hingga 30+ bab
- **Riset internet real-time** via Brave Search API — Agent 2 mencari data terbaru sebelum menulis
- **Fallback otomatis** — jika API key tidak ada, Agent 2 tetap berjalan dari pengetahuan LLM
- **Konten panjang & berkualitas** — minimum 1.500 kata per bab, auto-retry jika terlalu pendek
- **Manajemen RAM otomatis** — model di-unload dari RAM setelah selesai, maksimal 1 model aktif setiap saat
- **Optimasi skip-reload** — jika dua agen berturutan memakai model sama, model tidak di-reload ulang
- **Output bertahap** — setiap tahap disimpan ke file terpisah sehingga mudah di-resume jika gagal
- **Mode Lite** — gunakan model 3B jika RAM terbatas
- **Diagnosa Brave Search** — perintah `--test-brave` untuk verifikasi koneksi API sebelum mulai

---

## Alur Pipeline

```
Topik + Jumlah Bab (input manual)
        │
        ▼
┌──────────────────────────────────────┐
│  Agent 1 · Outline Planner           │  mistral:7b
│  Membuat struktur TEPAT N bab        │  → 01_outline.json
└──────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────┐
│  Agent 2 · Content Researcher        │  llama3.1:8b
│  Brave Search (3 query/bab)          │  → 02_riset_babXX.txt
│  + sintesis LLM dari hasil internet  │
└──────────────────────────────────────┘
        │  (model tetap di RAM, skip reload)
        ▼
┌──────────────────────────────────────┐
│  Agent 3 · Chapter Writer            │  llama3.1:8b
│  Menulis min. 1.500 kata/bab         │  → 03_draft_babXX.md
│  Auto-retry jika konten < 600 kata   │
└──────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────┐
│  Agent 4 · Editor & Reviewer         │  mistral:7b
│  Perbaiki, perluas, hilangkan        │  → 04_edited_babXX.md
│  duplikasi & konten tipis            │
└──────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────┐
│  Agent 5 · Formatter                 │  phi3:mini
│  Buat halaman depan + penutup        │  → BUKU_FINAL.md
│  Sambung bab langsung (tanpa LLM)    │
└──────────────────────────────────────┘
        │
        ▼
📖 BUKU_FINAL.md
```

---

## Spesifikasi yang Direkomendasikan

| Komponen | Minimum | Direkomendasikan |
|---|---|---|
| RAM | 8 GB | 16 GB |
| CPU | 4 core / 8 thread | Ryzen 7 / Core i7 ke atas |
| GPU | — (opsional) | AMD Vega 8 / NVIDIA GTX 1060+ |
| Storage | 20 GB bebas | 40 GB bebas (untuk semua model) |
| OS | Windows 10 / Ubuntu 20.04 | Windows 11 / Ubuntu 22.04 |
| Python | 3.10+ | 3.11+ |
| Ollama | 0.3.0+ | versi terbaru |

---

## Instalasi

### 1. Install Ollama

Unduh dari [ollama.com](https://ollama.com) dan ikuti petunjuk instalasi untuk sistem operasi Anda.

Verifikasi Ollama berjalan:

```bash
ollama --version
```

### 2. Pull Model yang Diperlukan

```bash
# Mode Full (butuh ~12 GB storage) — untuk 16GB RAM
ollama pull mistral:7b
ollama pull llama3.1:8b
ollama pull phi3:mini

# Mode Lite (butuh ~5 GB storage) — untuk RAM 8–12 GB
ollama pull llama3.2:3b
ollama pull phi3:mini
```

Cek model yang sudah ter-install:

```bash
ollama list
```

### 3. Letakkan File di Folder Proyek

```
proyek-buku/
├── book_agents.py
└── .env              ← buat file ini untuk Brave Search API key
```

### 4. Install Dependensi Python

```bash
pip install ollama rich requests
```

---

## Brave Search API — Riset dari Internet

Agent 2 (Content Researcher) dapat mengambil data real-time dari internet sebelum mensintesis materi dengan LLM. Ini membuat konten buku jauh lebih akurat dan up-to-date.

### Cara Mendapatkan API Key (Gratis)

1. Buka [api.search.brave.com](https://api.search.brave.com)
2. Klik **Sign Up** → buat akun gratis
3. Pilih plan **Free** (2.000 request/bulan — cukup untuk ±30 buku per bulan)
4. Buka menu **API Keys** → klik **New API Key**
5. Copy API key yang tampil di dashboard

### Cara Termudah — File `.env`

Buat file bernama `.env` di folder yang sama dengan `book_agents.py`, lalu isi:

```
BRAVE_API_KEY=BSAAAVj6xxxxxxxxxxxxxxxxxxxxxxxx
```

Tidak perlu tanda kutip. Program membaca file ini otomatis saat dijalankan. Semua format berikut didukung:

```
BRAVE_API_KEY=BSAAAVj6xxx          ← tanpa kutip (direkomendasikan)
BRAVE_API_KEY="BSAAAVj6xxx"        ← dengan kutip ganda (ok)
BRAVE_API_KEY='BSAAAVj6xxx'        ← dengan kutip tunggal (ok)
BRAVE_API_KEY = BSAAAVj6xxx        ← ada spasi (ok, dibersihkan otomatis)
# ini komentar                     ← baris komentar diabaikan
```

### Cara Alternatif — Environment Variable

**Windows (PowerShell, permanen):**

```powershell
setx BRAVE_API_KEY "BSAAAVj6xxxxxxxxxxxxxxxxxxxxxxxx"
# Restart terminal setelah ini
```

**Windows (PowerShell, sementara):**

```powershell
$env:BRAVE_API_KEY = "BSAAAVj6xxxxxxxxxxxxxxxxxxxxxxxx"
python book_agents.py
```

**Linux / WSL (permanen):**

```bash
echo 'export BRAVE_API_KEY="BSAAAVj6xxxxxxxxxxxxxxxxxxxxxxxx"' >> ~/.bashrc
source ~/.bashrc
```

### Diagnosa Koneksi

Sebelum menjalankan pipeline, verifikasi API key dan koneksi internet:

```bash
python book_agents.py --test-brave
```

Output yang diharapkan:

```
[1] API Key  : BSAAAVj6...2U5h
[2] Panjang  : OK (40 karakter)
[3] Internet : OK (status 200)
[4] Test query: BERHASIL — 3 hasil ditemukan
   Contoh: Teknologi AI di Indonesia 2024...
```

### Cara Kerjanya

Untuk setiap bab, Agent 2 menjalankan **3 query Brave Search**:

```
Query 1: judul bab                          → 3 hasil teratas
Query 2: judul bab + poin utama pertama     → 3 hasil teratas
Query 3: judul bab + poin utama kedua       → 2 hasil teratas
```

Hasil pencarian (judul, URL, deskripsi) dikumpulkan dan dimasukkan ke dalam prompt LLM sebagai **referensi faktual**. LLM kemudian mensintesis informasi dari internet bersama pengetahuannya sendiri untuk menghasilkan materi yang lebih akurat.

### Tanpa API Key (Mode Offline)

Jika file `.env` tidak ada dan `BRAVE_API_KEY` tidak di-set, program tetap berjalan normal menggunakan pengetahuan internal LLM. Pesan peringatan akan muncul di terminal tapi pipeline tidak berhenti.

### Konfigurasi Lanjutan

Ubah konstanta ini di `book_agents.py`:

```python
BRAVE_MAX_RESULTS = 5   # jumlah hasil per query (1–20)
```

---

## Cara Penggunaan

### Menjalankan Pipeline

```bash
# Mode interaktif — program akan menanya topik & jumlah bab
python book_agents.py

# Mode Lite — model 3B, untuk RAM 8–12 GB
python book_agents.py --lite
```

### Input di Terminal

Setelah dijalankan, program akan menanya dua hal secara berurutan:

```
📖 Topik buku  : Panduan HTML & CSS untuk Pemula
📑 Jumlah bab  : 12
```

Panduan memilih jumlah bab:

| Jumlah Bab | Cocok untuk | Estimasi waktu |
|---|---|---|
| 3–5 | Booklet / panduan singkat | 20–40 menit |
| 5–10 | Buku pemula standar | 40–90 menit |
| 10–15 | Buku lengkap | 90–150 menit |
| 15–20 | Buku referensi / textbook | 2,5–4 jam |
| 20+ | Buku komprehensif | 4 jam+ |

*Estimasi untuk Mode Full (16GB RAM). Mode Lite lebih cepat tapi kualitas lebih rendah.*

### Cara CLI Langsung (Tanpa Prompt Interaktif)

```bash
# Topik via argumen, jumlah bab via --bab
python book_agents.py --bab 10 "Panduan Bisnis Online untuk UMKM Indonesia"

# Kombinasi dengan --lite
python book_agents.py --lite --bab 5 "Belajar Python dari Nol"

# Diagnosa Brave Search
python book_agents.py --test-brave
```

### Contoh Sesi Terminal

```
┌────────────────────────────────────────────────┐
│  📚 SISTEM MULTI-AGEN PENULISAN BUKU           │
│  Powered by Ollama · Optimized for 16GB RAM    │
└────────────────────────────────────────────────┘

📖 Topik buku  : Panduan HTML & CSS untuk Pemula
✓ Topik: Panduan HTML & CSS untuk Pemula

📑 Jumlah bab  : 10
✓ Jumlah bab: 10 bab

┌─────────────────────────────────────────────┐
│  Topik  : Panduan HTML & CSS untuk Pemula   │
│  Jumlah : 10 bab                            │
│  Mode   : Full (7-8B)                       │
└─────────────────────────────────────────────┘

Tekan Enter untuk mulai, atau Ctrl+C untuk batal...

▶ Outline Planner menggunakan mistral:7b  (ctx=8192)
✓ Selesai — 421 kata dalam 22.1 detik
🗑  Unloading mistral:7b dari RAM...

  Mencari data internet untuk Bab 1: Pengenalan HTML...
  🌐 3 query Brave Search → 8 hasil

▶ Researcher Bab 1 menggunakan llama3.1:8b  (ctx=8192)
✓ Selesai — 612 kata dalam 41.3 detik

▶ Writer Bab 1 menggunakan llama3.1:8b  (ctx=16384)
✓ Selesai — 1.847 kata dalam 98.5 detik
...
```

---

## Konfigurasi Model

### Model Default (Mode Full · 16 GB RAM)

* Default:

```python
MODEL_CONFIG = {
    "agent1_planner":    "mistral:7b",    # Outline & struktur JSON
    "agent2_researcher": "llama3.1:8b",  # Riset, konteks 128K token
    "agent3_writer":     "llama3.1:8b",  # Menulis konten panjang
    "agent4_editor":     "mistral:7b",   # Review analitis & kritis
    "agent5_formatter":  "phi3:mini",    # Halaman depan & penutup
}
```

* Untuk buku Pemrograman:

```python
MODEL_CONFIG = {
    "agent1_planner":    "mistral:7b",
    "agent2_researcher": "deepseek-r1:8b",
    "agent3_writer":     "qwen2.5-coder:7b",
    "agent4_editor":     "deepseek-r1:8b",
    "agent5_formatter":  "phi3:mini",
}
```

* Untuk buku DevOps:

```python
MODEL_CONFIG = {
    "agent1_planner":    "mistral:7b",
    "agent2_researcher": "deepseek-r1:8b",
    "agent3_writer":     "mistral-nemo:12b",
    "agent4_editor":     "deepseek-r1:8b",
    "agent5_formatter":  "phi3:mini",
}
```

* Untuk buku Networking:

```python
MODEL_CONFIG = {
    "agent1_planner":    "mistral:7b",
    "agent2_researcher": "deepseek-r1:8b",
    "agent3_writer":     "qwen2.5:7b",
    "agent4_editor":     "deepseek-r1:8b",
    "agent5_formatter":  "phi3:mini",
}
```

Satu hal yang perlu diperhatikan khusus untuk DevOps dengan `mistral-nemo:12b` — karena modelnya 7.1GB, sebaiknya tambah `num_ctx` Agent 3 kembali ke `8192` (bukan `16384`) agar RAM tidak jebol:

```python
# Di fungsi agent3_chapter_writer, baris call_agent Writer
chapter_content = call_agent(
    f"Writer Bab {nomor}", config["agent3_writer"], system, user,
    temperature=0.75, unload_after=is_last_bab,
    num_ctx=8192,   # ← turunkan dari 16384 ke 8192 untuk mistral-nemo:12b
)
```

### Model Lite (Mode Lite · 8–12 GB RAM)

```python
MODEL_CONFIG_LITE = {
    "agent1_planner":    "phi3:mini",
    "agent2_researcher": "llama3.2:3b",
    "agent3_writer":     "llama3.2:3b",
    "agent4_editor":     "phi3:mini",
    "agent5_formatter":  "phi3:mini",
}
```

### Mengubah Model Secara Manual

```python
MODEL_CONFIG = {
    ...
    "agent3_writer": "qwen2.5:7b",   # contoh: ganti writer
    ...
}
```

### Referensi Model Populer

| Model | RAM | Kelebihan |
|---|---|---|
| `llama3.1:8b` | ~5 GB | All-rounder terbaik, konteks 128K |
| `mistral:7b` | ~4.5 GB | Terstruktur, analitis, JSON stabil |
| `deepseek-r1:8b` | ~5 GB | Chain-of-thought, riset mendalam |
| `qwen2.5:7b` | ~4.5 GB | Multi-bahasa, coding, analisis |
| `phi3:mini` | ~2.3 GB | Cepat, ringan, formatting |
| `llama3.2:3b` | ~2 GB | Paling ringan, mode lite |
| `gemma2:2b` | ~1.5 GB | Tercepat, summarisasi |

---

## Manajemen RAM

Sistem memastikan **hanya 1 model aktif di RAM setiap saat** melalui mekanisme explicit unload.

### Urutan Load/Unload

```
[A1] mistral:7b   → load → kerja → UNLOAD
[A2] llama3.1:8b  → load → kerja → tetap (A3 butuh model sama)
[A3] llama3.1:8b  → langsung pakai → kerja → UNLOAD
[A4] mistral:7b   → load → kerja → UNLOAD
[A5] phi3:mini    → load → kerja → UNLOAD
```

Optimasi A2 → A3 menghemat ~15–20 detik per transisi.

### Context Window per Agen

| Agen | `num_ctx` | Alasan |
|---|---|---|
| Agent 1 | 8.192 | Outline JSON tidak butuh konteks besar |
| Agent 2 | 8.192 | Riset per bab |
| Agent 3 | 16.384 | Menulis bab panjang — butuh ruang lebih |
| Agent 4 | 16.384 | Menerima draft + menulis versi baru |
| Agent 5 | 4.096 | Hanya halaman depan & penutup |

### Mengatur VRAM untuk Vega 8 (AMD iGPU)

Naikkan alokasi shared VRAM via BIOS:

```
BIOS → Advanced → UMA Frame Buffer Size → 2 GB
```

Set environment variable (opsional, Windows):

```powershell
$env:HSA_OVERRIDE_GFX_VERSION = "9.0.6"
$env:OLLAMA_DEBUG = "1"
ollama serve
```

---

## Struktur Output

Semua hasil disimpan di folder `output_buku/` yang dibuat otomatis.

```
output_buku/
├── 01_outline.json           ← Struktur buku (JSON, N bab)
├── 02_riset_bab01.txt        ← Hasil Brave Search + sintesis LLM Bab 1
├── 02_riset_bab02.txt
├── ...
├── 03_draft_bab01.md         ← Draft awal Bab 1 (min. 1.500 kata)
├── 03_draft_bab02.md
├── ...
├── 04_edited_bab01.md        ← Bab 1 setelah diedit Agent 4
├── 04_edited_bab02.md
├── ...
└── BUKU_FINAL.md             ← 📖 Buku lengkap siap pakai
```

File `02_riset_babXX.txt` berisi dua bagian: hasil Brave Search mentah (URL, judul, deskripsi) dan hasil sintesis LLM — berguna untuk verifikasi sumber.

### Konversi ke Format Lain

```bash
pandoc BUKU_FINAL.md -o buku.pdf      # ke PDF
pandoc BUKU_FINAL.md -o buku.docx     # ke Word
pandoc BUKU_FINAL.md -o buku.epub     # ke EPUB (e-reader)
```

---

## Troubleshooting

### Diagnosa Brave Search gagal

Jalankan diagnosa terlebih dahulu:

```bash
python book_agents.py --test-brave
```

**`API key tidak ada`** — buat file `.env`:
```
BRAVE_API_KEY=BSAAAVj6xxxxxxxxxxxxxxxxxxxxxxxx
```

**`HTTP 401`** — API key ditolak. Cek apakah key sudah aktif di dashboard Brave:
```bash
python -c "import os; print(repr(os.environ.get('BRAVE_API_KEY', '')))"
```

**`HTTP 422`** — parameter tidak valid. Pastikan menggunakan versi terbaru `book_agents.py`.

**`HTTP 429`** — kuota 2.000 request/bulan habis. Pipeline otomatis fallback ke mode offline.

**`Tidak bisa terhubung`** — cek koneksi internet. Jika di jaringan proxy kantor, coba dari hotspot HP.

### Ollama tidak terdeteksi

```bash
ollama serve
# atau cari ikon Ollama di system tray (Windows)
```

### Model tidak ditemukan

```bash
ollama list
ollama pull mistral:7b
ollama pull llama3.1:8b
ollama pull phi3:mini
```

### Konten bab terlalu pendek

Agent 3 otomatis menulis ulang jika bab < 600 kata. Jika masih pendek, coba perluas deskripsi topik:

```
"Panduan HTML"  →  "Panduan Lengkap HTML5 dan CSS3 untuk Web Developer Pemula Indonesia"
```

### Gagal parse JSON di Agent 1

Program otomatis membuat template default sesuai jumlah bab yang diminta. Edit `output_buku/01_outline.json` secara manual lalu lanjutkan:

```python
from book_agents import *
import json

outline        = json.loads(Path("output_buku/01_outline.json").read_text(encoding="utf-8"))
config         = MODEL_CONFIG
research       = agent2_content_researcher(outline, config)
draft_chapters = agent3_chapter_writer(outline, research, config)
edited         = agent4_editor_reviewer(draft_chapters, config)
final          = agent5_formatter(outline, edited, config)
```

### RAM habis / sistem lambat

```bash
python book_agents.py --lite
```

Tutup browser dan aplikasi berat sebelum menjalankan pipeline. Untuk buku 15+ bab, hindari menjalankan aplikasi lain bersamaan.

### Unload model gagal

Pipeline tetap lanjut. Untuk unload manual:

```bash
ollama ps                   # cek model aktif
ollama stop mistral:7b
ollama stop llama3.1:8b
```

---

## Lisensi

MIT License — bebas digunakan, dimodifikasi, dan didistribusikan.

---

*Berjalan offline di laptop lokal. Riset internet membutuhkan Brave Search API key (gratis, 2.000 request/bulan).*
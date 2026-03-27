"""
╔══════════════════════════════════════════════════════════════╗
║        SISTEM MULTI-AGEN PENULISAN BUKU — OLLAMA             ║
║        Optimized for Ryzen 7 5825U + 16GB RAM                ║
╚══════════════════════════════════════════════════════════════╝

Alur:
  Agent 1: Outline Planner   → Struktur bab
  Agent 2: Content Researcher → Riset materi
  Agent 3: Chapter Writer     → Menulis konten
  Agent 4: Editor & Reviewer  → Review & perbaiki
  Agent 5: Formatter          → Format Markdown akhir

Dependensi:
  pip install ollama rich requests

Konfigurasi Brave Search API:
  Daftar gratis di https://api.search.brave.com → ambil API key
  Set environment variable:
    Windows : setx BRAVE_API_KEY "BSA-xxxxxxxxxxxx"
    Linux   : export BRAVE_API_KEY="BSA-xxxxxxxxxxxx"
  Atau isi langsung di BRAVE_API_KEY di bawah (tidak direkomendasikan).
"""

import ollama
import json
import os
import sys
import time
import requests
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich import print as rprint

console = Console()

# ══════════════════════════════════════════════════════════════
# LOAD .env FILE (jika ada) — prioritas di atas env var sistem
# Buat file .env di folder yang sama dengan book_agents.py
# Format isi .env:
#   BRAVE_API_KEY=BSAAAVj6xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
# ══════════════════════════════════════════════════════════════

def _load_dotenv():
    """Baca file .env dan masukkan ke os.environ tanpa library tambahan."""
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        # Hapus tanda kutip di awal/akhir value jika ada
        val = val.strip().strip('"').strip("'")
        if key and val:
            os.environ.setdefault(key, val)

_load_dotenv()

# ══════════════════════════════════════════════════════════════
# KONFIGURASI MODEL — Disesuaikan untuk 16GB RAM
# Ganti model sesuai yang sudah Anda pull via: ollama pull <model>
# ══════════════════════════════════════════════════════════════

MODEL_CONFIG = {
    "agent1_planner":    "mistral:7b",          # Outline & struktur
    "agent2_researcher": "deepseek-r1:8b",         # Riset & knowledge
    "agent3_writer":     "deepseek-r1:8b",         # Menulis panjang
    "agent4_editor":     "mistral:7b",          # Review kritis
    "agent5_formatter":  "qwen2.5-coder:7b",           # Format ringan
}

# Alternatif jika RAM terbatas (gunakan semua phi3:mini atau llama3.2:3b)
MODEL_CONFIG_LITE = {
    "agent1_planner":    "phi3:mini",
    "agent2_researcher": "llama3.2:3b",
    "agent3_writer":     "llama3.2:3b",
    "agent4_editor":     "phi3:mini",
    "agent5_formatter":  "phi3:mini",
}

OUTPUT_DIR = Path("output_buku")
OUTPUT_DIR.mkdir(exist_ok=True)


# ══════════════════════════════════════════════════════════════
# KONFIGURASI BRAVE SEARCH API
# Daftar gratis di: https://api.search.brave.com
# Free tier: 2.000 request/bulan — cukup untuk puluhan buku
#
# Cara termudah: buat file .env di folder yang sama:
#   BRAVE_API_KEY=BSAAAVj6xxxxxxxxxxxxxxxxxxxxxxxx
# ══════════════════════════════════════════════════════════════

BRAVE_API_KEY     = os.environ.get("BRAVE_API_KEY", "").strip().strip('"').strip("'")
BRAVE_SEARCH_URL  = "https://api.search.brave.com/res/v1/web/search"
BRAVE_MAX_RESULTS = 5      # jumlah hasil per query (1–20)
BRAVE_ENABLED     = bool(BRAVE_API_KEY)


# ══════════════════════════════════════════════════════════════
# BRAVE SEARCH — HELPER FUNCTIONS
# ══════════════════════════════════════════════════════════════

def brave_search(query: str, count: int = BRAVE_MAX_RESULTS) -> list[dict]:
    """
    Cari di internet via Brave Search API.
    Kembalikan list of dict: [{title, url, description}, ...]
    Jika API key tidak ada atau error, kembalikan list kosong.
    """
    if not BRAVE_ENABLED:
        return []

    headers = {
        "Accept":               "application/json",
        "Accept-Encoding":      "gzip",
        "X-Subscription-Token": BRAVE_API_KEY,
    }
    params = {
        "q":                query,
        "count":            min(count, 20),
        "country":          "ID",          # filter hasil dari Indonesia
        "text_decorations": 0,             # 0/1, bukan True/False
        "safesearch":       "moderate",
    }

    try:
        resp = requests.get(BRAVE_SEARCH_URL, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("web", {}).get("results", []):
            results.append({
                "title":       item.get("title", ""),
                "url":         item.get("url", ""),
                "description": item.get("description", ""),
            })
        return results

    except requests.exceptions.Timeout:
        console.print("[yellow]⚠ Brave Search timeout (>15 detik) — cek koneksi internet[/yellow]")
        return []
    except requests.exceptions.SSLError as e:
        console.print(f"[red]✗ Brave Search SSL error — coba: pip install --upgrade certifi[/red]")
        console.print(f"[dim]  Detail: {e}[/dim]")
        return []
    except requests.exceptions.ConnectionError as e:
        console.print(f"[red]✗ Brave Search tidak bisa terhubung — cek koneksi internet[/red]")
        console.print(f"[dim]  Detail: {e}[/dim]")
        return []
    except requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response else "?"
        body   = ""
        try:
            body = e.response.text[:200]
        except Exception:
            pass
        if status == 401:
            console.print("[red]✗ Brave API key ditolak (401 Unauthorized)[/red]")
            console.print("[dim]  Pastikan key dimulai dengan 'BSA-' dan sudah aktif di https://api.search.brave.com[/dim]")
        elif status == 422:
            console.print(f"[red]✗ Brave Search parameter tidak valid (422)[/red]")
            console.print(f"[dim]  Detail: {body}[/dim]")
        elif status == 429:
            console.print("[yellow]⚠ Brave Search rate limit tercapai (429) — kuota bulanan habis[/yellow]")
        else:
            console.print(f"[yellow]⚠ Brave Search HTTP {status}[/yellow]")
            console.print(f"[dim]  Detail: {body}[/dim]")
        return []
    except requests.exceptions.JSONDecodeError as e:
        console.print(f"[red]✗ Brave Search response bukan JSON — API mungkin berubah[/red]")
        console.print(f"[dim]  Detail: {e}[/dim]")
        return []
    except Exception as e:
        console.print(f"[red]✗ Brave Search error tak terduga: {type(e).__name__}: {e}[/red]")
        return []


def test_brave_connection() -> bool:
    """
    Tes koneksi Brave Search API secara menyeluruh.
    Jalankan: python book_agents.py --test-brave
    """
    console.print(Panel("[bold]🔍 Diagnosa Brave Search API[/bold]", style="cyan"))

    # 1. Cek API key ada
    console.print(f"[1] API Key  : ", end="")
    if not BRAVE_API_KEY:
        console.print("[red]TIDAK ADA[/red] — set env var BRAVE_API_KEY")
        return False
    masked = BRAVE_API_KEY[:8] + "..." + BRAVE_API_KEY[-4:]
    console.print(f"[green]{masked}[/green]")

    # 2. Cek panjang key (Brave key umumnya 30+ karakter)
    console.print(f"[2] Panjang  : ", end="")
    if len(BRAVE_API_KEY) < 20:
        console.print(f"[red]⚠ Key terlalu pendek ({len(BRAVE_API_KEY)} karakter) — mungkin tidak lengkap[/red]")
    else:
        console.print(f"[green]OK ({len(BRAVE_API_KEY)} karakter)[/green]")

    # 3. Cek koneksi internet dasar
    console.print(f"[3] Internet : ", end="")
    try:
        r = requests.get("https://api.search.brave.com", timeout=5)
        console.print(f"[green]OK (status {r.status_code})[/green]")
    except requests.exceptions.ConnectionError:
        console.print("[red]GAGAL — tidak bisa terhubung ke api.search.brave.com[/red]")
        return False
    except requests.exceptions.Timeout:
        console.print("[yellow]LAMBAT (timeout 5 detik)[/yellow]")
    except Exception as e:
        console.print(f"[yellow]{type(e).__name__}: {e}[/yellow]")

    # 4. Coba query nyata
    console.print(f"[4] Test query: ", end="")
    results = brave_search("teknologi Indonesia", count=1)
    if results:
        console.print(f"[green]BERHASIL — {len(results)} hasil ditemukan[/green]")
        console.print(f"   [dim]Contoh: {results[0]['title'][:60]}[/dim]")
        return True
    else:
        console.print("[red]GAGAL — lihat pesan error di atas[/red]")
        return False


def format_search_results(results: list[dict]) -> str:
    """Ubah hasil search menjadi teks terstruktur yang bisa dibaca LLM."""
    if not results:
        return ""

    lines = ["=== HASIL PENCARIAN INTERNET ===\n"]
    for i, r in enumerate(results, 1):
        lines.append(f"[{i}] {r['title']}")
        lines.append(f"    URL: {r['url']}")
        lines.append(f"    {r['description']}\n")
    return "\n".join(lines)


def search_for_chapter(bab_judul: str, poin_utama: list[str]) -> str:
    """
    Jalankan beberapa query Brave Search untuk satu bab.
    Gunakan judul bab + poin utama sebagai query.
    Kembalikan teks gabungan semua hasil.
    """
    if not BRAVE_ENABLED:
        return ""

    all_results_text = ""
    queries_used = []

    # Query 1: judul bab langsung
    q1 = bab_judul
    r1 = brave_search(q1, count=3)
    if r1:
        queries_used.append(q1)
        all_results_text += format_search_results(r1)

    # Query 2: poin pertama yang paling spesifik
    if poin_utama:
        q2 = f"{bab_judul} {poin_utama[0]}"
        r2 = brave_search(q2, count=3)
        if r2:
            queries_used.append(q2)
            all_results_text += format_search_results(r2)

    # Query 3: poin kedua jika ada
    if len(poin_utama) > 1:
        q3 = f"{bab_judul} {poin_utama[1]}"
        r3 = brave_search(q3, count=2)
        if r3:
            queries_used.append(q3)
            all_results_text += format_search_results(r3)

    if queries_used:
        console.print(
            f"  [dim cyan]🌐 {len(queries_used)} query Brave Search "
            f"→ {all_results_text.count('[')//2 if all_results_text else 0} hasil[/dim cyan]"
        )

    return all_results_text


# ══════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ══════════════════════════════════════════════════════════════

# Lacak model yang sedang aktif di RAM
_active_model: str | None = None


def unload_model(model: str):
    """
    Paksa Ollama unload model dari RAM segera.
    Caranya: kirim request dengan keep_alive=0 → Ollama langsung evict.
    """
    global _active_model
    try:
        console.print(f"[dim]🗑  Unloading [yellow]{model}[/yellow] dari RAM...[/dim]")
        ollama.chat(
            model=model,
            messages=[{"role": "user", "content": ""}],
            options={"num_predict": 0},   # jangan generate token apapun
            keep_alive=0,                 # langsung unload setelah request
        )
        _active_model = None
        console.print(f"[dim]✓  {model} berhasil di-unload[/dim]")
    except Exception as e:
        console.print(f"[dim yellow]⚠  Gagal unload {model}: {e}[/dim yellow]")


def unload_if_different(next_model: str):
    """Unload model aktif jika agen berikutnya memakai model berbeda."""
    global _active_model
    if _active_model and _active_model != next_model:
        unload_model(_active_model)


def call_agent(agent_name: str, model: str, system_prompt: str, user_prompt: str,
               temperature: float = 0.7, unload_after: bool = True,
               num_ctx: int = 8192) -> str:
    """
    Panggil satu agen dengan model dan prompt tertentu.
    - num_ctx: ukuran context window. Naikkan ke 16384 untuk bab panjang.
    - unload_after: unload model dari RAM setelah selesai.
    """
    global _active_model

    # Unload model lain jika masih aktif di RAM
    unload_if_different(model)

    console.print(f"\n[bold cyan]▶ {agent_name}[/bold cyan] menggunakan [yellow]{model}[/yellow]  [dim](ctx={num_ctx})[/dim]")
    _active_model = model

    start = time.time()
    full_response = ""

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"),
                  console=console) as progress:
        task = progress.add_task(f"[cyan]{agent_name} sedang bekerja...", total=None)

        stream = ollama.chat(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            options={"temperature": temperature, "num_ctx": num_ctx},
            keep_alive=300,
            stream=True,
        )
        
        for chunk in stream:
            token = chunk["message"]["content"]
            full_response += token
        
        progress.stop()
    
    elapsed = time.time() - start
    word_count = len(full_response.split())
    console.print(f"[green]✓ Selesai[/green] — {word_count} kata dalam {elapsed:.1f} detik")

    # Unload segera setelah agen selesai jika diminta
    if unload_after:
        unload_model(model)

    return full_response


def save_output(filename: str, content: str):
    """Simpan hasil ke file."""
    path = OUTPUT_DIR / filename
    path.write_text(content, encoding="utf-8")
    console.print(f"[dim]💾 Disimpan ke {path}[/dim]")


# ══════════════════════════════════════════════════════════════
# AGENT 1: OUTLINE PLANNER
# Model terbaik: mistral:7b (kreatif + terstruktur)
# Tugas: Membuat outline bab yang logis dan komprehensif
# ══════════════════════════════════════════════════════════════

def agent1_outline_planner(topic: str, config: dict, num_bab: int = 7) -> dict:
    console.print(Panel(
        f"[bold]AGENT 1 — OUTLINE PLANNER[/bold]\nMembuat struktur {num_bab} bab",
        style="blue"
    ))

    system = """Kamu adalah seorang editor buku senior yang ahli membuat outline.
Tugasmu: buat outline buku yang komprehensif, logis, dan menarik.
Selalu jawab dalam format JSON yang valid.
Bahasa output: Bahasa Indonesia."""

    user = f"""Buat outline buku tentang: "{topic}"

Format JSON yang harus dikembalikan:
{{
  "judul_buku": "...",
  "deskripsi_singkat": "...",
  "target_pembaca": "...",
  "bab": [
    {{
      "nomor": 1,
      "judul": "...",
      "deskripsi": "...",
      "poin_utama": ["poin1", "poin2", "poin3"]
    }}
  ]
}}

Buat TEPAT {num_bab} bab yang saling berkesinambungan dan mencakup topik secara menyeluruh.
PENTING: jumlah bab harus TEPAT {num_bab}, tidak kurang tidak lebih."""

    raw = call_agent("Outline Planner", config["agent1_planner"], system, user, temperature=0.8)

    # Parse JSON — cari blok JSON di dalam respons
    try:
        start = raw.find("{")
        end   = raw.rfind("}") + 1
        outline = json.loads(raw[start:end])
    except json.JSONDecodeError:
        console.print("[red]⚠ Gagal parse JSON, menggunakan outline default[/red]")
        outline = {
            "judul_buku": topic,
            "deskripsi_singkat": f"Panduan lengkap tentang {topic}",
            "target_pembaca": "Pembaca umum",
            "bab": [
                {"nomor": i, "judul": f"Bab {i}", "deskripsi": "", "poin_utama": []}
                for i in range(1, num_bab + 1)
            ]
        }
    
    save_output("01_outline.json", json.dumps(outline, indent=2, ensure_ascii=False))
    
    # Tampilkan tabel outline
    table = Table(title=f"📚 {outline.get('judul_buku', topic)}", show_header=True)
    table.add_column("Bab", style="cyan", width=5)
    table.add_column("Judul", style="bold")
    table.add_column("Deskripsi", style="dim")
    for bab in outline.get("bab", []):
        table.add_row(str(bab["nomor"]), bab["judul"], bab.get("deskripsi", "")[:60] + "...")
    console.print(table)
    
    return outline


# ══════════════════════════════════════════════════════════════
# AGENT 2: CONTENT RESEARCHER
# Model terbaik: llama3.1:8b (konteks 128K, knowledge luas)
# Tugas: Riset internet (Brave Search) + sintesis dengan LLM
# ══════════════════════════════════════════════════════════════

def agent2_content_researcher(outline: dict, config: dict) -> dict:
    mode_label = "[cyan]🌐 Internet + LLM[/cyan]" if BRAVE_ENABLED else "[yellow]LLM saja (tanpa internet)[/yellow]"
    console.print(Panel(
        f"[bold]AGENT 2 — CONTENT RESEARCHER[/bold]\nMeriset materi setiap bab · Mode: {mode_label}",
        style="magenta"
    ))

    if BRAVE_ENABLED:
        console.print("[dim]✓ Brave Search API aktif — riset akan mengambil data dari internet[/dim]")
    else:
        console.print(
            "[yellow]⚠ BRAVE_API_KEY tidak ditemukan — riset hanya dari pengetahuan LLM[/yellow]\n"
            "[dim]  Set env var: setx BRAVE_API_KEY \"BSA-xxxx\" (Windows) atau export BRAVE_API_KEY=... (Linux)[/dim]"
        )

    system = """Kamu adalah seorang peneliti konten yang sangat berpengalaman.
Tugasmu: menganalisis dan mensintesis data dari berbagai sumber menjadi materi riset yang mendalam.
Jika diberikan hasil pencarian internet, gunakan informasi tersebut sebagai referensi utama.
Selalu berikan: latar belakang, fakta penting, contoh nyata, dan hal wajib yang harus ada di bab.
Bahasa output: Bahasa Indonesia yang jelas dan informatif."""

    research_results = {}

    for bab in outline.get("bab", []):
        nomor = bab["nomor"]
        judul = bab["judul"]
        poin  = bab.get("poin_utama", [])
        poin_str = "\n".join(f"  - {p}" for p in poin)

        # ── Langkah 1: Cari data dari internet via Brave Search ────────
        web_context = ""
        if BRAVE_ENABLED:
            console.print(f"\n  [dim]Mencari data internet untuk Bab {nomor}: {judul}...[/dim]")
            web_context = search_for_chapter(judul, poin)

        # ── Langkah 2: Susun prompt — gabungkan web context + instruksi ─
        if web_context:
            web_section = f"""
REFERENSI DARI INTERNET (gunakan sebagai data faktual):
{web_context}

Berdasarkan referensi internet di atas dan pengetahuanmu sendiri, buat riset untuk bab ini:"""
        else:
            web_section = "\nBerdasarkan pengetahuanmu, buat riset untuk bab ini:"

        user = f"""Riset mendalam untuk bab dari buku "{outline['judul_buku']}":

BAB {nomor}: {judul}
Deskripsi: {bab.get('deskripsi', '')}
Poin utama yang harus dibahas:
{poin_str}
{web_section}

1. Latar belakang dan konteks (2–3 paragraf)
2. Fakta dan data penting (5–7 poin, sertakan angka/statistik jika ada)
3. Contoh kasus nyata atau studi kasus (2–3 contoh)
4. Perspektif pakar atau sumber terpercaya
5. Hal-hal WAJIB yang harus ada di bab ini
6. Daftar sumber referensi (jika dari internet, cantumkan URL-nya)"""

        # ── Langkah 3: LLM sintesis hasil riset ────────────────────────
        # unload_after=False → llama3.1 TETAP di RAM karena Agent 3 butuh model sama
        research = call_agent(
            f"Researcher Bab {nomor}", config["agent2_researcher"], system, user,
            temperature=0.6, unload_after=False,
        )

        # Simpan web context mentah + hasil sintesis LLM
        raw_context_note = (
            f"[SUMBER INTERNET — {len(web_context.splitlines())} baris data]\n\n"
            + web_context + "\n\n[SINTESIS LLM]\n\n"
            if web_context else "[Riset dari pengetahuan LLM — tanpa data internet]\n\n"
        )

        research_results[nomor] = {
            "bab_info":     bab,
            "web_context":  web_context,
            "materi_riset": research,
        }
        save_output(f"02_riset_bab{nomor:02d}.txt", raw_context_note + research)

    console.print(f"\n[green]✓ Riset selesai untuk {len(research_results)} bab[/green]")
    return research_results


# ══════════════════════════════════════════════════════════════
# AGENT 3: CHAPTER WRITER
# Model terbaik: llama3.1:8b (penulis terbaik, panjang konten)
# Tugas: Menulis konten lengkap setiap bab berdasarkan riset
# num_ctx dinaikkan ke 16384 agar tidak terpotong di tengah
# ══════════════════════════════════════════════════════════════

def agent3_chapter_writer(outline: dict, research: dict, config: dict) -> dict:
    console.print(Panel(
        "[bold]AGENT 3 — CHAPTER WRITER[/bold]\nMenulis konten lengkap setiap bab",
        style="green"
    ))

    system = """Kamu adalah penulis buku profesional Indonesia yang berpengalaman.

ATURAN WAJIB — JANGAN DILANGGAR:
1. Tulis MINIMUM 1.500 kata per bab. Lebih panjang SELALU lebih baik.
2. JANGAN copy-paste dari materi riset. Materi riset hanya sebagai REFERENSI — tulis ulang sepenuhnya dengan gaya naratif.
3. JANGAN gunakan format bullet point/daftar sebagai isi utama. Tulis dalam PARAGRAF yang mengalir.
4. Setiap sub-bab minimal 3 paragraf penuh.
5. Gunakan analogi, metafora, dan contoh konkret yang mudah dipahami pembaca Indonesia.
6. Gaya bahasa: hangat, mengalir, informatif — seperti buku teks berkualitas tinggi, bukan artikel Wikipedia.

STRUKTUR WAJIB per bab:
## [Judul Bab]

### Pembuka (hook 2–3 paragraf)
Mulai dengan cerita pendek, pertanyaan retoris, atau fakta mengejutkan yang relevan.

### [Sub-topik 1]
Minimal 3 paragraf mendalam. Jelaskan konsep, berikan contoh, hubungkan ke konteks Indonesia.

### [Sub-topik 2]
Minimal 3 paragraf mendalam.

### [Sub-topik 3 dan seterusnya...]
Minimal 3 paragraf mendalam per sub-topik.

### Rangkuman Bab
Simpulkan 3–5 poin utama dalam paragraf (BUKAN bullet point).

### Jembatan ke Bab Berikutnya
1 paragraf yang menghubungkan isi bab ini dengan bab selanjutnya."""

    chapters = {}

    for nomor, data in research.items():
        bab_info = data["bab_info"]
        materi   = data["materi_riset"]
        poin     = bab_info.get("poin_utama", [])

        # Buat sub-judul dari poin utama agar LLM tidak bingung
        sub_topics = "\n".join(f"  {i+1}. {p}" for i, p in enumerate(poin)) if poin else "  (sesuai materi riset)"

        # Bab sebelum dan sesudah untuk jembatan antar bab
        semua_bab  = outline.get("bab", [])
        bab_sebelum = next((b["judul"] for b in semua_bab if b["nomor"] == nomor - 1), None)
        bab_sesudah = next((b["judul"] for b in semua_bab if b["nomor"] == nomor + 1), None)
        jembatan_info = f'Bab berikutnya adalah BAB {nomor+1}: "{bab_sesudah}"' if bab_sesudah else "Ini adalah bab terakhir — tulis penutup yang menginspirasi."

        user = f"""Tulis BAB {nomor}: {bab_info['judul']}
Buku: "{outline['judul_buku']}"
Target pembaca: {outline.get('target_pembaca', 'Pembaca umum — pemula hingga menengah')}

SUB-TOPIK YANG HARUS DIBAHAS (jadikan sub-judul ###):
{sub_topics}

MATERI RISET (gunakan sebagai REFERENSI, jangan di-copy):
{materi}

INSTRUKSI KHUSUS:
- Target: MINIMUM 1.500 kata. Idealnya 1.800–2.500 kata.
- Tulis dalam paragraf naratif, BUKAN daftar/bullet point di isi utama.
- Setiap konsep teknis harus dijelaskan dengan analogi sehari-hari yang relevan untuk pembaca Indonesia.
- Sertakan setidaknya 2 contoh nyata atau skenario praktis.
- {jembatan_info}
- Mulai langsung dengan ## {bab_info['judul']} (tanpa teks pembuka sebelumnya).
- Format: Markdown."""

        all_nomor   = list(research.keys())
        is_last_bab = (nomor == all_nomor[-1])

        chapter_content = call_agent(
            f"Writer Bab {nomor}", config["agent3_writer"], system, user,
            temperature=0.75, unload_after=is_last_bab,
            num_ctx=16384,   # naikkan konteks agar bab panjang tidak terpotong
        )

        # Cek panjang — jika terlalu pendek, jalankan lagi dengan perintah lebih tegas
        word_count = len(chapter_content.split())
        if word_count < 600:
            console.print(f"  [yellow]⚠ Bab {nomor} terlalu pendek ({word_count} kata) — menulis ulang...[/yellow]")
            expand_user = f"""Bab yang kamu tulis sebelumnya terlalu pendek ({word_count} kata).
Tulis ulang BAB {nomor}: {bab_info['judul']} dengan JAUH lebih lengkap dan mendalam.
MINIMUM 1.500 kata. Kembangkan setiap sub-topik menjadi beberapa paragraf penuh.

Materi riset:
{materi}

Ingat: tulis dalam paragraf naratif mengalir, bukan daftar. Minimal 1.500 kata.
Mulai langsung dengan ## {bab_info['judul']}"""
            chapter_content = call_agent(
                f"Writer Bab {nomor} [ulang]", config["agent3_writer"], system, expand_user,
                temperature=0.8, unload_after=is_last_bab,
                num_ctx=16384,
            )

        chapters[nomor] = {"bab_info": bab_info, "konten": chapter_content}
        save_output(f"03_draft_bab{nomor:02d}.md", chapter_content)

    console.print(f"[green]✓ Draft selesai untuk {len(chapters)} bab[/green]")
    return chapters


# ══════════════════════════════════════════════════════════════
# AGENT 4: EDITOR & REVIEWER
# Model terbaik: mistral:7b (kritis, analitis, presisi)
# Tugas: Review, koreksi, perbaiki, dan PERLUAS konten tipis
# ══════════════════════════════════════════════════════════════

def agent4_editor_reviewer(chapters: dict, config: dict) -> dict:
    console.print(Panel(
        "[bold]AGENT 4 — EDITOR & REVIEWER[/bold]\nReview, perbaiki, dan perluas konten setiap bab",
        style="yellow"
    ))

    system = """Kamu adalah editor buku senior Indonesia yang sangat teliti.

TUGASMU:
1. Perbaiki tata bahasa, ejaan, dan tanda baca
2. Hapus duplikasi heading atau konten yang diulang
3. Perkuat argumen yang lemah atau terlalu dangkal
4. Pastikan setiap sub-bab minimal 3 paragraf penuh
5. Jika ada bagian yang terlalu pendek (< 2 paragraf), KEMBANGKAN dengan penjelasan tambahan
6. Ubah format bullet point di isi utama menjadi paragraf naratif
7. Pastikan ada rangkuman dan jembatan ke bab berikutnya di akhir
8. Pertahankan SEMUA informasi penting dari draft asli

PENTING: Kembalikan KONTEN LENGKAP yang sudah diedit dan diperluas — jangan hanya koreksi kecil.
Target akhir: setiap bab MINIMUM 1.200 kata setelah editing."""

    edited_chapters = {}

    for nomor, data in chapters.items():
        bab_info = data["bab_info"]
        draft    = data["konten"]
        wc_draft = len(draft.split())

        console.print(f"  [dim]Bab {nomor}: {wc_draft} kata di draft[/dim]")

        if wc_draft < 400:
            # Draft terlalu pendek — perintahkan expand agresif
            expand_note = (
                f"\n\n⚠ PERHATIAN EDITOR: Draft ini sangat pendek ({wc_draft} kata). "
                f"Kamu WAJIB mengembangkan setiap bagian secara signifikan hingga minimal 1.200 kata. "
                f"Tambahkan penjelasan mendalam, contoh tambahan, dan analogi baru untuk setiap sub-topik."
            )
        elif wc_draft < 800:
            expand_note = (
                f"\n\n⚠ PERHATIAN EDITOR: Draft ini kurang panjang ({wc_draft} kata). "
                f"Perluas setiap sub-bab yang ada — tambahkan contoh, penjelasan lebih dalam, atau perspektif tambahan."
            )
        else:
            expand_note = ""

        user = f"""Edit dan perbaiki BAB {nomor}: {bab_info['judul']}
{expand_note}

DRAFT ASLI ({wc_draft} kata):
{draft}

CHECKLIST EDITING:
✓ Hapus heading yang duplikat (hanya boleh ada satu ## per judul bab)
✓ Ubah bullet point di isi utama menjadi paragraf naratif
✓ Koreksi tata bahasa, ejaan (gunakan EYD yang benar)
✓ Setiap sub-bab minimal 3 paragraf penuh — kembangkan yang kurang
✓ Perkuat/ganti kalimat pembuka yang lemah
✓ Pastikan ada ### Rangkuman Bab di akhir (dalam paragraf, bukan bullet)
✓ Pastikan ada ### Jembatan ke Bab Berikutnya di akhir
✓ Pertahankan semua fakta dan informasi penting

Kembalikan KONTEN BAB YANG SUDAH DIEDIT SECARA LENGKAP dalam format Markdown."""

        edited = call_agent(
            f"Editor Bab {nomor}", config["agent4_editor"], system, user,
            temperature=0.4, num_ctx=16384,
        )

        wc_edited = len(edited.split())
        console.print(f"  [dim]Bab {nomor}: {wc_draft} → {wc_edited} kata setelah editing[/dim]")

        edited_chapters[nomor] = {"bab_info": bab_info, "konten_final": edited}
        save_output(f"04_edited_bab{nomor:02d}.md", edited)

    console.print(f"[green]✓ Editing selesai untuk {len(edited_chapters)} bab[/green]")
    return edited_chapters


# ══════════════════════════════════════════════════════════════
# AGENT 5: FORMATTER
# Model terbaik: phi3:mini (ringan, cukup untuk assembling)
# Tugas: Buat halaman depan + daftar isi, lalu SAMBUNG langsung
#        konten bab yang sudah diedit — TIDAK menulis ulang bab.
#        Ini mencegah Agent 5 meringkas/memenggal isi bab.
# ══════════════════════════════════════════════════════════════

def agent5_formatter(outline: dict, edited_chapters: dict, config: dict) -> str:
    console.print(Panel(
        "[bold]AGENT 5 — FORMATTER[/bold]\nMenyusun halaman depan & menggabungkan buku final",
        style="red"
    ))

    judul      = outline['judul_buku']
    deskripsi  = outline.get('deskripsi_singkat', '')
    target     = outline.get('target_pembaca', 'Pembaca umum')
    bab_list   = outline.get("bab", [])

    # ── Langkah 1: Minta LLM buat HANYA halaman depan + kata pengantar ──
    system_front = """Kamu adalah formatter dokumen buku.
Tugasmu: buat HANYA bagian depan buku (halaman judul, kata pengantar, daftar isi).
JANGAN menulis isi bab — isi bab akan ditambahkan secara terpisah."""

    daftar_isi_text = "\n".join(
        f"{b['nomor']}. {b['judul']}" for b in bab_list
    )

    user_front = f"""Buat bagian depan untuk buku berikut:

Judul     : {judul}
Deskripsi : {deskripsi}
Pembaca   : {target}

Daftar bab:
{daftar_isi_text}

Buat dalam format Markdown:
1. Halaman judul (# Judul, penulis: Tim AI Agent, tahun: {time.strftime('%Y')})
2. Kata pengantar singkat (2–3 paragraf, hangat dan memotivasi)
3. Daftar Isi (## Daftar Isi) dengan format:
   - [Bab N: Judul](#anchor)
4. Cara menggunakan buku ini (1 paragraf)

BERHENTI setelah daftar isi — jangan tulis isi bab apapun."""

    front_matter = call_agent(
        "Formatter (halaman depan)", config["agent5_formatter"],
        system_front, user_front, temperature=0.3, num_ctx=4096,
    )

    # ── Langkah 2: Sambung konten bab langsung dari file edited ──────────
    # Ini TIDAK melalui LLM — konten bab disambung apa adanya (sudah diedit A4)
    console.print("[dim]  Menggabungkan semua bab ke dokumen final...[/dim]")

    body_parts = []
    total_words = len(front_matter.split())

    for nomor, data in sorted(edited_chapters.items()):
        bab_konten = data["konten_final"].strip()
        bab_words  = len(bab_konten.split())
        total_words += bab_words
        console.print(f"  [dim]  + Bab {nomor}: {bab_words} kata[/dim]")
        body_parts.append(f"\n\n---\n\n{bab_konten}")

    # ── Langkah 3: Buat penutup & daftar pustaka via LLM ─────────────────
    system_back = """Kamu adalah formatter dokumen buku. Buat bagian penutup buku."""

    user_back = f"""Buat bagian penutup untuk buku "{judul}" dalam Markdown:

1. ## Penutup
   2–3 paragraf penutup yang inspiratif dan memotivasi pembaca untuk terus belajar.

2. ## Tentang Buku Ini
   Deskripsi singkat buku dan cara terbaik menggunakannya (1–2 paragraf).

3. ## Daftar Pustaka & Referensi Lanjutan
   Daftar 5–8 sumber belajar yang relevan (buku, website, kursus online) untuk topik "{judul}".
   Format:
   - **Nama Sumber** — Deskripsi singkat (URL jika ada)"""

    back_matter = call_agent(
        "Formatter (penutup)", config["agent5_formatter"],
        system_back, user_back, temperature=0.4, num_ctx=4096,
    )

    # ── Langkah 4: Gabung semua bagian ───────────────────────────────────
    final_book = (
        f"# {judul}\n\n"
        f"> *{deskripsi}*\n\n"
        + front_matter.strip()
        + "".join(body_parts)
        + f"\n\n---\n\n{back_matter.strip()}"
    )

    output_path = OUTPUT_DIR / "BUKU_FINAL.md"
    output_path.write_text(final_book, encoding="utf-8")

    file_size_kb = output_path.stat().st_size / 1024
    console.print(Panel(
        f"[bold green]✅ BUKU SELESAI![/bold green]\n\n"
        f"📄 File      : [cyan]{output_path}[/cyan]\n"
        f"📊 Total kata: [yellow]{total_words:,}[/yellow]\n"
        f"💾 Ukuran    : [yellow]{file_size_kb:.1f} KB[/yellow]",
        style="green"
    ))

    return final_book


# ══════════════════════════════════════════════════════════════
# PIPELINE UTAMA
# ══════════════════════════════════════════════════════════════

def run_book_pipeline(topic: str, use_lite_models: bool = False, num_bab: int = 7):
    """Jalankan seluruh pipeline 5 agen."""

    config = MODEL_CONFIG_LITE if use_lite_models else MODEL_CONFIG

    console.print(Panel(
        f"[bold white]🚀 SISTEM MULTI-AGEN PENULISAN BUKU[/bold white]\n\n"
        f"Topik  : [cyan]{topic}[/cyan]\n"
        f"Jumlah : [cyan]{num_bab} bab[/cyan]\n"
        f"Mode   : [yellow]{'Lite (3B)' if use_lite_models else 'Full (7-8B)'}[/yellow]\n"
        f"Output : [green]{OUTPUT_DIR.absolute()}[/green]",
        style="bold blue"
    ))
    
    # Tampilkan konfigurasi model
    table = Table(title="Konfigurasi Agen", show_header=True)
    table.add_column("Agen", style="cyan")
    table.add_column("Tugas")
    table.add_column("Model", style="yellow")
    rows = [
        ("Agent 1", "Outline Planner",    config["agent1_planner"]),
        ("Agent 2", "Content Researcher", config["agent2_researcher"]),
        ("Agent 3", "Chapter Writer",      config["agent3_writer"]),
        ("Agent 4", "Editor & Reviewer",  config["agent4_editor"]),
        ("Agent 5", "Formatter",          config["agent5_formatter"]),
    ]
    for agen, tugas, model in rows:
        table.add_row(agen, tugas, model)
    console.print(table)

    console.print("\n[bold]Tekan Enter untuk mulai, atau Ctrl+C untuk batal...[/bold]")
    try:
        input()
    except KeyboardInterrupt:
        console.print("\n[yellow]Pipeline dibatalkan.[/yellow]")
        sys.exit(0)

    start_total = time.time()

    # ── Jalankan 5 agen SATU PERSATU — model di-unload sebelum agen berikutnya ──
    #
    # Urutan RAM saat pipeline berjalan:
    #   [A1] mistral:7b loaded  → selesai → UNLOAD mistral
    #   [A2] llama3.1:8b loaded → selesai → TETAP (A3 sama)
    #   [A3] llama3.1:8b (sudah di RAM, langsung pakai)
    #         → selesai → UNLOAD llama3.1
    #   [A4] mistral:7b loaded  → selesai → UNLOAD mistral
    #   [A5] phi3:mini loaded   → selesai → UNLOAD phi3
    #
    # Maksimal hanya 1 model di RAM setiap saat.

    console.print("\n[bold dim]─── MULAI PIPELINE — MODEL BERJALAN SATU PERSATU ───[/bold dim]\n")

    # Agent 1
    console.print("[dim]RAM: kosong → load mistral:7b[/dim]")
    outline = agent1_outline_planner(topic, config, num_bab=num_bab)
    # unload otomatis terjadi di dalam call_agent (unload_after=True)

    # Agent 2
    console.print("[dim]RAM: kosong → load llama3.1:8b[/dim]")
    research = agent2_content_researcher(outline, config)
    # llama3.1 TIDAK di-unload di sini karena Agent 3 butuh model yang sama
    # (optimasi: skip reload jika model sama)

    # Agent 3 — model sama dengan Agent 2, skip reload
    console.print("[dim]RAM: llama3.1:8b masih aktif → langsung pakai[/dim]")
    draft_chapters = agent3_chapter_writer(outline, research, config)
    # setelah Agent 3 selesai, llama3.1 di-unload

    # Agent 4
    console.print("[dim]RAM: kosong → load mistral:7b[/dim]")
    edited_chapters = agent4_editor_reviewer(draft_chapters, config)

    # Agent 5
    console.print("[dim]RAM: kosong → load phi3:mini[/dim]")
    final_book = agent5_formatter(outline, edited_chapters, config)
    
    total_time = time.time() - start_total
    minutes = int(total_time // 60)
    seconds = int(total_time % 60)
    
    console.print(Panel(
        f"[bold green]🎉 PIPELINE SELESAI![/bold green]\n\n"
        f"⏱  Total waktu: [cyan]{minutes}m {seconds}s[/cyan]\n"
        f"📚 Semua file tersimpan di: [yellow]{OUTPUT_DIR.absolute()}[/yellow]\n\n"
        f"File yang dihasilkan:\n"
        f"  01_outline.json          → Struktur buku\n"
        f"  02_riset_babXX.txt       → Materi riset per bab\n"
        f"  03_draft_babXX.md        → Draft awal per bab\n"
        f"  04_edited_babXX.md       → Draft setelah editing\n"
        f"  BUKU_FINAL.md            → 📖 Buku final lengkap",
        style="bold green"
    ))
    
    return final_book


# ══════════════════════════════════════════════════════════════
# ENTRY POINT
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":

    use_lite = "--lite" in sys.argv

    # Mode diagnosa: python book_agents.py --test-brave
    if "--test-brave" in sys.argv:
        ok = test_brave_connection()
        sys.exit(0 if ok else 1)

    # ── Banner ────────────────────────────────────────────────
    console.print(Panel(
        "[bold white]📚 SISTEM MULTI-AGEN PENULISAN BUKU[/bold white]\n"
        "[dim]Powered by Ollama · Optimized for 16GB RAM[/dim]",
        style="bold blue", padding=(1, 4)
    ))

    # ── Parse argumen CLI ─────────────────────────────────────
    # Filter flag yang dikenal
    raw_args = sys.argv[1:]
    known_flags = {"--lite", "--test-brave"}

    # Cek --bab N  (mis: --bab 12)
    NUM_BAB_CLI = None
    filtered_args = []
    i = 0
    while i < len(raw_args):
        if raw_args[i] == "--bab":
            if i + 1 < len(raw_args) and raw_args[i + 1].isdigit():
                NUM_BAB_CLI = int(raw_args[i + 1])
                i += 2
                continue
        if raw_args[i] not in known_flags:
            filtered_args.append(raw_args[i])
        i += 1

    # ── Input topik ───────────────────────────────────────────
    if filtered_args:
        TOPIK_BUKU = " ".join(filtered_args)
        console.print(f"[dim]Topik dari argumen CLI: [cyan]{TOPIK_BUKU}[/cyan][/dim]\n")
    else:
        console.print("[bold]Masukkan topik atau judul buku yang ingin ditulis.[/bold]")
        console.print("[dim]Contoh: Panduan Bisnis Online untuk UMKM Indonesia[/dim]")
        console.print("[dim]         Belajar Python dari Nol untuk Pemula[/dim]\n")

        while True:
            try:
                TOPIK_BUKU = input("📖 Topik buku : ").strip()
            except (EOFError, KeyboardInterrupt):
                console.print("\n[yellow]Dibatalkan.[/yellow]")
                sys.exit(0)
            if len(TOPIK_BUKU) < 5:
                console.print("[red]⚠ Topik terlalu pendek, minimal 5 karakter.[/red]")
                continue
            if len(TOPIK_BUKU) > 200:
                console.print("[red]⚠ Topik terlalu panjang, maksimal 200 karakter.[/red]")
                continue
            break
        console.print(f"[green]✓ Topik:[/green] [bold cyan]{TOPIK_BUKU}[/bold cyan]")

    # ── Input jumlah bab ──────────────────────────────────────
    if NUM_BAB_CLI is not None:
        NUM_BAB = NUM_BAB_CLI
        console.print(f"[dim]Jumlah bab dari CLI: [cyan]{NUM_BAB}[/cyan][/dim]\n")
    else:
        console.print("\n[bold]Berapa jumlah bab yang diinginkan?[/bold]")
        console.print("[dim]Rekomendasi: 5–10 bab untuk buku pemula, 10–20 untuk buku lengkap[/dim]")
        console.print("[dim]Semakin banyak bab → semakin lama proses penulisan[/dim]\n")

        while True:
            try:
                bab_input = input("📑 Jumlah bab  : ").strip()
            except (EOFError, KeyboardInterrupt):
                console.print("\n[yellow]Dibatalkan.[/yellow]")
                sys.exit(0)
            if not bab_input.isdigit():
                console.print("[red]⚠ Masukkan angka, contoh: 10[/red]")
                continue
            NUM_BAB = int(bab_input)
            if NUM_BAB < 3:
                console.print("[red]⚠ Minimal 3 bab.[/red]")
                continue
            if NUM_BAB > 30:
                console.print("[yellow]⚠ Lebih dari 30 bab akan memakan waktu sangat lama. Lanjutkan? (y/n): [/yellow]", end="")
                try:
                    konfirm = input().strip().lower()
                except (EOFError, KeyboardInterrupt):
                    sys.exit(0)
                if konfirm != "y":
                    continue
            break
        console.print(f"[green]✓ Jumlah bab:[/green] [bold cyan]{NUM_BAB} bab[/bold cyan]\n")

    run_book_pipeline(TOPIK_BUKU, use_lite_models=use_lite, num_bab=NUM_BAB)
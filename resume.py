"""
╔══════════════════════════════════════════════════════════════╗
║           RESUME PIPELINE — LANJUT DARI MANA SAJA           ║
╚══════════════════════════════════════════════════════════════╝

Script ini membaca file yang sudah ada di output_buku/ lalu
melanjutkan pipeline dari agent yang belum selesai.

Cara pakai:
    python resume.py              ← deteksi otomatis, tanya interaktif
    python resume.py --from 2     ← paksa mulai dari Agent 2
    python resume.py --from 4     ← paksa mulai dari Agent 4
    python resume.py --lite       ← gunakan model 3B
    python resume.py --skip-done  ← skip bab yang sudah ada tanpa tanya

File yang dibaca per agent:
    Agent 1 → tidak ada (generate baru dari topik)
    Agent 2 → 01_outline.json
    Agent 3 → 01_outline.json + 02_riset_babXX.txt
    Agent 4 → 01_outline.json + 03_draft_babXX.md
    Agent 5 → 01_outline.json + 04_edited_babXX.md
"""

import sys
import json
import time
from pathlib import Path

# ── Import dari book_agents.py ────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent))
from book_agents import (
    OUTPUT_DIR, MODEL_CONFIG, MODEL_CONFIG_LITE,
    agent1_outline_planner,
    agent2_content_researcher,
    agent3_chapter_writer,
    agent4_editor_reviewer,
    agent5_formatter,
    run_book_pipeline,
    console,
)
from rich.panel import Panel
from rich.table import Table


# ══════════════════════════════════════════════════════════════
# HELPERS — baca file output yang sudah ada
# ══════════════════════════════════════════════════════════════

def load_outline() -> dict | None:
    """Baca 01_outline.json. Return None jika tidak ada."""
    p = OUTPUT_DIR / "01_outline.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        console.print(f"[red]✗ Gagal baca outline: {e}[/red]")
        return None


def get_bab_info(outline: dict, nomor: int) -> dict:
    """Ambil info bab dari outline, fallback ke default."""
    return next(
        (b for b in outline.get("bab", []) if b["nomor"] == nomor),
        {"nomor": nomor, "judul": f"Bab {nomor}", "deskripsi": "", "poin_utama": []}
    )


def load_research(outline: dict) -> dict:
    """Baca 02_riset_babXX.txt → dict {nomor: {bab_info, web_context, materi_riset}}"""
    results = {}
    for f in sorted(OUTPUT_DIR.glob("02_riset_bab*.md")) + sorted(OUTPUT_DIR.glob("02_riset_bab*.txt")):
        try:
            stem = f.stem  # 02_riset_bab03
            nomor = int(stem.replace("02_riset_bab", ""))
        except ValueError:
            continue
        konten = f.read_text(encoding="utf-8")
        results[nomor] = {
            "bab_info":    get_bab_info(outline, nomor),
            "web_context": "",
            "materi_riset": konten,
        }
    return results


def load_drafts(outline: dict) -> dict:
    """Baca 03_draft_babXX.md → dict {nomor: {bab_info, konten}}"""
    results = {}
    for f in sorted(OUTPUT_DIR.glob("03_draft_bab*.md")):
        try:
            nomor = int(f.stem.replace("03_draft_bab", ""))
        except ValueError:
            continue
        results[nomor] = {
            "bab_info": get_bab_info(outline, nomor),
            "konten":   f.read_text(encoding="utf-8"),
        }
    return results


def load_edited(outline: dict) -> dict:
    """Baca 04_edited_babXX.md → dict {nomor: {bab_info, konten_final}}"""
    results = {}
    for f in sorted(OUTPUT_DIR.glob("04_edited_bab*.md")):
        try:
            nomor = int(f.stem.replace("04_edited_bab", ""))
        except ValueError:
            continue
        results[nomor] = {
            "bab_info":     get_bab_info(outline, nomor),
            "konten_final": f.read_text(encoding="utf-8"),
        }
    return results


def count_files(pattern: str) -> int:
    return len(list(OUTPUT_DIR.glob(pattern)))


# ══════════════════════════════════════════════════════════════
# DETEKSI OTOMATIS — agent mana yang sudah selesai
# ══════════════════════════════════════════════════════════════

def detect_checkpoint() -> int:
    """
    Periksa file output dan return nomor agent TERAKHIR yang selesai.
    0 = belum ada sama sekali
    1 = outline sudah ada
    2 = riset sudah ada
    3 = draft sudah ada
    4 = edited sudah ada
    5 = BUKU_FINAL.md sudah ada (pipeline selesai)
    """
    if (OUTPUT_DIR / "BUKU_FINAL.md").exists():
        return 5
    if count_files("04_edited_bab*.md") > 0:
        return 4
    if count_files("03_draft_bab*.md") > 0:
        return 3
    if count_files("02_riset_bab*.txt") > 0 or count_files("02_riset_bab*.md") > 0:
        return 2
    if (OUTPUT_DIR / "01_outline.json").exists():
        return 1
    return 0


def missing_babs(outline: dict, pattern: str, prefix: str) -> list[int]:
    """
    Cari nomor bab yang BELUM ada filenya.
    Berguna untuk skip bab yang sudah selesai di tengah agent.
    """
    semua = {b["nomor"] for b in outline.get("bab", [])}
    sudah = set()
    for f in OUTPUT_DIR.glob(pattern):
        try:
            sudah.add(int(f.stem.replace(prefix, "")))
        except ValueError:
            pass
    return sorted(semua - sudah)


# ══════════════════════════════════════════════════════════════
# TAMPILKAN STATUS
# ══════════════════════════════════════════════════════════════

AGENT_LABELS = {
    1: ("Outline Planner",   "01_outline.json",      "blue"),
    2: ("Content Researcher","02_riset_babXX.txt",   "magenta"),
    3: ("Chapter Writer",    "03_draft_babXX.md",    "green"),
    4: ("Editor & Reviewer", "04_edited_babXX.md",   "yellow"),
    5: ("Formatter",         "BUKU_FINAL.md",         "red"),
}

def show_status(checkpoint: int, outline: dict | None):
    table = Table(title="📊 Status Pipeline", show_header=True, header_style="dim")
    table.add_column("Agen", width=8)
    table.add_column("Tugas")
    table.add_column("Output")
    table.add_column("Status", width=12)

    n_bab = len(outline.get("bab", [])) if outline else "?"

    counts = {
        1: 1 if (OUTPUT_DIR / "01_outline.json").exists() else 0,
        2: count_files("02_riset_bab*.txt") + count_files("02_riset_bab*.md"),
        3: count_files("03_draft_bab*.md"),
        4: count_files("04_edited_bab*.md"),
        5: 1 if (OUTPUT_DIR / "BUKU_FINAL.md").exists() else 0,
    }

    for ag, (label, output, _) in AGENT_LABELS.items():
        c = counts[ag]
        if ag == 1 or ag == 5:
            done = c == 1
            status = "[green]✓ Selesai[/green]" if done else "[dim]Belum[/dim]"
        else:
            total = n_bab if isinstance(n_bab, int) else "?"
            done  = isinstance(n_bab, int) and c == n_bab
            partial = c > 0 and not done
            if done:
                status = f"[green]✓ {c}/{total}[/green]"
            elif partial:
                status = f"[yellow]⚡ {c}/{total}[/yellow]"
            else:
                status = "[dim]Belum[/dim]"
        table.add_row(f"Agent {ag}", label, output, status)

    console.print(table)


# ══════════════════════════════════════════════════════════════
# RESUME PER AGENT
# ══════════════════════════════════════════════════════════════

def resume_from_agent2(outline, config, skip_done):
    """Jalankan Agent 2, skip bab yang risetnya sudah ada."""
    missing = missing_babs(outline, "02_riset_bab*.txt", "02_riset_bab")
    missing += missing_babs(outline, "02_riset_bab*.md",  "02_riset_bab")
    missing = sorted(set(missing))

    if not missing:
        console.print("[green]✓ Semua riset sudah ada — skip Agent 2[/green]")
        return load_research(outline)

    if skip_done and missing != [b["nomor"] for b in outline.get("bab", [])]:
        console.print(f"[yellow]⚡ Skip bab yang sudah ada, riset ulang bab: {missing}[/yellow]")
        # Buat outline sementara hanya dengan bab yang belum diproses
        partial_outline = {**outline, "bab": [b for b in outline["bab"] if b["nomor"] in missing]}
        agent2_content_researcher(partial_outline, config)
    else:
        agent2_content_researcher(outline, config)

    return load_research(outline)


def resume_from_agent3(outline, research, config, skip_done):
    """Jalankan Agent 3, skip bab yang draftnya sudah ada."""
    missing = missing_babs(outline, "03_draft_bab*.md", "03_draft_bab")

    if not missing:
        console.print("[green]✓ Semua draft sudah ada — skip Agent 3[/green]")
        return load_drafts(outline)

    if skip_done and missing != [b["nomor"] for b in outline.get("bab", [])]:
        console.print(f"[yellow]⚡ Skip bab yang sudah ada, tulis ulang bab: {missing}[/yellow]")
        partial_research = {k: v for k, v in research.items() if k in missing}
        agent3_chapter_writer(outline, partial_research, config)
    else:
        agent3_chapter_writer(outline, research, config)

    return load_drafts(outline)


def resume_from_agent4(outline, drafts, config, skip_done):
    """Jalankan Agent 4, skip bab yang sudah diedit."""
    missing = missing_babs(outline, "04_edited_bab*.md", "04_edited_bab")

    if not missing:
        console.print("[green]✓ Semua bab sudah diedit — skip Agent 4[/green]")
        return load_edited(outline)

    if skip_done and missing != [b["nomor"] for b in outline.get("bab", [])]:
        console.print(f"[yellow]⚡ Skip bab yang sudah ada, edit ulang bab: {missing}[/yellow]")
        partial_drafts = {k: v for k, v in drafts.items() if k in missing}
        agent4_editor_reviewer(partial_drafts, config)
    else:
        agent4_editor_reviewer(drafts, config)

    return load_edited(outline)


def resume_from_agent5(outline, edited, config):
    """Jalankan Agent 5."""
    if (OUTPUT_DIR / "BUKU_FINAL.md").exists():
        console.print("[yellow]⚠ BUKU_FINAL.md sudah ada. Timpa? (y/n): [/yellow]", end="")
        try:
            if input().strip().lower() != "y":
                console.print("[dim]Dibatalkan.[/dim]")
                return
        except (EOFError, KeyboardInterrupt):
            return
    agent5_formatter(outline, edited, config)


# ══════════════════════════════════════════════════════════════
# ENTRY POINT
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":

    USE_LITE  = "--lite"       in sys.argv
    SKIP_DONE = "--skip-done"  in sys.argv
    config    = MODEL_CONFIG_LITE if USE_LITE else MODEL_CONFIG

    # Parse --from N
    FROM_AGENT = None
    for i, arg in enumerate(sys.argv):
        if arg == "--from" and i + 1 < len(sys.argv):
            try:
                FROM_AGENT = int(sys.argv[i + 1])
            except ValueError:
                console.print("[red]✗ --from harus diikuti angka 1–5[/red]")
                sys.exit(1)

    # ── Banner ──────────────────────────────────────────────
    console.print(Panel(
        "[bold white]🔄 RESUME PIPELINE — LANJUT DARI MANA SAJA[/bold white]\n"
        "[dim]Membaca file yang sudah ada di output_buku/[/dim]",
        style="bold blue", padding=(1, 4)
    ))

    # ── Cek folder output ada ────────────────────────────────
    if not OUTPUT_DIR.exists():
        console.print(f"[red]✗ Folder {OUTPUT_DIR} tidak ditemukan.[/red]")
        console.print("[dim]  Pastikan menjalankan script ini di folder yang sama dengan book_agents.py[/dim]")
        sys.exit(1)

    # ── Deteksi checkpoint ───────────────────────────────────
    checkpoint = detect_checkpoint()
    outline    = load_outline()

    show_status(checkpoint, outline)
    console.print()

    if checkpoint == 5:
        console.print("[green]✓ Pipeline sudah selesai penuh.[/green]")
        console.print("[dim]  Gunakan --from 5 untuk regenerate BUKU_FINAL.md saja.[/dim]")
        if FROM_AGENT != 5:
            sys.exit(0)

    # ── Tentukan start agent ─────────────────────────────────
    if FROM_AGENT:
        start = FROM_AGENT
        console.print(f"[cyan]▶ Dipaksa mulai dari Agent {start}[/cyan]\n")
    else:
        # Otomatis: lanjut dari agent setelah checkpoint
        start = checkpoint + 1
        if start > 5:
            start = 5  # regenerate formatter saja

        console.print(f"[cyan]▶ Terdeteksi checkpoint: Agent {checkpoint} selesai[/cyan]")
        console.print(f"[cyan]▶ Melanjutkan dari: Agent {start} — {AGENT_LABELS[start][0]}[/cyan]")

        # Konfirmasi
        console.print(f"\n[bold]Lanjut dari Agent {start}? (Enter = ya, n = pilih manual): [/bold]", end="")
        try:
            jawab = input().strip().lower()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[yellow]Dibatalkan.[/yellow]")
            sys.exit(0)

        if jawab == "n":
            console.print("[bold]Mulai dari agent mana? (1–5): [/bold]", end="")
            try:
                start = int(input().strip())
                if start not in range(1, 6):
                    raise ValueError
            except (ValueError, EOFError, KeyboardInterrupt):
                console.print("[red]Input tidak valid.[/red]")
                sys.exit(1)

    # ── Validasi: pastikan file prasyarat ada ────────────────
    prereq_ok = True
    if start >= 2 and not (OUTPUT_DIR / "01_outline.json").exists():
        console.print("[red]✗ 01_outline.json tidak ada — tidak bisa mulai dari Agent 2+[/red]")
        prereq_ok = False
    if start >= 3 and count_files("02_riset_bab*.txt") + count_files("02_riset_bab*.md") == 0:
        console.print("[red]✗ Tidak ada file 02_riset_bab* — tidak bisa mulai dari Agent 3+[/red]")
        prereq_ok = False
    if start >= 4 and count_files("03_draft_bab*.md") == 0:
        console.print("[red]✗ Tidak ada file 03_draft_bab* — tidak bisa mulai dari Agent 4+[/red]")
        prereq_ok = False
    if start >= 5 and count_files("04_edited_bab*.md") == 0:
        console.print("[red]✗ Tidak ada file 04_edited_bab* — tidak bisa mulai dari Agent 5[/red]")
        prereq_ok = False

    if not prereq_ok:
        sys.exit(1)

    # ── Jika start == 1, langsung jalankan pipeline penuh ───
    if start == 1:
        console.print("\n[bold]Masukkan topik buku: [/bold]", end="")
        try:
            topik = input().strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit(0)
        console.print("[bold]Jumlah bab: [/bold]", end="")
        try:
            num_bab = int(input().strip())
        except (ValueError, EOFError, KeyboardInterrupt):
            num_bab = 7
        run_book_pipeline(topik, use_lite_models=USE_LITE, num_bab=num_bab)
        sys.exit(0)

    # ── Load data sesuai start agent ─────────────────────────
    outline  = load_outline()
    research = {}
    drafts   = {}
    edited   = {}

    if start <= 3:
        research = load_research(outline)
        console.print(f"[dim]  Riset dimuat: {len(research)} bab[/dim]")

    if start <= 4:
        drafts = load_drafts(outline)
        console.print(f"[dim]  Draft dimuat: {len(drafts)} bab[/dim]")

    if start <= 5:
        edited = load_edited(outline)
        if edited:
            console.print(f"[dim]  Edited dimuat: {len(edited)} bab[/dim]")

    console.print()

    # ── Jalankan dari start agent sampai selesai ─────────────
    start_time = time.time()

    if start <= 2:
        console.print(Panel("[bold]AGENT 2 — CONTENT RESEARCHER[/bold]", style="magenta"))
        research = resume_from_agent2(outline, config, SKIP_DONE)
        time.sleep(3)

    if start <= 3:
        console.print(Panel("[bold]AGENT 3 — CHAPTER WRITER[/bold]", style="green"))
        drafts = resume_from_agent3(outline, research, config, SKIP_DONE)
        time.sleep(5)  # jeda RAM sebelum Agent 4

    if start <= 4:
        console.print(Panel("[bold]AGENT 4 — EDITOR & REVIEWER[/bold]", style="yellow"))
        edited = resume_from_agent4(outline, drafts, config, SKIP_DONE)
        time.sleep(3)

    if start <= 5:
        # Gabungkan edited dari disk dengan yang baru saja diproses
        all_edited = load_edited(outline)
        resume_from_agent5(outline, all_edited, config)

    # ── Selesai ──────────────────────────────────────────────
    elapsed = time.time() - start_time
    m, s    = divmod(int(elapsed), 60)
    console.print(Panel(
        f"[bold green]✅ RESUME SELESAI[/bold green]\n\n"
        f"⏱  Waktu  : [cyan]{m}m {s}s[/cyan]\n"
        f"📖 Output : [yellow]{OUTPUT_DIR.absolute() / 'BUKU_FINAL.md'}[/yellow]",
        style="green"
    ))
from __future__ import annotations

import argparse
import glob
import os
import re
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.transfermarkt.com"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


# --------------------------------------------------------------------------- #
# Ambil HTML
# --------------------------------------------------------------------------- #
def build_url(club_slug: str, club_id: int, season: int | None) -> str:
    url = f"{BASE_URL}/{club_slug}/kader/verein/{club_id}"
    if season:
        url += f"/saison_id/{season}"
    return url + "/plus/1"


def fetch_html(url: str) -> str:
    print(f"[i] Mengambil: {url}")
    resp = requests.get(url, headers=HEADERS, timeout=30)
    blocked = resp.headers.get("x-amzn-waf-action") or (
        resp.status_code == 202 and "items" not in resp.text
    )
    if blocked or resp.status_code in (403, 429):
        sys.exit(
            "\n[!] Transfermarkt memblokir request otomatis (bot protection / WAF).\n"
            "    Solusi: buka URL di atas lewat browser, tekan Ctrl+S, simpan sebagai\n"
            '    "Webpage, HTML only", lalu jalankan:\n'
            '        python scrape_persija.py --html "nama_file.html"\n'
        )
    resp.raise_for_status()
    return resp.text


# --------------------------------------------------------------------------- #
# Helper parsing
# --------------------------------------------------------------------------- #
def clean(text: str | None) -> str | None:
    if text is None:
        return None
    text = re.sub(r"\s+", " ", text).strip()
    return None if text in ("", "-", "?") else text


def parse_money(text: str | None) -> float | None:
    """'€450.0K' -> 450000, '€1.20M' -> 1200000, '€1.5bn' -> 1.5e9."""
    text = clean(text)
    if not text:
        return None
    m = re.search(r"([\d.,]+)\s*(bn|m|k|th\.?|mio\.?|mrd\.?)?", text, re.I)
    if not m:
        return None
    num = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "").lower().rstrip(".")
    mult = {"k": 1e3, "th": 1e3, "m": 1e6, "mio": 1e6, "bn": 1e9, "mrd": 1e9}.get(unit, 1)
    return num * mult


def parse_date(text: str | None) -> str | None:
    """'22/07/2026' atau 'Jul 22, 2026' -> '2026-07-22' (ISO)."""
    text = clean(text)
    if not text:
        return None
    for fmt in ("%d/%m/%Y", "%b %d, %Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return text  # biarkan apa adanya kalau format tidak dikenal


def id_from_href(href: str | None, kind: str) -> str | None:
    if not href:
        return None
    m = re.search(rf"/{kind}/(\d+)", href)
    return m.group(1) if m else None


# --------------------------------------------------------------------------- #
# Parsing tabel skuad
# --------------------------------------------------------------------------- #
HEADER_KEYS = [
    # (kata kunci di header, nama internal) — dicek berurutan
    ("date of birth", "dob"),
    ("signed from", "signed_from"),
    ("current club", "current_club"),
    ("market value", "market_value"),
    ("contract", "contract"),
    ("height", "height"),
    ("foot", "foot"),
    ("joined", "joined"),
    ("nat", "nationality"),
    ("player", "player"),
    ("#", "number"),
]


def column_map(table) -> dict[str, int]:
    """Petakan nama kolom internal -> indeks kolom, berdasarkan teks header tabel."""
    mapping: dict[str, int] = {}
    for i, th in enumerate(table.select(":scope > thead > tr > th")):
        label = re.sub(r"\s+", " ", th.get_text(" ")).strip().lower()
        for keyword, key in HEADER_KEYS:
            if keyword in label and key not in mapping:
                mapping[key] = i
                break
    return mapping


CLUB_URL_RE = re.compile(r"transfermarkt\.[a-z.]+/([\w-]+)/[\w-]+/verein/(\d+)", re.I)


def detect_page_url(soup: BeautifulSoup, html: str) -> str | None:
    """Cari URL asli halaman: tag canonical/og:url (Ctrl+S) atau komentar URL (bookmarklet)."""
    tag = soup.select_one('link[rel="canonical"]')
    if tag and tag.get("href"):
        return tag["href"]
    tag = soup.select_one('meta[property="og:url"]')
    if tag and tag.get("content"):
        return tag["content"]
    m = re.search(r"<!--\s*(?:saved from url=\(\d+\))?\s*(https?://[^\s>]+)", html[:5000])
    return m.group(1) if m else None


def parse_squad(html: str) -> tuple[list[dict], dict]:
    soup = BeautifulSoup(html, "lxml")

    title = clean(soup.title.get_text()) if soup.title else ""
    season_match = re.search(r"(\d{2}/\d{2})", title or "")
    url_match = CLUB_URL_RE.search(detect_page_url(soup, html) or "")
    meta = {
        "club": clean(title.split(" - ")[0]) if title else None,
        "club_slug": url_match.group(1) if url_match else None,
        "club_id": url_match.group(2) if url_match else None,
        "season": season_match.group(1) if season_match else None,
    }

    table = soup.select_one("table.items")
    if table is None:
        raise ValueError(
            "Tabel pemain (table.items) tidak ditemukan. Pastikan HTML berasal dari "
            "halaman 'Detailed squad' (URL berakhiran /plus/1)."
        )

    # Kolom dipetakan berdasarkan NAMA header, karena susunannya berbeda antar musim:
    # musim berjalan punya kolom "Contract", musim lama punya "Current club".
    col_index = column_map(table)
    missing = {"number", "player", "market_value"} - col_index.keys()
    if missing:
        raise ValueError(f"Kolom wajib tidak ditemukan di tabel: {sorted(missing)}")

    scraped_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    players: list[dict] = []

    for row in table.select(":scope > tbody > tr"):
        cells = row.find_all("td", recursive=False)
        if not cells or "rueckennummer" not in (cells[0].get("class") or []):
            continue

        def cell(key: str):
            i = col_index.get(key)
            return cells[i] if i is not None and i < len(cells) else None

        def text(key: str) -> str | None:
            td = cell(key)
            return td.get_text() if td is not None else None

        num_td, player_td = cell("number"), cell("player")

        # --- nama, id, posisi
        name_a = player_td.select_one("td.hauptlink a")
        inner_rows = player_td.select("table.inline-table tr")
        position = clean(inner_rows[1].get_text()) if len(inner_rows) > 1 else None
        href = name_a.get("href") if name_a else None

        # --- tanggal lahir & umur: "09/03/1997 (29)"
        dob_raw = clean(text("dob"))
        dob, age = None, None
        if dob_raw:
            m = re.match(r"(.+?)\s*\((\d+)\)", dob_raw)
            if m:
                dob, age = parse_date(m.group(1)), int(m.group(2))
            else:
                dob = parse_date(dob_raw)

        # --- kewarganegaraan (bisa lebih dari satu)
        nat_td = cell("nationality")
        nats = (
            [img.get("title") for img in nat_td.find_all("img") if img.get("title")]
            if nat_td is not None
            else []
        )

        # --- tinggi "1,88m" -> 1.88
        h_raw = clean(text("height"))
        try:
            height = float(h_raw.replace(",", ".").replace("m", "")) if h_raw else None
        except ValueError:
            height = None

        # --- klub saat ini (hanya ada di halaman musim lama)
        cur_td = cell("current_club")
        cur_img = cur_td.find("img") if cur_td is not None else None
        current_club = cur_img.get("title") if cur_img else clean(text("current_club"))

        # --- klub asal + biaya transfer
        from_td = cell("signed_from")
        from_a = from_td.find("a") if from_td is not None else None
        from_img = from_td.find("img") if from_td is not None else None
        signed_from = from_img.get("title") if from_img else clean(text("signed_from"))
        fee_raw = None
        if from_a and from_a.get("title") and ":" in from_a["title"]:
            # format: "Klub: Ablöse <fee>"  (Ablöse = biaya transfer)
            fee_raw = clean(re.sub(r"^.*?:\s*(Ablöse|Fee)?\s*", "", from_a["title"]))

        # --- catatan transfer terbaru (ikon di samping nama), mis. "Joined from X; date: ..; fee: .."
        note_a = player_td.select_one(".wechsel-kader-wappen a, a.hide-for-small[title]")
        transfer_note = clean(note_a.get("title")) if note_a else None

        mv_raw = clean(text("market_value"))

        players.append(
            {
                "shirt_number": clean(num_td.get_text()),
                "player_id": id_from_href(href, "spieler"),
                "name": clean(name_a.get_text()) if name_a else None,
                "position": position,
                "date_of_birth": dob,
                "age": age,
                "nationality": nats[0] if nats else None,
                "second_nationality": nats[1] if len(nats) > 1 else None,
                "height_m": height,
                "foot": clean(text("foot")),
                "joined": parse_date(text("joined")),
                "signed_from": signed_from,
                "signed_from_club_id": id_from_href(from_a.get("href") if from_a else None, "verein"),
                "transfer_fee": fee_raw,
                "transfer_fee_eur": parse_money(fee_raw),
                "latest_transfer_note": transfer_note,
                "contract_until": parse_date(text("contract")),
                "current_club": current_club,
                "market_value": mv_raw,
                "market_value_eur": parse_money(mv_raw),
                "club": meta["club"],
                "club_id": meta["club_id"],
                "season": meta["season"],
                "profile_url": BASE_URL + href if href else None,
                "scraped_at": scraped_at,
            }
        )

    return players, meta


# --------------------------------------------------------------------------- #
# Simpan CSV & Excel
# --------------------------------------------------------------------------- #
EXCEL_HEADERS = {
    "shirt_number": "No.",
    "player_id": "ID Pemain",
    "name": "Nama Pemain",
    "position": "Posisi",
    "date_of_birth": "Tanggal Lahir",
    "age": "Umur",
    "nationality": "Kewarganegaraan",
    "second_nationality": "Kewarganegaraan ke-2",
    "height_m": "Tinggi (m)",
    "foot": "Kaki",
    "joined": "Bergabung",
    "signed_from": "Klub Asal",
    "signed_from_club_id": "ID Klub Asal",
    "transfer_fee": "Biaya Transfer",
    "transfer_fee_eur": "Biaya Transfer (EUR)",
    "latest_transfer_note": "Catatan Transfer Terbaru",
    "contract_until": "Kontrak Hingga",
    "current_club": "Klub Saat Ini",
    "market_value": "Nilai Pasar",
    "market_value_eur": "Nilai Pasar (EUR)",
    "club": "Klub",
    "club_id": "ID Klub",
    "season": "Musim",
    "profile_url": "URL Profil",
    "scraped_at": "Diambil Pada",
}


def save_csv(df: pd.DataFrame, path: Path) -> None:
    """CSV standar (pemisah koma, desimal titik) untuk pandas/R/Python."""
    # utf-8-sig agar karakter khusus (mis. "€", nama klub) tampil benar di Excel
    df.to_csv(path, index=False, encoding="utf-8-sig")


def save_csv_excel(df: pd.DataFrame, path: Path) -> None:
    """CSV untuk Excel dengan format regional Indonesia/Eropa (pemisah ';', desimal ',')."""
    df.to_csv(path, index=False, encoding="utf-8-sig", sep=";", decimal=",")


def save_excel(df: pd.DataFrame, path: Path) -> None:
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    nice = df.copy()
    for col in ("date_of_birth", "joined", "contract_until"):
        nice[col] = pd.to_datetime(nice[col], errors="coerce").dt.date
    nice["shirt_number"] = pd.to_numeric(nice["shirt_number"], errors="coerce").astype("Int64")
    nice = nice.rename(columns=EXCEL_HEADERS)

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        nice.to_excel(writer, sheet_name="Pemain", index=False)
        ws = writer.sheets["Pemain"]

        header_fill = PatternFill("solid", fgColor="B3001B")  # merah Persija
        header_font = Font(bold=True, color="FFFFFF")
        thin = Side(style="thin", color="D0D0D0")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        zebra = PatternFill("solid", fgColor="F7F7F7")

        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border
        ws.row_dimensions[1].height = 30

        fmt = {
            "Tanggal Lahir": "dd/mm/yyyy",
            "Bergabung": "dd/mm/yyyy",
            "Kontrak Hingga": "dd/mm/yyyy",
            "Nilai Pasar (EUR)": '"€"#,##0',
            "Biaya Transfer (EUR)": '"€"#,##0',
            "Tinggi (m)": "0.00",
        }
        headers = [c.value for c in ws[1]]
        for r_idx, row in enumerate(ws.iter_rows(min_row=2, max_row=ws.max_row), start=2):
            for cell, header in zip(row, headers):
                cell.border = border
                if header in fmt:
                    cell.number_format = fmt[header]
                if r_idx % 2 == 0:
                    cell.fill = zebra

        # lebar kolom otomatis
        for i, header in enumerate(headers, start=1):
            values = [str(header)] + [str(v) for v in nice.iloc[:, i - 1].tolist() if pd.notna(v)]
            width = min(max(len(v) for v in values) + 2, 50)
            ws.column_dimensions[get_column_letter(i)].width = width

        ws.freeze_panes = "F2"  # kunci header + kolom Klub/Musim/No/ID/Nama
        ws.auto_filter.ref = ws.dimensions

        # sheet ringkasan per musim & posisi
        summary = (
            df.groupby(["club", "season", "position"], dropna=False, sort=False)
            .agg(
                jumlah_pemain=("name", "count"),
                rata_umur=("age", "mean"),
                total_nilai_pasar_eur=("market_value_eur", "sum"),
            )
            .round({"rata_umur": 1})
            .reset_index()
            .rename(
                columns={
                    "club": "Klub",
                    "season": "Musim",
                    "position": "Posisi",
                    "jumlah_pemain": "Jumlah Pemain",
                    "rata_umur": "Rata-rata Umur",
                    "total_nilai_pasar_eur": "Total Nilai Pasar (EUR)",
                }
            )
        )
        summary.to_excel(writer, sheet_name="Ringkasan", index=False)
        ws2 = writer.sheets["Ringkasan"]
        for cell in ws2[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")
        for row in ws2.iter_rows(min_row=2, min_col=6, max_col=6):
            for cell in row:
                cell.number_format = '"€"#,##0'
        for col, w in zip("ABCDEF", (26, 10, 28, 15, 16, 24)):
            ws2.column_dimensions[col].width = w
        ws2.freeze_panes = "A2"
        ws2.auto_filter.ref = ws2.dimensions

        # sheet ringkasan total per musim
        per_season = (
            df.groupby(["club", "season"], dropna=False, sort=False)
            .agg(
                jumlah_pemain=("name", "count"),
                rata_umur=("age", "mean"),
                total_nilai_pasar_eur=("market_value_eur", "sum"),
                pemain_asing=("nationality", lambda s: int((s != "Indonesia").sum())),
            )
            .round({"rata_umur": 1})
            .reset_index()
            .rename(
                columns={
                    "club": "Klub",
                    "season": "Musim",
                    "jumlah_pemain": "Jumlah Pemain",
                    "rata_umur": "Rata-rata Umur",
                    "total_nilai_pasar_eur": "Total Nilai Pasar (EUR)",
                    "pemain_asing": "Pemain Asing",
                }
            )
        )
        per_season.to_excel(writer, sheet_name="Per Musim", index=False)
        ws3 = writer.sheets["Per Musim"]
        for cell in ws3[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")
        for row in ws3.iter_rows(min_row=2, min_col=5, max_col=5):
            for cell in row:
                cell.number_format = '"€"#,##0'
        for col, w in zip("ABCDEF", (26, 10, 15, 16, 24, 14)):
            ws3.column_dimensions[col].width = w
        ws3.freeze_panes = "A2"
        ws3.auto_filter.ref = ws3.dimensions


# --------------------------------------------------------------------------- #
def collect_html_files(paths: list[str]) -> list[Path]:
    """Terima file, folder (semua *.html / *.htm di dalamnya), atau pola glob."""
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            files += sorted(p.glob("*.htm*"))
        elif any(ch in raw for ch in "*?["):
            files += [Path(f) for f in sorted(glob.glob(os.path.expanduser(raw)))]
        elif p.is_file():
            files.append(p)
        else:
            print(f"[!] Dilewati, tidak ditemukan: {raw}")
    # buang duplikat, pertahankan urutan
    return list(dict.fromkeys(f.resolve() for f in files))


def parse_club_line(line: str) -> tuple[str, int] | None:
    """Baca satu baris daftar klub: URL Transfermarkt, 'slug id', 'slug,id', atau 'slug;id'."""
    line = line.split("#", 1)[0].strip()
    if not line:
        return None
    m = CLUB_URL_RE.search(line)
    if m:
        return m.group(1), int(m.group(2))
    parts = re.split(r"[\s,;]+", line)
    if len(parts) >= 2 and parts[1].isdigit():
        return parts[0], int(parts[1])
    raise ValueError(f"Format baris tidak dikenali: {line!r}")


def load_clubs(args) -> list[tuple[str, int]]:
    """Kumpulkan daftar klub dari --clubs (file) dan --club-url; jika kosong, pakai --club-slug/--club-id."""
    clubs: list[tuple[str, int]] = []
    if args.clubs:
        path = Path(args.clubs)
        if not path.is_file():
            sys.exit(f"[!] File daftar klub tidak ditemukan: {path}")
        for no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
            try:
                club = parse_club_line(line)
            except ValueError as e:
                sys.exit(f"[!] {path.name} baris {no}: {e}")
            if club:
                clubs.append(club)
    for url in args.club_url or []:
        club = parse_club_line(url)
        if club:
            clubs.append(club)
    if not clubs:
        clubs = [(args.club_slug, args.club_id)]
    return list(dict.fromkeys(clubs))  # buang duplikat, pertahankan urutan


def season_urls(club_slug: str, club_id: int, n: int, latest: int) -> list[tuple[str, str]]:
    """[(label musim, url), ...] untuk N musim terakhir, terbaru dulu."""
    return [
        (f"{y % 100:02d}/{(y + 1) % 100:02d}", build_url(club_slug, club_id, y))
        for y in range(latest, latest - n, -1)
    ]


def print_season_urls(urls_by_club: dict[str, list[tuple[str, str]]]) -> None:
    print("Buka URL berikut di browser, lalu simpan (Ctrl+S) ke satu folder, mis. 'html/':")
    for slug, urls in urls_by_club.items():
        print(f"\n  [{slug}]")
        for season, url in urls:
            print(f"    {season}  {url}")
    print("\nLalu jalankan:  python scrape_persija.py --html html")


def open_season_urls(urls_by_club: dict[str, list[tuple[str, str]]], html_dir: Path, from_downloads_cmd: str) -> None:
    """Buka halaman tiap musim sebagai tab di browser default, satu klub per giliran."""
    html_dir.mkdir(parents=True, exist_ok=True)
    items = list(urls_by_club.items())
    total_tabs = 0
    for c, (slug, urls) in enumerate(items, start=1):
        print(f"\n[{c}/{len(items)}] {slug}")
        for i, (season, url) in enumerate(urls):
            print(f"[i] Membuka {season}: {url}")
            # tab pertama di jendela baru, sisanya sebagai tab di jendela yang sama
            webbrowser.open(url, new=1 if i == 0 else 2)
            time.sleep(1.5)  # jeda kecil agar browser sempat membuka tiap tab
        total_tabs += len(urls)
        if c < len(items):
            # jeda per klub agar tidak membuka puluhan tab sekaligus
            input(
                f"    Simpan {len(urls)} tab di atas, lalu tekan Enter untuk lanjut ke "
                f"{items[c][0]} (Ctrl+C untuk berhenti)... "
            )
    print(
        f"\n[OK] {total_tabs} tab dibuka di browser Anda. Di setiap tab, tunggu halaman selesai dimuat, lalu:\n"
        "\n"
        "  Cara cepat  : klik bookmark 'Simpan Skuad TM' (pasang dari bookmarklet.html),\n"
        f"                lalu jalankan:  {from_downloads_cmd}\n"
        "\n"
        "  Cara manual : Ctrl+S -> 'Webpage, HTML only' -> simpan ke folder:\n"
        f"                {html_dir.resolve()}\n"
        f'                lalu jalankan:  python scrape_persija.py --html "{html_dir}"'
    )


def default_latest_season() -> int:
    today = datetime.now()
    return today.year if today.month >= 7 else today.year - 1


def main() -> None:
    ap = argparse.ArgumentParser(description="Scrape skuad klub dari Transfermarkt")
    ap.add_argument(
        "--html",
        nargs="+",
        help="File HTML, folder berisi file HTML, atau pola glob (boleh lebih dari satu)",
    )
    ap.add_argument("--club-slug", default="persib-bandung")
    ap.add_argument("--club-id", type=int, default=14105)
    ap.add_argument("--season", type=int, help="Tahun awal musim, mis. 2026 untuk 26/27")
    ap.add_argument(
        "--urls",
        type=int,
        metavar="N",
        help="Tampilkan URL halaman skuad untuk N musim terakhir, lalu keluar",
    )
    ap.add_argument(
        "--open",
        type=int,
        metavar="N",
        help="Buka halaman skuad N musim terakhir di browser default Anda, lalu keluar",
    )
    ap.add_argument(
        "--html-dir",
        default="html",
        help="Folder tujuan menyimpan HTML (dipakai --open), default: html",
    )
    ap.add_argument(
        "--from-downloads",
        action="store_true",
        help="Proses file tm_<club-slug>_*.html hasil bookmarklet di folder Downloads",
    )
    ap.add_argument(
        "--clubs",
        metavar="FILE",
        help="File daftar klub (satu klub per baris: URL Transfermarkt atau 'slug id')",
    )
    ap.add_argument(
        "--club-url",
        nargs="+",
        metavar="URL",
        help="Satu atau beberapa URL klub di Transfermarkt (alternatif --club-slug/--club-id)",
    )
    ap.add_argument(
        "--name",
        help="Awalan nama file output (default: nama klub, atau 'multi_club' jika lebih dari satu)",
    )
    ap.add_argument("--out", default="output", help="Folder output")
    args = ap.parse_args()

    clubs = load_clubs(args)
    if len(clubs) > 1:
        print(f"[i] {len(clubs)} klub: {', '.join(slug for slug, _ in clubs)}")

    if args.from_downloads:
        downloads = Path.home() / "Downloads"
        patterns = [str(downloads / f"tm_{slug}_*.htm*") for slug, _ in clubs]
        print(f"[i] Mencari file bookmarklet di {downloads} untuk {len(clubs)} klub")
        args.html = (args.html or []) + patterns

    if args.urls or args.open:
        latest = args.season or default_latest_season()
        n = args.urls or args.open
        urls_by_club = {slug: season_urls(slug, cid, n, latest) for slug, cid in clubs}
        if args.open:
            # perintah lanjutan memakai sumber klub yang sama dengan perintah ini
            cmd = "python scrape_persija.py --from-downloads"
            if args.clubs:
                cmd += f' --clubs "{args.clubs}"'
            if args.club_url:
                cmd += " --club-url " + " ".join(args.club_url)
            if not (args.clubs or args.club_url):
                cmd += f" --club-slug {args.club_slug} --club-id {args.club_id}"
            open_season_urls(urls_by_club, Path(args.html_dir), cmd)
        else:
            print_season_urls(urls_by_club)
        return

    all_players: list[dict] = []
    if args.html:
        files = collect_html_files(args.html)
        if not files:
            sys.exit("[!] Tidak ada file HTML yang ditemukan.")
        for f in files:
            try:
                players, meta = parse_squad(f.read_text(encoding="utf-8", errors="replace"))
            except ValueError as e:
                print(f"[!] {f.name}: {e}")
                continue
            print(f"[i] {f.name}: {meta.get('club')}, musim {meta.get('season')}, {len(players)} pemain")
            all_players += players
    else:
        for slug, cid in clubs:
            players, _ = parse_squad(fetch_html(build_url(slug, cid, args.season)))
            all_players += players

    if not all_players:
        sys.exit("[!] Tidak ada pemain yang ter-parse. Cek kembali file/halaman HTML-nya.")

    df = pd.DataFrame(all_players)
    for col in ("transfer_fee_eur", "market_value_eur"):
        df[col] = df[col].round().astype("Int64")  # 450000 bukan 450000.0

    # file yang sama disimpan dua kali -> ambil sekali saja
    before = len(df)
    df = df.drop_duplicates(subset=["club", "season", "player_id"], keep="first")
    if len(df) < before:
        print(f"[i] {before - len(df)} baris duplikat (klub + musim + pemain sama) dibuang")

    # urutkan: klub, musim terbaru dulu, lalu nomor punggung; kolom klub & musim di depan
    df["_num"] = pd.to_numeric(df["shirt_number"], errors="coerce")
    df = df.sort_values(["club", "season", "_num"], ascending=[True, False, True]).drop(columns="_num")
    front = ["club", "season"]
    df = df[front + [c for c in df.columns if c not in front]].reset_index(drop=True)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    club_names = df["club"].dropna().unique()
    if args.name:
        prefix = args.name
    elif len(club_names) == 1:
        prefix = club_names[0]
    else:
        prefix = "multi_club"
    prefix = re.sub(r"[^\w-]+", "_", prefix.lower()).strip("_")
    csv_path = out_dir / f"{prefix}_players_raw.csv"
    csv_excel_path = out_dir / f"{prefix}_players_raw_excel.csv"
    xlsx_path = out_dir / f"{prefix}_players.xlsx"

    try:
        save_csv(df, csv_path)
        save_csv_excel(df, csv_excel_path)
        save_excel(df, xlsx_path)
    except PermissionError as e:
        sys.exit(
            f"\n[!] Tidak bisa menulis file: {e.filename}\n"
            "    File tersebut kemungkinan sedang dibuka di Excel. Tutup dulu, lalu jalankan ulang.\n"
        )

    seasons = ", ".join(sorted(df["season"].dropna().unique(), reverse=True))
    print(f"[OK] {len(df)} baris | {len(club_names)} klub | musim: {seasons}")
    for name, n in df.groupby("club").size().items():
        print(f"     - {name}: {n} baris")
    print(f"[OK] CSV  : {csv_path.resolve()}")
    print(f"[OK] CSV (Excel ';'): {csv_excel_path.resolve()}")
    print(f"[OK] Excel: {xlsx_path.resolve()}")


if __name__ == "__main__":
    main()

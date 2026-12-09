# Scraper Skuad Persija Jakarta (Transfermarkt)

Script Python untuk mengumpulkan data pemain Persija Jakarta dari halaman
**Detailed squad** di [Transfermarkt](https://www.transfermarkt.com/persija-jakarta/kader/verein/14107/plus/1),
lalu menyimpannya sebagai **CSV** (data mentah) dan **Excel** (siap dibaca).

Data yang diambil meliputi nama, posisi, umur, kewarganegaraan, tinggi, kaki dominan,
tanggal bergabung, klub asal, biaya transfer, kontrak, dan nilai pasar. Data bisa diambil
untuk satu musim atau banyak musim sekaligus.

---

## Daftar Isi

- [Fitur](#fitur)
- [Struktur Project](#struktur-project)
- [Instalasi](#instalasi)
- [Mulai Cepat](#mulai-cepat)
- [Cara Pakai](#cara-pakai)
  - [A. Banyak musim dengan bookmarklet (disarankan)](#a-banyak-musim-dengan-bookmarklet-disarankan)
  - [B. Banyak musim dengan Ctrl+S](#b-banyak-musim-dengan-ctrls)
  - [C. Satu musim](#c-satu-musim)
  - [D. Mode online](#d-mode-online)
- [Referensi Opsi](#referensi-opsi)
- [Output](#output)
- [Kolom Data](#kolom-data)
- [Troubleshooting](#troubleshooting)
- [Batasan & Etika Penggunaan](#batasan--etika-penggunaan)

---

## Fitur

- Mengambil data dari tampilan **Detailed squad** Transfermarkt.
- **Multi-musim:** gabungkan beberapa musim ke dalam satu dataset dengan kolom `season`.
- **Bookmarklet sekali klik:** menyimpan tabel skuad tanpa dialog Ctrl+S.
- Membaca kolom berdasarkan nama header, sehingga tetap akurat walaupun susunan kolom
  musim lama berbeda dengan musim berjalan.
- Output **CSV standar**, **CSV untuk Excel regional Indonesia**, dan **Excel** yang
  sudah diformat, lengkap dengan sheet ringkasan.
- Membuang duplikat otomatis jika halaman musim yang sama tersimpan dua kali.

## Struktur Project

```text
.
├── scrape_persija.py   # script utama
├── bookmarklet.html    # halaman untuk memasang tombol "Simpan Skuad TM"
├── requirements.txt    # daftar library Python
├── README.md
├── html/               # (dibuat otomatis) halaman yang disimpan manual   ┐ diabaikan
└── output/             # (dibuat otomatis) hasil CSV & Excel              ┘ oleh git
```

## Instalasi

Membutuhkan **Python 3.10+**.

```powershell
git clone <url-repo-ini>
cd <nama-folder-repo>
```

Opsional, tapi disarankan: buat virtual environment.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Install library yang dibutuhkan:

```powershell
pip install -r requirements.txt
```

## Mulai Cepat

Untuk mengambil data **5 musim terakhir** (setelah bookmarklet terpasang, lihat
[langkah A](#a-banyak-musim-dengan-bookmarklet-disarankan)):

```powershell
python scrape_persija.py --open 5
```

Klik **Simpan Skuad TM** di setiap tab yang terbuka, lalu jalankan:

```powershell
python scrape_persija.py --from-downloads
```

Hasilnya ada di folder `output/`.

---

## Cara Pakai

> **Kenapa harus lewat browser?** Transfermarkt memakai proteksi bot (AWS WAF), sehingga
> request langsung dari script biasanya diblokir. Karena itu halaman dibuka dan disimpan
> lewat browser Anda sendiri, lalu script membaca file tersebut.

### A. Banyak musim dengan bookmarklet (disarankan)

Bookmarklet adalah tombol di bookmarks bar. Saat diklik di halaman skuad, tabel pemain
langsung terunduh ke folder **Downloads**.

**1. Pasang bookmarklet (cukup sekali)**

1. Buka `bookmarklet.html` di browser (klik dua kali file-nya).
2. Tampilkan bookmarks bar dengan `Ctrl+Shift+B`.
3. **Seret** tombol merah **Simpan Skuad TM** ke bookmarks bar.

**2. Buka halaman tiap musim**

```powershell
python scrape_persija.py --open 5
```

Perintah ini membuka 5 tab (musim terbaru sampai 5 musim ke belakang) di browser default Anda.

**3. Simpan tiap tab**

Di setiap tab, tunggu halaman selesai dimuat, lalu klik **Simpan Skuad TM**. File
seperti `tm_persija-jakarta_2025.html` akan masuk ke folder Downloads.

**4. Proses semua file**

```powershell
python scrape_persija.py --from-downloads
```

> Bookmarklet hanya menyimpan tabel yang sedang Anda lihat, tanpa request tambahan ke
> Transfermarkt.

### B. Banyak musim dengan Ctrl+S

Gunakan cara ini jika tidak ingin memasang bookmarklet.

1. Buka halaman tiap musim. Folder `html/` akan dibuat otomatis.

   ```powershell
   python scrape_persija.py --open 5
   ```

2. Di setiap tab, tekan **Ctrl+S**, pilih **"Webpage, HTML only"**, lalu simpan ke
   folder `html/`. Nama file bebas, karena musim dibaca dari judul halaman.

3. Proses seluruh folder:

   ```powershell
   python scrape_persija.py --html html
   ```

> Hanya butuh daftar URL tanpa membuka browser? Gunakan `python scrape_persija.py --urls 5`.

### C. Satu musim

1. Buka halaman skuad di browser. Pastikan URL-nya berakhiran `/plus/1`:
   <https://www.transfermarkt.com/persija-jakarta/kader/verein/14107/plus/1>
2. Simpan dengan **Ctrl+S** sebagai **"Webpage, HTML only"**, misalnya sebagai `persija.html`.
3. Jalankan:

   ```powershell
   python scrape_persija.py --html persija.html
   ```

> Tampilan biasa (tanpa `/plus/1`) tidak memuat kolom tinggi, kaki, klub asal, dan
> kontrak, sehingga datanya tidak lengkap.

### D. Mode online

Script mencoba mengambil halaman langsung dari web:

```powershell
python scrape_persija.py
python scrape_persija.py --season 2025
```

Jika diblokir oleh proteksi bot, script berhenti dengan pesan yang menjelaskan langkah
selanjutnya. Gunakan cara A, B, atau C.

---

## Referensi Opsi

### Sumber data

| Opsi | Keterangan |
|------|------------|
| `--html PATH...` | File HTML, folder, atau pola glob. Boleh lebih dari satu, misalnya `--html a.html b.html` atau `--html "html/*.html"`. |
| `--from-downloads` | Membaca file `tm_<club-slug>_*.html` hasil bookmarklet dari folder Downloads. |
| *(tanpa opsi)* | Mode online. |

### Membuka halaman musim

| Opsi | Default | Keterangan |
|------|---------|------------|
| `--open N` | – | Membuka halaman N musim terakhir di browser default, lalu keluar. |
| `--urls N` | – | Hanya menampilkan URL N musim terakhir, lalu keluar. |
| `--html-dir FOLDER` | `html` | Folder untuk menyimpan HTML secara manual (dibuat otomatis oleh `--open`). |
| `--season TAHUN` | musim berjalan | Tahun awal musim, misalnya `2025` untuk 25/26. Dipakai mode online, dan sebagai musim terbaru untuk `--open`/`--urls`. |

### Klub & output

| Opsi | Default | Keterangan |
|------|---------|------------|
| `--club-slug SLUG` | `persija-jakarta` | Slug klub di URL Transfermarkt. |
| `--club-id ID` | `14107` | ID klub di Transfermarkt. |
| `--out FOLDER` | `output` | Folder tujuan file hasil. |

### Contoh

```powershell
# 5 musim, dimulai dari 24/25 (24/25 sampai 20/21)
python scrape_persija.py --open 5 --season 2024

# Gabungkan file dari beberapa lokasi
python scrape_persija.py --html html "C:\Users\nama\Downloads\tm_persija-jakarta_*.html"

# Simpan hasil ke folder lain
python scrape_persija.py --from-downloads --out hasil_riset
```

> **Klub lain:** ambil slug dan ID dari URL klub di Transfermarkt, dengan pola
> `transfermarkt.com/<club-slug>/startseite/verein/<club-id>`, lalu isi `--club-slug` dan
> `--club-id`. Nama file output mengikuti nama klub.

---

## Output

Semua file disimpan di folder `output/`. Hasil sebelumnya akan ditimpa.

| File | Kegunaan |
|------|----------|
| `persija_jakarta_players_raw.csv` | Data mentah format standar (pemisah `,`, desimal `.`). Cocok untuk pandas, R, dan tools analisis. |
| `persija_jakarta_players_raw_excel.csv` | Data yang sama dengan pemisah `;` dan desimal `,`, agar langsung terbaca rapi saat dibuka di Excel dengan format regional Indonesia. |
| `persija_jakarta_players.xlsx` | Versi siap baca: header berwarna, filter, freeze pane, serta format tanggal dan €. |

Sheet di file Excel:

| Sheet | Isi |
|-------|-----|
| **Pemain** | Seluruh data pemain dari semua musim. |
| **Ringkasan** | Per musim dan posisi: jumlah pemain, rata-rata umur, total nilai pasar. |
| **Per Musim** | Per musim: jumlah pemain, rata-rata umur, total nilai pasar, jumlah pemain asing. |

---

## Kolom Data

Urutan data: musim terbaru dulu, lalu nomor punggung. Tanggal di CSV berformat ISO
(`YYYY-MM-DD`). Nilai kosong di Transfermarkt (`-` atau `?`) disimpan sebagai sel kosong.

### Identitas

| Kolom CSV | Kolom Excel | Contoh |
|-----------|-------------|--------|
| `season` | Musim | `26/27` |
| `shirt_number` | No. | `23` |
| `player_id` | ID Pemain | `506141` |
| `name` | Nama Pemain | `Nadeo Argawinata` |
| `position` | Posisi | `Goalkeeper` |
| `profile_url` | URL Profil | `https://www.transfermarkt.com/...` |

### Profil

| Kolom CSV | Kolom Excel | Contoh |
|-----------|-------------|--------|
| `date_of_birth` | Tanggal Lahir | `1997-03-09` |
| `age` | Umur | `29` |
| `nationality` | Kewarganegaraan | `Indonesia` |
| `second_nationality` | Kewarganegaraan ke-2 | `Netherlands` |
| `height_m` | Tinggi (m) | `1.88` |
| `foot` | Kaki | `right` |

### Transfer & kontrak

| Kolom CSV | Kolom Excel | Contoh |
|-----------|-------------|--------|
| `joined` | Bergabung | `2026-07-22` |
| `signed_from` | Klub Asal | `Borneo FC Samarinda` |
| `signed_from_club_id` | ID Klub Asal | `50276` |
| `transfer_fee` | Biaya Transfer | `free transfer`, `€300.0K` |
| `transfer_fee_eur` | Biaya Transfer (EUR) | `300000` |
| `latest_transfer_note` | Catatan Transfer Terbaru | `Joined from ...; date: ...; fee: ...` |
| `contract_until` | Kontrak Hingga | `2031-06-30` |
| `current_club` | Klub Saat Ini | `Persija Jakarta` |

### Nilai pasar & metadata

| Kolom CSV | Kolom Excel | Contoh |
|-----------|-------------|--------|
| `market_value` | Nilai Pasar | `€450.0K` |
| `market_value_eur` | Nilai Pasar (EUR) | `450000` |
| `club` | Klub | `Persija Jakarta` |
| `scraped_at` | Diambil Pada | `2026-12-10 06:09:22` |

### Catatan tentang data

- **Kolom berbeda antar musim.** Halaman musim berjalan memuat kolom *Contract*,
  sedangkan halaman musim lama menggantinya dengan *Current club*. Karena itu
  `contract_until` hanya terisi untuk musim berjalan, dan `current_club` hanya untuk
  musim lama.
- **Umur dan nilai pasar** mengikuti angka yang ditampilkan Transfermarkt di halaman
  musim tersebut.
- **Data transfer** adalah transfer terakhir pemain ke klub. Riwayat transfer lengkap ada
  di halaman profil masing-masing pemain dan tidak ikut diambil.

---

## Troubleshooting

#### Semua data menumpuk di kolom A saat CSV dibuka di Excel

Windows dengan format regional Indonesia memakai `;` sebagai pemisah, sehingga Excel
tidak memecah CSV berpemisah koma. Buka `*_raw_excel.csv`, atau di Excel pilih
**Data → From Text/CSV** dengan delimiter *Comma*.

#### `Tidak bisa menulis file ... sedang dibuka di Excel`

File output sedang terbuka di Excel, sehingga terkunci. Tutup file tersebut, lalu
jalankan ulang script.

#### `Transfermarkt memblokir request otomatis`

Mode online diblokir proteksi bot. Gunakan [cara A](#a-banyak-musim-dengan-bookmarklet-disarankan)
atau [cara B](#b-banyak-musim-dengan-ctrls).

#### `Tabel pemain (table.items) tidak ditemukan`

File HTML bukan dari halaman *Detailed squad*. Pastikan URL berakhiran `/plus/1`, dan
halaman sudah selesai dimuat sebelum disimpan.

#### Bookmarklet: "Tabel skuad tidak ditemukan"

Tombol diklik di halaman yang salah, atau sebelum halaman selesai dimuat. Buka halaman
skuad (`.../kader/verein/.../plus/1`), tunggu sampai tabel tampil, lalu klik lagi.

#### `--from-downloads` tidak menemukan file

Pastikan file berawalan `tm_persija-jakarta_` dan ada di folder Downloads default. Jika
browser menyimpan unduhan ke folder lain, gunakan `--html` dengan path folder tersebut,
misalnya `--html "D:\Unduhan\tm_*.html"`.

---

## Batasan & Etika Penggunaan

- Project ini dibuat untuk **riset pribadi berskala kecil**. Gunakan secara wajar dan
  jangan membuka halaman berulang-ulang dalam waktu singkat.
- Script **tidak** mengakali proteksi bot Transfermarkt. Halaman dibuka dan disimpan
  oleh Anda sendiri melalui browser.
- Perhatikan Terms of Use Transfermarkt (tautan di bagian bawah situsnya) terkait
  penggunaan dan publikasi data.
- Data hasil scraping berisi data pribadi pemain, misalnya tanggal lahir. File HTML dan
  hasil output sengaja diabaikan oleh `.gitignore` agar tidak ikut ter-push ke repository.

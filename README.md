# DSIC-2604 — Paket Reproduksi

**Ukuran berkas Parquet × selektivitas kueri pada lakehouse simpul tunggal (Trino + Iceberg + MinIO)**

| Saya ingin… | Baca |
|---|---|
| memahami hasil penelitian dalam 5 menit | [Bagian 1](#1-ringkasan-eksekutif) |
| tahu apa yang dimaksud "hasil sama" | [Bagian 2](#2-apa-arti-hasil-sama) |
| menjalankan reproduksi di VM dan membawa pulang log | [Bagian 4](#4-menjalankan-di-vm) |
| memeriksa angka tanpa VM | [Bagian 5](#5-memeriksa-analisis-di-laptop) |
| mencatat pemahaman sebelum dan sesudah run | [`docs/LEMBAR-KERJA.md`](docs/LEMBAR-KERJA.md) |

---

## 1. Ringkasan eksekutif

### Pertanyaan

Di tabel Iceberg, ukuran berkas Parquet bisa diatur. Berkas kecil memudahkan Trino melewati data yang tidak perlu, tetapi jumlah berkas yang harus dibuka bertambah. **Apakah ukuran berkas terbaik bergantung pada selektivitas kueri, dan adakah titik ketika berkas besar menjadi lebih cepat (*crossover*)?**

### Cara menguji

| Unsur | Isi |
|---|---|
| Data | AIS_POS (MMDEC, Zenodo `10.5281/zenodo.17491518`): 19.014.229 baris, 450.935.970 bita, diurutkan menurut `Date` |
| Faktor 1: ukuran berkas | 8, 16, **32 (pembanding)**, 64 MiB → 52 / 28 / 15 / 8 berkas |
| Faktor 2: selektivitas | S1–S6 = 0,01 % / 0,1 % / 1 % / 5 % / 10 % / 50 % |
| Kueri | Q1 (hitung baris), Q2 (agregat), Q3 (agregat per grup); Q4 (pencarian per kapal) untuk uji ketahanan |
| Rancangan | 72 kondisi × (2 blok pemanasan + 30 blok terukur) = **2.304 eksekusi**. Urutan di tiap blok diacak dengan seed tercatat |
| Ukuran utama | `elapsed_ms` (waktu eksekusi di server Trino) |
| Keputusan | Bootstrap per blok, CI 95 % persentil **dan** BCa, koreksi Holm. Crossover harus memenuhi empat kriteria, pada ≥ 2 dari 3 jenis kueri |

### Hasil utama (EC2 m7a.2xlarge, Trino 6 vCPU, 23 November 2026)

**Berkas 8 MiB paling cepat di semua kondisi, dan tidak ada crossover.** Dibandingkan 32 MiB, varian 8 MiB lebih cepat di **18 dari 18** kombinasi kueri × selektivitas, dengan selisih **9–33 %**. Dari 18 kombinasi itu, 16 lolos koreksi Holm. Keunggulannya paling besar pada selektivitas 1 % (S3) dan mengecil pada 50 % (S6).

![Median latensi per kueri, selektivitas, dan ukuran berkas pada run acuan m7a](gambar/gambar-1-latensi.png)

*Median latensi run acuan m7a. Data:* `acuan/m7a/results/T9/condition_summary.csv`*. Gambar lain ada di* [`gambar/`](gambar/)*.*

Median latensi Q2 (ms):

| Selektivitas | 8 MiB | 16 MiB | 32 MiB | 64 MiB |
|---|---:|---:|---:|---:|
| S1 (0,01 %) | **25,8** | 28,0 | 32,3 | 36,1 |
| S2 (0,1 %) | **27,2** | 28,6 | 31,6 | 35,7 |
| S3 (1 %) | **27,9** | 32,6 | 38,0 | 37,4 |
| S4 (5 %) | **34,0** | 37,3 | 39,7 | 40,1 |
| S5 (10 %) | **38,7** | 45,9 | 49,1 | 55,3 |
| S6 (50 %) | **94,1** | 100,6 | 109,5 | 109,1 |

**Mengapa berkas kecil unggul?** Penjelasan yang didukung data: pada tabel ini, Trino hanya melewati data **per berkas**, tidak sampai per *row group*. Pada kueri yang sangat selektif (S1), Trino tetap membaca seluruh isi satu berkas, dan berkas 8 MiB jauh lebih kecil daripada berkas 32 atau 64 MiB. Saat urutan baris diacak, pemangkasan ini tidak lagi bekerja dan keunggulan 8 MiB hilang di 15 dari 18 perbandingan.

### Status hipotesis

Aturan keputusan dibekukan sebelum data diambil. Hasil kedua mesin disajikan berdampingan, **tidak digabung**.

| Hipotesis | EC2 m7a (acuan reproduksi) | Lightsail (3 vCPU, run lebih awal) |
|---|---|---|
| **H1** Pengaruh ukuran berkas bergantung pada selektivitas | **Didukung**: 17/60 kontras lolos | **Didukung**: 16/60 |
| **H2a** Bita yang dibaca berbeda antarukuran (pertanyaan terbuka) | **Berbeda**: 72/72 kontras | **Berbeda**: 72/72 |
| **H2b** Ukuran berkas setara pada s ≤ 0,1 % | **Tidak didukung**: 2/24 kontras setara | **Tidak didukung**: 0/24 |
| **H3** Ada crossover | **Tidak didukung**: 0/20 | **Tidak didukung**: 0/20 |
| **H4** Latensi bisa diuraikan ke tiga komponen | **Tidak didukung**: R² tinggi (0,99), tetapi VIF 27–40 (syarat < 5) | **Tidak didukung**: VIF 69–176 |
| **H5** 8 MiB lebih mahal ditulis, tetapi terbaik secara keseluruhan | **Sebagian**: regret terendah, tetapi 8 MiB justru **3,6 % lebih cepat** ditulis | **Didukung**: regret terendah, 8 MiB **3,5 % lebih lambat** ditulis |

Hipotesis yang tidak didukung tetap hasil penelitian. Aturannya tidak diubah agar hipotesis itu terlihat didukung.

### Batas kesimpulan

- **Satu tabel kecil (±425 MiB)** di MinIO lokal. Jangan digeneralisasi ke tabel besar atau penyimpanan jarak jauh.
- **Hasil bergantung pada tipe kolom waktu.** Di Lightsail, dengan `timestamp` tanpa zona waktu, Trino 476 bisa melewati *row group*. Akibatnya keunggulan 8 MiB menyempit (tidak hilang), dan 16–64 MiB tidak dapat dibedakan. Eksperimen ini tidak diulang di m7a.
- **Arah biaya tulis berbeda antarmesin**, dan penyebabnya belum diuji.
- **Latensi dua mesin tidak bisa dibandingkan per faktor.** CPU, jumlah inti, memori, dan disk berbeda sekaligus.
- **AIS_SPEC hanya bisa diuji dengan Q1.** Dataset itu tidak punya kolom `SpeedOverGround`, jadi Q2 dan Q3 gagal. Kegagalan itu tercatat (288 eksekusi: 240 terukur + 48 pemanasan) dan **akan muncul juga di run-mu**.
- **Tata letak bawaan mahasiswa diubah (DL-23).** Pada tata letak awal, kendali ukuran *row group* (gerbang G4) gagal tipis: 0,2547, batasnya 0,25. Properti penulisan lalu diperbaiki, dan target *row group* 6 MiB dipilih dari kandidat yang ditetapkan sebelumnya. Di m7a, G4 = 0,161 (lolos).

---

## 2. Apa arti "hasil sama"?

Latensi **tidak akan** sama sampai milidetik, bahkan bila kode yang sama dijalankan di mesin yang sama. Ukuran berkas Parquet juga berbeda antara Lightsail dan m7a, meskipun identik pada dua run di VM yang sama (lihat uji coba di bawah). Karena itu hasil dibandingkan dalam tiga tingkat, yang sudah ditetapkan **sebelum** kamu menjalankan run:

| Tingkat | Yang dibandingkan | Yang diharapkan |
|---|---|---|
| **A. Harus sama persis** | Jendela waktu tiap band; sampel 50 kapal Q4; jumlah berkas dan baris di 11 tabel; keputusan gerbang G3/G4; urutan acak, SQL, dan status setiap eksekusi; **hasil setiap kueri** (sidik SHA-256) | **18/18 butir SAMA.** Bila ada yang beda, cari penyebabnya dulu |
| **B. Kesimpulan** | Status H1–H5 dan arah 8 vs 32 MiB, dihitung dengan aturan yang sama | Diharapkan sama. **Bila berbeda, laporkan apa adanya** |
| **C. Angka** | Latensi, ambang derau τ, bita, waktu tulis | Tidak akan identik. Dilaporkan dengan rasio hasil ÷ acuan, tanpa lulus/gagal |

**Mengapa Tingkat A masuk akal?** Kedua run pembimbing, di mesin yang sangat berbeda, sama persis pada ke-18 butir itu, termasuk 379/379 sidik hasil kueri. Sebaliknya, latensi T7 di Lightsail 2,6–4,9 kali latensi di m7a, dan bita yang dibaca pun tidak selalu sama.

**Uji coba paket ini oleh pembimbing (30 November 2026, VM yang sama).** Hasilnya: Tingkat A 18/18, Tingkat B 7/7. Ini run pembimbing, bukan hasilmu, dan dijalankan setelah kriteria di atas ditetapkan. Kriterianya tidak diubah setelah hasil keluar. Angka berikut memberi gambaran variasi yang wajar, **bukan batas lulus**:

| Besaran | Uji coba | Acuan m7a |
|---|---:|---:|
| Rasio latensi T7 terhadap acuan, 72 kondisi: median (rentang) | 1,023 (0,967–1,104) | 1 |
| Ambang derau τ | 0,108 | 0,130 |
| H1: kontras DiD yang lolos | 15/60 | 17/60 |
| H2b: kontras yang setara | 0/24 | 2/24 |
| 8 vs 32 MiB: sel yang lolos Holm | 17/18 | 16/18 |
| X6b: waktu tulis 8 vs 32 MiB | −4,0 % | −3,6 % |

Dengan mesin dan konfigurasi Spark yang sama, ukuran berkas dan *row group* keempat tabel utama juga identik. Bita yang dibaca sama di 2.304/2.304 eksekusi T7. Keduanya **tidak** termasuk syarat Tingkat A, karena kriteria tidak ditambah setelah hasil keluar. Pada model campuran H1, model Q1 dan Q3 di uji coba belum konvergen, sedangkan ketiga model acuan konvergen. Status H1 tidak bergantung pada model itu, melainkan pada kontras DiD.

**Aturan yang tidak boleh dilanggar:** jalankan sekali. Ulangi hanya bila ada **kegagalan teknis** (galat, kontainer mati, VM mati), bukan karena angkanya berbeda dari acuan. Semua percobaan, termasuk yang gagal, tetap disimpan di `arsip/`. Mengulang run sampai cocok lalu hanya melaporkan yang cocok termasuk pelaporan selektif.

---

## 3. Isi paket

```text
repro-dsic-2604/
├── README.md                  berkas ini
├── repro.sh                   satu pintu untuk semua perintah di VM
├── profil/m7a.env             batas CPU dan memori, sama dengan run acuan
├── sup/                       kode pengukuran dan analisis dari pembimbing
│   ├── bench.py, lib.py       pelaksana blok acak, telemetri, sidik hasil
│   ├── t3b_layouts_fixed.py   membangun tabel (Spark)
│   ├── t3_audit.py … t8_*.py  audit, mekanisme, kalibrasi, derau, sampel Q4
│   ├── t9_analysis.py         analisis utama H1–H5
│   ├── xa_analysis.py, …      waktu tulis (X6, X6b) dan analisis run tambahan
│   ├── plans/*.yaml           rancangan T6–T8: tabel, kueri, band, blok, seed
│   ├── docker/                Compose, Dockerfile, versi pustaka
│   └── tests/                 uji unit statistik
├── src/ scripts/ configs/ infra/trino/   kode Desman (commit 41c1aef), tidak diubah
├── infra/minio/               cara membangun MinIO dari kode sumber
├── repro/                     alat reproduksi: snapshot, pembanding, verifikasi, gambar
├── acuan/m7a/                 hasil dan log run acuan (JANGAN diubah)
├── acuan/lightsail/           hasil run Lightsail, untuk memeriksa analisis laporan
├── gambar/                    gambar dari run acuan m7a
├── docs/                      lembar kerja, asal-usul berkas, kontribusi
└── MANIFEST-*.sha256          sidik setiap berkas kode dan acuan
```

Folder berikut muncul setelah kamu menjalankan paket: `results-sup/` (hasilmu), `log/` (log setiap langkah), `banding/` (perbandingan dengan acuan), `arsip/` (percobaan lama), dan `paket/` (berkas untuk diunduh). Selain itu ada `volumes/`, `Dataset/`, dan `.env`, yang **tidak** ikut dibungkus.

Urutan membaca kode: `sup/plans/T7-main.yaml` → `sup/bench.py` → `sup/lib.py` → `configs/queries.yaml` (**hanya templat SQL-nya**; jendela band di berkas itu dari pilot dan salah label, jadi tidak dipakai) → `sup/t9_analysis.py`.

---

## 4. Menjalankan di VM

Total waktu komputasi run acuan sekitar 40 menit: 21 menit untuk `semua` dan 18 menit untuk `x6b`. Sediakan waktu tambahan untuk menyiapkan citra dan data.

### 4.0 Kirim kunci publik ke pembimbing (sekali saja)

Buat pasangan kunci di laptopmu. Perintah ini berlaku di PowerShell, macOS, dan Linux:

```bash
ssh-keygen -t ed25519 -C "dsic-2604" -f "$HOME/.ssh/dsic2604"
```

Cetak kunci **publik**-nya:

```bash
cat "$HOME/.ssh/dsic2604.pub"
```

Cek alamat IP internetmu (di PowerShell, pakai `curl.exe`):

```bash
curl -s https://checkip.amazonaws.com
```

Kirim isi `dsic2604.pub` dan alamat IP itu ke pembimbing. **Berkas** `dsic2604` **tanpa** `.pub` **adalah kunci privat; jangan pernah dikirim ke siapa pun.** Pembimbing lalu memberimu nama akun (`<akun>`) dan alamat VM (`<IP_VM>`). Bila IP-mu berubah, misalnya karena pindah jaringan, kabari pembimbing. SSH hanya menerima IP yang terdaftar.

### 4.1 Masuk dan buat folder kerjamu

```bash
ssh -i "$HOME/.ssh/dsic2604" <akun>@<IP_VM>
```

Semua perintah berikutnya dijalankan **di VM**. Buka paket di folder milikmu, di disk `/data`. Run acuan juga memakai disk itu; disk lain bisa mengubah hasil pengukuran. `/data/dsic-2604` hanya bisa dibuka anggota grup lab ini (dan admin).

```bash
mkdir "/data/dsic-2604/repro-$USER" && tar -xzf /data/dsic-2604/repro-dsic-2604.tar.gz -C "/data/dsic-2604/repro-$USER" --strip-components=1
```

```bash
cd "/data/dsic-2604/repro-$USER"
```

**Sebelum lanjut, isi Bagian A di** `docs/LEMBAR-KERJA.md`, yaitu dugaanmu tentang hasilnya. Dugaan ini hanya berguna bila ditulis sebelum run.

### 4.2 Siapkan stack dan data

VM ini dipakai beberapa penelitian. Karena itu, perintah yang berat harus memakai `dsic-run`, yang memastikan hanya satu penelitian berjalan pada satu waktu. Bila kunci sedang dipegang, perintah ditolak dengan kode 75. Tunggu sampai kuncinya bebas, lalu coba lagi.

```bash
dsic-run --status
```

```bash
dsic-run dsic-2604 -- bash repro.sh siapkan
```

Unduh dataset dari Zenodo (±630 MiB):

```bash
dsic-run dsic-2604 -- bash repro.sh data
```

Bila pembimbing memberi lokasi dataset di VM, tambahkan lokasinya: `… bash repro.sh data <FOLDER>`. Di kedua cara, SHA-256 dataset selalu diperiksa.

```bash
bash repro.sh cek
```

Lanjutkan hanya bila baris terakhirnya `Hasil: 0 penolakan`. Pemeriksaan ini mencakup kode, akses Docker, CPU, disk, kontainer lain, biner MinIO, dan dataset. `PAKSA=ya` bisa melewati penolakan, tetapi pemakaiannya tercatat di log dan laporan banding. Jangan dipakai tanpa izin pembimbing.

### 4.3 Periksa analisis acuan

Langkah ini menghitung ulang analisis dari log mentah run acuan, lalu mencocokkan setiap angkanya:

```bash
dsic-run dsic-2604 -- bash repro.sh verifikasi
```

Yang diharapkan: baris terakhir `HASIL: SEMUA COCOK`, dengan 24 berkas untuk m7a dan 38 berkas untuk Lightsail. Artinya, perbedaan yang nanti muncul di hasilmu berasal dari **pengukuran**, bukan dari kode analisis.

### 4.4 Jalankan rangkaian utama

**Cek timer VM dulu.** Timer sinkronisasi penelitian 2606 berjalan sekitar 6 detik, kira-kira setiap 30 menit. Timer ini tidak ikut aturan `dsic-run`. Lihat jadwalnya:

```bash
systemctl list-timers sinkron-2606-sup.timer --no-pager
```

Bila timer tampil di daftar, mulai `semua` (±22 menit) dan `x6b` (±18 menit) **kira-kira setengah menit setelah timer selesai**. Dengan begitu, masing-masing selesai sebelum timer berikutnya. Jangan mematikan timer itu; timer tersebut milik penelitian lain. Tentukan waktu mulai sebelum melihat data. Bila timer tetap berjalan saat T6–T8, X6, atau X6b, tulis di lembar kerja. Jangan membuang atau mengulang data karena itu. Jadwal di awal dan akhir rangkaian tersimpan di `log/timer-*.txt`.

Jalankan di latar belakang, supaya proses tetap berjalan bila SSH terputus:

```bash
setsid nohup dsic-run dsic-2604 -- bash repro.sh semua > semua.out 2>&1 < /dev/null &
```

Pantau kemajuannya (tekan `Ctrl+C` untuk berhenti memantau; run tetap berjalan):

```bash
tail -f semua.out
```

Selama run, **jangan** menjalankan hal lain yang berat di VM, karena bisa mengganggu latensi. Tunggu sampai muncul `SELESAI semua`, lalu `stack dimatikan (kode keluar rangkaian 0)`.

| Langkah | Yang dikerjakan | Durasi acuan | Yang kamu periksa |
|---|---|---:|---|
| `T2` | Mencatat lingkungan mesin dan kontainer | 6 s | Trino `nproc=6`, cpuset 2-7, memori 10 GiB |
| `T3b-final` | 19 pembangunan dengan Spark untuk 11 tabel (Trino dimatikan) | 3 m 16 s | `row_count` AIS_POS selalu 19.014.229 |
| `T3b-audit-*`, `T3b-rg-diag` | Memeriksa ukuran berkas dan *row group* | 1 m | G3 dan G4 lolos; bila gagal, rangkaian **berhenti** |
| `T5-*` | Mencari jendela waktu S1–S6, jangkar, dan AIS_SPEC | 1 m 5 s | Jendela harus sama dengan acuan; bila beda, rangkaian **berhenti** |
| `T8-q4-sample`, `T4-explain` | Mengambil sampel 50 kapal; memeriksa cara Trino membaca berkas | 7 s | Berkas yang disentuh, *split*, baris yang dibaca |
| `T6-*` | Mengukur derau mesin, lalu membekukan τ | 4 s | Nilai τ (acuan 0,130); dibekukan **sebelum** T7 |
| `T7-main` | **Matriks utama, 2.304 eksekusi** | 2 m 19 s | 0 gagal |
| `T8-*` | Urutan acak, AIS_SPEC, titik jangkar, Q4 | 5 m 14 s | Q2/Q3 di AIS_SPEC memang gagal (288 eksekusi) |
| `T9-*` | Menghitung H1–H5 dan uji ketahanan | 33 s | `T9/models.json`, `T9/crossover.csv` |
| `X6-build`, `XA-x6` | Mengukur waktu tulis, 10 ulangan | 6 m 17 s | `X6/x6_summary.json` |

### 4.5 Jalankan X6b: waktu tulis 30 ulangan

X6b adalah dasar keputusan H5 di m7a. Jumlah 30 ulangan ditetapkan sebelum data diambil, jadi jangan ditambah atau dihentikan lebih awal.

```bash
setsid nohup dsic-run dsic-2604 -- bash repro.sh x6b > x6b.out 2>&1 < /dev/null &
```

```bash
tail -f x6b.out
```

Tunggu sampai muncul `SELESAI x6b` (±18 menit), lalu `stack dimatikan (kode keluar rangkaian 0)`.

### 4.6 Bandingkan dengan acuan

```bash
dsic-run dsic-2604 -- bash repro.sh bandingkan
```

Perintah ini membuat:

- `banding/laporan-banding.md`: perbandingan Tingkat A, B, dan C, serta siapa yang menjalankan, dengan kode dan profil apa;
- `banding/banding-T7.csv`: hasilmu dan hasil acuan untuk ke-72 kondisi;
- `banding/gambar/`: empat gambar utama dari **datamu**. Bandingkan dengan `gambar/`.

Kode keluar 0 berarti semua butir Tingkat A sama, 1 berarti ada yang beda, dan 2 berarti hasil belum lengkap. Status Tingkat B tidak memengaruhi kode keluar.

Setelah itu, isi Bagian B–D di `docs/LEMBAR-KERJA.md`, misalnya dengan `nano docs/LEMBAR-KERJA.md`.

### 4.7 Bawa pulang log

```bash
bash repro.sh kemas
```

Hasilnya `paket/log-repro-2604-<akun>-<waktu>.tar.gz`, yang berisi hasil mentah, log setiap langkah, percobaan yang diarsipkan, laporan banding, gambar, lembar kerjamu, dan `SHA256SUMS` untuk semua berkas itu. Bila kata sandi MinIO ditemukan di log, proses pengemasan berhenti.

Unduh **dari laptopmu**, bukan dari VM:

```bash
scp -i "$HOME/.ssh/dsic2604" "<akun>@<IP_VM>:/data/dsic-2604/repro-<akun>/paket/*" .
```

Periksa bahwa berkas tidak rusak saat diunduh. Cocokkan nilainya dengan isi berkas `.tar.gz.sha256`. Di macOS/Linux:

```bash
shasum -a 256 log-repro-2604-*.tar.gz
```

Di PowerShell:

```powershell
Get-FileHash -Algorithm SHA256 log-repro-2604-*.tar.gz
```

Kirim paket itu ke pembimbing dan simpan satu salinan. Folder kerjamu di VM jangan dihapus sampai pembimbing memastikan paketnya sudah diterima. Kabari pembimbing bila sudah selesai, karena VM dikenai biaya selama menyala.

### 4.8 Isi log

Setiap langkah punya folder `log/<LANGKAH>/`:

| Berkas | Isi |
|---|---|
| `sebelum.txt` | Siapa, di mesin apa, perintah, sidik kode, profil, beban mesin, kontainer yang hidup, waktu mulai dan selesai |
| `stdout.txt`, `stderr.txt` | Keluaran program apa adanya |
| `sar-u-5s.txt` | Pemakaian CPU tiap 5 detik. Kolom `%steal` menunjukkan waktu CPU yang diambil hypervisor |
| `exit_code` | 0 berarti berhasil |

Di `log/` juga ada `status.tsv` (kronologi seluruh langkah), `identitas.txt` (siapa yang menjalankan tiap rangkaian), `cek-terakhir.txt`, `gerbang-T5.txt`, `compose.log`, jadwal timer (`timer-*.txt`), dan log kontainer (`kontainer-*.log.gz`). Log katalog REST memuat ribuan `ERROR … NoSuchViewException`. Itu wajar: Trino memeriksa dulu apakah nama tabel sebenarnya *view*, dan katalog menjawab bahwa *view* itu tidak ada. Log run acuan ada di `acuan/m7a/logs/`, tetapi strukturnya sedikit berbeda.

Setiap baris `results-sup/*/runs.jsonl` adalah satu eksekusi kueri, termasuk yang gagal. Isinya antara lain SQL, latensi, bita dan baris yang dibaca, sidik hasil, sidik kode (`study_commit`), dan `profile` yang diakhiri `oleh=<akunmu>`.

### 4.9 Bila ada masalah

| Gejala | Yang dilakukan |
|---|---|
| `Permission denied` atau SSH tidak merespons | Cek IP-mu dengan `checkip.amazonaws.com`. Bila sudah berubah, kirim IP baru ke pembimbing |
| Kode 75 | VM sedang dipakai penelitian lain. Lihat `dsic-run --status`, tunggu, lalu coba lagi |
| Docker tidak dapat diakses | Keluar dari SSH, lalu masuk lagi. Bila masih gagal, hubungi pembimbing |
| `cek` menolak karena ada kontainer lain yang hidup | **Jangan** mematikan kontainer orang lain. Hubungi pembimbing |
| `cek` menolak karena kode berubah | Pulihkan berkas itu dari `repro-dsic-2604.tar.gz` |
| `katalog REST tidak siap` | Jalankan `siapkan` lagi untuk memperbaiki pemilik folder katalog. Run acuan juga pernah gagal di langkah ini |
| Satu langkah gagal (`rc` bukan 0) | Baca `log/<LANGKAH>/stderr.txt`. Catat sebabnya di lembar kerja, perbaiki, lalu ikuti dua perintah di bawah |
| Gerbang G3/G4 atau T5 gagal | **Berhenti dan lapor.** Jangan mengubah parameter agar gerbangnya lolos |

Untuk melanjutkan setelah kegagalan teknis, arsipkan langkah yang gagal beserta semua langkah sesudahnya. Contoh untuk `T7-main`:

```bash
bash repro.sh arsip T7-main
```

```bash
setsid nohup dsic-run dsic-2604 -- bash repro.sh semua T7-main > semua-lanjutan.out 2>&1 < /dev/null &
```

Langkah `X6b-build`, `XA-x6b`, dan `X6b-flags` dilanjutkan dengan `x6b`, bukan `semua`. Arsip tidak pernah menghapus hasil. Run ditolak selama hasil lama untuk langkah yang akan dijalankan masih ada, karena `runs.jsonl` dan `write_cost.csv` terus bertambah dan hasil dua run bisa tercampur.

---

## 5. Memeriksa analisis di laptop

Bagian ini tidak memerlukan VM atau Docker, cukup [uv](https://docs.astral.sh/uv/). Jalankan dari folder paket:

```bash
uv run --no-project --python 3.11 --with-requirements sup/docker/requirements-client.txt --with-requirements sup/docker/constraints-client.txt python repro/verifikasi_analisis.py
```

Perintah ini menghitung ulang semua analisis dari log mentah `acuan/`. Saat paket dibuat, **62 berkas (59.179 nilai) cocok**, dengan selisih relatif terbesar 1,1 × 10⁻⁹ di laptop (ARM) dan tepat 0 di VM. Di laptop, prosesnya bisa memakan waktu sekitar 10 menit, termasuk unduhan pustaka pertama.

Uji unit statistik:

```bash
uv run --no-project --python 3.11 --with-requirements sup/docker/requirements-client.txt --with-requirements sup/docker/constraints-client.txt python -m pytest -q sup/tests
```

Membuat ulang gambar acuan:

```bash
uv run --no-project --python 3.11 --with-requirements sup/docker/requirements-client.txt --with-requirements sup/docker/constraints-client.txt python repro/gambar.py acuan/m7a/results gambar
```

---

## 6. Cakupan dan status pengujian

**Bisa dijalankan ulang di VM:** T2–T9, X6, dan X6b, yaitu semua run acuan m7a.

**Hanya analisisnya yang bisa diperiksa:** hasil Lightsail, termasuk X1, X1b, X2, dan X3 (tipe kolom, 128/256 MiB, Trino 1–3 vCPU). Mesin Lightsail sudah tidak ada. Menjalankan eksperimen tambahan itu di m7a berarti **eksperimen baru**, bukan reproduksi. Data mentah X7 (penyebab pengaruh tipe kolom) disertakan, tetapi pemeriksaannya tidak termasuk dalam `verifikasi`. Kode run tambahan itu disimpan pembimbing di repo terpisah.

**Pengujian paket per 30 November 2026:**

| Bagian                                                                        | Status                                                                                                                                                                                                                                                                                                                                                                                                                               |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Analisis dari log mentah                                                      | Diuji: 62/62 berkas cocok; uji unit 4/4 lulus                                                                                                                                                                                                                                                                                                                                                                                        |
| Pembanding hasil                                                              | Diuji: acuan vs acuan; Lightsail vs m7a (18/18 butir A sama); 7 perbedaan buatan semuanya terdeteksi                                                                                                                                                                                                                                                                                                                                 |
| Compose                                                                       | Dibandingkan per nilai dengan konfigurasi run acuan. Yang berbeda hanya jalur folder, digest citra, cara membangun citra Spark, dan satu variabel agar Python tidak menulis cache                                                                                                                                                                                                                                                    |
| Citra                                                                         | Digest keenam citra publik yang dikunci masih ada di registry (dicek 30 November 2026). Pembangunan citra belum diuji ulang                                                                                                                                                                                                                                                                                                          |
| Alur kegagalan, arsip, dan penolakan                                          | Diuji di laptop dengan Docker **tiruan**; sebagian juga di VM (lihat baris berikutnya)                                                                                                                                                                                                                                                                                                                                               |
| **Run lengkap dengan** `repro.sh` **di VM**                                   | **Diuji pembimbing pada 30 November 2026** (versi kode `repro-f8b1575e7df5`): dari `siapkan` sampai `kemas`, ke-24 langkah berhasil. Setelah itu hanya log kontainer, pencatatan timer, dan satu komentar yang diubah. Versi ini (`repro-97e9104d540b`) diuji terpisah di VM dengan mematikan kontainer Spark di tengah T3b. Rangkaian berhenti, log tersimpan, run ulang ditolak, dan arsip berfungsi. Run lengkapnya tidak diulang |
| Akun mahasiswa (bukan admin), unduhan Zenodo, dan pembangunan citra dari awal | **Belum diuji (NOT VERIFIED).** Uji coba memakai akun admin, serta dataset dan citra yang sudah ada di VM                                                                                                                                                                                                                                                                                                                            |

**Lisensi dataset.** Halaman Zenodo mencantumkan **CC-BY-NC-SA-4.0** (dicek 30 November 2026), sedangkan `source_manifest.csv` di repo mahasiswa mencantumkan CC-BY-NC-4.0. Sebelum data atau turunannya dibagikan, pastikan dulu lisensinya; ikuti yang tercantum di Zenodo. Dataset tidak disertakan di paket ini.

Asal setiap berkas: [`docs/PROVENANCE.md`](docs/PROVENANCE.md). Siapa mengerjakan apa: [`docs/KONTRIBUSI.md`](docs/KONTRIBUSI.md).

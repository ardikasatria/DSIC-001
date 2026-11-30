# Lembar kerja reproduksi DSIC-2604

Diisi **mahasiswa** dengan kata-katamu sendiri. Berkas ini ikut terbungkus oleh `repro.sh kemas`.
Jawab berdasarkan berkas hasil dan **tulis nama berkasnya**. "Saya belum paham" juga jawaban yang berguna, karena dari situ kita tahu apa yang perlu dibahas.

| | |
|---|---|
| Nama / akun VM | |
| Tanggal dan jam run (UTC, dari `log/identitas.txt`) | |
| Sidik kode (`kode=` di `log/identitas.txt`) | |

## A. Sebelum run (wajib diisi lebih dulu)

Waktu mengisi (UTC): ______

1. Menurutmu, ukuran berkas mana yang tercepat pada S1, dan mana pada S6? Mengapa?
2. Apa itu crossover? Sebutkan empat kriterianya. Petunjuk: fungsi `crossover` di `sup/t9_analysis.py`.
3. Bagian hasil mana yang menurutmu akan sama persis dengan acuan, dan mana yang tidak? Mengapa?

## B. Selama run: catat per tahap

| Tahap | Pertanyaan | Angka yang kamu temukan (dan berkasnya) | Acuan (dan berkasnya) | Penjelasanmu |
|---|---|---|---|---|
| T2 | Berapa inti dan memori yang dipakai Trino? Mengapa dikunci ke inti 2–7? | | | |
| T3b | Berapa berkas untuk tiap ukuran? Apakah ukuran berkasmu (`T3/rg_diag_*.csv`) sama dengan acuan m7a, dan dengan Lightsail? Apa yang mungkin menjelaskan bedanya? | | | |
| Gerbang G4 | Berapa sebaran *row group*? Apa akibatnya bila G4 gagal? | | | |
| T5 | Kapan jendela S3 berakhir? Berapa barisnya, dan berapa selektivitasnya? | | | |
| T4 | Pada S1, berapa baris yang dibaca Trino untuk 8 MiB dan 64 MiB, dan berapa yang sebenarnya cocok? Apa artinya? | | | |
| T6 | Berapa τ? Mengapa harus dibekukan **sebelum** T7? | | | |
| T7 | Berapa eksekusi terukur dan berapa yang gagal? Adakah `%steal`? | | | |
| T8 | Apa yang terjadi saat urutan baris diacak? Mengapa Q2/Q3 gagal di AIS_SPEC? | | | |
| T9 | Berapa kontras DiD yang lolos (H1)? Berapa crossover (H3)? | | | |
| X6b | Apakah 8 MiB lebih cepat atau lebih lambat ditulis? Berapa CI-nya? | | | |

Kejadian tak terduga (galat, langkah yang diulang, perubahan yang kamu buat, timer yang berjalan saat pengukuran menurut `log/timer-*.txt`), beserta waktunya. Tulis "tidak ada" bila memang tidak ada:

-

## C. Sesudah run: hasil banding

1. Berapa butir Tingkat A yang SAMA? Bila ada yang BEDA, butir mana dan apa dugaan penyebabnya?
2. Status hipotesis mana yang berbeda dari acuan? Bila ada, jelaskan buktinya. **Jangan mengulang run agar statusnya sama.**
3. Berapa median dan rentang rasio latensi T7? Pilih satu kondisi dengan rasio terjauh dari 1 (`banding/banding-T7.csv`). Apa yang bisa menyebabkannya?
4. Bandingkan Gambar 1 hasilmu dengan acuan. Adakah garis yang urutannya berubah? Apakah CI di Gambar 2 mendukung perubahan itu?
5. Bandingkan dugaanmu di Bagian A dengan hasilnya. Apa yang keliru, dan mengapa?

## D. Pemahaman

1. Mengapa "8 MiB paling cepat" tidak boleh ditulis sebagai kesimpulan untuk semua tabel dan mesin?
2. H4 punya R² ≈ 0,99. Mengapa tetap tidak didukung?
3. Apa bedanya mereproduksi run ini dengan melakukan replikasi independen? Yang mana yang kamu lakukan, dan mengapa?
4. Bagian mana yang dibangun olehmu, dan mana yang dibangun pembimbing? Lihat `docs/KONTRIBUSI.md`.
5. Apa yang masih belum kamu pahami?

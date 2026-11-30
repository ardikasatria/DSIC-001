# Kontribusi

**SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE.**

| Bagian | Dibuat oleh | Keterangan |
|---|---|---|
| Rumusan masalah RM1–RM5, hipotesis H1–H5, pilihan dataset, ukuran berkas 8–64 MiB, kueri Q1–Q4 | Desman Velius Halawa | Proposal 26 Oktober 2026. H2 dipecah menjadi H2a dan H2b atas keputusan pembimbing (DL-07) |
| `src/`, `scripts/audit_layouts.py`, `configs/`, `infra/trino/catalog/` | Desman Velius Halawa | Repo DSIC-2604, commit `41c1aef`, tidak diubah |
| Protokol: kalibrasi ulang band, kriteria crossover, persentil + BCa, MDE, aturan pencilan | Pembimbing | DL-08 s.d. DL-16 |
| `sup/`: testbed, perbaikan penulis tata letak, kalibrasi, pelaksana run, analisis | Pembimbing | DL-18 s.d. DL-31 |
| Run acuan di `acuan/` (Lightsail, 21–22 November 2026; m7a, 23 November 2026) | Pembimbing | DL-25, DL-30, DL-31 |
| `infra/minio/Dockerfile` | Pembimbing | Dari stack lab DSIC-2606 |
| `repro.sh`, `repro/`, `profil/`, `docs/`, Compose reproduksi | Pembimbing (disusun dengan bantuan Claude sebagai Supervisor 2) | 30 November 2026 |
| `results-sup/`, `log/`, `banding/`, jawaban `docs/LEMBAR-KERJA.md` | **Akun yang tercatat di `log/identitas.txt`** | Muncul setelah paket dijalankan |

Yang dikerjakan mahasiswa dalam reproduksi adalah **menjalankan run, memeriksa hasilnya, dan menafsirkannya**. Rancangan, kode pengukuran, dan analisisnya tidak menjadi karya mahasiswa karena dijalankan ulang. Reproduksi di VM yang sama menguji apakah hasil bisa diperoleh kembali dengan kode dan data yang sama. Itu bukan replikasi independen.

Pemakaian hasil reproduksi di skripsi atau artikel menunggu keputusan pembimbing. Bila dipakai, naskah harus menyebutkan pembagian ini.

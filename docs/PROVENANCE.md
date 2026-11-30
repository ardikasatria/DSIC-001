# Asal-usul berkas

**SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE.** Disusun 30 November 2026.

## 1. Dataset (tidak disertakan)

| Berkas | Bita | Baris | SHA-256 |
|---|---:|---:|---|
| `Dataset_AIS_POS.parquet` | 450.935.970 | 19.014.229 | `88998c43f7e152710c3b157cf47c8119cdef05554d2a6d32e980ce36101b5785` |
| `Dataset_AIS_SPEC.parquet` | 209.957.042 | 13.558.007 | `58324a031088b312f4c2e80cb6cdbc3c979fa14ff3c2164f48635833b0e4ac44` |

Sumber: MMDEC, Zenodo `10.5281/zenodo.17491518`, versi v1 (12 November 2025). Ukuran di Zenodo sama dengan tabel ini (dicek 30 November 2026 lewat API; berkasnya tidak diunduh ulang). SHA-256 berasal dari `data/manifests/source_manifest.csv` di repo mahasiswa dan `acuan/m7a/dataset-sha256.txt`. Lisensi di API Zenodo: **CC-BY-NC-SA-4.0**. Manifest mahasiswa mencantumkan CC-BY-NC-4.0, jadi perlu diklarifikasi.

## 2. Berkas Desman, tidak diubah

Diambil dengan `git show 41c1aef:<berkas>` dari repo DSIC-2604, dan sama persis dengan salinan di repo studi pembimbing.

| Berkas | SHA-256 |
|---|---|
| `src/__init__.py` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `src/common.py` | `ee80a2484e76bbd6bf73025859a378adf8d6513eaf139c75f6c1f06acddb1040` |
| `src/generate_layouts.py` | `73937551c2d2eaea87c13942e3141fbdc668d080d116f0da1f0b6c85116d70a2` |
| `src/collect_trino_stats.py` | `736438867c7b7cc013393ab7f9581b96b53e8ce92f95beb9a8fbdd9989dcf27f` |
| `src/inspect_parquet.py` | `58d51e6940e847c80808c997e4c9fd691782f30e78ec33295b056f5e970c883b` |
| `scripts/audit_layouts.py` | `2ac9f863fc513a592c363b7f9ec8bf9b2725db10d80e4f7e381333ce9c35bc82` |
| `configs/queries.yaml` | `f9adffef090deed99430e24cbc63bdf676c0c86a640cf81031f739fb54f36c66` |
| `configs/selectivity.yaml` | `5a69aacac072d1f650188cd2835beec9aed3efaa98002377ca40d777e4c7f628` |
| `infra/trino/catalog/iceberg.properties` | `fe20eeb09df0480badbb8cf5a3e80e502caebfa2457c4972c7dd566c083ceb40` |

- `configs/queries.yaml` dipakai **hanya untuk templat SQL**. Jendela band di dalamnya dari pilot dan salah label (isu C-04). Jendela yang dipakai adalah keluaran T5.
- `configs/selectivity.yaml` hanya dipakai T5 untuk memeriksa gerbang G6.
- `scripts/audit_layouts.py` menulis ke `data/manifests/`. `repro/audit_desman.py` menjalankan skrip itu, lalu menyalin hasilnya ke `results-sup/T3b/desman-audit/`. Di paket ini, `data/manifests/` hanya folder kerja; manifest pilot tidak disertakan.

## 3. Kode pembimbing

| Bagian | Asal |
|---|---|
| `sup/*.py`, `sup/plans/`, `sup/tests/`, `requirements-client.txt` | Repo studi pembimbing, commit `d4c81fe`, tidak diubah |
| `sup/docker/compose.yaml` | Gabungan `compose.yaml` dan `m7a.yaml` dari repo studi. Batas sumber daya kini di `profil/`, data di folder sendiri, citra dikunci dengan digest |
| `sup/docker/*.Dockerfile` | Dari repo studi, dengan digest citra dasar ditambahkan |
| `sup/docker/constraints-client.txt` | `pip freeze` klien pada snapshot T2 m7a |
| `infra/minio/Dockerfile` | `dsic-lab-stack/images/minio/Dockerfile`; nilai `ARG` dari `versions.env` |
| `repro.sh` | Ditulis ulang dari `jalankan.sh`, `m7a-seq.sh`, dan `x6b-seq.sh` |
| `repro/snapshot.sh`, `repro/gambar.py` | Diturunkan dari `t2_snapshot.sh` dan skrip gambar artikel |
| `repro/bandingkan.py`, `verifikasi_analisis.py`, `audit_desman.py` | Baru |

Perbedaan `repro.sh` dari skrip run acuan: memakai akun tanpa `sudo`; klien berjalan dengan UID pengguna dan tidak lagi memakai mount terpisah untuk hasil; kunci diambil oleh `dsic-run` di luar skrip untuk seluruh rangkaian, bukan per langkah; pemeriksaan awal dan penjaga hasil ditambahkan; run ditolak bila ada kontainer lain yang hidup; bendera pencilan X6b dihitung di akhir rangkaian; log kontainer disimpan dan stack dimatikan setelah selesai **atau gagal**. Urutan langkah T2–XA-x6 serta X6b-build–XA-x6b tidak berubah.

Skrip yang hanya untuk mesin lab (deploy, kunci antar-lab, alamat host) dan kode untuk **menjalankan** X1–X3 dan X7 tidak disertakan.

## 4. Run acuan

| Folder | Isi | Commit kode di repo studi |
|---|---|---|
| `acuan/m7a/` | T2–T9, X6, XA-x6 (`vm-dsic-01`, 23 November 2026) | `09ab22c` |
| `acuan/m7a/` | X6b-build, XA-x6b | `597b858` |
| `acuan/m7a/` | Bendera pencilan X6b, dihitung setelah run | `d4c81fe` |
| `acuan/lightsail/` | T2–T9, X1–X3, X6, X7 (21–23 November 2026) | Beberapa commit; untuk run kueri, lihat `study_commit` di `runs.jsonl` |

Berkas hasil disalin tanpa perubahan. Log Lightsail tidak disertakan karena sebagian memuat alamat IP pengguna. Log m7a sudah diperiksa dan tidak memuat alamat IP publik atau kata sandi. Percobaan m7a yang gagal pada 23 November pukul 14:43 UTC tetap tercatat di `acuan/m7a/logs/m7a-seq.status`.

## 5. Pemeriksaan keutuhan

`MANIFEST-KODE.sha256` mencakup kode yang menentukan hasil dan diperiksa oleh `repro.sh cek`. `MANIFEST-ACUAN.sha256` mencakup berkas di `acuan/`:

```bash
shasum -a 256 -c MANIFEST-ACUAN.sha256 | grep -v ': OK$' || echo "acuan utuh"
```

"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/t3b_layouts_fixed.py — pembangkit tata letak versi perbaikan G4 (DL-22, DL-23).
Dijalankan DI DALAM kontainer Spark.

  python3 sup/t3b_layouts_fixed.py trial          # kandidat target RG 6/7/8 MiB -> tabel ais_pos_XX_rgN (sekali)
  python3 sup/t3b_layouts_fixed.py final <N>      # varian utama 3x + acak + AIS_SPEC dengan target RG N MiB
  python3 sup/t3b_layouts_fixed.py ntz <N>        # X1 (DL-26): varian ais_pos_XX_ntz, Date = timestamp tanpa zona
  python3 sup/t3b_layouts_fixed.py x3 <N>         # X3 (DL-27): ais_pos_128/256 (+ _ntz), pembanding praktik
  python3 sup/t3b_layouts_fixed.py wc <N>         # X6 (DL-27): waktu tulis 10 ulangan ke tabel ais_pos_XX_wc
  python3 sup/t3b_layouts_fixed.py wcb <N> <R>    # X6b (DL-31): seperti wc, R ulangan, keluaran results-sup/X6b

Apa yang SAMA dengan src/generate_layouts.build_variant (Desman):
  sumber, konversi Date, sortir Date (repartitionByRange + sortWithinPartitions),
  jumlah partisi per varian {8: 52, 16: 28, 32: 15, 64: 8}, Snappy, tanpa partisi
  tabel, sesi Spark yang sama (get_spark_session Desman).
Apa yang BERBEDA (DL-23):
  1. write.target-file-size-bytes = 2 x target. Penulis Iceberg menutup berkas saat
     mencapai target; partisi 8 MiB Desman berisi ~8,2 MiB data, sehingga dulu terpotong
     menjadi berkas ~8 MiB + berkas sisa 0,03 MiB. Dengan 2 x target, satu partisi = satu
     berkas, dan ukuran berkas ditentukan jumlah partisi (yang memang dipilih Desman).
  2. write.parquet.row-group-size-bytes = N MiB (kandidat 6/7/8), karena row group penuh
     realisasinya ~1,32 x target (W-002) dan varian 8 MiB tidak bisa memuat row group penuh.
"""
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.generate_layouts import (  # noqa: E402  (kode Desman)
    COMPRESSION, _drop_iceberg_table_via_rest, _purge_s3_table_data, get_spark_session,
)

SRC = {"pos": ROOT / "Dataset" / "Dataset_AIS_POS.parquet", "spec": ROOT / "Dataset" / "Dataset_AIS_SPEC.parquet"}
FILE_COUNTS = {"pos": {8: 52, 16: 28, 32: 15, 64: 8,          # Desman, src/generate_layouts.py
                       128: 4, 256: 2},                         # X3 (DL-27): pembanding praktik, < 8 berkas
               "spec": {8: 26, 16: 14, 32: 7, 64: 4}}           # Desman, generate_secondary_variants.py
_MODE = sys.argv[1] if len(sys.argv) > 1 else ""
OUT = ROOT / "results-sup" / {"ntz": "X1", "x3": "X3", "wc": "X6", "wcb": "X6b"}.get(_MODE, "T3b") / "write_cost.csv"
SHUFFLE_SEED = 42
MIB = 2**20


def log_row(row):
    OUT.parent.mkdir(parents=True, exist_ok=True)
    new = not OUT.exists()
    with OUT.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print(json.dumps(row), flush=True)


def build(spark, dataset, target_mib, rg_mib, table_short, shuffled=False, ntz=False):
    from pyspark.sql import functions as F
    tbl = f"iceberg.dsic2604.{table_short}"
    # LANGKAH 1 — hapus tabel lama dari katalog dan S3 (fungsi Desman)
    _drop_iceberg_table_via_rest(table_short)
    _purge_s3_table_data(table_short)
    # LANGKAH 2 — baca sumber, konversi Date persis seperti Desman
    df = spark.read.parquet(str(SRC[dataset]))
    if dict(df.dtypes).get("Date") == "bigint":
        df = df.withColumn("Date", F.timestamp_micros((F.col("Date") / 1000).cast("long")))
    if ntz:
        # X1 (DL-26): SATU-SATUNYA perbedaan dari tata letak final — Date disimpan sebagai
        # timestamp tanpa zona (Parquet isAdjustedToUTC=false; Iceberg `timestamp`). Sesi Spark
        # memakai UTC, jadi nilai jam-dinding sama dengan instan UTC pada tabel asli.
        df = df.withColumn("Date", F.col("Date").cast("timestamp_ntz"))
    n = FILE_COUNTS[dataset][target_mib]
    # LANGKAH 3 — urutan baris: Date (utama) atau kunci hash isi baris (acak, seed tercatat)
    if shuffled:
        key_cols = ["Date", "Mmsi", "MessageType", "Latitude", "Longitude", "SpeedOverGround",
                    "CourseOverGroundDegrees", "TrueHeadingDegrees", "Source"]
        df = df.withColumn("_k", F.xxhash64(F.lit(SHUFFLE_SEED), *[F.col(c) for c in key_cols]))
        dfp = df.repartitionByRange(n, "_k").sortWithinPartitions("_k").drop("_k")
    else:
        dfp = df.repartitionByRange(n, "Date").sortWithinPartitions("Date")
    # LANGKAH 4 — tulis; HANYA dua properti ini yang berbeda dari Desman (DL-23)
    t0 = time.perf_counter()
    dfp.writeTo(tbl).using("iceberg") \
        .tableProperty("write.target-file-size-bytes", str(2 * target_mib * MIB)) \
        .tableProperty("write.parquet.row-group-size-bytes", str(rg_mib * MIB)) \
        .tableProperty("write.parquet.compression-codec", COMPRESSION) \
        .createOrReplace()
    wall = time.perf_counter() - t0
    cnt = spark.sql(f"SELECT COUNT(*) AS n FROM {tbl}").collect()[0]["n"]
    return {"dataset": dataset, "target_file_size_mib": target_mib, "rg_target_mib": rg_mib,
            "shuffled": shuffled, "ntz": ntz, "partitions": n, "table_name": table_short, "row_count": cnt,
            "wall_seconds": wall, "recorded_at": datetime.now(timezone.utc).isoformat()}


def main():
    mode = sys.argv[1]
    spark = get_spark_session()
    spark.sql("CREATE NAMESPACE IF NOT EXISTS iceberg.dsic2604")
    try:
        if mode == "trial":
            for rg in (6, 7, 8):                      # kandidat ditetapkan di DL-23 sebelum dicoba
                for mib in (8, 16, 32, 64):
                    log_row({"kind": "trial", "rep": 1, **build(spark, "pos", mib, rg, f"ais_pos_{mib:02d}_rg{rg}")})
        elif mode == "ntz":
            rg = int(sys.argv[2])
            for mib in (8, 16, 32, 64):
                log_row({"kind": "ntz", "rep": 1, **build(spark, "pos", mib, rg, f"ais_pos_{mib:02d}_ntz", ntz=True)})
        elif mode == "x3":
            rg = int(sys.argv[2])
            for mib in (128, 256):
                log_row({"kind": "x3", "rep": 1, **build(spark, "pos", mib, rg, f"ais_pos_{mib}")})
                log_row({"kind": "x3", "rep": 1, **build(spark, "pos", mib, rg, f"ais_pos_{mib}_ntz", ntz=True)})
        elif mode in ("wc", "wcb"):
            # X6: 10 ulangan; X6b (DL-31): mode wcb, jumlah ulangan dari argumen ke-3 (30),
            # keluaran results-sup/X6b. Selain itu identik dengan X6.
            # Urutan varian diacak per ulangan (seed = nomor ulangan) agar
            # posisi dalam ulangan (mis. pemanasan JVM pada pembangunan pertama) tidak selalu
            # jatuh pada varian yang sama. Tabel *_wc terpisah; tabel ukur tidak disentuh.
            import random
            rg = int(sys.argv[2])
            reps = int(sys.argv[3]) if mode == "wcb" else 10
            for rep in range(1, reps + 1):
                urut = [8, 16, 32, 64]
                random.Random(rep).shuffle(urut)
                for pos, mib in enumerate(urut):
                    log_row({"kind": "wc", "rep": rep, "pos_in_rep": pos,
                             **build(spark, "pos", mib, rg, f"ais_pos_{mib:02d}_wc")})
            for mib in (8, 16, 32, 64):               # bersihkan tabel ukur waktu tulis
                _drop_iceberg_table_via_rest(f"ais_pos_{mib:02d}_wc")
                _purge_s3_table_data(f"ais_pos_{mib:02d}_wc")
        elif mode == "final":
            rg = int(sys.argv[2])
            for rep in (1, 2, 3):                     # Bagian 3.9.4: >= 3 pembangunan per varian
                for mib in (8, 16, 32, 64):
                    log_row({"kind": "main", "rep": rep, **build(spark, "pos", mib, rg, f"ais_pos_{mib:02d}")})
            for mib in (8, 32, 64):
                log_row({"kind": "shuffled", "rep": 1,
                         **build(spark, "pos", mib, rg, f"ais_pos_{mib:02d}_shuffled", shuffled=True)})
            for mib in (8, 16, 32, 64):
                log_row({"kind": "spec", "rep": 1, **build(spark, "spec", mib, rg, f"ais_spec_{mib:02d}")})
    finally:
        spark.stop()


if __name__ == "__main__":
    main()

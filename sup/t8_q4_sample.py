"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/t8_q4_sample.py — sampel 50 MMSI untuk Q4 (Bagian 3.10 butir 1, isu N-12).
Sampel acak sederhana tanpa pengembalian dari SEMUA MMSI unik di ais_pos_32,
seed 42, setelah daftar MMSI diurutkan (agar hasil tidak bergantung urutan Trino).
"""
import random
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sup.lib import ROOT, trino_conn, utcnow  # noqa: E402

cur = trino_conn().cursor()
cur.execute('SELECT "Mmsi", COUNT(*) FROM iceberg.dsic2604.ais_pos_32 GROUP BY "Mmsi" ORDER BY "Mmsi"')
rows = cur.fetchall()
pick = random.Random(42).sample(rows, 50)
bands = {f"M{i:02d}": {"mmsi": int(m), "rows_for_mmsi": int(n)} for i, (m, n) in enumerate(pick, 1)}
out = ROOT / "results-sup" / "T8-q4"
out.mkdir(parents=True, exist_ok=True)
(out / "bands_q4.yaml").write_text(yaml.safe_dump({"meta": {"unique_mmsi": len(rows), "seed": 42,
    "created_utc": utcnow()}, "bands": bands}, sort_keys=False))
print(len(rows), "MMSI unik;", sorted(b["rows_for_mmsi"] for b in bands.values()))
print("SELESAI")

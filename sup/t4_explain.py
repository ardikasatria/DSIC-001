"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/t4_explain.py — tahap T4: memeriksa mekanisme sebelum mengukur (laporan Bagian 3.3, brief B3).

Untuk varian 08 dan 64 MiB x Q1, Q2, Q3 x band S1 (terendah) dan S6 (tertinggi):
  1. EXPLAIN ANALYZE (teks disimpan apa adanya);
  2. eksekusi biasa + QueryInfo lengkap dari /v1/query/{id} (disimpan JSON);
  3. dari QueryInfo: jumlah split (driver) pada tahap pemindaian, bita fisik, baris;
  4. dari metadata Iceberg ($files): berapa berkas yang rentang Date-nya beririsan
     dengan jendela band (n_t), dihitung deterministik.

Pertanyaan yang dijawab (DL-07 DT-2, isu M-13):
  (a) apakah row group dipangkas  -> bita fisik dibanding ukuran berkas yang disentuh;
  (b) apakah Q1 hanya membaca metadata -> bita fisik Q1 = 0?;
  (c) split vs berkas yang disentuh -> apakah "satu berkas = satu split" benar.

Catatan urutan: Bagian 3.3 menaruh T4 sebelum T5, tetapi T4 membutuhkan jendela band
yang benar; jendela pilot berlabel salah (C-04). Karena itu T4 dijalankan SETELAH T5
dengan jendela yang baru dibekukan. T4 tidak mengubah apa pun yang dibekukan T5.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sup.lib import ROOT, load_yaml, trino_conn, trino_rest, utcnow  # noqa: E402

OUT = ROOT / "results-sup" / "T4"


def files_touched(cur, table, start, end):
    # readable_metrics menyimpan batas bawah/atas setiap kolom per berkas data.
    cur.execute(f'SELECT file_path, file_size_in_bytes, record_count, '
                f'json_extract_scalar(CAST(readable_metrics AS JSON), \'$.Date.lower_bound\'), '
                f'json_extract_scalar(CAST(readable_metrics AS JSON), \'$.Date.upper_bound\') '
                f'FROM "{table}$files"')
    rows = cur.fetchall()
    s, e = datetime.fromisoformat(start), datetime.fromisoformat(end)
    touched, info = [], []
    for path, size, rc, lo, hi in rows:
        lo_t = datetime.fromisoformat(lo[:19].replace("T", " "))
        hi_t = datetime.fromisoformat(hi[:19].replace("T", " "))
        hit = not (hi_t < s or lo_t > e)
        info.append({"file": path.split("/")[-1], "bytes": size, "rows": rc, "lo": lo, "hi": hi, "touched": hit})
        if hit:
            touched.append(size)
    return {"n_files": len(rows), "n_touched": len(touched), "bytes_touched": sum(touched), "files": info}


def stage_splits(info):
    """Jumlah driver per tahap; tahap daun (tanpa sub-tahap) adalah tahap pemindaian."""
    out = []

    def walk(st):
        if not st:
            return
        stats = st.get("stageStats", {})
        out.append({"stage": st.get("stageId"), "leaf": not st.get("subStages"),
                    "total_drivers": stats.get("totalDrivers"), "completed_drivers": stats.get("completedDrivers"),
                    "physical_input": stats.get("physicalInputDataSize"),
                    "raw_input_rows": stats.get("rawInputPositions")})
        for sub in st.get("subStages", []) or []:
            walk(sub)
    walk(info.get("outputStage"))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    bands = load_yaml(ROOT / "results-sup" / "T5" / "bands_ais_pos.yaml")["bands"]
    tmpl = load_yaml(ROOT / "configs" / "queries.yaml")["queries"]
    conn = trino_conn()
    cur = conn.cursor()
    summary = []
    for var in ("08", "64"):
        table = f"ais_pos_{var}"
        for band in ("S1", "S6"):
            b = bands[band]
            ft = files_touched(cur, table, b["start_ts"], b["end_ts"])
            for q in ("Q1", "Q2", "Q3"):
                sql = tmpl[q]["template"].format(table_name=f"iceberg.dsic2604.{table}", **b).strip()
                tag = f"{var}_{band}_{q}"
                cur.execute("EXPLAIN ANALYZE " + sql)
                (OUT / f"explain_{tag}.txt").write_text("\n".join(r[0] for r in cur.fetchall()))
                cur.execute(sql)
                cur.fetchall()
                info = trino_rest(f"/v1/query/{cur.query_id}")
                (OUT / f"queryinfo_{tag}.json").write_text(json.dumps(info))
                qs = info["queryStats"]
                st = stage_splits(info)
                leaf = [s for s in st if s["leaf"]]
                row = {"variant": var, "band": band, "query": q, "n_files": ft["n_files"],
                       "files_touched_metadata": ft["n_touched"], "bytes_touched_metadata": ft["bytes_touched"],
                       "physical_input": qs.get("physicalInputDataSize"),
                       "physical_input_positions": qs.get("physicalInputPositions"),
                       "processed_input_positions": qs.get("processedInputPositions"),
                       "total_drivers_query": qs.get("totalDrivers"),
                       "leaf_stage_drivers": [s["total_drivers"] for s in leaf],
                       "stages": st}
                summary.append(row)
                print(json.dumps({k: v for k, v in row.items() if k != "stages"}), flush=True)
            (OUT / f"files_{var}_{band}.json").write_text(json.dumps(ft, indent=1))
    (OUT / "t4_summary.json").write_text(json.dumps({"generated_utc": utcnow(), "rows": summary}, indent=1))
    # LANGKAH 5 — n_t untuk SEMUA varian x band (dipakai X_file pada Pers. 3.4, T9).
    with (OUT / "n_t_all.csv").open("w") as f:
        f.write("variant,band,n_files,n_touched,bytes_touched\n")
        for var in ("08", "16", "32", "64"):
            for band, b in bands.items():
                ft = files_touched(cur, f"ais_pos_{var}", b["start_ts"], b["end_ts"])
                f.write(f"{int(var)},{band},{ft['n_files']},{ft['n_touched']},{ft['bytes_touched']}\n")
    print("SELESAI", flush=True)


if __name__ == "__main__":
    main()

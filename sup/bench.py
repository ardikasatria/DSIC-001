"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/bench.py — pelaksana blok acak berpasangan untuk T6, T7, dan T8 (laporan Bagian 3.8).

Pemakaian (lewat sup/jalankan.sh, mode client):
  python sup/bench.py sup/plans/T7-main.yaml

Rancangan (sama dengan Bagian 3.8.2):
  - Satu BLOK = semua kondisi rencana masing-masing SEKALI, urutan diacak dengan
    seed (seed_base + b) untuk blok ke-b. Blok 0..warmup-1 = pemanasan (dicatat,
    tidak dianalisis), sisanya terukur.
  - Karena setiap kondisi muncul di setiap blok, selisih antarvarian dihitung
    BERPASANGAN di dalam blok, sehingga pergeseran lambat sistem ikut terhapus.
  - Satu kueri pada satu waktu (concurrency 1).
  - Semua eksekusi dicatat, termasuk yang gagal (record_failed_runs: true).
    Tidak ada eksekusi ulang otomatis (DL-16).

Perbedaan dari src/benchmark.py Desman, dan alasannya:
  - seed per blok = seed_base + b (Bagian 3.8.2), bukan seed turunan dari RNG;
  - metrik primer elapsed_ms tetap diambil dengan normalize_query_info Desman,
    ditambah sidik hasil, steal CPU host, batas waktu 120 s, dan provenance;
  - jendela band dibaca dari berkas beku hasil T5 (bukan configs/queries.yaml pilot,
    yang labelnya salah — isu C-04).
"""
import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sup.lib import ROOT, append_jsonl, execute, load_yaml, provenance, sha256_file, sha256_text, trino_conn, utcnow  # noqa: E402


def build_conditions(plan, bands):
    # LANGKAH 1 — daftar kondisi dalam urutan tetap (sebelum diacak).
    conds = []
    for var, table in plan["tables"].items():
        for q in plan["queries"]:
            for b in plan["bands"]:
                conds.append({"variant": str(var), "table": table, "query": q, "band": b,
                              "params": bands[b]})
    return conds


def main():
    plan_path = Path(sys.argv[1])
    plan = load_yaml(plan_path)
    run_id = os.getenv("RUN_ID", plan["run_id"])
    start_block = int(sys.argv[2]) if len(sys.argv) > 2 else 0   # untuk mengulang blok dari awal
    bands_doc = load_yaml(ROOT / plan["bands_file"])
    bands = bands_doc["bands"]
    templates = load_yaml(ROOT / "configs" / "queries.yaml")["queries"]
    schema = plan.get("schema", "dsic2604")
    out = ROOT / plan["output"]

    prov = provenance(extra_files=[str(plan_path), plan["bands_file"], "sup/bench.py"])
    prov_sha = sha256_text(json.dumps(prov, sort_keys=True))
    (out.parent).mkdir(parents=True, exist_ok=True)
    (out.parent / f"provenance-{run_id}.json").write_text(json.dumps(prov, indent=2))

    conds = build_conditions(plan, bands)
    W, M = plan["warmup_blocks"], plan["measured_blocks"]
    print(f"{run_id}: {len(conds)} kondisi x ({W}+{M}) blok = {len(conds)*(W+M)} eksekusi", flush=True)

    conn = trino_conn(schema)
    seq = 0
    t_start = time.time()
    for b in range(start_block, W + M):
        # LANGKAH 2 — acak urutan kondisi di dalam blok dengan seed tercatat.
        order = list(conds)
        random.Random(plan["seed_base"] + b).shuffle(order)
        for pos, c in enumerate(order):
            sql = templates[c["query"]]["template"].format(
                table_name=f"iceberg.{schema}.{c['table']}", **c["params"]).strip()
            rec = execute(conn, sql)
            seq += 1
            append_jsonl(out, {
                "run_id": run_id, "block": b, "pos_in_block": pos, "seq": seq,
                "run_type": "warmup" if b < W else "measured",
                "ts_utc": utcnow(), "variant": c["variant"], "table": c["table"],
                "query": c["query"], "band": c["band"],
                "target": c["params"].get("target"), "measured_selectivity": c["params"].get("measured"),
                "sql": sql, **rec,
                "study_commit": prov["study_commit"], "profile": prov["profile"],
                "provenance_sha256": prov_sha,
            })
            if rec["status"] != "FINISHED":
                print(f"GAGAL blok={b} {c['variant']} {c['query']} {c['band']}: {rec['error']}", flush=True)
        el = time.time() - t_start
        print(f"blok {b} selesai; {seq} eksekusi; {el:.0f} s", flush=True)
    conn.close()
    print("SELESAI", flush=True)


if __name__ == "__main__":
    main()

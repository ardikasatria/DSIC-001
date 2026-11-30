"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/t5_calibrate.py — tahap T5: kalibrasi ulang band selektivitas (DL-09, laporan Bagian 3.7).

  python sup/t5_calibrate.py pos       # enam band AIS_POS pada ais_pos_32 -> sup/frozen/bands_ais_pos.yaml
  python sup/t5_calibrate.py anchors   # sensitivitas titik jangkar ±1, ±3 hari (S1, S6)
  python sup/t5_calibrate.py spec      # S1, S4, S6 pada ais_spec_32 (Bagian 3.10 butir 2)

Aturan (Bagian 3.7):
  - jendela berawal di titik jangkar 2023-07-07 00:00:00 UTC, batas akhir dicari;
  - selektivitas terukur = COUNT(*) yang lolos / COUNT(*) seluruh tabel;
  - G5: |s - s*| / s* <= 0,20 ; G6: monoton naik + tiga berkas konfigurasi sama persis.

Perbedaan dari scripts/calibrate_selectivity.py Desman:
  - target 0,0001 / 0,001 / 0,01 / 0,05 / 0,10 / 0,50 (DL-09), bukan 0,001..0,90;
  - pencarian biner pada resolusi 1 detik sampai MENDEKATI target (baris terdekat),
    bukan berhenti begitu masuk toleransi 20 %. Toleransi adalah syarat lolos,
    bukan sasaran; berhenti di tepi toleransi membuat band bergeser tanpa perlu.
  - N diambil dari COUNT(*) tabel itu sendiri, bukan konstanta.
"""
import csv
import sys
from datetime import datetime, timedelta
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sup.lib import ROOT, trino_conn, utcnow  # noqa: E402

ANCHOR = datetime(2023, 7, 7, 0, 0, 0)
TARGETS = {"S1": 0.0001, "S2": 0.001, "S3": 0.01, "S4": 0.05, "S5": 0.10, "S6": 0.50}
TOL = 0.20
FMT = "%Y-%m-%d %H:%M:%S"


def count(cur, table, start, end):
    cur.execute(f'SELECT COUNT(*) FROM {table} WHERE "Date" BETWEEN TIMESTAMP \'{start.strftime(FMT)}\' '
                f"AND TIMESTAMP '{end.strftime(FMT)}'")
    return int(cur.fetchall()[0][0])


def calibrate(cur, table, anchor, targets):
    cur.execute(f"SELECT COUNT(*), MIN(\"Date\"), MAX(\"Date\") FROM {table}")
    n_total, dmin, dmax = cur.fetchall()[0]
    n_total = int(n_total)
    # Kolom Date bertipe timestamp WITH time zone (ditulis Spark sebagai timestamptz);
    # sesi Trino dikunci ke UTC (sup/lib.py), jadi zona dibuang setelah dipastikan UTC.
    from datetime import timezone as _tz
    dmin = dmin.astimezone(_tz.utc).replace(tzinfo=None) if dmin.tzinfo else dmin
    dmax = dmax.astimezone(_tz.utc).replace(tzinfo=None) if dmax.tzinfo else dmax
    out, n_queries = {}, 0
    for band, s_star in targets.items():
        goal = s_star * n_total
        # LANGKAH 1 — cari detik terkecil e (dihitung dari jangkar) dengan count >= goal.
        lo, hi = 0, int((dmax - anchor).total_seconds()) + 1
        while lo < hi:
            mid = (lo + hi) // 2
            n_queries += 1
            if count(cur, table, anchor, anchor + timedelta(seconds=mid)) >= goal:
                hi = mid
            else:
                lo = mid + 1
        # LANGKAH 2 — bandingkan e dan e-1 detik; ambil yang barisnya paling dekat target.
        cands = [(lo, count(cur, table, anchor, anchor + timedelta(seconds=lo)))]
        if lo > 0:
            cands.append((lo - 1, count(cur, table, anchor, anchor + timedelta(seconds=lo - 1))))
        sec, n = min(cands, key=lambda t: abs(t[1] - goal))
        s = n / n_total
        out[band] = {
            "target": s_star, "start_ts": anchor.strftime(FMT),
            "end_ts": (anchor + timedelta(seconds=sec)).strftime(FMT),
            "matched_rows": n, "total_rows": n_total, "measured": round(s, 8),
            "relative_error": round(abs(s - s_star) / s_star, 6),
            "accepted": abs(s - s_star) / s_star <= TOL,
        }
        print(band, out[band], flush=True)
    meas = [out[b]["measured"] for b in targets]
    meta = {"table": table, "anchor": anchor.strftime(FMT), "date_min": str(dmin), "date_max": str(dmax),
            "total_rows": n_total, "count_queries": n_queries, "calibrated_at_utc": utcnow(),
            "G5_all_within_tolerance": all(out[b]["accepted"] for b in targets),
            "G6_monotonic": all(a < b for a, b in zip(meas, meas[1:]))}
    return out, meta


def write_g6_copies(bands):
    """G6 butir kedua: queries.yaml, selectivity.yaml, dan selectivity_manifest.csv
    memuat jendela yang sama persis dengan berkas beku. Ketiganya ditulis ke
    results-sup/T5/g6/ (salinan dari berkas asli Desman di configs/ dan data/manifests/),
    supaya kode yang di-deploy tetap identik dengan commit repo studi."""
    g6 = ROOT / "results-sup" / "T5" / "g6"
    g6.mkdir(parents=True, exist_ok=True)
    key = {"S1": "0.0001", "S2": "0.001", "S3": "0.01", "S4": "0.05", "S5": "0.10", "S6": "0.50"}
    qp = g6 / "queries.yaml"
    q = yaml.safe_load((ROOT / "configs" / "queries.yaml").read_text())
    q["selectivity_bands"] = {key[b]: {"start_ts": v["start_ts"], "end_ts": v["end_ts"]} for b, v in bands.items()}
    qp.write_text("# SUPERVISOR PROPOSED SOLUTION — jendela ditulis ulang oleh sup/t5_calibrate.py (DL-09)\n"
                  + yaml.safe_dump(q, sort_keys=False, allow_unicode=True))
    sp = g6 / "selectivity.yaml"
    s = yaml.safe_load((ROOT / "configs" / "selectivity.yaml").read_text())
    s["selectivity"]["frozen_windows_sup"] = {key[b]: {"start_ts": v["start_ts"], "end_ts": v["end_ts"],
                                                       "measured": v["measured"]} for b, v in bands.items()}
    sp.write_text("# SUPERVISOR PROPOSED SOLUTION — frozen_windows_sup ditambahkan oleh sup/t5_calibrate.py\n"
                  + yaml.safe_dump(s, sort_keys=False, allow_unicode=True))
    mp = g6 / "selectivity_manifest.csv"
    with mp.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["band", "target", "start_ts", "end_ts", "matched_rows", "total_rows",
                    "measured_selectivity", "relative_error", "accepted", "source"])
        for b, v in bands.items():
            w.writerow([b, v["target"], v["start_ts"], v["end_ts"], v["matched_rows"], v["total_rows"],
                        v["measured"], v["relative_error"], v["accepted"], "sup/t5_calibrate.py"])
    # Periksa ulang dari berkas yang baru ditulis, bukan dari memori.
    q2 = yaml.safe_load(qp.read_text())["selectivity_bands"]
    s2 = yaml.safe_load(sp.read_text())["selectivity"]["frozen_windows_sup"]
    m2 = {r["band"]: r for r in csv.DictReader(mp.open())}
    same = all(q2[key[b]]["end_ts"] == s2[key[b]]["end_ts"] == m2[b]["end_ts"] == v["end_ts"]
               and q2[key[b]]["start_ts"] == v["start_ts"] for b, v in bands.items())
    return same


def main():
    mode = sys.argv[1]
    frozen = ROOT / "results-sup" / "T5"
    frozen.mkdir(parents=True, exist_ok=True)
    cur = trino_conn().cursor()
    if mode == "pos":
        bands, meta = calibrate(cur, "iceberg.dsic2604.ais_pos_32", ANCHOR, TARGETS)
        meta["G6_three_files_identical"] = write_g6_copies(bands)
        doc = {"meta": meta, "bands": bands}
        (frozen / "bands_ais_pos.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    elif mode == "anchors":
        doc = {}
        for d in (-3, -1, 0, 1, 3):
            a = ANCHOR + timedelta(days=d)
            bands, meta = calibrate(cur, "iceberg.dsic2604.ais_pos_32", a, {"S1": 0.0001, "S6": 0.50})
            doc[f"anchor{d:+d}d"] = {"meta": meta, "bands": bands}
        # satu berkas band per jangkar, nama band diberi akhiran agar dapat digabung
        flat = {f"{b}@{k}": v for k, d in doc.items() for b, v in d["bands"].items()}
        (frozen / "bands_anchors.yaml").write_text(yaml.safe_dump({"meta": {k: d["meta"] for k, d in doc.items()},
                                                                   "bands": flat}, sort_keys=False))
    elif mode == "spec":
        bands, meta = calibrate(cur, "iceberg.dsic2604.ais_spec_32", ANCHOR,
                                {"S1": 0.0001, "S4": 0.05, "S6": 0.50})
        (frozen / "bands_ais_spec.yaml").write_text(yaml.safe_dump({"meta": meta, "bands": bands}, sort_keys=False))
    print("SELESAI", flush=True)


if __name__ == "__main__":
    main()

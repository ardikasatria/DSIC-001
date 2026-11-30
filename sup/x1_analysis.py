"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/x1_analysis.py — analisis X1 (DL-26), memakai fungsi T9 yang sama persis
(sup/t9_analysis.py: bootstrap blok persentil + BCa, Holm, MDE, kriteria crossover DL-12).

Keluaran: results-sup/X1/{qc.json, condition_summary.csv, delta_ntz.csv, delta_tz_x1.csv,
          delta_ntz_vs_tz.csv, crossover_ntz.csv, crossover_tz_x1.csv}
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sup.lib import ROOT, utcnow  # noqa: E402
from sup.t9_analysis import BANDS, crossover, delta_rows, flag_outliers  # noqa: E402

RES = ROOT / "results-sup"
OUT = RES / "X1"


def main():
    rows = [json.loads(l) for l in open(OUT / "runs.jsonl")]
    df = pd.DataFrame(rows)
    df["variant"] = df["variant"].astype(str)
    meas = df[df["run_type"] == "measured"]
    ok = meas[meas["status"] == "FINISHED"].copy()
    tau = yaml.safe_load(open(RES / "T6" / "noise_floor.yaml"))["tau_noise_iqr_relative"]

    # LANGKAH 1 — QC dan kesetaraan hasil antara tz dan ntz (Q1 = jumlah baris band)
    eq = ok.groupby(["query", "band"])["result_sha256"].nunique()
    files_rows = {"8": 19014229 / 52, "16": 19014229 / 28, "32": 19014229 / 15, "64": 19014229 / 8}
    phys = ok.groupby(["variant", "query", "band"])["physical_input_rows"].median()
    s1_64 = {v: float(phys[(v, "Q2", "S1")]) for v in ("64", "64n")}
    qc = {"generated_utc": utcnow(), "rows_total": int(len(df)), "measured": int(len(meas)),
          "finished": int(len(ok)), "failed": int((meas["status"] != "FINISHED").sum()),
          "missing_telemetry_rows": int(ok["missing_metrics"].apply(bool).sum()),
          "result_equivalence_conditions_with_1_hash": int((eq == 1).sum()), "result_equivalence_conditions": int(len(eq)),
          "result_equivalence_mismatch": eq[eq > 1].reset_index().to_dict("records"),
          "steal_fraction_of_host_jiffies": float(df["host_steal_jiffies"].sum() / max(1, df["host_total_jiffies"].sum())),
          "study_commits": sorted(df["study_commit"].unique().tolist()),
          "physical_rows_64MiB_S1_Q2": s1_64,
          "rows_per_64MiB_file_avg": files_rows["64"],
          # kriteria DL-26 butir 3: pemangkasan aktif bila baris fisik < 50 % isi berkas yang disentuh
          "rowgroup_pruning_active_ntz": bool(s1_64["64n"] < 0.5 * files_rows["64"]),
          "rowgroup_pruning_active_tz": bool(s1_64["64"] < 0.5 * files_rows["64"]),
          "tau_noise": tau}

    ok = flag_outliers(ok, ["query", "band", "variant"])
    summ = ok.groupby(["query", "band", "variant"]).agg(
        n=("elapsed_ms", "size"), elapsed_median=("elapsed_ms", "median"),
        elapsed_iqr=("elapsed_ms", lambda x: x.quantile(0.75) - x.quantile(0.25)),
        physical_rows_median=("physical_input_rows", "median"), physical_bytes_median=("physical_input_bytes", "median"),
        scan_drivers_median=("scan_stage_drivers", "median"), outliers=("outlier_flag", "sum")).reset_index()
    summ.to_csv(OUT / "condition_summary.csv", index=False)

    # LANGKAH 2 — kontras utama pada set ntz (aturan T9 yang sama) dan replikasi tz di blok yang sama
    cache = {}
    q = ["Q1", "Q2", "Q3"]
    d_ntz = delta_rows(ok, q, BANDS, [("8n", "32n"), ("16n", "32n"), ("64n", "32n"), ("8n", "64n")], cache, tau=tau)
    # delta_rows mengelompokkan Holm per rumpun dengan "b == '32'"; untuk set ntz kelompoknya
    # dihitung ulang agar keluarga = 18 kontras vs 32n per rumpun, seperti T9.
    from sup.t9_analysis import holm
    for qq in q:
        for fam in (True, False):
            m = (d_ntz["query"] == qq) & ((d_ntz["b"] == "32n") == fam)
            d_ntz.loc[m, "p_holm"] = holm(d_ntz.loc[m, "p_boot"].values)
    d_ntz.to_csv(OUT / "delta_ntz.csv", index=False)
    d_tz = delta_rows(ok, q, BANDS, [("8", "32"), ("16", "32"), ("64", "32"), ("8", "64")], cache, tau=tau)
    d_tz.to_csv(OUT / "delta_tz_x1.csv", index=False)
    d_vs = delta_rows(ok, q, BANDS, [("8n", "8"), ("16n", "16"), ("32n", "32"), ("64n", "64")], cache)
    d_vs.to_csv(OUT / "delta_ntz_vs_tz.csv", index=False)

    xo_n = crossover(d_ntz, q, BANDS)
    xo_n.to_csv(OUT / "crossover_ntz.csv", index=False)
    xo_t = crossover(d_tz, q, BANDS)
    xo_t.to_csv(OUT / "crossover_tz_x1.csv", index=False)
    qc["crossover_ntz_count"] = int(xo_n["crossover"].sum())
    qc["crossover_tz_x1_count"] = int(xo_t["crossover"].sum())
    (OUT / "qc.json").write_text(json.dumps(qc, indent=1, default=str))

    print(json.dumps(qc, indent=1, default=str))
    piv = summ.pivot_table(index=["query", "band"], columns="variant", values="elapsed_median").round(1)
    print(piv.to_string())
    pr = summ[summ["query"] == "Q2"].pivot_table(index="band", columns="variant", values="physical_rows_median")
    print((pr / 1000).round(0).to_string())
    for name, d in (("NTZ", d_ntz), ("TZ (X1)", d_tz), ("NTZ vs TZ", d_vs)):
        print("==", name)
        print(d[["query", "band", "a", "b", "est", "rel_delta", "excl0_both", "p_holm"]].round(3).to_string())
    print(xo_n[xo_n["crossover"] | (xo_n["replicated_families"] > 0)].to_string())
    print("SELESAI")


if __name__ == "__main__":
    main()

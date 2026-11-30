"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/x6b_flags.py — DL-31 butir 9 / DL-16: bendera waktu tulis ekstrem pada X6b.

Kriteria DL-16, sama dengan t9_analysis.flag_outliers: |x − median| > 3 × IQR per varian.
Tidak ada yang dibuang. Hasil utama X6b (x6_summary.json) TIDAK diubah; berkas ini hanya
menambah (1) bendera per baris dan (2) analisis sensitivitas 8/16/64 vs 32 MiB tanpa ulangan
yang salah satu anggota pasangannya berbendera (selisih berpasangan per ulangan), dengan
bootstrap dan Wilcoxon yang sama persis dengan xa_analysis.x6 (seed 42, 2000 sampel).

Pakai (laptop atau kontainer klien):  python sup/x6b_flags.py <folder results>   (mis. runs-m7a/results)
Keluaran: <folder>/X6b/outlier_flags.csv, <folder>/X6b/sensitivity_no_outliers.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

RES = Path(sys.argv[1]) / "X6b"
wc = pd.read_csv(RES / "write_cost.csv")


def flag(g):
    med = g["wall_seconds"].median()
    iqr = g["wall_seconds"].quantile(0.75) - g["wall_seconds"].quantile(0.25)
    return (g["wall_seconds"] - med).abs() > 3 * iqr


wc["outlier_flag"] = wc.groupby("target_file_size_mib", group_keys=False).apply(flag)
wc[["rep", "pos_in_rep", "target_file_size_mib", "wall_seconds", "outlier_flag"]].to_csv(
    RES / "outlier_flags.csv", index=False)

piv = wc.pivot_table(index="rep", columns="target_file_size_mib", values="wall_seconds")
fl = wc.pivot_table(index="rep", columns="target_file_size_mib", values="outlier_flag", aggfunc="max")
rng = np.random.default_rng(42)
out = {"criterion": "|x - median| > 3 x IQR per varian (DL-16)",
       "flagged": wc[wc.outlier_flag][["rep", "pos_in_rep", "target_file_size_mib", "wall_seconds"]]
       .to_dict("records"),
       "sensitivity_no_outliers_vs_32": {}}
for m in (8, 16, 64):
    keep = ~(fl[m].astype(bool) | fl[32].astype(bool))
    a, b = piv.loc[keep, m], piv.loc[keep, 32]
    diff = (a - b).values
    boots = [np.median(rng.choice(diff, len(diff))) for _ in range(2000)]
    out["sensitivity_no_outliers_vs_32"][str(m)] = {
        "n_pairs": int(keep.sum()), "median_diff_s": float(np.median(diff)),
        "rel": float(np.median(diff) / b.median()),
        "ci95_pct": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
        "wilcoxon_p": float(stats.wilcoxon(a, b).pvalue)}
(RES / "sensitivity_no_outliers.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))

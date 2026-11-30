"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/t6_report.py — ringkasan dan pembekuan ambang derau T6 (DL-11, laporan Bagian 3.8.3).

tau_noise = (Q3 - Q1) / median dari elapsed_ms pada ulangan TERUKUR (Pers. 3.1).
Dilaporkan juga CV, histogram, dan koefisien bimodalitas Sarle (BC > 0,555 =
tanda distribusi bergerombol ganda; bila begitu, penyebab dicari dulu sebelum
nilai dipakai, seperti diminta Bagian 3.8.3).
"""
import json
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sup.lib import ROOT, utcnow  # noqa: E402

rows = [json.loads(l) for l in open(ROOT / "results-sup" / "T6" / "runs.jsonl")]
meas = [r for r in rows if r["run_type"] == "measured"]
ok = [r for r in meas if r["status"] == "FINISHED" and r.get("elapsed_ms") is not None]
x = np.array([r["elapsed_ms"] for r in ok])
d = np.array([r["duration_ms"] for r in ok])
q1, med, q3 = np.percentile(x, [25, 50, 75])
n = len(x)
g, k = stats.skew(x), stats.kurtosis(x)        # k = kurtosis berlebih
bc = (g**2 + 1) / (k + 3 * (n - 1) ** 2 / ((n - 2) * (n - 3)))
hist, edges = np.histogram(x, bins=12)
doc = {
    "generated_utc": utcnow(), "metric": "elapsed_ms", "query": "Q2", "variant": "32", "band": "S3",
    "n_measured": len(meas), "n_finished": n, "n_failed": len(meas) - n,
    "median_ms": float(med), "q1_ms": float(q1), "q3_ms": float(q3),
    "tau_noise_iqr_relative": float((q3 - q1) / med),
    "cv": float(x.std(ddof=1) / x.mean()), "min_ms": float(x.min()), "max_ms": float(x.max()),
    "sarle_bimodality_coefficient": float(bc), "bimodal_flag": bool(bc > 0.555),
    "histogram": {"counts": hist.tolist(), "edges_ms": [float(round(e, 2)) for e in edges]},
    "duration_ms_secondary": {"median": float(np.median(d)),
                              "tau_iqr_relative": float(np.subtract(*np.percentile(d, [75, 25])) / np.median(d))},
    "host_steal_jiffies_total": int(sum(r["host_steal_jiffies"] for r in ok)),
    "queued_ms_max": float(max(r.get("queued_ms") or 0 for r in ok)),
}
(ROOT / "results-sup" / "T6" / "noise_floor.yaml").write_text(
    "# SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE\n# Dibekukan sebelum T7 (DL-11)\n"
    + yaml.safe_dump(doc, sort_keys=False))
print(yaml.safe_dump(doc, sort_keys=False))

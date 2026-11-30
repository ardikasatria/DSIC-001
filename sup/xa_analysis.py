"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/xa_analysis.py — analisis eksperimen lanjutan DL-27 dengan fungsi T9 yang sama
(sup/t9_analysis.py: bootstrap blok persentil + BCa, MDE, kriteria crossover DL-12).

  python sup/xa_analysis.py x1b3   # tipe kolom sebagai faktor (30 blok) + pembanding praktik 128/256 MiB
  python sup/xa_analysis.py x2     # sapuan sumber daya P = 1, 2 (dan P = 3 dari X1b3)
  python sup/xa_analysis.py x6     # waktu tulis 10 ulangan + uji interaksi OLS efek tetap blok (T7, X1b3)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sup.lib import ROOT, utcnow  # noqa: E402
from sup.t9_analysis import BANDS, crossover, delta_rows, flag_outliers, holm, mixed_models  # noqa: E402

RES = ROOT / "results-sup"
TAU = yaml.safe_load(open(RES / "T6" / "noise_floor.yaml"))["tau_noise_iqr_relative"]


def load(run):
    df = pd.DataFrame([json.loads(l) for l in open(RES / run / "runs.jsonl")])
    df["variant"] = df["variant"].astype(str)
    return df


def ok_rows(df):
    m = df[df["run_type"] == "measured"]
    return m, m[m["status"] == "FINISHED"].copy()


def reholm(d, base):
    """Holm per rumpun kueri: keluarga = kontras terhadap `base` (m = 18), sisanya keluarga sendiri."""
    for q in d["query"].unique():
        for fam in (True, False):
            m = (d["query"] == q) & ((d["b"] == base) == fam)
            if m.any():
                d.loc[m, "p_holm"] = holm(d.loc[m, "p_boot"].values)
    return d


def ols_interaction(df, queries, variants):
    """Pembanding model campuran: OLS log(l) ~ ukuran * band + C(blok), uji F interaksi."""
    import statsmodels.api as sm
    import statsmodels.formula.api as smf
    out = {}
    for q in queries:
        d = df[(df["query"] == q) & df["variant"].isin(variants)].copy()
        d["y"] = np.log(d["elapsed_ms"])
        f_full = smf.ols("y ~ C(variant) * C(band) + C(block)", d).fit()
        f_add = smf.ols("y ~ C(variant) + C(band) + C(block)", d).fit()
        a = sm.stats.anova_lm(f_add, f_full)
        out[q] = {"F": float(a["F"].iloc[1]), "df_num": float(a["df_diff"].iloc[1]),
                  "df_den": float(a["df_resid"].iloc[1]), "p_value": float(a["Pr(>F)"].iloc[1])}
    return out


def qc(df, ok, meas):
    eq = ok.groupby(["query", "band"])["result_sha256"].nunique()
    return {"generated_utc": utcnow(), "rows_total": int(len(df)), "measured": int(len(meas)),
            "finished": int(len(ok)), "failed": int((meas["status"] != "FINISHED").sum()),
            "missing_telemetry_rows": int(ok["missing_metrics"].apply(bool).sum()),
            "result_equivalence_conditions_with_1_hash": int((eq == 1).sum()),
            "result_equivalence_conditions": int(len(eq)),
            "steal_fraction_of_host_jiffies": float(df["host_steal_jiffies"].sum() / max(1, df["host_total_jiffies"].sum())),
            "queued_ms_max": float(ok["queued_ms"].max()),
            "study_commits": sorted(df["study_commit"].unique().tolist()), "tau_noise": TAU}


def ringkas(d):
    """Jumlah sel per kontras: arah, CI sepakat, lolos Holm, rentang Δ relatif."""
    rows = []
    for (a, b), g in d.groupby(["a", "b"]):
        rows.append({"a": a, "b": b, "cells": int(len(g)), "a_faster": int((g["est"] < 0).sum()),
                     "excl0_both": int(g["excl0_both"].sum()),
                     "holm_sig": int((g["excl0_both"] & (g["p_holm"] < 0.05)).sum()),
                     "rel_min": float(g["rel_delta"].min()), "rel_max": float(g["rel_delta"].max())})
    return pd.DataFrame(rows)


def x1b3():
    out = RES / "X1b3"
    df = load("X1b3"); meas, ok = ok_rows(df)
    Q = qc(df, ok, meas)
    ok = flag_outliers(ok, ["query", "band", "variant"])
    Q["outliers_flagged"] = int(ok["outlier_flag"].sum())
    summ = ok.groupby(["query", "band", "variant"]).agg(
        n=("elapsed_ms", "size"), elapsed_median=("elapsed_ms", "median"),
        elapsed_iqr=("elapsed_ms", lambda x: x.quantile(0.75) - x.quantile(0.25)),
        physical_rows_median=("physical_input_rows", "median"), physical_bytes_median=("physical_input_bytes", "median"),
        scan_drivers_median=("scan_stage_drivers", "median")).reset_index()
    summ.to_csv(out / "condition_summary.csv", index=False)
    pr = summ[(summ["query"] == "Q2") & (summ["band"] == "S1")].set_index("variant")["physical_rows_median"]
    Q["physical_rows_Q2_S1"] = {k: float(v) for k, v in pr.items()}
    cache, res, xo_all = {}, [], []
    for t, lab in (("", "asli"), ("n", "ntz")):
        c = [(f"8{t}", f"32{t}"), (f"16{t}", f"32{t}"), (f"64{t}", f"32{t}"), (f"8{t}", f"64{t}")]
        d = reholm(delta_rows(ok, ["Q1", "Q2", "Q3"], BANDS, c, cache, tau=TAU), f"32{t}")
        d["tipe"] = lab
        res.append(d)
        xo = crossover(d, ["Q1", "Q2", "Q3"], BANDS); xo["tipe"] = lab; xo_all.append(xo)
        Q[f"crossover_{lab}"] = int(xo["crossover"].sum())
        Q[f"mixed_model_{lab}"] = mixed_models(ok[ok["variant"].isin([x for p in c for x in p])], ["Q1", "Q2", "Q3"])
        Q[f"ols_fe_interaction_{lab}"] = ols_interaction(ok, ["Q1", "Q2", "Q3"], [f"8{t}", f"16{t}", f"32{t}", f"64{t}"])
    d = pd.concat(res); d.to_csv(out / "delta_by_type.csv", index=False)
    pd.concat(xo_all).to_csv(out / "crossover_by_type.csv", index=False)
    tipe = delta_rows(ok, ["Q1", "Q2", "Q3"], BANDS, [(f"{m}n", m) for m in ("8", "16", "32", "64", "128", "256")], cache)
    tipe.to_csv(out / "delta_ntz_vs_asli.csv", index=False)
    prak = delta_rows(ok, ["Q1", "Q2", "Q3"], BANDS,
                      [(f"{m}{t}", f"{b}{t}") for t in ("", "n") for m in ("128", "256") for b in ("32", "8")], cache)
    prak.to_csv(out / "delta_praktik_128_256.csv", index=False)
    r = pd.concat([ringkas(x).assign(tipe=x["tipe"].iloc[0]) for x in res] +
                  [ringkas(tipe).assign(tipe="ntz vs asli"), ringkas(prak).assign(tipe="praktik")])
    r.to_csv(out / "ringkasan_kontras.csv", index=False)
    (out / "qc.json").write_text(json.dumps(Q, indent=1, default=str))
    print(json.dumps(Q, indent=1, default=str)); print(r.round(3).to_string())
    print(summ.pivot_table(index=["query", "band"], columns="variant", values="elapsed_median").round(1).to_string())
    print("SELESAI")


def x2():
    out = RES / "X2"; out.mkdir(parents=True, exist_ok=True)
    allr, Q, med = [], {}, []
    for P, run in ((1, "X2-p1"), (2, "X2-p2"), (3, "X1b3")):
        df = load(run); meas, ok = ok_rows(df)
        ok = ok[ok["query"].isin(["Q2", "Q3"]) & ok["variant"].isin(["8", "16", "32", "64", "8n", "16n", "32n", "64n"])]
        Q[f"P{P}"] = qc(df, ok, meas[meas["query"].isin(["Q2", "Q3"])])
        Q[f"P{P}"]["blocks"] = int(ok["block"].nunique())
        cache = {}
        for t, lab in (("", "asli"), ("n", "ntz")):
            c = [(f"8{t}", f"32{t}"), (f"16{t}", f"32{t}"), (f"64{t}", f"32{t}"), (f"8{t}", f"64{t}")]
            d = reholm(delta_rows(ok, ["Q2", "Q3"], BANDS, c, cache, tau=TAU), f"32{t}")
            d["P"], d["tipe"] = P, lab
            allr.append(d)
            xo = crossover(d, ["Q2", "Q3"], BANDS)            # 2 dari 2 rumpun (protokol DL-27 butir 3)
            Q[f"P{P}"][f"crossover_{lab}"] = int(xo["crossover"].sum())
            Q[f"P{P}"][f"crossover_rows_{lab}"] = xo[xo["replicated_families"] > 0].to_dict("records")
        m = ok.groupby(["query", "band", "variant"])["elapsed_ms"].median().reset_index()
        m["P"] = P; med.append(m)
    d = pd.concat(allr); d.to_csv(out / "delta_by_P_type.csv", index=False)
    pd.concat(med).to_csv(out / "medians_by_P.csv", index=False)
    r = pd.concat([ringkas(g).assign(P=p, tipe=t) for (p, t), g in d.groupby(["P", "tipe"])])
    r.to_csv(out / "ringkasan_kontras.csv", index=False)
    (out / "qc.json").write_text(json.dumps(Q, indent=1, default=str))
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if not kk.startswith("crossover_rows")} for k, v in Q.items()},
                     indent=1, default=str))
    print(r.round(3).to_string())
    mm = pd.concat(med); print(mm[mm["query"] == "Q2"].pivot_table(index=["P", "band"], columns="variant", values="elapsed_ms").round(1).to_string())
    print("SELESAI")


def x6():
    # DL-31: folder masukan dari argumen (X6 bawaan; X6b = 30 ulangan)
    out = RES / (sys.argv[2] if len(sys.argv) > 2 else "X6")
    wc = pd.read_csv(out / "write_cost.csv")
    s = wc.groupby("target_file_size_mib")["wall_seconds"].agg(
        n="count", median="median", q1=lambda x: x.quantile(0.25), q3=lambda x: x.quantile(0.75),
        min="min", max="max").reset_index()
    s.to_csv(out / "write_cost_summary.csv", index=False)
    # Δ waktu tulis per ulangan (berpasangan dalam ulangan) terhadap 32 MiB, CI bootstrap persentil
    piv = wc.pivot_table(index="rep", columns="target_file_size_mib", values="wall_seconds")
    rng = np.random.default_rng(42)
    dws = {}
    for m in (8, 16, 64):
        diff = (piv[m] - piv[32]).values
        boots = [np.median(rng.choice(diff, len(diff))) for _ in range(2000)]
        dws[m] = {"median_diff_s": float(np.median(diff)), "rel": float(np.median(diff) / piv[32].median()),
                  "ci95_pct": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
                  "wilcoxon_p": float(stats.wilcoxon(piv[m], piv[32]).pvalue)}
    t7 = load("T7"); _, ok7 = ok_rows(t7)
    # DL-31 butir 6: N* 8 vs 32 = median penalti (ms) / delta_read_ms_vs32 (T9), profil utama x Q1-Q3
    h5 = pd.read_csv(RES / "T9" / "h5_regret_nstar.csv")
    h5 = h5[(h5.variant.astype(str) == "8") & h5.profile.isin(["selektif_85", "seimbang", "luas_85"])]
    pen_ms = dws[8]["median_diff_s"] * 1000
    nstar = {f"{r.query}|{r.profile}": (float(pen_ms / r.delta_read_ms_vs32) if pen_ms > 0 else 0.0)
             for r in h5.itertuples()}
    res = {"write_cost_delta_vs_32": dws, "n_star_8_vs_32_from_this_run": nstar,
           "ols_fe_interaction_T7": ols_interaction(ok7, ["Q1", "Q2", "Q3"], ["8", "16", "32", "64"])}
    (out / "x6_summary.json").write_text(json.dumps(res, indent=1))
    print(s.round(2).to_string()); print(json.dumps(res, indent=1)); print("SELESAI")


if __name__ == "__main__":
    {"x1b3": x1b3, "x2": x2, "x6": x6}[sys.argv[1]]()

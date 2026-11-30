"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/t9_analysis.py — tahap T9: analisis run pembimbing (laporan Bagian 3.9 dan 3.10).

  python sup/t9_analysis.py main      # T7: Delta, CI persentil+BCa, Holm, MDE, crossover, DiD, H2a, model campuran, H4, H5
  python sup/t9_analysis.py t8        # T8: varian acak, AIS_SPEC, jangkar, Q4

Aturan yang diterapkan (semuanya dibekukan SEBELUM data T7 ada):
  - metrik primer elapsed_ms (DL-10); duration_ms dilaporkan sekunder;
  - Delta_{a,b}(q,s) = median_b[l_a,b - l_b,b] (Pers. 2.6), baseline 32 MiB + pasangan 8 vs 64;
  - bootstrap tingkat blok B = 2.000, seed 42; CI 95 % persentil DAN BCa; "CI tidak memuat
    nol" hanya bila keduanya sepakat (DL-13); p bootstrap dua sisi; Holm per rumpun kueri
    (m = 18 untuk Delta vs 32; DL-07 DT-5);
  - MDE Pers. 3.2 dengan alpha' = 0,05, daya 0,80 (DL-15); tau_noise dari T6 (DL-11);
  - crossover: empat kriteria, replikasi >= 2 dari 3 rumpun; Q1 dipisah bila hanya membaca
    metadata (DL-12);
  - pencilan > 3 x IQR dari median kondisi diberi bendera, tidak dibuang; analisis
    sensitivitas tanpa pengamatan berbendera dilaporkan terpisah (DL-16).
"""
import json
import math
import os
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sup.lib import ROOT, utcnow  # noqa: E402

warnings.filterwarnings("ignore")
RES = ROOT / "results-sup"
OUT = RES / "T9"
B_BOOT, SEED, ALPHA = 2000, 42, 0.05
BANDS = ["S1", "S2", "S3", "S4", "S5", "S6"]
P_THREADS = int(os.getenv("SUP_P_THREADS", "3"))  # DL-19: P = 3 (Lightsail); DL-30: 6 (m7a)


def load(run):
    rows = [json.loads(l) for l in open(RES / run / "runs.jsonl")]
    df = pd.DataFrame(rows)
    df["variant"] = df["variant"].astype(str)
    return df


# -----------------------------------------------------------------------------
# LANGKAH 1 — bootstrap tingkat blok dengan CI persentil dan BCa
# -----------------------------------------------------------------------------
def boot_ci(data, stat, idx):
    """data: array (n_blok, k); stat: fungsi dari array baris -> skalar; idx: (B, n) indeks blok."""
    theta = stat(data)
    boots = np.array([stat(data[i]) for i in idx])
    lo_p, hi_p = np.percentile(boots, [2.5, 97.5])
    # BCa: koreksi bias z0 dan percepatan a (jackknife tinggalkan-satu-blok)
    n = data.shape[0]
    prop = (np.sum(boots < theta) + 0.5 * np.sum(boots == theta)) / len(boots)
    prop = min(max(prop, 1 / (2 * len(boots))), 1 - 1 / (2 * len(boots)))
    z0 = stats.norm.ppf(prop)
    jack = np.array([stat(np.delete(data, i, axis=0)) for i in range(n)])
    d = jack.mean() - jack
    den = 6 * (np.sum(d**2) ** 1.5)
    a = np.sum(d**3) / den if den > 0 else 0.0
    def adj(z):
        return stats.norm.cdf(z0 + (z0 + z) / (1 - a * (z0 + z)))
    a1, a2 = adj(stats.norm.ppf(0.025)), adj(stats.norm.ppf(0.975))
    lo_b, hi_b = np.percentile(boots, [100 * a1, 100 * a2])
    p = min(1.0, 2 * min(np.mean(boots <= 0), np.mean(boots >= 0)))
    excl_p = not (lo_p <= 0 <= hi_p)
    excl_b = not (lo_b <= 0 <= hi_b)
    return {"est": float(theta), "ci_pct_lo": float(lo_p), "ci_pct_hi": float(hi_p),
            "ci_bca_lo": float(lo_b), "ci_bca_hi": float(hi_b), "bca_a": float(a), "bca_z0": float(z0),
            "p_boot": float(p), "excl0_pct": excl_p, "excl0_bca": excl_b,
            "excl0_both": bool(excl_p and excl_b),
            "ci_disagree": bool(excl_p != excl_b)}


def holm(pvals):
    p = np.asarray(pvals, float)
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj


def mde(diff, base):
    n = len(diff)
    t = stats.t.ppf(1 - ALPHA / 2, n - 1) + stats.t.ppf(0.80, n - 1)
    return float(t * np.std(diff, ddof=1) / (math.sqrt(n) * np.median(base)))


def flag_outliers(df, keys, col="elapsed_ms"):
    def f(g):
        med = g[col].median()
        iqr = g[col].quantile(0.75) - g[col].quantile(0.25)
        return (g[col] - med).abs() > 3 * iqr
    df["outlier_flag"] = df.groupby(keys, group_keys=False).apply(f)
    return df


def paired(df, q, band, a, b, col="elapsed_ms"):
    sub = df[(df["query"] == q) & (df["band"] == band) & df["variant"].isin([a, b])]
    w = sub.pivot_table(index="block", columns="variant", values=col, aggfunc="first")
    if a not in w.columns or b not in w.columns:      # kondisi tanpa eksekusi berhasil
        return np.array([]), np.array([]), np.array([])
    w = w[[a, b]].dropna()
    return w[a].values, w[b].values, w.index.values


def delta_rows(df, queries, bands, contrasts, idx_cache, col="elapsed_ms", tau=None):
    rows = []
    for q in queries:
        for band in bands:
            for a, b in contrasts:
                la, lb, blocks = paired(df, q, band, a, b, col)
                n = len(la)
                if n < 5:
                    continue
                if n not in idx_cache:
                    idx_cache[n] = np.random.default_rng(SEED).integers(0, n, size=(B_BOOT, n))
                data = np.column_stack([la, lb])
                r = boot_ci(data, lambda x: np.median(x[:, 0] - x[:, 1]), idx_cache[n])
                medb = float(np.median(lb))
                r.update({"query": q, "band": band, "a": a, "b": b, "n_blocks": n,
                          "median_a": float(np.median(la)), "median_b": medb,
                          "rel_delta": r["est"] / medb, "mde_rel": mde(la - lb, lb)})
                if tau is not None:
                    r["exceeds_noise_and_mde"] = bool(abs(r["rel_delta"]) > max(tau, r["mde_rel"]))
                rows.append(r)
    out = pd.DataFrame(rows)
    if len(out):
        out["p_holm"] = np.nan
        for (q, fam), g in out.groupby(["query", out["b"] == "32"]):
            out.loc[g.index, "p_holm"] = holm(g["p_boot"].values)
    return out


# -----------------------------------------------------------------------------
# LANGKAH 2 — kriteria crossover (DL-12)
# -----------------------------------------------------------------------------
def crossover(dt, families, bands):
    rows = []
    for (a, b), g in dt.groupby(["a", "b"]):
        for j in range(len(bands) - 1):
            s0, s1 = bands[j], bands[j + 1]
            per_fam = {}
            for q in families:
                r0 = g[(g["query"] == q) & (g["band"] == s0)]
                r1 = g[(g["query"] == q) & (g["band"] == s1)]
                if r0.empty or r1.empty:
                    continue
                r0, r1 = r0.iloc[0], r1.iloc[0]
                c1 = np.sign(r0["est"]) != np.sign(r1["est"]) and r0["est"] != 0 and r1["est"] != 0
                c2 = bool(r0["excl0_both"] and r1["excl0_both"])
                c3 = bool(r0["exceeds_noise_and_mde"] and r1["exceeds_noise_and_mde"])
                direction = f"{'-' if r0['est'] < 0 else '+'}->{'-' if r1['est'] < 0 else '+'}"
                label = ("memenuhi 1-3" if (c1 and c2 and c3) else
                         "kandidat (hanya kriteria 1)" if c1 else
                         "zona ketidakpastian" if not (r0["excl0_both"] and r1["excl0_both"]) else "tanpa perubahan tanda")
                per_fam[q] = {"c1": bool(c1), "c2": c2, "c3": c3, "dir": direction, "label": label}
            dirs = [v["dir"] for v in per_fam.values() if v["c1"] and v["c2"] and v["c3"]]
            best = max(set(dirs), key=dirs.count) if dirs else None
            n_rep = dirs.count(best) if best else 0
            need = 2
            rows.append({"a": a, "b": b, "from": s0, "to": s1, "families": ",".join(families),
                         "replicated_families": n_rep, "direction": best,
                         "crossover": bool(n_rep >= need),
                         **{f"{q}_{k}": v[k] for q, v in per_fam.items() for k in ("c1", "c2", "c3", "label")}})
    return pd.DataFrame(rows)


def did_rows(df, queries, contrasts, bands, idx_cache):
    rows = []
    for q in queries:
        for a, b in contrasts:
            for j in range(len(bands) - 1):
                la0, lb0, bl0 = paired(df, q, bands[j], a, b)
                la1, lb1, bl1 = paired(df, q, bands[j + 1], a, b)
                common = np.intersect1d(bl0, bl1)
                m0 = np.isin(bl0, common); m1 = np.isin(bl1, common)
                d = (np.log(la1[m1]) - np.log(lb1[m1])) - (np.log(la0[m0]) - np.log(lb0[m0]))
                n = len(d)
                if n not in idx_cache:
                    idx_cache[n] = np.random.default_rng(SEED).integers(0, n, size=(B_BOOT, n))
                r = boot_ci(d.reshape(-1, 1), lambda x: np.median(x[:, 0]), idx_cache[n])
                r.update({"query": q, "a": a, "b": b, "from": bands[j], "to": bands[j + 1], "n_blocks": n})
                rows.append(r)
    out = pd.DataFrame(rows)
    out["p_holm"] = np.nan
    for (q, fam), g in out.groupby(["query", out["b"] == "32"]):
        out.loc[g.index, "p_holm"] = holm(g["p_boot"].values)
    return out


def mixed_models(df, queries):
    import statsmodels.formula.api as smf
    res = {}
    for q in queries:
        d = df[df["query"] == q].copy()
        d["y"] = np.log(d["elapsed_ms"])
        # Model campuran efek acak blok, ML. Bila optimizer gagal (llf tak hingga, mis. varian
        # blok di batas nol), dicoba optimizer lain; bila tetap gagal, dilaporkan pembanding
        # OLS dengan efek TETAP blok + uji F interaksi (dicatat sebagai fallback).
        out = {"error": None}
        for method in ("bfgs", "lbfgs", "powell", "nm"):
            try:
                full = smf.mixedlm("y ~ C(variant) * C(band)", d, groups=d["block"]).fit(reml=False, method=method)
                add = smf.mixedlm("y ~ C(variant) + C(band)", d, groups=d["block"]).fit(reml=False, method=method)
                if not (np.isfinite(full.llf) and np.isfinite(add.llf)):
                    out = {"error": f"llf tidak hingga dengan method={method}"}
                    continue
                lr = 2 * (full.llf - add.llf)
                dof = len(full.fe_params) - len(add.fe_params)
                out = {"method": method, "llf_full": float(full.llf), "llf_additive": float(add.llf),
                       "lr_stat": float(lr), "df": int(dof), "p_value": float(stats.chi2.sf(lr, dof)),
                       "block_var": float(full.cov_re.iloc[0, 0]), "resid_var": float(full.scale),
                       "converged": bool(full.converged and add.converged)}
                break
            except Exception as e:
                out = {"error": f"{method}: {type(e).__name__}: {e}"}
        if "lr_stat" not in out:
            import statsmodels.api as sm
            f_full = smf.ols("y ~ C(variant) * C(band) + C(block)", d).fit()
            f_add = smf.ols("y ~ C(variant) + C(band) + C(block)", d).fit()
            a = sm.stats.anova_lm(f_add, f_full)
            out["fallback_ols_block_fixed"] = {"F": float(a["F"].iloc[1]), "df_num": float(a["df_diff"].iloc[1]),
                                               "df_den": float(a["df_resid"].iloc[1]), "p_value": float(a["Pr(>F)"].iloc[1])}
        res[q] = out
    return res


def h4_regression(df, queries, nt):
    import statsmodels.api as sm
    from statsmodels.stats.outliers_influence import variance_inflation_factor as vif
    out = {}
    rng = np.random.default_rng(SEED)
    blocks = np.sort(df["block"].unique())
    def design(d):
        g = d.groupby(["variant", "band"]).agg(y=("elapsed_ms", "median"), B=("physical_input_bytes", "median"),
                                               R=("processed_input_rows", "median"),
                                               nsp=("scan_stage_drivers", "median")).reset_index()
        g["variant_i"] = g["variant"].astype(int)
        g = g.merge(nt, left_on=["variant_i", "band"], right_on=["variant", "band"], suffixes=("", "_nt"))
        par = np.minimum(P_THREADS, g["nsp"].clip(lower=1))
        X = pd.DataFrame({"X_file": g["n_touched"] / par, "X_io": g["B"], "X_cpu": g["R"] / par})
        return g["y"].values, X
    for q in queries:
        d = df[df["query"] == q]
        y, X = design(d)
        Xc = sm.add_constant(X)
        fit = sm.OLS(y, Xc).fit()
        v = {c: float(vif(Xc.values, i)) for i, c in enumerate(Xc.columns) if c != "const"}
        coefs = []
        for _ in range(500):            # 500 replikasi cukup untuk CI koefisien deskriptif
            sb = rng.choice(blocks, size=len(blocks), replace=True)
            db = pd.concat([d[d["block"] == b_] for b_ in sb])
            yb, Xb = design(db)
            try:
                coefs.append(sm.OLS(yb, sm.add_constant(Xb)).fit().params.values)
            except Exception:
                pass
        coefs = np.array(coefs)
        out[q] = {"n_points": int(len(y)), "r2": float(fit.rsquared), "vif": v,
                  "params": {c: float(p) for c, p in fit.params.items()},
                  "ci95_boot": {c: [float(np.percentile(coefs[:, i], 2.5)), float(np.percentile(coefs[:, i], 97.5))]
                                for i, c in enumerate(Xc.columns)},
                  "adequate_r2_ge_0_70": bool(fit.rsquared >= 0.70), "adequate_vif_lt_5": bool(max(v.values()) < 5)}
    return out


def h5(df, queries):
    # Waktu tulis tata letak YANG DIUKUR: T3b final (DL-23, RG 6 MiB), bukan T3 v1.
    wc = pd.read_csv(RES / "T3b" / "write_cost.csv")
    wc = wc[wc["kind"] == "main"]
    wmed = wc.groupby("target_file_size_mib")["wall_seconds"].median()
    med = df.groupby(["query", "variant", "band"])["elapsed_ms"].median()
    profiles = {}
    for p_sel in (0.70, 0.85, 0.95):
        w_lo, w_hi = p_sel / 3, (1 - p_sel) / 3
        profiles[f"selektif_{int(p_sel*100)}"] = dict(zip(BANDS, [w_lo] * 3 + [w_hi] * 3))
        profiles[f"luas_{int(p_sel*100)}"] = dict(zip(BANDS, [w_hi] * 3 + [w_lo] * 3))
    profiles["seimbang"] = {b: 1 / 6 for b in BANDS}
    rows = []
    for q in queries:
        for pname, w in profiles.items():
            best = {s: min(med[(q, v, s)] for v in ("8", "16", "32", "64")) for s in BANDS}
            denom = sum(w[s] * best[s] for s in BANDS)
            for v in ("8", "16", "32", "64"):
                reg = sum(w[s] * (med[(q, v, s)] - best[s]) for s in BANDS)
                dl = sum(w[s] * (med[(q, "32", s)] - med[(q, v, s)]) for s in BANDS)   # ms/kueri dihemat vs 32
                dtw = float(wmed[int(v)] - wmed[32]) * 1000.0                           # ms
                if v == "32":
                    nstar = None
                elif dl <= 0:
                    nstar = math.inf
                elif dtw <= 0:
                    nstar = 0.0
                else:
                    nstar = dtw / dl
                rows.append({"query": q, "profile": pname, "variant": v, "regret_ms": reg,
                             "regret_pct": 100 * reg / denom, "delta_read_ms_vs32": dl,
                             "write_median_s": float(wmed[int(v)]), "delta_write_ms_vs32": dtw, "n_star": nstar})
    return pd.DataFrame(rows), wc


def main_analysis():
    OUT.mkdir(parents=True, exist_ok=True)
    df = load("T7")
    meas = df[df["run_type"] == "measured"].copy()
    ok = meas[meas["status"] == "FINISHED"].copy()
    tau = yaml.safe_load(open(RES / "T6" / "noise_floor.yaml"))["tau_noise_iqr_relative"]

    # QC (Bagian 3.8.1)
    eq = ok.groupby(["query", "band"])["result_sha256"].nunique()
    qc = {"generated_utc": utcnow(), "rows_total": int(len(df)), "measured": int(len(meas)),
          "finished": int(len(ok)), "failed": int((meas["status"] != "FINISHED").sum()),
          "failed_detail": meas[meas["status"] != "FINISHED"][["block", "variant", "query", "band", "error"]].to_dict("records"),
          "missing_telemetry_rows": int(ok["missing_metrics"].apply(lambda m: bool(m)).sum()),
          "queued_ms_max": float(ok["queued_ms"].max()), "queued_ms_p99": float(ok["queued_ms"].quantile(0.99)),
          "result_equivalence_conditions_with_1_hash": int((eq == 1).sum()), "result_equivalence_conditions": int(len(eq)),
          "result_equivalence_mismatch": eq[eq > 1].reset_index().to_dict("records"),
          "steal_jiffies_total": int(df["host_steal_jiffies"].sum()),
          "steal_fraction_of_host_jiffies": float(df["host_steal_jiffies"].sum() / max(1, df["host_total_jiffies"].sum())),
          "runs_with_steal_gt0": int((df["host_steal_jiffies"] > 0).sum()),
          "study_commits": sorted(df["study_commit"].unique().tolist()),
          "provenance_sha256": sorted(df["provenance_sha256"].unique().tolist()),
          "wall_clock_first_last": [df["ts_utc"].min(), df["ts_utc"].max()],
          "tau_noise": tau}
    q1_meta_only = bool((ok[ok["query"] == "Q1"]["physical_input_bytes"].fillna(0) == 0).all())
    qc["Q1_metadata_only"] = q1_meta_only
    families = ["Q2", "Q3"] if q1_meta_only else ["Q1", "Q2", "Q3"]

    ok = flag_outliers(ok, ["query", "band", "variant"])
    qc["outliers_flagged"] = int(ok["outlier_flag"].sum())
    summ = ok.groupby(["query", "band", "variant"]).agg(
        n=("elapsed_ms", "size"), elapsed_median=("elapsed_ms", "median"),
        elapsed_p95=("elapsed_ms", lambda x: x.quantile(0.95)),
        elapsed_iqr=("elapsed_ms", lambda x: x.quantile(0.75) - x.quantile(0.25)),
        duration_median=("duration_ms", "median"), physical_bytes_median=("physical_input_bytes", "median"),
        processed_rows_median=("processed_input_rows", "median"), cpu_ms_median=("cpu_ms", "median"),
        scan_drivers_median=("scan_stage_drivers", "median"), total_splits_median=("total_splits", "median"),
        measured_selectivity=("measured_selectivity", "first"), outliers=("outlier_flag", "sum")).reset_index()
    summ.to_csv(OUT / "condition_summary.csv", index=False)

    contrasts = [("8", "32"), ("16", "32"), ("64", "32"), ("8", "64")]
    cache = {}
    dt = delta_rows(ok, ["Q1", "Q2", "Q3"], BANDS, contrasts, cache, tau=tau)
    dt.to_csv(OUT / "delta_main.csv", index=False)
    sens = delta_rows(ok[~ok["outlier_flag"]], ["Q1", "Q2", "Q3"], BANDS, contrasts, cache, tau=tau)
    sens.to_csv(OUT / "delta_sensitivity_no_outliers.csv", index=False)
    dsec = delta_rows(ok, ["Q1", "Q2", "Q3"], BANDS, contrasts, cache, col="duration_ms", tau=tau)
    dsec.to_csv(OUT / "delta_secondary_duration_ms.csv", index=False)
    h2a = delta_rows(ok, ["Q1", "Q2", "Q3"], BANDS, contrasts, cache, col="physical_input_bytes")
    h2a.to_csv(OUT / "h2a_physical_bytes.csv", index=False)

    xo = crossover(dt, families, BANDS)
    xo.to_csv(OUT / "crossover.csv", index=False)
    xo_q1 = crossover(dt, ["Q1"], BANDS) if q1_meta_only else None
    did = did_rows(ok, ["Q1", "Q2", "Q3"], contrasts, BANDS, cache)
    did.to_csv(OUT / "did_log.csv", index=False)
    mm = mixed_models(ok, ["Q1", "Q2", "Q3"])
    nt = pd.read_csv(RES / "T4" / "n_t_all.csv")
    h4 = h4_regression(ok, ["Q1", "Q2", "Q3"], nt)
    h5t, wc = h5(ok, ["Q1", "Q2", "Q3"])
    h5t.to_csv(OUT / "h5_regret_nstar.csv", index=False)
    wcs = wc.groupby("target_file_size_mib")["wall_seconds"].agg(["median", "min", "max", "count"]).reset_index()
    wcs.to_csv(OUT / "h5_write_cost_summary.csv", index=False)
    (OUT / "models.json").write_text(json.dumps({"qc": qc, "mixed_models": mm, "h4": h4,
                                                 "crossover_families": families,
                                                 "crossover_q1_separate": None if xo_q1 is None else xo_q1.to_dict("records")},
                                                indent=1, default=str))
    print(json.dumps(qc, indent=1, default=str))
    print(dt[["query", "band", "a", "b", "est", "rel_delta", "excl0_both", "p_holm", "mde_rel"]].round(4).to_string())
    print(xo[xo["crossover"] | (xo["replicated_families"] > 0)].to_string())
    print(json.dumps(mm, indent=1)); print(json.dumps(h4, indent=1))
    print(wcs.to_string())
    print("SELESAI")


def t8_analysis():
    OUT.mkdir(parents=True, exist_ok=True)
    cache, res = {}, {}
    # (a) varian acak: acak vs terurut pada ukuran yang sama, dan 8 vs 64 di kedua urutan
    d = load("T8-shuffled"); d = d[(d["run_type"] == "measured") & (d["status"] == "FINISHED")]
    c = [("8s", "8"), ("32s", "32"), ("64s", "64"), ("8", "64"), ("8s", "64s"), ("8", "32"), ("8s", "32s")]
    t = delta_rows(d, ["Q1", "Q2", "Q3"], ["S1", "S4", "S6"], c, cache)
    t.to_csv(OUT / "t8_shuffled_delta.csv", index=False)
    res["shuffled_failed"] = int(len(load("T8-shuffled").query("run_type=='measured' and status!='FINISHED'")))
    phys = d.groupby(["variant", "query", "band"])[["physical_input_bytes", "elapsed_ms", "scan_stage_drivers"]].median()
    phys.reset_index().to_csv(OUT / "t8_shuffled_medians.csv", index=False)
    # (b) AIS_SPEC: Delta vs 32 dan kesesuaian arah dengan AIS_POS.
    #     HANYA Q1: AIS_SPEC tidak punya kolom SpeedOverGround, sehingga Q2/Q3 gagal
    #     (COLUMN_NOT_FOUND, dicatat di runs.jsonl). Desman juga hanya memakai Q1 (H23).
    s_all = load("T8-spec")
    res["spec_failed_by_query"] = s_all[(s_all["run_type"] == "measured") & (s_all["status"] != "FINISHED")].groupby("query").size().to_dict()
    s = s_all[(s_all["run_type"] == "measured") & (s_all["status"] == "FINISHED")]
    ts = delta_rows(s, ["Q1"], ["S1", "S4", "S6"], [("8", "32"), ("16", "32"), ("64", "32"), ("8", "64")], cache)
    ts.to_csv(OUT / "t8_spec_delta.csv", index=False)
    pos = pd.read_csv(OUT / "delta_main.csv", dtype={"a": str, "b": str})
    m = ts.merge(pos, on=["query", "band", "a", "b"], suffixes=("_spec", "_pos"))
    agree = int((np.sign(m["est_spec"]) == np.sign(m["est_pos"])).sum())
    w = stats.wilcoxon(m["rel_delta_spec"], m["rel_delta_pos"]) if len(m) > 5 else None
    res["spec_vs_pos"] = {"cells": int(len(m)), "same_sign": agree,
                          "wilcoxon_rel_delta_spec_vs_pos": None if w is None else {"stat": float(w.statistic), "p": float(w.pvalue)},
                          "median_rel_delta_diff": float(np.median(m["rel_delta_spec"] - m["rel_delta_pos"]))}
    m.to_csv(OUT / "t8_spec_vs_pos.csv", index=False)
    # (c) jangkar: Delta vs 32 untuk Q2, S1/S6 per jangkar
    a = load("T8-anchors"); a = a[(a["run_type"] == "measured") & (a["status"] == "FINISHED")]
    ta = delta_rows(a, ["Q2"], sorted(a["band"].unique()), [("8", "32"), ("16", "32"), ("64", "32"), ("8", "64")], cache)
    ta.to_csv(OUT / "t8_anchor_delta.csv", index=False)
    # (d) Q4: tiap MMSI satu "band"; ringkasan per varian dari median per MMSI
    q = load("T8-q4"); qm = q[(q["run_type"] == "measured")]
    res["q4_failed"] = int((qm["status"] != "FINISHED").sum())
    qm = qm[qm["status"] == "FINISHED"]
    per = qm.groupby(["variant", "band"]).agg(lat=("elapsed_ms", "median"), phys=("physical_input_bytes", "median"),
                                              drivers=("scan_stage_drivers", "median"), rows=("row_count", "median")).reset_index()
    per.to_csv(OUT / "t8_q4_per_mmsi.csv", index=False)
    piv = per.pivot(index="band", columns="variant", values="lat")
    q4 = {}
    for v in ("8", "16", "64"):
        diff = (piv[v] - piv["32"]).values
        q4[f"{v}_vs_32"] = {"median_diff_ms": float(np.median(diff)), "rel": float(np.median(diff) / np.median(piv["32"])),
                            "wilcoxon_p": float(stats.wilcoxon(piv[v], piv["32"]).pvalue), "n_mmsi": int(len(diff))}
    q4["median_latency_by_variant"] = {v: float(piv[v].median()) for v in piv.columns}
    q4["median_physical_bytes_by_variant"] = per.groupby("variant")["phys"].median().to_dict()
    res["q4"] = q4
    (OUT / "t8_summary.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    print(t[["query", "band", "a", "b", "median_a", "median_b", "est", "rel_delta", "excl0_both"]].round(3).to_string())
    print(ts[["query", "band", "a", "b", "est", "rel_delta", "excl0_both"]].round(3).to_string())
    print(ta[["band", "a", "b", "est", "rel_delta", "excl0_both"]].round(3).to_string())
    print("SELESAI")


if __name__ == "__main__":
    {"main": main_analysis, "t8": t8_analysis}[sys.argv[1]]()

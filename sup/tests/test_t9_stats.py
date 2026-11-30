"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE
Uji kecil untuk statistik T9 (DL-13: CI persentil + BCa diuji pada data miring)."""
import numpy as np
from statsmodels.stats.multitest import multipletests

from sup.t9_analysis import boot_ci, holm, mde


def test_bca_on_skewed_data_matches_scipy_roughly():
    from scipy.stats import bootstrap
    rng = np.random.default_rng(1)
    x = rng.lognormal(0, 1, size=30)
    idx = np.random.default_rng(42).integers(0, 30, size=(2000, 30))
    r = boot_ci(x.reshape(-1, 1), lambda d: np.mean(d[:, 0]), idx)
    ref = bootstrap((x,), np.mean, method="BCa", n_resamples=4000, random_state=0).confidence_interval
    assert abs(r["ci_bca_lo"] - ref.low) / ref.low < 0.08
    assert abs(r["ci_bca_hi"] - ref.high) / ref.high < 0.08
    # pada data miring kanan BCa bergeser ke kanan dibanding persentil
    assert r["ci_bca_hi"] >= r["ci_pct_hi"] - 1e-9


def test_agreement_rule():
    idx = np.random.default_rng(42).integers(0, 30, size=(2000, 30))
    clear = np.column_stack([np.full(30, 10.0) + np.arange(30) * 0.01, np.full(30, 5.0)])
    r = boot_ci(clear, lambda d: np.median(d[:, 0] - d[:, 1]), idx)
    assert r["excl0_both"] and not r["ci_disagree"]
    noise = np.random.default_rng(3).normal(0, 1, size=(30, 2))
    r2 = boot_ci(noise, lambda d: np.median(d[:, 0] - d[:, 1]), idx)
    assert not r2["excl0_both"]


def test_holm_matches_statsmodels():
    p = [0.001, 0.04, 0.03, 0.2, 0.0005]
    assert np.allclose(holm(p), multipletests(p, method="holm")[1])


def test_mde_formula():
    rng = np.random.default_rng(0)
    base = rng.normal(100, 5, 30)
    diff = rng.normal(0, 10, 30)
    from scipy import stats
    expect = (stats.t.ppf(0.975, 29) + stats.t.ppf(0.8, 29)) * diff.std(ddof=1) / (np.sqrt(30) * np.median(base))
    assert abs(mde(diff, base) - expect) < 1e-12

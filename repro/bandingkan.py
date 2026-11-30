"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

repro/bandingkan.py — membandingkan hasil reproduksi dengan run acuan, tanpa menggabungkan datanya.

  python repro/bandingkan.py <hasil> <acuan> [--log log] [--keluaran banding]
  python repro/bandingkan.py --hanya-jendela <hasil> <acuan>      (gerbang T5 di repro.sh)

Tiga tingkat, masing-masing dibaca dengan cara berbeda:

  A. HARUS SAMA PERSIS — hal yang ditentukan oleh data, kode, dan seed, bukan oleh kecepatan mesin.
     Dua run pembimbing di mesin berbeda (Lightsail dan m7a) sama persis pada butir A1–A6.
     Bila ada yang BEDA, yang diukur bukan kueri, data, atau rancangan yang sama. Cari sebabnya dulu.
  B. KESIMPULAN — status H1–H5 dengan aturan beku. Diharapkan sama, tetapi TIDAK dipaksakan.
     Status yang berbeda adalah temuan yang dilaporkan, bukan alasan untuk mengulang run sampai sama.
  C. ANGKA — latensi, tau, waktu tulis, bita. Tidak akan identik. Dilaporkan apa adanya,
     tanpa lulus/gagal.

Kode keluar: 0 bila semua butir A sama, 1 bila ada yang beda, 2 bila hasil belum lengkap.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

RUNS = ["T6", "T7", "T8-shuffled", "T8-spec", "T8-anchors", "T8-q4"]
BANDS = ["S1", "S2", "S3", "S4", "S5", "S6"]
PROFIL_UTAMA = ["selektif_85", "seimbang", "luas_85"]


def jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(x) for x in f]


def yml(p):
    return yaml.safe_load(p.read_text(encoding="utf-8"))


# -----------------------------------------------------------------------------
# TINGKAT A — harus sama persis
# -----------------------------------------------------------------------------
def a_jendela(h, a):
    """A1: jendela waktu hasil kalibrasi T5 (batas waktu dan jumlah baris, bukan latensi)."""
    out = []
    for f in ("bands_ais_pos", "bands_anchors", "bands_ais_spec"):
        x, y = yml(h / f"T5/{f}.yaml")["bands"], yml(a / f"T5/{f}.yaml")["bands"]
        beda = sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))
        out.append((f"A1 jendela {f}", not beda, f"{len(y) - len(set(beda) & set(y))}/{len(y)} band sama"
                    + (f"; beda: {beda}" if beda else "")))
    return out


def a_q4(h, a):
    x, y = yml(h / "T8-q4/bands_q4.yaml"), yml(a / "T8-q4/bands_q4.yaml")
    sama = x["bands"] == y["bands"] and x["meta"]["unique_mmsi"] == y["meta"]["unique_mmsi"]
    return [("A2 sampel MMSI Q4", sama, f"{len(x['bands'])} MMSI dari {x['meta']['unique_mmsi']} MMSI unik")]


def a_tata_letak(h, a):
    """A3: jumlah berkas dan baris per tabel, serta keputusan gerbang. BUKAN ukuran berkas:
    ukurannya berbeda antara run Lightsail dan m7a (Spark 3 dan 6 vCPU)."""
    x = json.loads((h / "T3/layout_audit_sup_v2.json").read_text())
    y = json.loads((a / "T3/layout_audit_sup_v2.json").read_text())

    def tabel(d):
        return {t: (v["file_count"], v["row_count"]) for t, v in d["tables"].items()}

    def gerbang(d):
        return {g: (v["G3_largest_feasible"]["feasible"], [s["separated"] for s in v["G3_adjacent_separation"]],
                    v["G4_row_group_control"]["controlled"], v["row_counts_equal"]) for g, v in d["gates"].items()}

    tx, ty = tabel(x), tabel(y)
    beda = sorted(t for t in set(tx) | set(ty) if tx.get(t) != ty.get(t))
    return [("A3 jumlah berkas dan baris per tabel", not beda,
             f"{len(ty) - len(set(beda) & set(ty))}/{len(ty)} tabel sama" + (f"; beda: {beda}" if beda else "")),
            ("A4 keputusan gerbang G3/G4", gerbang(x) == gerbang(y),
             f"sebaran row group G4 (tabel utama): {x['gates']['main']['G4_row_group_control']['relative_spread']:.3f}"
             f" (acuan {y['gates']['main']['G4_row_group_control']['relative_spread']:.3f}; batas 0,25)")]


def a_eksekusi(h, a):
    """A5: urutan blok acak, SQL, dan status sama. A6: hasil setiap kueri sama (sidik SHA-256)."""
    out = []
    for r in RUNS:
        x, y = jsonl(h / r / "runs.jsonl"), jsonl(a / r / "runs.jsonl")

        def kunci(b):
            return (b["run_type"], b["block"], b["pos_in_block"], b["variant"], b["query"], b["band"], b["sql"], b["status"])

        def sidik(d):
            s = {}
            for b in d:
                if b["status"] == "FINISHED":
                    s.setdefault((b["query"], b["band"], b["variant"]), set()).add(b["result_sha256"])
            return s

        kx, ky = [kunci(b) for b in x], [kunci(b) for b in y]
        n_beda = sum(p != q for p, q in zip(kx, ky)) + abs(len(kx) - len(ky))
        out.append((f"A5 {r}: urutan, SQL, dan status", n_beda == 0,
                    f"{len(x)} eksekusi (acuan {len(y)}), {n_beda} baris berbeda, "
                    f"{sum(b['status'] != 'FINISHED' for b in x)} gagal (acuan {sum(b['status'] != 'FINISHED' for b in y)})"))
        sx, sy = sidik(x), sidik(y)
        sama = sum(len(v) == 1 and sx.get(k) == v for k, v in sy.items())
        out.append((f"A6 {r}: hasil kueri", sama == len(sy) and set(sx) == set(sy),
                    f"{sama}/{len(sy)} kondisi memberi hasil yang sama"))
    return out


# -----------------------------------------------------------------------------
# TINGKAT B — kesimpulan dengan aturan beku (DL-12, DL-13, DL-15, DL-30 butir 8, DL-31)
# -----------------------------------------------------------------------------
def b_kesimpulan(r):
    out = {}
    dm = pd.read_csv(r / "T9/delta_main.csv", dtype={"a": str, "b": str})
    did = pd.read_csv(r / "T9/did_log.csv")
    n = int((did.excl0_both & (did.p_holm < 0.05)).sum())
    out["H1 interaksi"] = ("Didukung" if n > 0 else "Tidak didukung", f"{n}/{len(did)} kontras DiD lolos kedua CI dan Holm")

    h2a = pd.read_csv(r / "T9/h2a_physical_bytes.csv")
    n = int(h2a.excl0_both.sum())
    out["H2a bita fisik"] = ("Berbeda" if n == len(h2a) else "Sebagian berbeda" if n else "Tidak berbeda",
                             f"{n}/{len(h2a)} kontras dengan CI tidak memuat nol")

    # H2b memakai batas ±MDE (DL-30 butir 8), bukan ±max(tau, MDE) seperti teks Tabel 3.4 laporan.
    s = dm[dm.band.isin(["S1", "S2"])]
    di_dalam = pd.Series(True, index=s.index)
    for k in ("pct", "bca"):
        di_dalam &= (s[f"ci_{k}_lo"] / s.median_b >= -s.mde_rel) & (s[f"ci_{k}_hi"] / s.median_b <= s.mde_rel)
    n = int(di_dalam.sum())
    out["H2b setara pada s ≤ 0,1 %"] = ("Didukung" if n == len(s) else "Tidak didukung", f"{n}/{len(s)} kontras di dalam ±MDE")

    cx = pd.read_csv(r / "T9/crossover.csv")
    n = int(cx.crossover.sum())
    out["H3 crossover"] = ("Didukung" if n else "Tidak didukung", f"{n}/{len(cx)} transisi memenuhi empat kriteria")

    h4 = json.loads((r / "T9/models.json").read_text())["h4"]
    lolos = all(v["adequate_r2_ge_0_70"] and v["adequate_vif_lt_5"] for v in h4.values())
    vif = [x for v in h4.values() for x in (v["vif"]["X_io"], v["vif"]["X_cpu"])]
    r2 = [v["r2"] for v in h4.values()]
    out["H4 dekomposisi"] = ("Didukung" if lolos else "Tidak didukung",
                             f"R² {min(r2):.3f}–{max(r2):.3f}; VIF X_io dan X_cpu {min(vif):.0f}–{max(vif):.0f} (syarat < 5)")

    # H5 (DL-31 butir 5–7). Untuk m7a, buktinya X6b (30 ulangan).
    rg = pd.read_csv(r / "T9/h5_regret_nstar.csv", dtype={"variant": str})
    rg = rg[rg.profile.isin(PROFIL_UTAMA)]
    terendah = all(g.loc[g.variant == "8", "regret_ms"].iloc[0] <= g.regret_ms.min() + 1e-9
                   for _, g in rg.groupby(["query", "profile"]))
    f = r / "X6b/x6_summary.json"
    if f.exists():
        x6 = json.loads(f.read_text())
        d = x6["write_cost_delta_vs_32"]["8"]
        lo, hi = d["ci95_pct"]
        if d["median_diff_s"] > 0 and lo > 0 and d["wilcoxon_p"] < 0.05:
            tulis = "penalti tulis ada"
        elif d["median_diff_s"] < 0 and hi < 0 and d["wilcoxon_p"] < 0.05:
            tulis = "8 MiB lebih cepat ditulis"
        else:
            tulis = "tidak dapat dipastikan"
        hingga = all(pd.notna(v) and v != float("inf") for v in x6["n_star_8_vs_32_from_this_run"].values())
        status = ("Tidak didukung" if not terendah else
                  "Didukung" if tulis == "penalti tulis ada" and hingga else "Sebagian didukung")
        out["H5 biaya tulis dan regret"] = (status, f"regret 8 MiB {'terendah' if terendah else 'BUKAN terendah'}; {tulis} "
                                            f"({d['median_diff_s']:+.2f} s, {100 * d['rel']:+.1f} %, p = {d['wilcoxon_p']:.1e})")
    else:
        out["H5 biaya tulis dan regret"] = ("Belum dinilai", "X6b belum dijalankan")

    e = dm[(dm.a == "8") & (dm.b == "32")]
    out["Arah utama: 8 vs 32 MiB"] = (
        f"8 MiB lebih cepat di {int(((e.est < 0) & e.excl0_both).sum())}/{len(e)} sel",
        f"{int((e.excl0_both & (e.p_holm < 0.05)).sum())}/{len(e)} lolos Holm; Δ relatif "
        f"{100 * e.rel_delta.min():.0f} % s.d. {100 * e.rel_delta.max():.0f} %")
    return out


# -----------------------------------------------------------------------------
# TINGKAT C — angka (deskriptif)
# -----------------------------------------------------------------------------
def c_angka(h, a):
    k = ["query", "band", "variant"]
    x, y = (pd.read_csv(r / "T9/condition_summary.csv", dtype={"variant": str}) for r in (h, a))
    m = x.merge(y, on=k, suffixes=("", "_acuan"))
    m["rasio_latensi"] = m.elapsed_median / m.elapsed_median_acuan
    m["rasio_bita"] = m.physical_bytes_median / m.physical_bytes_median_acuan
    tabel = m[k + ["elapsed_median", "elapsed_median_acuan", "rasio_latensi", "physical_bytes_median",
                   "physical_bytes_median_acuan", "rasio_bita"]]
    tx, ty = yml(h / "T6/noise_floor.yaml"), yml(a / "T6/noise_floor.yaml")
    tau = ty["tau_noise_iqr_relative"]
    qx, qy = (json.loads((r / "T9/models.json").read_text())["qc"] for r in (h, a))
    baris = [
        ("Ambang derau τ (T6)", f"{tx['tau_noise_iqr_relative']:.3f}", f"{tau:.3f}"),
        ("Median latensi T6 (ms)", f"{tx['median_ms']:.1f}", f"{ty['median_ms']:.1f}"),
        ("Median rasio latensi T7, hasil ÷ acuan (72 kondisi)", f"{m.rasio_latensi.median():.3f}", "1"),
        ("Rentang rasio latensi T7", f"{m.rasio_latensi.min():.3f} – {m.rasio_latensi.max():.3f}", "1"),
        ("Kondisi T7 dengan selisih median ≤ τ acuan", f"{int(((m.rasio_latensi - 1).abs() <= tau).sum())}/{len(m)}", "—"),
        ("Rentang rasio bita fisik T7", f"{m.rasio_bita.min():.3f} – {m.rasio_bita.max():.3f}", "1"),
        ("Pencilan T7 yang ditandai (tidak dibuang)", str(qx["outliers_flagged"]), str(qy["outliers_flagged"])),
        ("Steal CPU selama T7", f"{100 * qx['steal_fraction_of_host_jiffies']:.2f} %", f"{100 * qy['steal_fraction_of_host_jiffies']:.2f} %"),
    ]
    for nama in ("X6", "X6b"):
        fx, fy = h / nama / "write_cost_summary.csv", a / nama / "write_cost_summary.csv"
        if fy.exists():
            def med(f):
                if not f.exists():
                    return "belum ada"
                d = pd.read_csv(f)
                return " / ".join(f"{v:.2f}" for v in d.sort_values("target_file_size_mib")["median"])
            baris.append((f"Median waktu tulis {nama}, 8/16/32/64 MiB (s)", med(fx), med(fy)))
    return baris, tabel


# -----------------------------------------------------------------------------
# Laporan
# -----------------------------------------------------------------------------
def provenans(h, log):
    rows = jsonl(h / "T7/runs.jsonl")
    out = [("Kode (study_commit di T7)", ", ".join(sorted({b["study_commit"] for b in rows}))),
           ("Profil di T7", ", ".join(sorted({b["profile"] for b in rows}))),
           ("T7 berjalan (UTC)", f"{min(b['ts_utc'] for b in rows)[:19]} – {max(b['ts_utc'] for b in rows)[:19]}")]
    if log:
        st = Path(log) / "status.tsv"
        if st.exists():
            t = st.read_text().splitlines()
            out.append(("Langkah gagal / arsip / PAKSA tercatat",
                        "; ".join(x.split("\t", 1)[1] for x in t if any(w in x for w in ("BERHENTI", "ARSIP", "PAKSA=ya"))) or "tidak ada"))
    out.append(("Percobaan yang diarsipkan", f"{len(list(Path('arsip').glob('*')))} folder di arsip/" if Path("arsip").exists() else "tidak ada"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hasil", type=Path)
    ap.add_argument("acuan", type=Path)
    ap.add_argument("--hanya-jendela", action="store_true")
    ap.add_argument("--log")
    ap.add_argument("--keluaran", type=Path)
    z = ap.parse_args()

    if z.hanya_jendela:
        res = a_jendela(z.hasil, z.acuan)
        for n, ok, d in res:
            print("SAMA" if ok else "BEDA", n, "|", d)
        return 0 if all(ok for _, ok, _ in res) else 1

    wajib = ["T5/bands_ais_pos.yaml", "T8-q4/runs.jsonl", "T9/models.json", "T9/t8_summary.json"]
    kurang = [f for f in wajib if not (z.hasil / f).exists()]
    if kurang:
        print("hasil belum lengkap:", ", ".join(kurang))
        return 2

    A = a_jendela(z.hasil, z.acuan) + a_q4(z.hasil, z.acuan) + a_tata_letak(z.hasil, z.acuan) + a_eksekusi(z.hasil, z.acuan)
    bx, by = b_kesimpulan(z.hasil), b_kesimpulan(z.acuan)
    baris, tabel = c_angka(z.hasil, z.acuan)
    n_ok = sum(ok for _, ok, _ in A)
    n_b = sum(bx[k][0] == by[k][0] for k in by)

    o = [f"# Laporan banding reproduksi DSIC-2604\n\nDibuat {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. "
         f"Hasil: `{z.hasil}`. Acuan: `{z.acuan}` (run pembimbing). Kedua data tidak digabung.\n",
         f"**Tingkat A (harus sama persis): {n_ok}/{len(A)} sama. "
         f"Tingkat B (kesimpulan): {n_b}/{len(by)} sama. Tingkat C: deskriptif, tanpa lulus/gagal.**\n",
         "## Asal hasil\n\n| Butir | Nilai |\n|---|---|"]
    # Profil memuat tanda |, yang harus di-escape di dalam tabel Markdown.
    o += ["| {} | {} |".format(k, v.replace("|", "\\|")) for k, v in provenans(z.hasil, z.log)]
    o += ["\n## A. Harus sama persis\n\n| Butir | Status | Rincian |\n|---|---|---|"]
    o += [f"| {n} | {'SAMA' if ok else '**BEDA**'} | {d} |" for n, ok, d in A]
    o += ["\n## B. Kesimpulan dengan aturan beku\n\nStatus yang berbeda dilaporkan apa adanya. Jangan mengulang run "
          "sampai statusnya sama.\n\n| Hipotesis | Hasil | Acuan | Sama? | Rincian hasil | Rincian acuan |\n|---|---|---|---|---|---|"]
    o += [f"| {k} | {bx[k][0]} | {by[k][0]} | {'ya' if bx[k][0] == by[k][0] else '**tidak**'} | {bx[k][1]} | {by[k][1]} |" for k in by]
    o += ["\n## C. Angka (tidak akan identik)\n\n| Besaran | Hasil | Acuan |\n|---|---|---|"]
    o += [f"| {n} | {p} | {q} |" for n, p, q in baris]
    o += ["\nPerbandingan 72 kondisi T7: `banding-T7.csv`."]
    teks = "\n".join(o) + "\n"
    print(teks)
    if z.keluaran:
        z.keluaran.mkdir(parents=True, exist_ok=True)
        (z.keluaran / "laporan-banding.md").write_text(teks, encoding="utf-8")
        tabel.to_csv(z.keluaran / "banding-T7.csv", index=False)
    return 0 if n_ok == len(A) else 1


if __name__ == "__main__":
    sys.exit(main())

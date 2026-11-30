"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

repro/gambar.py — empat gambar utama dari satu folder hasil (acuan atau hasilmu).

  python repro/gambar.py <folder hasil> <folder keluaran>
  python repro/gambar.py acuan/m7a/results gambar

Diturunkan dari skrip gambar artikel (artikel/gambar/buat_gambar_artikel.py). Dua hal diubah agar
skrip ini berlaku untuk run mana pun: tau dibaca dari T6/noise_floor.yaml, dan batas sumbu
dihitung dari data, bukan ditulis tetap. Gambar 4 hanya dibuat bila X6b sudah ada.
"""
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

import yaml

RES, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

WARNA = {"8": "#2e8540", "16": "#8bb045", "32": "#2a78d6", "64": "#d06a1a"}
PENANDA = {"8": "o", "16": "s", "32": "D", "64": "^"}
VARIAN = ["8", "16", "32", "64"]
BAND = ["S1", "S2", "S3", "S4", "S5", "S6"]
LABEL_S = ["0,01", "0,1", "1", "5", "10", "50"]
TAU = yaml.safe_load((RES / "T6/noise_floor.yaml").read_text())["tau_noise_iqr_relative"]

plt.rcParams.update({
    "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5,
    "legend.fontsize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#6b6b6b", "axes.linewidth": 0.6,
    "xtick.color": "#4a4a4a", "ytick.color": "#4a4a4a",
    "grid.color": "#e3e3e3", "grid.linewidth": 0.6,
    "savefig.dpi": 300, "pdf.fonttype": 42,
})


def koma(x, _pos=None):
    if abs(x - round(x)) < 1e-9:
        return f"{int(round(x))}"
    return f"{x:g}".replace(".", ",")


def baca(nama):
    with open(RES / nama) as f:
        return list(csv.DictReader(f))


def simpan(fig, nama):
    fig.savefig(OUT / f"{nama}.png", bbox_inches="tight")
    plt.close(fig)


# ---------- Gambar 1: median latensi per band ----------
cs = baca("T9/condition_summary.csv")
idx = {(r["query"], r["band"], r["variant"]): r for r in cs}
semua_med = [float(r["elapsed_median"]) for r in cs]
y0, y1 = 0.85 * min(semua_med), 1.12 * max(semua_med)
fig, axs = plt.subplots(1, 3, figsize=(7.0, 2.5), sharey=True)
for ax, q in zip(axs, ["Q1", "Q2", "Q3"]):
    x = range(len(BAND))
    for v in VARIAN:
        y = [float(idx[(q, b, v)]["elapsed_median"]) for b in BAND]
        ax.plot(x, y, color=WARNA[v], marker=PENANDA[v], ms=4, lw=1.6,
                markeredgecolor="white", markeredgewidth=0.6, label=f"{v} MiB")
    ax.set_yscale("log")
    ax.set_yticks([t for t in (20, 30, 40, 50, 70, 100, 140, 200, 300, 500, 700, 1000) if y0 <= t <= y1])
    ax.set_ylim(y0, y1)
    ax.yaxis.set_major_formatter(FuncFormatter(koma))
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.set_xticks(list(x), LABEL_S)
    ax.set_xlabel("selektivitas terukur $s$ (%)")
    ax.set_title(q)
    ax.grid(axis="y")
axs[0].set_ylabel("median latensi (ms, skala log)")
axs[0].legend(frameon=False, loc="upper left", handlelength=1.6)
fig.tight_layout()
simpan(fig, "gambar-1-latensi")

# ---------- Gambar 2: selisih relatif terhadap 32 MiB dengan CI ----------
dm = baca("T9/delta_main.csv")
fig, axs = plt.subplots(1, 3, figsize=(7.0, 2.6), sharey=True)
geser = {"8": -0.18, "16": 0.0, "64": 0.18}
for ax, q in zip(axs, ["Q1", "Q2", "Q3"]):
    ax.axhspan(-100 * TAU, 100 * TAU, color="#efefef", zorder=0, lw=0)
    ax.axhline(0, color="#6b6b6b", lw=0.8)
    for v in ["8", "16", "64"]:
        rows = {r["band"]: r for r in dm if r["query"] == q and r["a"] == v and r["b"] == "32"}
        xs, ys, lo, hi = [], [], [], []
        for i, b in enumerate(BAND):
            r = rows[b]
            mb = float(r["median_b"])
            xs.append(i + geser[v])
            ys.append(100 * float(r["rel_delta"]))
            lo.append(100 * float(r["ci_pct_lo"]) / mb)
            hi.append(100 * float(r["ci_pct_hi"]) / mb)
        ax.vlines(xs, lo, hi, color=WARNA[v], lw=1.4)
        ax.plot(xs, ys, ls="none", marker=PENANDA[v], ms=4.5, color=WARNA[v],
                markeredgecolor="white", markeredgewidth=0.6, label=f"{v} vs 32 MiB")
    ax.set_xticks(range(len(BAND)), LABEL_S)
    ax.set_xlabel("selektivitas terukur $s$ (%)")
    ax.set_title(q)
    ax.yaxis.set_major_formatter(FuncFormatter(koma))
    ax.grid(axis="y")
axs[0].set_ylabel(r"$\Delta$ relatif terhadap 32 MiB (%)")
h, l = axs[0].get_legend_handles_labels()
fig.legend(h, l, frameon=False, loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.02), handlelength=1.0)
fig.tight_layout(rect=(0, 0.07, 1, 1))
simpan(fig, "gambar-2-selisih-relatif")

# ---------- Gambar 3: mekanisme ----------
nt = {(r["variant"], r["band"]): int(r["n_touched"]) for r in baca("T4/n_t_all.csv")}
fig, axs = plt.subplots(1, 3, figsize=(7.0, 2.5))
x = range(len(BAND))
for v in VARIAN:
    kw = dict(color=WARNA[v], marker=PENANDA[v], ms=4, lw=1.6,
              markeredgecolor="white", markeredgewidth=0.6, label=f"{v} MiB")
    axs[0].plot(x, [nt[(v, b)] for b in BAND], **kw)
    axs[1].plot(x, [float(idx[("Q2", b, v)]["physical_bytes_median"]) / 2**20 for b in BAND], **kw)
    axs[2].plot(x, [float(idx[("Q2", b, v)]["scan_drivers_median"]) for b in BAND], **kw)
axs[0].set_ylabel("berkas disentuh $n_t$")
axs[0].set_title("(a) berkas lolos pemangkasan")
axs[1].set_yscale("log")
axs[1].yaxis.set_major_locator(LogLocator(subs=(1.0, 2.0, 5.0)))
axs[1].yaxis.set_major_formatter(FuncFormatter(koma))
axs[1].yaxis.set_minor_formatter(NullFormatter())
axs[1].set_ylabel("bita fisik (MiB, skala log)")
axs[1].set_title("(b) bita fisik dibaca, Q2")
axs[2].axhline(6, color="#6b6b6b", lw=0.8, ls="--")
axs[2].text(-0.1, 9.6, "$P = 6$ utas", fontsize=7, color="#4a4a4a")
axs[2].set_ylabel("split tahap pemindaian")
axs[2].set_title("(c) split pemindaian, Q2")
for ax in axs:
    ax.set_xticks(list(x), LABEL_S)
    ax.set_xlabel("$s$ (%)")
    ax.grid(axis="y")
axs[0].legend(frameon=False, loc="upper left", handlelength=1.6)
fig.tight_layout()
simpan(fig, "gambar-3-mekanisme")

# ---------- Gambar 4: waktu tulis X6b ----------
if (RES / "X6b/write_cost.csv").exists():
    wc = baca("X6b/write_cost.csv")
    data = {v: sorted(float(r["wall_seconds"]) for r in wc if r["target_file_size_mib"] == v) for v in VARIAN}
    # Titik ekstrem (mis. pembangunan pertama setelah Spark menyala) tetap dihitung, tetapi bisa
    # berada di luar sumbu. Jumlah dan nilai titik itu ditulis di gambar.
    semua_t = sorted(t for d in data.values() for t in d)
    q1, q3 = semua_t[len(semua_t) // 4], semua_t[3 * len(semua_t) // 4]
    atas = q3 + 3 * (q3 - q1)
    luar = [(v, t) for v in VARIAN for t in data[v] if t > atas]
    fig, ax = plt.subplots(figsize=(3.4, 2.4))
    bp = ax.boxplot([data[v] for v in VARIAN], positions=range(4), widths=0.5,
                    showfliers=False, patch_artist=True, medianprops=dict(color="#1a1a1a", lw=1.2))
    for patch, v in zip(bp["boxes"], VARIAN):
        patch.set_facecolor(WARNA[v]); patch.set_alpha(0.35); patch.set_edgecolor(WARNA[v])
    for i, v in enumerate(VARIAN):
        ys = [t for t in data[v] if t <= atas]
        xs = [i + ((k % 7) - 3) * 0.04 for k in range(len(ys))]
        ax.plot(xs, ys, ls="none", marker=PENANDA[v], ms=3, color=WARNA[v], alpha=0.85,
                markeredgecolor="white", markeredgewidth=0.4)
    ax.set_xticks(range(4), [f"{v} MiB" for v in VARIAN])
    ax.set_ylabel("waktu tulis (s)")
    ax.set_ylim(0.95 * semua_t[0], atas * 1.02)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda t, _p: f"{t:.1f}".replace(".", ",")))
    ax.grid(axis="y")
    if luar:
        ket = "; ".join(f"{v} MiB {t:.1f} s".replace(".", ",") for v, t in luar)
        ax.set_title(f"{len(luar)} titik di luar sumbu: {ket}", fontsize=6.5, color="#4a4a4a")
    fig.tight_layout()
    simpan(fig, "gambar-4-waktu-tulis")
print("gambar ditulis ke", OUT)

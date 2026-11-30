"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

repro/verifikasi_analisis.py — menghitung ulang SEMUA analisis dari log mentah di acuan/,
lalu mencocokkan setiap angka dengan berkas hasil yang tersimpan. Tidak membutuhkan Trino.

  python repro/verifikasi_analisis.py            # m7a dan lightsail
  python repro/verifikasi_analisis.py m7a        # satu platform

CARA KERJA
  1. Hanya MASUKAN analisis (runs.jsonl, write_cost.csv, n_t_all.csv) yang disalin ke folder
     sementara. Keluaran lama tidak ikut, jadi angka yang keluar pasti hasil hitungan baru.
  2. Skrip sup/*.py dijalankan tanpa diubah; hanya akar foldernya (sup.lib.ROOT) yang dialihkan.
     Folder acuan/ tidak pernah ditulisi.
  3. Keluaran baru dibandingkan dengan acuan: struktur dan teks harus sama, angka boleh berbeda
     relatif paling besar 1e-6 (pembulatan pustaka numerik). Waktu pembuatan diabaikan.

Kode keluar: 0 bila semua berkas cocok, 1 bila tidak.
"""
import csv
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TOL = 1e-6
ABAIKAN = {"generated_utc"}
MASUKAN = ["*/runs.jsonl", "T3b/write_cost.csv", "X6/write_cost.csv", "X6b/write_cost.csv", "T4/n_t_all.csv"]
ANALISIS = {
    # P = jumlah utas pekerja Trino (Pers. 2.5), dipakai analisis H4
    "m7a": ("6", [["t6_report"], ["t9_analysis", "main"], ["t9_analysis", "t8"], ["xa_analysis", "x6"],
                  ["xa_analysis", "x6", "X6b"], ["x6b_flags", "{res}"]]),
    "lightsail": ("3", [["t6_report"], ["t9_analysis", "main"], ["t9_analysis", "t8"], ["xa_analysis", "x6"],
                        ["xa_analysis", "x1b3"], ["xa_analysis", "x2"], ["x1_analysis"]]),
}
JALAN = ("import runpy, sys; from pathlib import Path; import sup.lib; "
         "sup.lib.ROOT = Path(sys.argv[1]); m = sys.argv[2]; sys.argv = [m] + sys.argv[3:]; "
         "runpy.run_module('sup.' + m, run_name='__main__')")


class Banding:
    """Menelusuri dua struktur sejajar; mencatat perbedaan dan selisih relatif terbesar."""

    def __init__(self):
        self.n, self.maks, self.beda = 0, 0.0, []

    def nilai(self, x, y, jalur):
        self.n += 1
        try:
            p, q = float(x), float(y)
        except (TypeError, ValueError):
            if x != y:
                self.beda.append(f"{jalur}: {x!r} != {y!r}")
            return
        if p == q or (math.isnan(p) and math.isnan(q)):
            return
        rel = abs(p - q) / max(abs(p), abs(q))
        if abs(p - q) > 1e-12:          # di bawah ini hanya sisa pembulatan di sekitar nol
            self.maks = max(self.maks, rel)
        if not (rel <= TOL or abs(p - q) <= 1e-12):
            self.beda.append(f"{jalur}: {x} != {y}")

    def pohon(self, baru, acuan, jalur=""):
        if isinstance(acuan, dict) and isinstance(baru, dict):
            for k in acuan:                       # kunci tambahan di keluaran baru tidak dianggap beda
                if k in ABAIKAN:
                    continue
                if k not in baru:
                    self.beda.append(f"{jalur}/{k}: tidak ada di keluaran baru")
                else:
                    self.pohon(baru[k], acuan[k], f"{jalur}/{k}")
        elif isinstance(acuan, list) and isinstance(baru, list):
            if len(acuan) != len(baru):
                self.beda.append(f"{jalur}: panjang {len(baru)} != {len(acuan)}")
            for i, (p, q) in enumerate(zip(baru, acuan)):
                self.pohon(p, q, f"{jalur}[{i}]")
        else:
            self.nilai(baru, acuan, jalur)


def baca(p):
    if p.suffix == ".csv":
        with p.open(newline="") as f:
            return list(csv.reader(f))
    if p.suffix == ".json":
        return json.loads(p.read_text())
    return yaml.safe_load(p.read_text())


def periksa(nama):
    acuan = ROOT / "acuan" / nama / "results"
    P, daftar = ANALISIS[nama]
    print(f"\n=== {nama} (P = {P})")
    gagal = 0
    with tempfile.TemporaryDirectory() as tmp:
        res = Path(tmp) / "results-sup"
        masukan = set()
        for pola in MASUKAN:
            for src in acuan.glob(pola):
                rel = src.relative_to(acuan)
                (res / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, res / rel)
                masukan.add(rel)
        env = {**os.environ, "SUP_P_THREADS": P, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
        for cmd in daftar:
            argv = [c.replace("{res}", str(res)) for c in cmd]
            r = subprocess.run([sys.executable, "-c", JALAN, tmp, *argv], cwd=ROOT, env=env, capture_output=True, text=True)
            print(f"  jalankan {' '.join(cmd):28s} rc={r.returncode}")
            if r.returncode:
                gagal += 1
                print(r.stderr[-1500:])
        keluaran = sorted(p.relative_to(res) for p in res.rglob("*") if p.is_file() and p.relative_to(res) not in masukan)
        total = 0
        for rel in keluaran:
            b = Banding()
            if (acuan / rel).exists():
                b.pohon(baca(res / rel), baca(acuan / rel))
            else:
                b.beda.append("tidak ada padanannya di acuan")
            total += b.n
            print(f"  {'COCOK' if not b.beda else 'BEDA '}  {str(rel):42s} {b.n:6d} nilai, selisih relatif maks {b.maks:.1e}")
            for d in b.beda[:5]:
                print("           ", d)
            gagal += bool(b.beda)
        print(f"  {len(keluaran)} berkas, {total} nilai dibandingkan, {gagal} masalah")
    return gagal


if __name__ == "__main__":
    pilih = sys.argv[1:] or list(ANALISIS)
    total_gagal = sum(periksa(n) for n in pilih)
    print("\nHASIL:", "SEMUA COCOK" if total_gagal == 0 else f"{total_gagal} MASALAH")
    sys.exit(1 if total_gagal else 0)

"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

repro/audit_desman.py — menjalankan scripts/audit_layouts.py (karya Desman, commit 41c1aef,
tidak diubah), lalu menyalin dua keluarannya dari data/manifests/ ke folder hasil run ini.
Keluaran tetap disalin walaupun gerbangnya gagal. Kode keluar skrip asli diteruskan, sehingga
gerbang G2/G3/G4 yang gagal menghentikan rangkaian (DL-30 butir 5).

Pemakaian (oleh repro.sh):  python repro/audit_desman.py results-sup/T3b/desman-audit
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
tujuan = ROOT / sys.argv[1]
rc = subprocess.call([sys.executable, "-u", str(ROOT / "scripts" / "audit_layouts.py")], cwd=ROOT)
tujuan.mkdir(parents=True, exist_ok=True)
for nama in ("layout_manifest.csv", "gate_g2g3g4_audit_report.json"):
    asal = ROOT / "data" / "manifests" / nama
    if asal.exists():
        shutil.copyfile(asal, tujuan / nama)
sys.exit(rc)

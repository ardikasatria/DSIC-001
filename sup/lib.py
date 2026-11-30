"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/lib.py — fungsi bersama untuk run pembimbing DSIC-2604 di Lightsail (DL-18..DL-21).

Modul ini sengaja MEMAKAI ULANG instrumen Desman bila bisa:
  - src.collect_trino_stats.normalize_query_info  -> cara membaca telemetri Trino
  - configs/queries.yaml (templat Q1-Q4)           -> SQL yang sama persis
Yang ditambahkan pembimbing:
  - koneksi dengan batas waktu 120 detik (Bagian 3.11 laporan),
  - steal CPU per eksekusi (kontrol kredit burstable, DL-19),
  - provenance per baris log (commit, hash konfigurasi, profil lingkungan),
  - sidik hasil kueri untuk memeriksa kesetaraan antarvarian (Bagian 3.8.1).
"""
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
import yaml
from trino.dbapi import connect as trino_connect

# LANGKAH 0 — akar repo studi (satu tingkat di atas folder sup/).
ROOT = Path(__file__).resolve().parent.parent

# Profil lingkungan ditulis ke setiap baris log, agar hasil ini tidak pernah
# tertukar dengan hasil Desman (pilot) atau hasil VM GCP (DL-08).
PROFILE = os.getenv(
    "SUP_PROFILE",
    "lightsail-t3.xlarge|trino476-cpuset1-3-cpus3-mem8g|minio-cpu0-mem3g|DL-19",
)


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


# -----------------------------------------------------------------------------
# LANGKAH 1 — koneksi Trino
#   query_max_execution_time = 120s: batas kegagalan teknis di Bagian 3.11.
#   Kueri yang melewatinya GAGAL dan dicatat, tidak diulang diam-diam (DL-16).
# -----------------------------------------------------------------------------
def trino_conn(schema="dsic2604"):
    return trino_connect(
        host=os.getenv("TRINO_HOST", "127.0.0.1"),
        port=int(os.getenv("TRINO_PORT", "18080")),
        user=os.getenv("TRINO_USER", "dsic2604"),
        catalog="iceberg",
        schema=schema,
        session_properties={"query_max_execution_time": "120s"},
        # Zona waktu sesi dikunci ke UTC: kolom Date bertipe timestamp with time zone,
        # dan literal TIMESTAMP '...' di kueri ditafsirkan menurut zona sesi. Tanpa ini,
        # zona mengikuti mesin klien (pilot Desman di Windows: zona lokal, NOT VERIFIED).
        timezone="UTC",
    )


def trino_rest(path):
    host = os.getenv("TRINO_HOST", "127.0.0.1")
    port = os.getenv("TRINO_PORT", "18080")
    r = requests.get(
        f"http://{host}:{port}{path}",
        headers={"X-Trino-User": os.getenv("TRINO_USER", "dsic2604")},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


# -----------------------------------------------------------------------------
# LANGKAH 2 — steal CPU dari /proc/stat
#   Pada instans burstable, saat kredit CPU habis hypervisor "mencuri" waktu CPU.
#   Itu terlihat sebagai kenaikan kolom steal (kolom ke-8 baris "cpu").
#   /proc/stat tidak di-namespace oleh Docker, jadi dari dalam kontainer klien
#   pun yang terbaca adalah angka host. Satuan: jiffies (biasanya 1/100 detik).
# -----------------------------------------------------------------------------
def read_cpu_jiffies():
    with open("/proc/stat") as f:
        parts = f.readline().split()
    vals = [int(x) for x in parts[1:]]
    # user nice system idle iowait irq softirq steal ...
    return {"total": sum(vals[:8]), "steal": vals[7], "idle": vals[3] + vals[4]}


# -----------------------------------------------------------------------------
# LANGKAH 3 — satu eksekusi kueri dengan telemetri
#   duration_ms = jam klien (metrik sekunder, DL-10)
#   elapsed_ms  = waktu server Trino dari QueryInfo (metrik PRIMER, DL-10)
# -----------------------------------------------------------------------------
def execute(conn, sql):
    # Impor di sini agar modul ini tetap bisa diimpor tanpa src/ (mis. di uji kecil).
    from src.collect_trino_stats import normalize_query_info

    cpu0 = read_cpu_jiffies()
    cur = conn.cursor()
    t0 = time.perf_counter()
    status, err, rows, qid = "FINISHED", None, None, None
    try:
        cur.execute(sql)
        rows = cur.fetchall()
    except Exception as e:  # kegagalan dicatat, bukan disembunyikan
        status, err = "FAILED", f"{type(e).__name__}: {e}"[:500]
    t1 = time.perf_counter()
    cpu1 = read_cpu_jiffies()
    qid = getattr(cur, "query_id", None) or getattr(getattr(cur, "_query", None), "query_id", None)

    rec = {
        "status": status,
        "error": err,
        "duration_ms": (t1 - t0) * 1000.0,
        "row_count": None if rows is None else len(rows),
        # Sidik hasil: hash dari nilai hasil yang dibulatkan. Varian berbeda pada
        # kondisi yang sama harus memberi sidik yang sama (kesetaraan semantik).
        "result_sha256": None if rows is None else sha256_text(json.dumps(_round_rows(rows), default=str)),
        "result_head": None if rows is None else json.loads(json.dumps(rows[:6], default=str)),
        "host_steal_jiffies": cpu1["steal"] - cpu0["steal"],
        "host_total_jiffies": cpu1["total"] - cpu0["total"],
        "query_id": qid,
    }
    if qid:
        try:
            info = trino_rest(f"/v1/query/{qid}")
            rec.update(normalize_query_info(info))
            # Split pada TAHAP PEMINDAIAN (tahap daun = tahap tanpa sub-tahap).
            # completed_splits Desman menjumlah driver semua tahap; untuk n_sp pada
            # Pers. 3.4 yang dibutuhkan hanya tahap yang membaca berkas (isu M-13).
            rec["scan_stage_drivers"] = _leaf_drivers(info.get("outputStage"))
        except Exception as e:
            rec["telemetry_error"] = f"{type(e).__name__}: {e}"[:300]
    return rec


def _leaf_drivers(stage):
    if not stage:
        return None
    subs = stage.get("subStages") or []
    if not subs:
        return stage.get("stageStats", {}).get("totalDrivers")
    vals = [_leaf_drivers(s) for s in subs]
    vals = [v for v in vals if v is not None]
    return sum(vals) if vals else None


def _round_rows(rows):
    out = []
    for r in rows:
        out.append([round(v, 6) if isinstance(v, float) else v for v in r])
    return out


def provenance(extra_files=()):
    """Commit repo studi dan hash konfigurasi yang menentukan sebuah run."""
    files = ["configs/queries.yaml", "infra/trino/catalog/iceberg.properties",
             "sup/docker/compose.yaml", "sup/lib.py", *extra_files]
    return {
        "study_commit": os.getenv("SUP_COMMIT", "UNKNOWN"),
        "profile": PROFILE,
        "config_sha256": {f: sha256_file(ROOT / f) for f in files if (ROOT / f).exists()},
    }


def append_jsonl(path, rec):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

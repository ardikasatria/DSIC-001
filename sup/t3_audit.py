"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE

sup/t3_audit.py — audit tata letak terwujud untuk semua tabel pembimbing (G3/G4, Bagian 3.5).

Pelengkap scripts/audit_layouts.py Desman (yang juga dijalankan, untuk empat varian
utama). Bedanya: daftar berkas diambil dari metadata Iceberg ("<tabel>$files" =
berkas yang HIDUP pada snapshot terkini), bukan dari semua objek di prefiks S3, dan
mencakup varian acak serta AIS_SPEC. Statistik berkas dihitung dengan fungsi Desman
src.inspect_parquet.inspect_directory, jadi definisinya sama.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import boto3
from botocore.client import Config

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.inspect_parquet import file_size_separation, grid_is_feasible, inspect_directory, row_group_control  # noqa: E402
from sup.lib import ROOT, trino_conn, utcnow  # noqa: E402

GROUPS = {
    "main": ["ais_pos_08", "ais_pos_16", "ais_pos_32", "ais_pos_64"],
    "shuffled": ["ais_pos_08_shuffled", "ais_pos_32_shuffled", "ais_pos_64_shuffled"],
    "spec": ["ais_spec_08", "ais_spec_16", "ais_spec_32", "ais_spec_64"],
}


TRIAL_GROUPS = {f"rg{n}": [f"ais_pos_{m:02d}_rg{n}" for m in (8, 16, 32, 64)] for n in (6, 7, 8)}


def main():
    # python sup/t3_audit.py [label]   label "trial" = kandidat DL-23; lainnya = GROUPS
    label = sys.argv[1] if len(sys.argv) > 1 else "v1"
    groups = (TRIAL_GROUPS if label == "trial" else
              {"ntz": [f"ais_pos_{m:02d}_ntz" for m in (8, 16, 32, 64)]} if label == "ntz" else
              {"x3": ["ais_pos_128", "ais_pos_256"], "x3_ntz": ["ais_pos_128_ntz", "ais_pos_256_ntz"]} if label == "x3" else GROUPS)
    s3 = boto3.client("s3", endpoint_url=os.environ["MINIO_ENDPOINT_HOST"],
                      aws_access_key_id=os.environ["MINIO_ROOT_USER"],
                      aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"],
                      region_name="us-east-1", config=Config(signature_version="s3v4"))
    cur = trino_conn().cursor()
    res = {}
    with tempfile.TemporaryDirectory() as tmp:
        for grp, tables in groups.items():
            for t in tables:
                cur.execute(f'SELECT file_path FROM "{t}$files"')
                paths = [r[0] for r in cur.fetchall()]
                d = Path(tmp) / t
                d.mkdir()
                for p in paths:                       # s3://bucket/key
                    bucket, key = p[5:].split("/", 1)
                    s3.download_file(bucket, key, str(d / key.split("/")[-1]))
                info = inspect_directory(d)
                info.pop("directory")
                res[t] = {"group": grp, **info}
                print(t, info["file_count"], round(info["file_size_mib_median"], 2),
                      info["row_count"], round(info["row_group_mib_median"], 2), flush=True)
                for f in d.iterdir():
                    f.unlink()
    gates = {}
    for grp, tables in groups.items():
        inf = [res[t] for t in tables]
        sep = [file_size_separation(a, b) for a, b in zip(inf, inf[1:])]
        rg = row_group_control({t: res[t] for t in tables})
        gates[grp] = {"G3_largest_feasible": grid_is_feasible(inf[-1]), "G3_adjacent_separation": sep,
                      "G4_row_group_control": rg,
                      "row_counts_equal": len({i["row_count"] for i in inf}) == 1}
    out = ROOT / "results-sup" / "T3"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"layout_audit_sup_{label}.json").write_text(json.dumps({"generated_utc": utcnow(), "tables": res,
                                                           "gates": gates}, indent=1, default=str))
    print(json.dumps(gates, indent=1, default=str))
    print("SELESAI", flush=True)


if __name__ == "__main__":
    main()

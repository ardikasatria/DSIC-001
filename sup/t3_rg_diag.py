"""SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE
sup/t3_rg_diag.py — diagnosis G4: rincian row group per berkas untuk tabel yang diberikan.
python sup/t3_rg_diag.py ais_pos_08 ais_pos_64 ...  -> results-sup/T3/rg_diag_<tabel>.csv
"""
import os, sys, csv, tempfile
from pathlib import Path
import boto3, pyarrow.parquet as pq
from botocore.client import Config
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sup.lib import ROOT, trino_conn
s3 = boto3.client("s3", endpoint_url=os.environ["MINIO_ENDPOINT_HOST"], aws_access_key_id=os.environ["MINIO_ROOT_USER"],
                  aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"], region_name="us-east-1",
                  config=Config(signature_version="s3v4"))
cur = trino_conn().cursor()
for t in sys.argv[1:]:
    cur.execute(f'SELECT file_path FROM "{t}$files"')
    out = ROOT / "results-sup" / "T3" / f"rg_diag_{t}.csv"
    with tempfile.TemporaryDirectory() as d, out.open("w", newline="") as f:
        w = csv.writer(f); w.writerow(["file", "file_bytes", "rg", "rows", "uncompressed_bytes", "compressed_bytes"])
        for (p,) in cur.fetchall():
            b, k = p[5:].split("/", 1); lp = Path(d) / "x.parquet"; s3.download_file(b, k, str(lp))
            md = pq.ParquetFile(lp).metadata
            for i in range(md.num_row_groups):
                rg = md.row_group(i)
                comp = sum(rg.column(j).total_compressed_size for j in range(rg.num_columns))
                w.writerow([k.split("/")[-1], lp.stat().st_size, i, rg.num_rows, rg.total_byte_size, comp])
    print("tulis", out)

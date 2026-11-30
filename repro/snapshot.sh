#!/usr/bin/env bash
# =============================================================================
# SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE
# repro/snapshot.sh — T2: mencatat lingkungan yang DIAMATI (bukan yang diinginkan).
# Turunan sup/t2_snapshot.sh di repo studi. Bedanya: nama proyek Docker dan folder keluaran
# datang dari repro.sh, dan metadata instance tidak dibaca (akun non-admin diblokir di VM).
# Pemakaian (oleh repro.sh):  PROYEK=.. KODE=.. DOCKER=.. bash repro/snapshot.sh <berkas keluaran>
# =============================================================================
set -uo pipefail
F=${1:?berkas keluaran}; D=${DOCKER:-docker}
bagian() { printf '\n### %s\n' "$1"; }
kontainer() { $D ps -q --filter "label=com.docker.compose.project=$PROYEK" --filter "label=com.docker.compose.service=$1"; }
T=$(kontainer trino); M=$(kontainer minio); K=$(kontainer iceberg-rest)
[ -n "$T" ] && [ -n "$M" ] && [ -n "$K" ] || { echo "stack belum lengkap" >&2; exit 1; }
{
  echo "# Snapshot lingkungan reproduksi DSIC-2604. Diambil $(date -u +%FT%TZ) oleh $(id -un)"
  echo "kode: $KODE"
  bagian "host"
  hostname; uname -a; grep -E '^(PRETTY_NAME|VERSION_ID)=' /etc/os-release
  lscpu | grep -E 'Model name|^CPU\(s\)|Thread|Core|Socket|L[123]'
  free -b; df -B1 . | tail -1; findmnt -no FSTYPE,SOURCE -T .
  cat /sys/devices/system/clocksource/clocksource0/current_clocksource
  grep -E '^instance_type=' /var/lib/dsic-lab/environment.txt 2>/dev/null
  bagian "docker"
  $D version --format 'server {{.Server.Version}} client {{.Client.Version}}'; $D compose version
  $D info --format 'cgroup={{.CgroupVersion}} driver={{.Driver}} storage={{.DockerRootDir}}'
  bagian "citra yang dipakai kontainer"
  for c in "$T" "$M" "$K"; do $D inspect -f '{{.Config.Image}}  id={{.Image}}' "$c"; done
  for i in "$IMG_CLIENT" "$IMG_SPARK"; do echo "$i  id=$($D image inspect -f '{{.Id}}' "$i")"; done
  echo "minio --version: $($D exec "$M" /usr/local/bin/minio --version | head -1)"
  echo "minio binary sha256: $($D exec "$M" cat /usr/local/share/minio-build/minio.sha256)"
  bagian "batas kontainer (diamati)"
  for c in "$T" "$M" "$K"; do
    $D inspect -f '{{index .Config.Labels "com.docker.compose.service"}} cpuset={{.HostConfig.CpusetCpus}} nanocpus={{.HostConfig.NanoCpus}} mem={{.HostConfig.Memory}} memswap={{.HostConfig.MemorySwap}}' "$c"
  done
  bagian "Trino efektif"
  $D exec "$T" sh -c 'echo nproc=$(nproc); java -version 2>&1 | head -1'
  # Citra Trino tidak punya pgrep; PID dicari dari /proc.
  $D exec "$T" sh -c 'for p in /proc/[0-9]*; do grep -q TrinoServer $p/cmdline 2>/dev/null && { jcmd ${p#/proc/} VM.flags | tr " " "\n" | grep -E "MaxHeapSize|InitialHeapSize|UseG1GC"; break; }; done'
  $D exec "$T" trino --output-format TSV --execute "SHOW SESSION LIKE 'task%'" 2>/dev/null
  $D exec "$T" trino --output-format TSV --execute "SELECT node_id, node_version, coordinator, state FROM system.runtime.nodes" 2>/dev/null
  bagian "Spark (citra layout)"
  $D run --rm --entrypoint sh "$IMG_SPARK" -c '/opt/spark/bin/spark-submit --version 2>&1 | grep -E "version [0-9]"; pip3 freeze 2>/dev/null | grep -i -E "boto3|pyarrow|pyyaml|requests"'
  bagian "klien"
  $D run --rm --entrypoint sh "$IMG_CLIENT" -c 'python --version; pip freeze'
} > "$F" 2>&1
echo "tulis $F"

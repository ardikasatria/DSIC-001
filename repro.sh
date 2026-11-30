#!/usr/bin/env bash
# =============================================================================
# SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE
# repro.sh — satu pintu untuk mereproduksi run acuan DSIC-2604 di VM (m7a)
#
# PEMAKAIAN (dari folder ini, di VM)
#   Ringan, dijalankan langsung:
#     bash repro.sh cek               periksa akses, mesin, kode, dan data (tidak mengubah apa pun)
#     bash repro.sh status            kemajuan per langkah
#     bash repro.sh kemas             bungkus hasil dan log menjadi satu .tar.gz untuk diunduh
#     bash repro.sh arsip [LANGKAH]   pindahkan (bukan hapus) hasil LANGKAH dan sesudahnya ke arsip/
#     bash repro.sh berhenti          matikan stack (data tetap ada)
#   Berat, WAJIB di bawah kunci VM:  dsic-run dsic-2604 -- bash repro.sh <perintah>
#     siapkan                         buat folder, .env, dan citra Docker
#     data [FOLDER]                   pakai dataset dari FOLDER, atau unduh dari Zenodo; cek SHA-256
#     verifikasi                      hitung ulang analisis dari log mentah acuan
#     semua [LANGKAH]                 T2 sampai XA-x6 (atau mulai dari LANGKAH)
#     x6b [LANGKAH]                   waktu tulis 30 ulangan (setelah `semua` selesai)
#     bandingkan                      bandingkan hasilmu dengan acuan/m7a, lalu buat gambarnya
#
# ASAL
#   Urutan langkah dan perintah diambil dari sup/m7a-seq.sh, sup/x6b-seq.sh, dan
#   sup/jalankan.sh di repo studi pembimbing (commit 09ab22c dan 597b858). Yang berubah:
#   jalur folder, akun tanpa sudo, kunci lewat dsic-run, dan penjaga agar hasil tidak tertumpuk.
#   Skrip Python pengukuran dan analisis tidak diubah.
#
# ATURAN
#   1. Satu langkah pada satu waktu; berhenti pada langkah pertama yang gagal.
#   2. Tidak ada pengulangan otomatis. Percobaan gagal diarsipkan, tidak dihapus.
#   3. Langkah menolak berjalan bila keluarannya sudah ada. runs.jsonl ditulis dengan cara
#      menambah baris, jadi run kedua akan bercampur dengan run pertama.
#   4. PAKSA=ya melewati penolakan `cek`. Pemakaiannya tercatat di log dan laporan banding.
# =============================================================================
set -uo pipefail

# -----------------------------------------------------------------------------
# LANGKAH 0 — Pengaturan
# -----------------------------------------------------------------------------
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
REPRO_ROOT=$PWD; export REPRO_ROOT
PROFIL=${PROFIL:-m7a}
PROFIL_F=profil/$PROFIL.env
DOCKER=${DOCKER:-docker}
PAKSA=${PAKSA:-tidak}
ORANG=$(id -un)
PROYEK="dsic2604repro-$(printf '%s' "$ORANG" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9_\n' '-')"
export IMG_MINIO=${IMG_MINIO:-dsic2604sup/minio:RELEASE.2025-04-22T22-12-26Z}
export IMG_CLIENT=${IMG_CLIENT:-dsic2604sup/client:py311}
export IMG_SPARK=${IMG_SPARK:-dsic2604sup/spark:3.5.6-sup}
KUNCI=${KUNCI:-/run/lock/dsic-run.lock}
H=results-sup            # hasil run ini (nama folder dipakai skrip di sup/)
L=log                    # log per langkah
SHA_POS=88998c43f7e152710c3b157cf47c8119cdef05554d2a6d32e980ce36101b5785
SHA_SPEC=58324a031088b312f4c2e80cb6cdbc3c979fa14ff3c2164f48635833b0e4ac44

[ -f "$PROFIL_F" ] || { echo "profil tidak ada: $PROFIL_F" >&2; exit 64; }
nilai() { sed -n "s/^$1=//p" "$PROFIL_F" | head -1; }
utc() { date -u +%FT%TZ; }
sha() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
DATASET_DIR=$(cat .dataset_dir 2>/dev/null || echo "$REPRO_ROOT/Dataset"); export DATASET_DIR
SUP_PROFILE="$(nilai SUP_PROFILE)|repro|oleh=$ORANG"

# Sidik kode: hash dari hash semua berkas kode. Ditulis ke setiap baris runs.jsonl
# (kolom study_commit), sehingga hasil dapat ditelusuri ke kode yang menghasilkannya.
kode_utuh() { sha -c MANIFEST-KODE.sha256 >/dev/null 2>&1; }
sidik_kode() {
  if kode_utuh; then echo "repro-$(sha MANIFEST-KODE.sha256 | cut -c1-12)"
  else echo "repro-DIUBAH-$(sed 's/^[0-9a-f]*  //' MANIFEST-KODE.sha256 | while read -r f; do sha "$f" 2>/dev/null; done | sha | cut -c1-12)"; fi
}

dc() { $DOCKER compose -p "$PROYEK" --env-file "$PROFIL_F" --env-file .env -f sup/docker/compose.yaml "$@"; }
catat() { mkdir -p $L; printf '%s\t%s\n' "$(utc)" "$*" | tee -a $L/status.tsv; }

# Kunci VM bersama. dsic-run membuka berkas kunci di deskriptor 9 dan anak prosesnya
# (skrip ini) mewarisinya. Jadi, bila deskriptor 9 menunjuk ke berkas kunci, kita berada di bawah dsic-run.
kunci_dipegang() {
  command -v dsic-run >/dev/null || return 0          # mesin tanpa dsic-run: tidak ada kunci bersama
  [ "$(readlink "/proc/$$/fd/9" 2>/dev/null)" = "$KUNCI" ]
}

# -----------------------------------------------------------------------------
# LANGKAH 1 — cek: hanya membaca. TOLAK = run tidak sah sebagai reproduksi.
# -----------------------------------------------------------------------------
cek() {
  local tolak=0
  ok()  { printf '  OK     %s\n' "$*"; }
  no()  { printf '  TOLAK  %s\n' "$*"; tolak=$((tolak + 1)); }
  echo "Pemeriksaan (akun $ORANG, profil $PROFIL, $(utc))"

  if kode_utuh; then ok "kode sama dengan paket: $(sidik_kode)"
  else no "ada berkas kode yang berubah atau hilang:"; sha -c MANIFEST-KODE.sha256 2>/dev/null | grep -v ': OK$' | sed 's/^/           /'; fi

  if $DOCKER info >/dev/null 2>&1; then
    ok "Docker dapat diakses ($($DOCKER version --format '{{.Server.Version}}'))"
    local lain
    lain=$($DOCKER ps --format '{{.Label "com.docker.compose.project"}} {{.Names}}' | awk -v p="$PROYEK" '$1 != p')
    if [ -z "$lain" ]; then ok "tidak ada kontainer lain yang hidup"
    else no "ada kontainer lain yang hidup (bisa mengganggu latensi); hubungi pembimbing:"; echo "$lain" | sed 's/^/           /'; fi
    local i
    for i in "$IMG_MINIO" "$IMG_CLIENT" "$IMG_SPARK"; do
      if $DOCKER image inspect "$i" >/dev/null 2>&1; then ok "citra $i"; else no "citra $i belum ada: jalankan 'bash repro.sh siapkan'"; fi
    done
    if $DOCKER image inspect "$IMG_MINIO" >/dev/null 2>&1; then
      local m; m=$($DOCKER run --rm --entrypoint cat "$IMG_MINIO" /usr/local/share/minio-build/minio.sha256 | cut -d' ' -f1)
      if [ "$m" = "$(nilai MINIO_SHA256)" ]; then ok "biner MinIO identik dengan run acuan"; else no "biner MinIO berbeda dari run acuan: $m"; fi
    fi
  else no "Docker tidak dapat diakses oleh akun $ORANG: minta pembimbing menambahkan akunmu ke grup docker, lalu masuk ulang"; fi

  if [ "$(uname -s)" = Linux ]; then
    local cpu; cpu=$(awk -F': ' '/model name/ {print $2; exit}' /proc/cpuinfo)
    case "$cpu" in *"$(nilai HW_CPU)"*) ok "CPU: $cpu" ;; *) no "CPU '$cpu' bukan '$(nilai HW_CPU)'" ;; esac
    if [ "$(nproc)" = "$(nilai HW_NPROC)" ]; then ok "jumlah inti: $(nproc)"; else no "jumlah inti $(nproc), seharusnya $(nilai HW_NPROC)"; fi
    local mnt; mnt=$(findmnt -n -o TARGET -T "$REPRO_ROOT")
    if [ "$mnt" = "$(nilai HW_MOUNT)" ]; then ok "folder berada di disk $mnt"; else no "folder berada di '$mnt', seharusnya di disk $(nilai HW_MOUNT) (disk yang sama dengan run acuan)"; fi
    local sisa; sisa=$(df -Pk "$REPRO_ROOT" | awk 'NR==2 {print int($4/1048576)}')
    if [ "$sisa" -ge 20 ]; then ok "sisa disk ${sisa} GiB"; else no "sisa disk ${sisa} GiB, minimal 20 GiB"; fi
    if command -v sar >/dev/null; then ok "sar tersedia"; else no "sar tidak tersedia (paket sysstat); minta pembimbing memasangnya"; fi
  else no "bukan Linux; jalur run hanya didukung di VM"; fi
  if command -v dsic-run >/dev/null; then
    if id -nG | tr ' ' '\n' | grep -qxE 'lab2604|dsic-admin'; then ok "anggota grup lab2604 atau dsic-admin"; else no "akun $ORANG bukan anggota grup lab2604"; fi
  fi

  if [ -f .env ]; then ok ".env ada"; else no ".env belum ada: jalankan 'bash repro.sh siapkan'"; fi
  if [ -f "$DATASET_DIR/Dataset_AIS_POS.parquet" ] && [ -f "$DATASET_DIR/Dataset_AIS_SPEC.parquet" ]; then
    if printf '%s  %s\n%s  %s\n' $SHA_POS "$DATASET_DIR/Dataset_AIS_POS.parquet" $SHA_SPEC "$DATASET_DIR/Dataset_AIS_SPEC.parquet" | sha -c - >/dev/null 2>&1
    then ok "dataset di $DATASET_DIR, SHA-256 cocok"; else no "SHA-256 dataset di $DATASET_DIR tidak cocok"; fi
  else no "dataset belum ada di $DATASET_DIR: jalankan 'bash repro.sh data'"; fi

  echo "Hasil: $tolak penolakan"
  [ "$tolak" -eq 0 ]
}

# -----------------------------------------------------------------------------
# LANGKAH 2 — siapkan: folder, rahasia lokal, dan citra
# -----------------------------------------------------------------------------
buat_folder() {
  # Dibuat lebih dulu oleh akunmu. Bila tidak, Docker membuatnya sebagai root
  # dan klien (yang berjalan sebagai akunmu) tidak bisa menulis ke sana.
  local d
  for d in T2 T3 T3b/desman-audit T4 T5 T6 T7 T8-shuffled T8-spec T8-anchors T8-q4 T9 X6; do mkdir -p "$H/$d"; done
  mkdir -p volumes/minio volumes/catalog volumes/ivy data/manifests $L
}

siapkan() {
  buat_folder
  # Proses Trino memakai UID lain. Tanpa izin baca untuk semua orang, katalog tidak terbaca dan
  # Trino gagal menyala. Berkas ini tidak memuat rahasia (kuncinya diambil dari variabel lingkungan).
  chmod a+rx infra/trino/catalog && chmod a+r infra/trino/catalog/iceberg.properties || return 1
  if [ ! -f .env ]; then
    # Kata sandi MinIO dibuat acak. MinIO ini hanya menerima koneksi dari VM (127.0.0.1).
    ( umask 077
      { echo "MINIO_ROOT_USER=dsic2604"
        echo "MINIO_ROOT_PASSWORD=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"
        echo "MINIO_BUCKET=dsic2604"
        echo "MINIO_ENDPOINT=http://minio:9000"
        echo "ICEBERG_WAREHOUSE=s3://dsic2604/warehouse"
        echo "ICEBERG_CATALOG_URI=http://iceberg-rest:8181"
        echo "TRINO_USER=dsic2604"; } > .env )
    echo ".env dibuat"
  fi
  # Citra yang sudah ada tidak dibangun ulang. Di VM, citra run acuan dipakai bersama.
  punya() { $DOCKER image inspect "$1" >/dev/null 2>&1; }
  punya "$IMG_MINIO"  || $DOCKER build -t "$IMG_MINIO" infra/minio || return 1
  punya "$IMG_CLIENT" || $DOCKER build -t "$IMG_CLIENT" -f sup/docker/client.Dockerfile sup/docker || return 1
  punya "$IMG_SPARK"  || $DOCKER build -t "$IMG_SPARK" -f sup/docker/spark.Dockerfile sup/docker || return 1
  dc pull trino iceberg-rest || return 1
  # Katalog REST berjalan sebagai UID 1000 dan harus bisa menulis SQLite. Percobaan pertama
  # run acuan (23 Nov, 14:43 UTC) gagal di sini karena foldernya bukan milik UID 1000.
  $DOCKER run --rm -v "$REPRO_ROOT/volumes/catalog:/c" --entrypoint chown "$IMG_CLIENT" -R 1000:1000 /c || return 1
  echo "siap. Berikutnya: bash repro.sh data"
}

# -----------------------------------------------------------------------------
# LANGKAH 3 — data: pakai salinan yang ada, atau unduh dari Zenodo
# -----------------------------------------------------------------------------
data() {
  if [ -n "${1:-}" ]; then
    DATASET_DIR=$(cd "$1" && pwd) || return 1
  else
    DATASET_DIR=$REPRO_ROOT/Dataset; mkdir -p "$DATASET_DIR"
    local f
    for f in Dataset_AIS_POS.parquet Dataset_AIS_SPEC.parquet; do
      [ -f "$DATASET_DIR/$f" ] && continue
      echo "mengunduh $f dari Zenodo 10.5281/zenodo.17491518"
      curl -fL --retry 3 -o "$DATASET_DIR/$f.tmp" "https://zenodo.org/api/records/17491518/files/$f/content" \
        && mv "$DATASET_DIR/$f.tmp" "$DATASET_DIR/$f" || return 1
    done
  fi
  printf '%s  %s\n%s  %s\n' $SHA_POS "$DATASET_DIR/Dataset_AIS_POS.parquet" $SHA_SPEC "$DATASET_DIR/Dataset_AIS_SPEC.parquet" | sha -c - || { echo "SHA-256 tidak cocok; jangan dipakai" >&2; return 1; }
  echo "$DATASET_DIR" > .dataset_dir
}

# -----------------------------------------------------------------------------
# LANGKAH 4 — pembungkus satu langkah: penjaga, log, sar, perintah, kode keluar
# -----------------------------------------------------------------------------
# Urutan semua langkah. Hasil sebuah langkah bergantung pada langkah sebelumnya, jadi
# mengulang satu langkah berarti mengulang semua langkah sesudahnya. Tanpa aturan ini,
# tabel baru (T3b) bisa bercampur dengan latensi lama (T7).
URUTAN="T2 T3b-final T3b-audit-v2 T3b-audit-desman T3b-rg-diag T5-calibrate-pos T5-calibrate-anchors
T5-calibrate-spec T8-q4-sample T4-explain T6-noise T6-report T7-main T8-shuffled T8-spec T8-anchors
T8-q4 T9-main T9-t8 X6-build XA-x6 X6b-build XA-x6b X6b-flags"

mulai_dari() {  # cetak LANGKAH dan semua langkah sesudahnya
  local id lihat=0
  for id in $URUTAN; do [ "$id" = "$1" ] && lihat=1; [ $lihat -eq 1 ] && echo "$id"; done
  return 0
}

# Berkas yang membuktikan sebuah langkah sudah pernah berjalan.
keluaran() {
  case "$1" in
    T2) echo T2/environment_snapshot.txt ;;            T3b-final) echo T3b/write_cost.csv ;;
    T3b-audit-v2) echo T3/layout_audit_sup_v2.json ;;  T3b-audit-desman) echo T3b/desman-audit/layout_manifest.csv ;;
    T3b-rg-diag) echo T3/rg_diag_ais_pos_08.csv ;;     T5-calibrate-pos) echo T5/bands_ais_pos.yaml ;;
    T5-calibrate-anchors) echo T5/bands_anchors.yaml ;; T5-calibrate-spec) echo T5/bands_ais_spec.yaml ;;
    T8-q4-sample) echo T8-q4/bands_q4.yaml ;;          T4-explain) echo T4/n_t_all.csv ;;
    T6-noise) echo T6/runs.jsonl ;;                    T6-report) echo T6/noise_floor.yaml ;;
    T7-main) echo T7/runs.jsonl ;;                     T8-shuffled|T8-spec|T8-anchors|T8-q4) echo "$1/runs.jsonl" ;;
    T9-main) echo T9/models.json ;;                    T9-t8) echo T9/t8_summary.json ;;
    X6-build) echo X6/write_cost.csv ;;                XA-x6) echo X6/x6_summary.json ;;
    X6b-build) echo X6b/write_cost.csv ;;              XA-x6b) echo X6b/x6_summary.json ;;
    X6b-flags) echo X6b/outlier_flags.csv ;;           *) echo "" ;;
  esac
}

# SEMUA berkas milik sebuah langkah, termasuk ringkasan turunannya. Dipakai `arsip`: bila
# ringkasan lama tertinggal, laporan banding bisa menampilkan angka dari run yang sudah diarsipkan.
milik() {
  case "$1" in
    T2) echo 'T2/*' ;;                                 T3b-final) echo 'T3b/write_cost.csv' ;;
    T3b-audit-v2) echo 'T3/layout_audit*' ;;           T3b-audit-desman) echo 'T3b/desman-audit/*' ;;
    T3b-rg-diag) echo 'T3/rg_diag*' ;;                 T5-calibrate-pos) echo 'T5/bands_ais_pos.yaml T5/g6' ;;
    T4-explain) echo 'T4/*' ;;                         T6-noise) echo 'T6/runs.jsonl T6/provenance*' ;;
    T7-main) echo 'T7/*' ;;                            T8-q4) echo 'T8-q4/runs.jsonl T8-q4/provenance*' ;;
    T8-shuffled|T8-spec|T8-anchors) echo "$1/*" ;;     T9-main) echo 'T9/[!t]*' ;;
    T9-t8) echo 'T9/t8_*' ;;                           XA-x6) echo 'X6/write_cost_summary.csv X6/x6_summary.json' ;;
    XA-x6b) echo 'X6b/write_cost_summary.csv X6b/x6_summary.json' ;;
    X6b-flags) echo 'X6b/outlier_flags.csv X6b/sensitivity*' ;;
    *) keluaran "$1" ;;                                # langkah dengan satu berkas keluaran
  esac
}

klien() {   # klien <RUN_ID> <skrip.py> [argumen...]
  local id=$1; shift
  # --user: berkas hasil menjadi milik akunmu. --cpuset-cpus: klien tidak memakai inti Trino.
  $DOCKER run --rm --network host --cpuset-cpus "$(nilai CLIENT_CPUSET)" \
    --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    -v "$REPRO_ROOT:/w" -w /w -e PYTHONPATH=/w --env-file .env \
    -e TRINO_HOST=127.0.0.1 -e TRINO_PORT=18080 -e MINIO_ENDPOINT_HOST=http://127.0.0.1:19000 \
    -e SUP_COMMIT="$KODE" -e SUP_PROFILE="$SUP_PROFILE" -e SUP_P_THREADS="$(nilai SUP_P_THREADS)" \
    -e RUN_ID="$id" "$IMG_CLIENT" python -u "$@"
}

percik() {  # percik <RUN_ID> <skrip.py> [argumen...] : di kontainer Spark
  local id=$1; shift
  dc exec -T -e SUP_COMMIT="$KODE" -e RUN_ID="$id" spark python3 -u "$@"
}

AWAL=""; aktif=0
aktifkan() { [ "$1" = "$AWAL" ] && aktif=1; [ $aktif -eq 1 ]; }

henti() { catat "BERHENTI: $*"; exit 1; }

langkah() {   # langkah <ID> <klien|percik|snapshot> [skrip] [argumen...]
  local id=$1 mode=$2 rc sar_pid=""; shift 2
  aktifkan "$id" || return 0
  local out; out=$(keluaran "$id")
  [ -e "$H/$out" ] && henti "$id: $H/$out sudah ada. Arsipkan dulu: bash repro.sh arsip $id"
  [ -e "$L/$id" ] && henti "$id: log percobaan sebelumnya masih ada. Arsipkan dulu: bash repro.sh arsip $id"
  mkdir -p "$L/$id"
  { echo "run_id=$id"; echo "oleh=$ORANG"; echo "mesin=$(hostname)"; echo "perintah=$mode $*"
    echo "kode=$KODE"; echo "profil=$SUP_PROFILE"; echo "paksa=$PAKSA"; echo "mulai_utc=$(utc)"
    echo "--- beban mesin"; uptime
    echo "--- kontainer hidup"; $DOCKER ps --format '{{.Names}} {{.Status}}'
  } > "$L/$id/sebelum.txt" 2>&1
  catat "$id mulai"
  # sar merekam pemakaian CPU tiap 5 detik, termasuk %steal (waktu CPU yang diambil hypervisor).
  # 9>&-: sar tidak ikut memegang deskriptor kunci dsic-run.
  if command -v sar >/dev/null; then LC_ALL=C sar -u 5 > "$L/$id/sar-u-5s.txt" 2>&1 9>&- & sar_pid=$!; fi
  case "$mode" in
    klien)    klien "$id" "$@"  > "$L/$id/stdout.txt" 2> "$L/$id/stderr.txt" 9>&-; rc=$? ;;
    percik)   percik "$id" "$@" > "$L/$id/stdout.txt" 2> "$L/$id/stderr.txt" 9>&-; rc=$? ;;
    snapshot) PROYEK=$PROYEK KODE=$KODE DOCKER=$DOCKER bash repro/snapshot.sh "$H/$out" > "$L/$id/stdout.txt" 2> "$L/$id/stderr.txt" 9>&-; rc=$? ;;
    *) rc=64 ;;
  esac
  [ -n "$sar_pid" ] && { kill "$sar_pid"; wait "$sar_pid"; } 2>/dev/null
  # Spark berjalan sebagai root di kontainernya; kembalikan kepemilikan hasilnya ke akunmu.
  [ "$mode" = percik ] && $DOCKER run --rm -v "$REPRO_ROOT/$H:/r" --entrypoint chown "$IMG_CLIENT" -R "$(id -u):$(id -g)" /r
  echo "selesai_utc=$(utc)" >> "$L/$id/sebelum.txt"; echo "$rc" > "$L/$id/exit_code"
  catat "$id rc=$rc"
  [ $rc -eq 0 ] || henti "$id gagal (rc=$rc). Baca $L/$id/stderr.txt"
  [ -e "$H/$out" ] || henti "$id: rc=0, tetapi $H/$out tidak terbentuk"
}

# -----------------------------------------------------------------------------
# LANGKAH 5 — stack
# -----------------------------------------------------------------------------
sehat() {
  local i
  for i in $(seq 1 90); do
    [ "$($DOCKER inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$(dc ps -q "$1")" 2>/dev/null)" = healthy ] && return 0
    sleep "${JEDA:-5}"
  done
  henti "$1 tidak sehat"
}
rest_siap() {
  local i
  for i in $(seq 1 60); do curl -sf http://127.0.0.1:18181/v1/config >/dev/null && return 0; sleep "${JEDA:-2}"; done
  henti "katalog REST tidak siap (periksa pemilik volumes/catalog, lalu jalankan 'siapkan' lagi)"
}
dasar_on()  { dc up -d minio minio-init iceberg-rest >> $L/compose.log 2>&1 || henti "stack dasar gagal menyala (lihat $L/compose.log)"; sehat minio; rest_siap; }
trino_on()  { dc up -d trino >> $L/compose.log 2>&1 || henti "Trino gagal menyala (lihat $L/compose.log)"; sehat trino; }
spark_on()  { dc stop trino >> $L/compose.log 2>&1; dc --profile layout up -d spark >> $L/compose.log 2>&1 || henti "Spark gagal menyala (lihat $L/compose.log)"; sleep "${JEDA:-5}"; }
spark_off() { dc --profile layout stop spark >> $L/compose.log 2>&1; }

# Dijalankan setiap kali rangkaian berakhir, sukses atau gagal: simpan log kontainer,
# lalu matikan stack supaya tidak membebani penelitian lain di VM.
tutup() {
  local rc=$?
  trap - EXIT
  # --since: hanya log rangkaian ini. gzip: katalog REST mencetak jejak galat panjang setiap kali Trino
  # menanyakan view yang tidak ada (NoSuchViewException, tidak berbahaya). Pada uji coba
  # 2026-11-30, log tanpa kompresi mencapai 84 MB per rangkaian.
  dc --profile layout logs --no-color --timestamps --since "$MULAI_UTC" 2>&1 9>&- | gzip > "$L/kontainer-$(date -u +%Y%m%dT%H%M%SZ).log.gz" 9>&-
  catat_timer akhir
  dc --profile layout stop >> $L/compose.log 2>&1 9>&-
  catat "stack dimatikan (kode keluar rangkaian $rc)"
  exit $rc
}

# Jadwal timer sistem di awal dan akhir rangkaian. Timer (mis. sinkronisasi S3 penelitian lain)
# tidak mengikuti dsic-run. Kolom LAST pada berkas "akhir" menunjukkan kapan timer terakhir berjalan.
catat_timer() {
  command -v systemctl >/dev/null || return 0
  { echo "dicatat_utc=$(utc)"; LC_ALL=C systemctl list-timers --all --no-pager; } > "$L/timer-$(date -u +%Y%m%dT%H%M%SZ)-$1.txt" 2>&1 9>&-
}

mulai_rangkaian() {   # mulai_rangkaian <nama> <langkah awal bawaan> [LANGKAH]
  AWAL=${3:-$2}
  local milik=semua
  case "$AWAL" in X6b-*|XA-x6b) milik=x6b ;; esac
  [ -n "$(keluaran "$AWAL")" ] && [ "$milik" = "$1" ] \
    || { echo "langkah '$AWAL' tidak ada di rangkaian '$1'" >&2; exit 64; }
  local id lama=""
  for id in $(mulai_dari "$AWAL"); do
    if [ -e "$H/$(keluaran "$id")" ] || [ -e "$L/$id" ]; then lama="$lama $id"; fi
  done
  [ -z "$lama" ] || { echo "Ditolak: masih ada hasil atau log lama untuk:$lama" >&2
                      echo "Arsipkan dulu (dipindahkan, tidak dihapus): bash repro.sh arsip $AWAL" >&2; exit 73; }
  mkdir -p $L
  KODE=$(sidik_kode)
  if cek > $L/cek-terakhir.txt 2>&1; then :
  elif [ "$PAKSA" = ya ]; then catat "PAKSA=ya: pemeriksaan berikut DILEWATI"; grep -E '^  TOLAK|^           ' $L/cek-terakhir.txt | tee -a $L/paksa.txt
  else cat $L/cek-terakhir.txt; exit 78; fi
  buat_folder
  MULAI_UTC=$(utc); catat_timer awal
  { echo "rangkaian=$1 mulai_dari=$AWAL"; echo "oleh=$ORANG"; echo "mesin=$(hostname)"; echo "kode=$KODE"
    echo "profil=$SUP_PROFILE"; echo "paksa=$PAKSA"; echo "mulai_utc=$(utc)"; echo; } >> $L/identitas.txt
  catat "=== $1 dari $AWAL; oleh $ORANG; kode $KODE"
  trap tutup EXIT
  trap 'exit 130' INT TERM HUP
}

# -----------------------------------------------------------------------------
# LANGKAH 6 — rangkaian utama. Urutannya sama dengan run acuan (DL-30 butir 7).
# -----------------------------------------------------------------------------
semua() {
  mulai_rangkaian semua T2 "${1:-}"
  dasar_on; trino_on

  langkah T2 snapshot

  # T3b: 12 pembangunan tabel utama (3 x 4 ukuran), 3 tabel acak, 4 tabel AIS_SPEC
  if [ "$AWAL" = T2 ] || [ "$AWAL" = T3b-final ]; then
    spark_on; langkah T3b-final percik sup/t3b_layouts_fixed.py final 6; spark_off; trino_on
  fi

  # Gerbang G3/G4. Audit mahasiswa keluar dengan kode bukan 0 bila gerbang gagal -> rangkaian berhenti.
  langkah T3b-audit-v2 klien sup/t3_audit.py v2
  audit_desman
  langkah T3b-rg-diag klien sup/t3_rg_diag.py ais_pos_08 ais_pos_16 ais_pos_32 ais_pos_64

  # T5: kalibrasi jendela, lalu gerbang "jendela harus sama dengan acuan"
  langkah T5-calibrate-pos klien sup/t5_calibrate.py pos
  langkah T5-calibrate-anchors klien sup/t5_calibrate.py anchors
  langkah T5-calibrate-spec klien sup/t5_calibrate.py spec
  if [ $aktif -eq 1 ]; then
    klien gerbang-T5 repro/bandingkan.py --hanya-jendela $H acuan/m7a/results > $L/gerbang-T5.txt 2>&1 9>&- \
      || { cat $L/gerbang-T5.txt; henti "jendela T5 berbeda dari acuan (lihat $L/gerbang-T5.txt)"; }
    catat "gerbang T5: jendela SAMA dengan acuan"
  fi

  langkah T8-q4-sample klien sup/t8_q4_sample.py
  langkah T4-explain klien sup/t4_explain.py
  langkah T6-noise klien sup/bench.py sup/plans/T6-noise.yaml
  langkah T6-report klien sup/t6_report.py             # tau dibekukan SEBELUM T7
  langkah T7-main klien sup/bench.py sup/plans/T7-main.yaml
  langkah T8-shuffled klien sup/bench.py sup/plans/T8-shuffled.yaml
  langkah T8-spec klien sup/bench.py sup/plans/T8-spec.yaml
  langkah T8-anchors klien sup/bench.py sup/plans/T8-anchors.yaml
  langkah T8-q4 klien sup/bench.py sup/plans/T8-q4.yaml
  langkah T9-main klien sup/t9_analysis.py main
  langkah T9-t8 klien sup/t9_analysis.py t8

  # X6: waktu tulis 10 ulangan (Trino mati)
  if [ $aktif -eq 1 ] || [ "$AWAL" = X6-build ]; then
    spark_on; langkah X6-build percik sup/t3b_layouts_fixed.py wc 6; spark_off; trino_on
  fi
  langkah XA-x6 klien sup/xa_analysis.py x6
  catat "SELESAI semua"
}

# Audit gerbang milik mahasiswa (scripts/audit_layouts.py). Skrip itu selalu menulis ke
# data/manifests/, jadi keluarannya disalin ke folder hasil setelah skrip selesai.
audit_desman() {
  aktifkan T3b-audit-desman || return 0
  local tujuan=$H/T3b/desman-audit
  [ -e "$tujuan/layout_manifest.csv" ] && henti "T3b-audit-desman: keluaran sudah ada. Arsipkan dulu: bash repro.sh arsip T3b-audit-desman"
  rm -f data/manifests/layout_manifest.csv data/manifests/gate_g2g3g4_audit_report.json   # salinan kerja saja
  langkah T3b-audit-desman klien repro/audit_desman.py "$tujuan"
}

# X6b: waktu tulis 30 ulangan (DL-31). Dijalankan setelah `semua`, karena N* memakai hasil T9.
x6b() {
  mulai_rangkaian x6b X6b-build "${1:-}"
  [ -e $H/T9/h5_regret_nstar.csv ] || henti "T9 belum ada; jalankan 'semua' dulu"
  mkdir -p $H/X6b
  dasar_on
  if [ "$AWAL" = X6b-build ]; then
    spark_on; langkah X6b-build percik sup/t3b_layouts_fixed.py wcb 6 30; spark_off
  fi
  langkah XA-x6b klien sup/xa_analysis.py x6 X6b
  langkah X6b-flags klien sup/x6b_flags.py $H
  catat "SELESAI x6b"
}

# -----------------------------------------------------------------------------
# LANGKAH 7 — sesudah run
# -----------------------------------------------------------------------------
bandingkan() {
  mkdir -p banding; KODE=$(sidik_kode)
  klien banding repro/bandingkan.py $H acuan/m7a/results --log $L --keluaran banding; local rc=$?
  [ $rc -ne 2 ] && klien gambar repro/gambar.py $H banding/gambar
  return $rc       # 0 = tingkat A sama semua, 1 = ada yang beda, 2 = hasil belum lengkap
}

verifikasi() { KODE=$(sidik_kode); klien verifikasi repro/verifikasi_analisis.py; }

status() {
  [ -f $L/status.tsv ] && cat $L/status.tsv || echo "belum ada run"
  command -v dsic-run >/dev/null && { echo "--- kunci VM"; dsic-run --status; }
  return 0
}

arsip() {   # arsip [LANGKAH] : LANGKAH dan semua langkah sesudahnya; tanpa argumen = semuanya
  local t id pola f; t=arsip/$(date -u +%Y%m%dT%H%M%SZ)
  [ -e "$t" ] && { echo "$t sudah ada; coba lagi sebentar" >&2; return 73; }
  if [ -z "${1:-}" ]; then
    mkdir -p "$t"
    for id in $H $L banding; do [ -e "$id" ] && mv "$id" "$t/"; done
  else
    [ -n "$(keluaran "$1")" ] || { echo "langkah tidak dikenal: $1" >&2; return 64; }
    mkdir -p "$t/$L"
    for id in $(mulai_dari "$1"); do
      for pola in $(set -f; milik "$id"); do           # set -f: pola tidak dibuka di folder ini
        for f in "$H"/$pola; do
          [ -e "$f" ] && { mkdir -p "$t/$(dirname "$f")"; mv "$f" "$t/$f"; }
        done
      done
      [ -e "$L/$id" ] && mv "$L/$id" "$t/$L/"
    done
    [ -e banding ] && mv banding "$t/"          # laporan banding lama sudah tidak berlaku
    catat "ARSIP dari $1 -> $t"
  fi
  echo "dipindahkan ke $t"
}

kemas() {
  [ -d $L ] || { echo "belum ada log" >&2; return 1; }
  [ -f banding/laporan-banding.md ] || echo "PERINGATAN: laporan banding belum ada; jalankan 'bandingkan' bila run sudah selesai" >&2
  # Pengaman: kata sandi MinIO tidak boleh ikut terbawa.
  local pw; pw=$(sed -n 's/^MINIO_ROOT_PASSWORD=//p' .env 2>/dev/null)
  local isi="" x
  for x in $H $L banding arsip docs/LEMBAR-KERJA.md; do [ -e "$x" ] && isi="$isi $x"; done
  # shellcheck disable=SC2086
  if [ -n "$pw" ] && grep -rqF "$pw" $isi; then echo "BERHENTI: kata sandi MinIO ditemukan di log; hubungi pembimbing" >&2; grep -rlF "$pw" $isi >&2; return 1; fi
  mkdir -p paket
  local n; n=log-repro-2604-$ORANG-$(date -u +%Y%m%dT%H%M%SZ)
  # shellcheck disable=SC2086
  find $isi -type f -print | LC_ALL=C sort | while IFS= read -r f; do sha "$f"; done > "paket/$n.SHA256SUMS"
  # shellcheck disable=SC2086
  tar -czf "paket/$n.tar.gz" MANIFEST-KODE.sha256 "$PROFIL_F" $isi -C paket "$n.SHA256SUMS" || return 1
  ( cd paket && sha "$n.tar.gz" | tee "$n.tar.gz.sha256" )
  echo "paket: $REPRO_ROOT/paket/$n.tar.gz"
}

berhenti() { dc --profile layout stop; }

wajib_kunci() {
  kunci_dipegang || { echo "VM ini dipakai bersama. Jalankan: dsic-run dsic-2604 -- bash repro.sh $1" >&2; exit 75; }
}

bantuan() { sed -n '/^# PEMAKAIAN/,/^# ASAL/p' "$0" | sed '$d; s/^# \{0,1\}//'; }

case "${1:-bantuan}" in
  cek|status|kemas|berhenti) "$1" ;;
  arsip) arsip "${2:-}" ;;
  siapkan|bandingkan|verifikasi) wajib_kunci "$1"; "$1" ;;
  data|semua|x6b) wajib_kunci "$1"; "$1" "${2:-}" ;;
  bantuan|-h|--help) bantuan ;;
  *) echo "perintah tidak dikenal: $1" >&2; bantuan >&2; exit 64 ;;
esac

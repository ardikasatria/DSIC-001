# =============================================================================
# SUPERVISOR PROPOSED SOLUTION — NOT STUDENT EVIDENCE
# infra/minio/Dockerfile — disalin dari dsic-lab-stack (images/minio/Dockerfile);
#   nilai ARG diisi dari versions.env stack itu, jadi `docker build` tidak perlu --build-arg.
#
# TUJUAN
#   Membangun MinIO dari kode sumber pada tag rilis yang dikunci, karena image
#   dan biner resminya tidak lagi tersedia (diperiksa 2026-11-21).
#
# KONSEP multi-stage build
#   Tahap "build" berisi kompiler Go (besar). Tahap akhir hanya menyalin SATU
#   berkas hasil kompilasi ke image kecil. Kompiler tidak ikut ke image akhir.
#
# BATAS
#   Biner ini BUKAN biner resmi MinIO; ia hasil kompilasi lab dari sumber yang
#   sama. Byte-nya belum tentu identik dengan rilis resmi. Yang dapat
#   dinyatakan: commit sumber, versi kompiler, dan SHA-256 biner yang dihasilkan.
# =============================================================================

# LANGKAH 1 — Tahap build. ARG sebelum FROM boleh dipakai di baris FROM.
ARG MINIO_BUILD_IMAGE=golang:1.24-bookworm@sha256:1a6d4452c65dea36aac2e2d606b01b4a029ec90cc1ae53890540ce6173ea77ac
ARG MINIO_RUNTIME_IMAGE=alpine:3.20@sha256:d9e853e87e55526f6b2917df91a2115c36dd7c696a35be12163d44e6e2a4b6bc
FROM ${MINIO_BUILD_IMAGE} AS build

# ARG harus dideklarasikan ulang setelah FROM agar terlihat di tahap ini.
ARG MINIO_SOURCE_REPO=https://github.com/minio/minio
ARG MINIO_RELEASE_TAG=RELEASE.2025-04-22T22-12-26Z
ARG MINIO_RELEASE_TIME=2025-04-22T22:12:26Z
ARG MINIO_SOURCE_COMMIT=0d7408fc9969caf07de6a8c3a84f9fbb10a6739e

# LANGKAH 2 — Ambil sumber pada tag itu saja (--depth 1 = tanpa riwayat).
RUN git clone --depth 1 --branch "${MINIO_RELEASE_TAG}" "${MINIO_SOURCE_REPO}" /src
WORKDIR /src

# LANGKAH 3 — Pengaman asal-usul: commit yang terambil HARUS sama dengan yang
# dikunci. Bila tag dipindahkan ke commit lain, build berhenti di sini.
RUN test "$(git rev-parse HEAD)" = "${MINIO_SOURCE_COMMIT}" \
    || { echo "COMMIT TIDAK COCOK: $(git rev-parse HEAD) != ${MINIO_SOURCE_COMMIT}" >&2; exit 1; }

# LANGKAH 4 — Kompilasi, mengikuti Makefile MinIO sendiri (target `build`):
#   CGO_ENABLED=0  -> biner statis, tidak bergantung pustaka C di image akhir
#   -trimpath      -> jalur direktori build tidak ikut tertanam di biner
#   gen-ldflags.go -> menanam nomor versi; MINIO_RELEASE=RELEASE dan waktu rilis
#                     membuat `minio --version` melaporkan tag rilis yang benar.
# GOTOOLCHAIN=local: pakai kompiler di image ini, jangan mengunduh versi lain.
ENV CGO_ENABLED=0 GOTOOLCHAIN=local
RUN MINIO_RELEASE=RELEASE go build -tags kqueue -trimpath \
      -ldflags "$(MINIO_RELEASE=RELEASE go run buildscripts/gen-ldflags.go "${MINIO_RELEASE_TIME}")" \
      -o /out/minio . \
 && sha256sum /out/minio | tee /out/minio.sha256 \
 && go version | tee /out/go.version

# LANGKAH 5 — Image akhir: Alpine (punya `wget` untuk healthcheck) + biner.
FROM ${MINIO_RUNTIME_IMAGE}
COPY --from=build /out/minio /usr/local/bin/minio
COPY --from=build /out/minio.sha256 /out/go.version /usr/local/share/minio-build/
EXPOSE 9000 9001
ENTRYPOINT ["/usr/local/bin/minio"]

# MinIO server + mc build từ mã nguồn.
# Bản cộng đồng chỉ còn phát hành dạng mã nguồn: image minio/minio, minio/mc đã bị gỡ khỏi Docker Hub và quay.io,
# file nhị phân cũ trên dl.min.io trả 410, hai repo GitHub đã archive. Một image dùng chung cho hai service compose:
# `minio` (server) và `minio-init` (mc tạo bucket).
FROM golang:1.22-alpine AS build
RUN apk add --no-cache git
ENV CGO_ENABLED=0 GOFLAGS=-trimpath
# Tag phát hành + commit tương ứng: build dừng nếu tag bị trỏ sang commit khác.
ARG MINIO_RELEASE=RELEASE.2024-10-13T13-34-11Z
ARG MINIO_COMMIT=d10bb7e1b667c2df72c394ef1fa52ab4a6802d0f
ARG MC_RELEASE=RELEASE.2024-10-08T09-37-26Z
ARG MC_COMMIT=cf128de2cf42e763e7bd30c6df8b749fa94e0c10
WORKDIR /src
# Cờ build giống `make build` của từng repo (gen-ldflags.go ghi phiên bản/commit lấy từ git).
RUN git clone --quiet --depth 1 --branch "$MINIO_RELEASE" https://github.com/minio/minio.git minio \
 && cd minio && test "$(git rev-parse HEAD)" = "$MINIO_COMMIT" \
 && go build -tags kqueue -ldflags "$(go run buildscripts/gen-ldflags.go)" -o /out/minio .
RUN git clone --quiet --depth 1 --branch "$MC_RELEASE" https://github.com/minio/mc.git mc \
 && cd mc && test "$(git rev-parse HEAD)" = "$MC_COMMIT" \
 && go build -ldflags "$(go run buildscripts/gen-ldflags.go)" -o /out/mc .

FROM alpine:3.20
RUN apk add --no-cache ca-certificates
COPY --from=build /out/minio /out/mc /usr/bin/
# Như image gốc: mc lưu cấu hình (alias `local` mặc định mà healthcheck dùng) trong /tmp.
ENV MC_CONFIG_DIR=/tmp/.mc
EXPOSE 9000 9001
VOLUME ["/data"]
# Entrypoint của image gốc tự thêm `minio` phía trước, nên `command: server /data ...` trong compose vẫn chạy.
ENTRYPOINT ["minio"]
CMD ["server", "/data"]

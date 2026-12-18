#!/bin/sh
# 从专用实例做逻辑备份。照片为追加写入，先建立数据库快照再归档照片。
set -eu
cd "$(dirname "$0")/.."
umask 077
out="${1:-./backups}/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$(dirname "$out")"
mkdir "$out"
docker compose exec -T db sh -ec 'export MYSQL_PWD="$MYSQL_PASSWORD"; exec mysqldump --host=127.0.0.1 --user="$MYSQL_USER" --default-character-set=utf8mb4 --single-transaction --quick --set-gtid-purged=OFF --no-tablespaces --ignore-table=fleet_web.sessions "$MYSQL_DATABASE"' > "$out/fleet.sql"
test -s "$out/fleet.sql"
tar -C data/files -czf "$out/photos.tar.gz" photos
(cd "$out" && sha256sum fleet.sql photos.tar.gz > SHA256SUMS && sha256sum -c SHA256SUMS)
printf '备份写入 %s，请加密并异机保存。\n' "$out"

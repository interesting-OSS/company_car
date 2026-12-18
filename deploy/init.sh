#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -e .env ] || [ -e data/mysql ] || [ -e data/files/photos ]; then echo '已有配置或数据，不做覆盖。'; exit 1; fi
printf '请输入正式域名（如 fleet.example.com，不含协议或路径） > '
read -r host
case "$host" in ''|*[!a-z0-9.-]*|*.example.com) echo '请使用实际域名和小写字母'; exit 1;; esac
umask 077
db_password=$(openssl rand -hex 32)
root_password=$(openssl rand -hex 32)
[ "${#db_password}" -eq 64 ] && [ "${#root_password}" -eq 64 ] || exit 1
set -C
{
  printf 'PUBLIC_ORIGIN=https://%s\n' "$host"
  printf 'DB_PASSWORD=%s\n' "$db_password"
  printf 'MYSQL_ROOT_PASSWORD=%s\n' "$root_password"
} > .env
install -d -m 700 -o 10001 -g 10001 data/files
echo '初始化完成。请妥善保管 .env。'

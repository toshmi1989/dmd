#!/bin/sh
# Резервная копия базы Платформы: sh tools/backup.sh [каталог]. Запускать на сервере рядом с docker-compose.yml, из cron раз в сутки.
# Копия — сжатый дамп PostgreSQL; хранить не рядом с сервером. Восстановление: см. docs/07-deploy.md.
set -eu
DIR="${1:-./backups}"; PROJECT="${COMPOSE_PROJECT_NAME:-dmd-prod}"
mkdir -p "$DIR"
FILE="$DIR/dmd-$(date +%Y%m%d-%H%M%S).sql.gz"
docker compose -p "$PROJECT" exec -T db pg_dump -U dmd dmd | gzip > "$FILE"
echo "Готово: $FILE"
# Храним 30 последних копий.
ls -1t "$DIR"/dmd-*.sql.gz | tail -n +31 | xargs -r rm --

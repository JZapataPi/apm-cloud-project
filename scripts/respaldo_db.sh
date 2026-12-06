#!/usr/bin/env bash
# Respaldo de la base de datos del MES/ERP (contenedor db) hacia Huawei Cloud OBS.
#
# Uso en la ECS, desde la raíz del repo:
#     ./scripts/respaldo_db.sh
# Programado cada 5 minutos con cron (crontab -e):
#     */5 * * * * cd /home/<usuario>/apm-cloud-project && ./scripts/respaldo_db.sh >> respaldos/respaldo.log 2>&1
#
# Variables opcionales (se pueden poner en .env):
#     RESPALDO_OBS_BUCKET   obs://<bucket>/cremia-db   (si falta, solo se guarda en la ECS)
#     RESPALDO_DIAS_LOCAL   días que se conservan en la ECS (por defecto 7)
#
# Requiere obsutil configurado (obsutil config -i <AK> -k <SK> -e <endpoint>) para subir a OBS.
# Restaurar:
#     gunzip -c respaldos/cremia-AAAAMMDD-HHMM.sql.gz | docker compose exec -T postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ -f .env ]]; then
  set -a; source .env; set +a
fi
POSTGRES_DB="${POSTGRES_DB:-apm}"
POSTGRES_USER="${POSTGRES_USER:-apm}"
DIAS="${RESPALDO_DIAS_LOCAL:-7}"

mkdir -p respaldos
archivo="respaldos/cremia-$(date +%Y%m%d-%H%M).sql.gz"

# --clean --if-exists: el archivo restaura sobre una base existente sin errores de duplicados.
docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner \
  | gzip -9 > "$archivo.tmp"
mv "$archivo.tmp" "$archivo"
echo "$(date -Iseconds) respaldo local: $archivo ($(du -h "$archivo" | cut -f1))"

if [[ -n "${RESPALDO_OBS_BUCKET:-}" ]]; then
  obsutil cp "$archivo" "${RESPALDO_OBS_BUCKET%/}/" > /dev/null
  echo "$(date -Iseconds) copiado a ${RESPALDO_OBS_BUCKET%/}/$(basename "$archivo")"
fi

find respaldos -name 'cremia-*.sql.gz' -mtime +"$DIAS" -delete

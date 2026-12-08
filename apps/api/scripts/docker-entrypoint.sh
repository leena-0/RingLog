#!/bin/sh
# API 컨테이너 시작: DB 마이그레이션을 최신으로 올린 뒤 받은 명령(uvicorn, 스케줄러 등)을 실행한다.
# 같은 이미지로 스케줄러를 띄울 때는 SKIP_MIGRATIONS=1로 API 쪽에서만 마이그레이션한다.
set -eu
if [ "${SKIP_MIGRATIONS:-0}" != "1" ]; then
  alembic upgrade head
fi
exec "$@"

#!/bin/sh
# cron에서 리포트 정기 작업(생성 → 우체통 → Slack DM)을 한 번 실행한다.
# API·봇과 같은 체크아웃의 apps/api에서, 같은 .env(DATABASE_URL, SLACK_BOT_TOKEN)로 돈다.
# 겹친 실행은 scheduler가 DB 옆 잠금 파일로 건너뛴다. 실패가 있으면 종료 코드 1.
#
# crontab -e 예시 (10분마다. 시각 판단은 설정 timezone(기본 Asia/Seoul) 기준이라 서버 시간대와 무관):
#   */10 * * * * /path/to/Ringtopia/apps/api/scripts/report-cron.sh >> /path/to/ringlog-report.log 2>&1
set -eu
cd "$(dirname "$0")/.."
# macOS Homebrew의 Pango(WeasyPrint)는 기본 라이브러리 경로 밖에 있다. (brew install pango)
for dir in /opt/homebrew/lib /usr/local/lib; do
  if [ "$(uname)" = Darwin ] && [ -e "$dir/libpango-1.0.dylib" ]; then
    export DYLD_FALLBACK_LIBRARY_PATH="$dir${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
    break
  fi
done
if [ -x .venv/bin/python ]; then
  PYTHON=.venv/bin/python  # uv sync로 만든 가상환경. cron PATH에 uv가 없어도 된다
else
  PYTHON=python
fi
exec "$PYTHON" -m app.reports.scheduler --once "$@"

# syntax=docker/dockerfile:1
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
# 리포트 PDF(WeasyPrint)용 Pango와 한글 폰트(나눔고딕)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-nanum \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
# SQLite DB와 리포트 잠금 파일은 /data에 둔다. 운영에서는 이 경로에 볼륨을 붙인다.
# (컨테이너를 새로 만들어도 데이터가 남고, ringlog 사용자가 쓸 수 있는 곳이어야 한다)
RUN useradd -r ringlog \
    && mkdir -p /data \
    && chown ringlog:ringlog /data \
    && chmod +x /usr/local/bin/docker-entrypoint.sh
ENV DATABASE_URL=sqlite:////data/ringlog.db
VOLUME /data
USER ringlog
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"
ENTRYPOINT ["docker-entrypoint.sh"]
# 리버스 프록시 뒤에서 https·클라이언트 주소를 X-Forwarded-* 헤더로 받는다.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

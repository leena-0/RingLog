# syntax=docker/dockerfile:1
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
# 리포트 PDF(WeasyPrint)용 Pango와 한글 폰트(나눔고딕)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-nanum ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
# LLM_PROVIDER=claude_code일 때 쓰는 Claude Code CLI (app/services/llm.py ClaudeCodeLLM).
# 설치 스크립트가 받은 실행 파일 하나를 /usr/local/bin에 복사한다. 자동 업데이트는 끈다.
ARG CLAUDE_CODE_VERSION=stable
RUN curl -fsSL https://claude.ai/install.sh | bash -s "$CLAUDE_CODE_VERSION" \
    && cp -L /root/.local/bin/claude /usr/local/bin/claude \
    && rm -rf /root/.local/share/claude /root/.local/bin/claude /root/.claude \
    && claude --version
ENV DISABLE_AUTOUPDATER=1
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
# 홈 폴더: Claude Code가 설정 파일(~/.claude)을 쓴다
RUN useradd -r -m ringlog \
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

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# apps/api. 어느 폴더에서 실행해도 .env와 SQLite 파일을 여기서 찾는다.
API_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=API_DIR / ".env", extra="ignore")

    app_name: str = "RingLog API"
    environment: str = "local"
    cors_origins: list[str] = ["http://localhost:3000"]
    database_url: str = "sqlite:///./ringlog.db"
    timezone: str = "Asia/Seoul"  # 작업일 날짜를 정하는 기준 시간대

    # 로그인 세션 쿠키. 운영에서는 꼭 바꾼다.
    session_secret: str = "dev-only-change-me"
    session_cookie: str = "ringlog_session"
    session_days: int = 14
    # 시연용 로그인: 사용자를 골라 바로 로그인한다. Slack 로그인 전까지만 켠다. (운영에서는 끈다)
    dev_login: bool = False

    # Slack (Socket Mode)
    slack_bot_token: str = ""  # xoxb-...
    slack_app_token: str = ""  # xapp-...
    slack_journal_channel_id: str = ""  # 업무일지 채널 ID (C...)

    # 항목 분류·목표 추천 LLM (로컬 Ollama)
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:8b"
    llm_timeout: float = 120
    # 막힌 일 도우미: 동료 해결 경험 검색용 임베딩. `ollama pull bge-m3` 후 사용
    embed_model: str = "bge-m3"
    # 막힌 일과 해결 경험의 유사도(코사인)가 이 값 미만이면 보여 주지 않는다. 실제 일지로 조정한다.
    solution_min_similarity: float = 0.55
    # 확신도가 이 값 이상이면 연결 확정, pending 이상이면 우체통 확인 대상, 그 아래는 버린다.
    link_confirm_threshold: float = 0.8
    link_pending_threshold: float = 0.5

    # Langfuse (LLM 호출 추적). 키가 비어 있으면 추적하지 않는다.
    langfuse_public_key: str = ""  # pk-lf-...
    langfuse_secret_key: str = ""  # sk-lf-...
    langfuse_base_url: str = "https://cloud.langfuse.com"

    @field_validator("database_url")
    @classmethod
    def _anchor_sqlite_path(cls, url: str) -> str:
        """sqlite:///./ringlog.db 같은 상대 경로를 apps/api 기준 절대 경로로 바꾼다."""
        prefix = "sqlite:///"
        path = url.removeprefix(prefix)
        if url.startswith(prefix) and path != ":memory:" and not Path(path).is_absolute():
            return f"{prefix}{(API_DIR / path).resolve()}"
        return url


settings = Settings()

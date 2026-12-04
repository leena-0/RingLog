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

    # Slack (Socket Mode)
    slack_bot_token: str = ""  # xoxb-...
    slack_app_token: str = ""  # xapp-...
    slack_journal_channel_id: str = ""  # 업무일지 채널 ID (C...)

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

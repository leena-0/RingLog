from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "RingLog API"
    environment: str = "local"
    cors_origins: list[str] = ["http://localhost:3000"]
    database_url: str = "sqlite:///./ringlog.db"
    timezone: str = "Asia/Seoul"  # 작업일 날짜를 정하는 기준 시간대

    # Slack (Socket Mode)
    slack_bot_token: str = ""  # xoxb-...
    slack_app_token: str = ""  # xapp-...
    slack_journal_channel_id: str = ""  # 업무일지 채널 ID (C...)


settings = Settings()

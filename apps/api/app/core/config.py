from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SESSION_SECRET = "dev-only-change-me"

# apps/api. 어느 폴더에서 실행해도 .env와 SQLite 파일을 여기서 찾는다.
API_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """환경 설정.

    토큰·비밀번호 같은 비밀 값은 SecretStr이라 출력·로그·오류 메시지에 `**********`로 보인다.
    값을 쓸 때만 `.get_secret_value()`로 꺼낸다.
    """

    model_config = SettingsConfigDict(env_file=API_DIR / ".env", extra="ignore")

    app_name: str = "Ringtopia API"
    environment: str = "local"
    cors_origins: list[str] = ["http://localhost:3000"]
    database_url: str = "sqlite:///./ringlog.db"
    timezone: str = "Asia/Seoul"  # 작업일 날짜를 정하는 기준 시간대

    # 로그인 세션 쿠키. 운영에서는 꼭 바꾼다.
    session_secret: SecretStr = SecretStr(DEFAULT_SESSION_SECRET)
    session_cookie: str = "ringlog_session"
    session_days: int = 14
    # 시연용 로그인: 사용자를 골라 바로 로그인한다. 로컬 시연에서만 켠다. (운영에서는 끈다)
    dev_login: bool = False
    # 테스트·Swagger용: 세션 쿠키 대신 X-User-Id 헤더로 사용자를 정한다.
    # 운영에서는 절대 켜지 않는다. (아무나 다른 사람으로 로그인할 수 있다)
    allow_user_id_header: bool = False
    # 이 이메일로 로그인하면 admin(회사 설정 관리). 쉼표로 구분한다.
    admin_emails: str = ""
    # API가 외부에서 보이는 주소. Slack 로그인 콜백 주소를 만든다.
    api_base_url: str = "http://localhost:8000"

    # Sign in with Slack (OpenID Connect). Slack 앱 설정 > Basic Information > App Credentials
    slack_client_id: str = ""
    slack_client_secret: SecretStr = SecretStr("")
    # .env의 봇 토큰·일지 채널을 쓰는 기본 워크스페이스 ID (T...). 10M_Heroes.
    # 다른 워크스페이스는 /slack/install로 봇을 설치하면 로그인할 수 있다.
    slack_team_id: str = ""
    # 설치한 워크스페이스의 봇 토큰을 DB에 암호화해 둘 키 (Fernet 키, 44자).
    # 비우면 SESSION_SECRET에서 만든다. 운영에서는 따로 정해 두고 바꾸지 않는다.
    # 만들기: .env.example의 TOKEN_ENCRYPTION_KEY 설명 참고
    token_encryption_key: SecretStr = SecretStr("")

    # Slack 봇. 이벤트는 HTTP로 받는다: Slack → POST <API_BASE_URL>/slack/events
    slack_bot_token: SecretStr = SecretStr("")  # xoxb-... (기본 워크스페이스, 설치 안 했을 때)
    # 이벤트 요청이 Slack에서 왔는지 확인한다. Slack 앱 설정 > Basic Information > Signing Secret
    slack_signing_secret: SecretStr = SecretStr("")
    slack_journal_channel_id: str = ""  # 업무일지 채널 ID (C...)
    # 로컬 시연용: Slack 이메일이 없을 때 이름이 같은 시드 사용자에 일지를 잇는다.
    # 동명이인의 일지가 섞일 수 있어 운영에서는 끈다.
    slack_link_by_name: bool = False
    # 리포트의 Slack 원문 링크용 (https://<워크스페이스>.slack.com). 비우면 봇 토큰으로 조회한다.
    slack_workspace_url: str = ""
    # 배포된 웹 도시 주소. 비어 있으면 Slack 앱 홈에 웹 링크를 표시하지 않는다.
    ringlog_web_url: str = ""

    # 리포트 정기 생성 (timezone 기준). 주간은 월요일, 평가 패키지는 분기·반기 종료 다음 날.
    report_hour: int = 9
    # 이 기간이 지난 분기·반기 패키지는 새로 만들지 않는다. (처음 배포할 때 옛 분기 DM 방지)
    report_catch_up_days: int = 7
    report_slack_max_attempts: int = 3  # Slack DM 실패 시 다시 보내는 최대 횟수
    report_llm_timeout: float = 300  # 리포트 문장 생성 LLM 제한 시간(초)
    # 리포트 LLM 컨텍스트(프롬프트 + 응답 토큰). 분기 입력이 4천 토큰 가까이 되어
    # Ollama 기본값(4096)으로는 앞부분이 잘린다.
    report_llm_num_ctx: int = 16384

    # LLM 제공자. ollama(기본): 로컬 모델, 데이터가 서버 밖으로 나가지 않는다.
    # claude_code: Claude Code 헤드리스(`claude -p`). GPU 없는 서버에서도 몇 초 안에 끝난다.
    # 해결 경험 검색 임베딩(EMBED_MODEL)은 어느 쪽이든 Ollama를 쓴다.
    llm_provider: Literal["ollama", "claude_code"] = "ollama"
    claude_model: str = "haiku"  # claude_code일 때 모델. 별칭(haiku, sonnet)이나 전체 이름
    claude_effort: str = "low"  # 생각하는 양. 분류·요약은 low로 충분하고 빠르다. 비우면 기본값
    claude_bin: str = "claude"

    # LLM (로컬 Ollama). 일지 분류·목표 연결, 리포트 문장, 막힌 일 도우미 모두 이 모델을 쓴다.
    # experiments/help_agent_models 비교에서 gemma3:4b가 속도·품질 균형이 가장 좋아 통일했다.
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "gemma3:4b"
    llm_timeout: float = 120
    # 마지막 요청 뒤 모델을 메모리에 남겨 두는 시간 (Ollama keep_alive). 기본 5분이면 한동안 일지가
    # 없다가 들어올 때마다 모델을 다시 올리느라(CPU 서버에서 수십 초) 연결이 늦어진다.
    llm_keep_alive: str = "30m"
    # 일지 → 목표 연결만 다른 모델로 돌릴 때. 비우면 llm_model.
    # 어떤 모델이 충분히 정확한지는 app.evals.link_goals로 비교한다.
    link_model: str = ""
    # 막힌 일 도우미 대화(답 판단·항목 정리·다시 묻기)만 다른 모델로 돌릴 때. 비우면 llm_model.
    help_model: str = ""
    # 대화 한 번의 응답 토큰 한도. 정상 응답은 100~200토큰. 모델이 같은 말을 반복하면
    # 2048토큰까지 1분 넘게 생성하므로 짧게 끊는다.
    help_max_tokens: int = 512
    # 막힌 일 도우미: 동료 해결 경험 검색용 임베딩. `ollama pull bge-m3` 후 사용
    embed_model: str = "bge-m3"
    # 막힌 일과 해결 경험의 유사도(코사인)가 이 값 미만이면 보여 주지 않는다. 실제 일지로 조정한다.
    solution_min_similarity: float = 0.55
    # 확신도가 이 값 이상이면 연결 확정, pending 이상이면 우체통 확인 대상, 그 아래는 버린다.
    link_confirm_threshold: float = 0.8
    link_pending_threshold: float = 0.5
    # 이름으로 못 정한 업무를 비슷한 목표(임베딩 코사인 유사도)로 우체통에 올리는 최소 유사도
    link_suggest_min_similarity: float = 0.55

    # Langfuse (LLM 호출 추적). 키가 비어 있으면 추적하지 않는다.
    langfuse_public_key: str = ""  # pk-lf-...
    langfuse_secret_key: SecretStr = SecretStr("")  # sk-lf-...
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

    @property
    def admin_email_set(self) -> set[str]:
        return _csv(self.admin_emails)

    @property
    def web_base_url(self) -> str:
        """로그인 후 돌아갈 웹 주소. 메일 링크도 이 주소로 만든다."""
        return (self.ringlog_web_url or self.cors_origins[0]).rstrip("/")


LOCAL_ENVIRONMENTS = {"local", "test"}


def production_problems(s: Settings) -> list[str]:
    """운영(ENVIRONMENT가 local·test가 아님)에서 켜 두면 안 되는 설정. 비어 있으면 괜찮다."""
    if s.environment in LOCAL_ENVIRONMENTS:
        return []
    problems = []
    secret = s.session_secret.get_secret_value()
    if secret == DEFAULT_SESSION_SECRET or len(secret) < 32:
        problems.append("SESSION_SECRET을 32자 이상 임의 값으로 바꿔 주세요")
    if not s.token_encryption_key.get_secret_value():
        problems.append(
            "TOKEN_ENCRYPTION_KEY를 정해 주세요. 비우면 SESSION_SECRET에서 만들어서, "
            "SESSION_SECRET을 바꾸는 순간 설치한 봇 토큰을 못 읽어요"
        )
    if s.dev_login:
        problems.append(
            "DEV_LOGIN=true는 아무나 다른 사람으로 로그인하게 해요. false로 바꿔 주세요"
        )
    if s.allow_user_id_header:
        problems.append("ALLOW_USER_ID_HEADER=true는 아무나 다른 사람으로 로그인하게 해요")
    for name, url in (
        ("API_BASE_URL", s.api_base_url),
        ("RINGLOG_WEB_URL", s.web_base_url),
        ("CORS_ORIGINS", ",".join(s.cors_origins)),
    ):
        if "localhost" in url or "127.0.0.1" in url:
            problems.append(f"{name}가 로컬 주소예요 ({url}). 배포한 https 주소로 정해 주세요")
        elif not url.startswith("https://"):
            problems.append(f"{name}는 https 주소여야 로그인 쿠키(Secure)가 동작해요 ({url})")
    return problems


def _csv(value: str) -> set[str]:
    return {v.strip().lower() for v in value.split(",") if v.strip()}


settings = Settings()

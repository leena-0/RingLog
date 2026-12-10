from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import LOCAL_ENVIRONMENTS, production_problems, settings
from app.routers import (
    auth,
    company_goals,
    departments,
    goals,
    health,
    help_cards,
    kpis,
    mailbox,
    me,
    reports,
    slack_events,
    village,
    visits,
    workspaces,
)
from app.slack import home_refresh

if problems := production_problems(settings):
    # 운영에서 위험한 설정으로 뜨지 않게 아예 멈춘다. (로그에 무엇을 고칠지 남는다)
    raise RuntimeError("운영 설정을 고쳐 주세요:\n- " + "\n- ".join(problems))

# Swagger(/docs)는 로컬에서만. 운영에서 API 목록을 밖에 드러내지 않는다.
local = settings.environment in LOCAL_ENVIRONMENTS
app = FastAPI(
    title=settings.app_name,
    docs_url="/docs" if local else None,
    redoc_url="/redoc" if local else None,
    openapi_url="/openapi.json" if local else None,
)


@app.middleware("http")
async def refresh_slack_home(request: Request, call_next):
    """마을을 바꾸는 요청이 성공하면 그 사람의 Slack 앱 홈 마을 그림도 다시 게시한다."""
    response = await call_next(request)
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and response.status_code < 400:
        home_refresh.schedule(getattr(request.state, "slack_user_id", None))
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(goals.router)
app.include_router(kpis.router)
app.include_router(departments.router)
app.include_router(help_cards.router)
app.include_router(me.router)
app.include_router(village.router)
app.include_router(mailbox.router)
app.include_router(reports.router)
app.include_router(workspaces.router)
app.include_router(company_goals.router)
app.include_router(slack_events.router)

app.include_router(visits.router)

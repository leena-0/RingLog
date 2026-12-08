from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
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

app = FastAPI(title=settings.app_name)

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

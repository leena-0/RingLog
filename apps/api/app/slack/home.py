"""Ringtopia Slack 앱 홈에 사용자별 도시와 우체통 요약을 보여준다."""

from collections.abc import Callable
from urllib.parse import urljoin

from slack_sdk import WebClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import (
    Goal,
    GoalLink,
    GoalMember,
    Journal,
    JournalItem,
    LinkStatus,
    MailboxItem,
    Quarter,
    User,
)
from app.reports.periods import local_now
from app.services.workdays import buildings
from app.slack.ingest import SlackProfile, get_or_create_user


def _text(value: str) -> dict[str, str]:
    return {"type": "plain_text", "text": value}


def journal_template(goals: list[Goal]) -> str:
    """내 목표 이름을 묶음 제목으로 넣은 업무일지 양식. 이름이 같으면 LLM 없이 바로 연결된다."""
    lines = ["- 오늘 한 일"]
    for n, goal in enumerate(goals, 1):
        lines += [f"  {n}. {goal.title}", "     - "]
    lines += [
        "- 잘된 점",
        "  1. ",
        "- 어려웠던 점 · 해결",
        "  1. [문제] ",
        "     [해결] ",
        "- 내일 계획",
        "  1. ",
    ]
    return "\n".join(lines)


def home_view(session: Session, user_id: int, name: str) -> dict:
    """Slack Home 탭의 내용. 숫자는 현재 DB의 사용자 데이터만 집계한다."""
    today = local_now().date()
    user = session.get(User, user_id)
    quarter = session.scalar(
        select(Quarter)
        .where(
            Quarter.company_id == (user.company_id if user else None),
            Quarter.start_date <= today,
            Quarter.end_date >= today,
        )
        .order_by(Quarter.id.desc())
    )
    goals = (
        list(
            session.scalars(
                select(Goal)
                .join(GoalMember, GoalMember.goal_id == Goal.id)
                .where(GoalMember.user_id == user_id, Goal.quarter_id == quarter.id)
                .order_by(Goal.id)
            )
        )
        if quarter
        else []
    )
    report_count = session.scalar(
        select(func.count(MailboxItem.id)).where(MailboxItem.user_id == user_id)
    )
    unread_count = session.scalar(
        select(func.count(MailboxItem.id)).where(
            MailboxItem.user_id == user_id, MailboxItem.read_at.is_(None)
        )
    )
    pending_links = session.scalar(
        select(func.count(GoalLink.id))
        .join(JournalItem, JournalItem.id == GoalLink.journal_item_id)
        .join(Journal, Journal.id == JournalItem.journal_id)
        .where(Journal.user_id == user_id, GoalLink.status == LinkStatus.PENDING)
    )
    blocks: list[dict] = [
        {"type": "header", "text": _text(f"{name}님의 도시")},
        {
            "type": "section",
            "text": _text(
                f"{quarter.year}년 {quarter.quarter}분기 · 건물 {len(goals)}개"
                if quarter
                else "현재 진행 중인 분기가 없습니다."
            ),
        },
    ]
    for building in buildings(session, goals)[:8]:
        summary = f"🏠 {building.goal.title} · {building.floors}층 · 작업일 {building.work_days}일"
        blocks.append(
            {
                "type": "section",
                "text": _text(summary),
            }
        )
    if len(goals) > 8:
        blocks.append({"type": "context", "elements": [_text(f"외 {len(goals) - 8}개 건물")]})
    if goals:
        blocks += [
            {"type": "divider"},
            {"type": "header", "text": _text("업무일지 양식")},
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"```{journal_template(goals)}```"},
            },
            {
                "type": "context",
                "elements": [
                    _text(
                        "'오늘 한 일'의 번호 줄에 목표 이름을 그대로 쓰면 바로 연결돼요. "
                        "줄여 쓰거나 다르게 쓰면 우체통에서 한 번 골라 주세요. "
                        "다음 일지부터는 그 이름도 자동으로 연결돼요."
                    )
                ],
            },
        ]
    blocks += [
        {"type": "divider"},
        {"type": "header", "text": _text("우체통")},
        {
            "type": "section",
            "text": _text(
                f"저장된 리포트 {report_count or 0}건 (안 읽음 {unread_count or 0}건) · "
                f"확인할 목표 연결 {pending_links or 0}건"
            ),
        },
    ]
    web_url = settings.ringlog_web_url.strip()
    if web_url:
        base = web_url.rstrip("/") + "/"
        blocks.append(
            {
                "type": "actions",
                "elements": [
                    {"type": "button", "text": _text("내 도시 열기"), "url": base},
                    {
                        "type": "button",
                        "text": _text("우체통 열기"),
                        "url": urljoin(base, "mailbox"),
                    },
                ],
            }
        )
    return {"type": "home", "blocks": blocks}


def publish_home(
    slack_user_id: str,
    client: WebClient,
    fetch_profile: Callable[[str], SlackProfile],
    session_factory: Callable[[], Session] = SessionLocal,
    company_id: int | None = None,
) -> None:
    """앱 홈을 연 Slack 사용자를 연결하고, 그 사람에게만 홈 뷰를 게시한다."""
    with session_factory() as session:
        user = get_or_create_user(session, slack_user_id, fetch_profile, company_id)
        session.commit()
        view = home_view(session, user.id, user.name)
    client.views_publish(user_id=slack_user_id, view=view)

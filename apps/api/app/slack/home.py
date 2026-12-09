"""Ringtopia Slack 앱 홈에 사용자별 도시와 우체통 요약을 보여준다."""

import logging
from collections.abc import Callable
from urllib.parse import urljoin

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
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
from app.services.village import goal_views
from app.services.workdays import WORK_DAYS_PER_FLOOR
from app.slack.ingest import SlackProfile, get_or_create_user
from app.slack.village_image import image_url

logger = logging.getLogger(__name__)

# 홈 탭은 블록 100개까지. 목표가 많아도 넘지 않도록
MAX_GOALS = 8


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


STAGE_ICON = {"lot": "🌱", "frame": "🏗️", "building": "🏗️", "completed": "🏠"}


def _mrkdwn(value: str) -> str:
    """Slack mrkdwn에서 특별한 뜻이 있는 글자를 이스케이프한다."""
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def goal_progress(goal: dict) -> str:
    """목표 하나의 진행 상황 (mrkdwn). goal은 GoalView.as_dict()."""
    stage, work_days, floors = goal["stage"], goal["work_days"], goal["floors"]
    done = WORK_DAYS_PER_FLOOR if stage == "completed" else work_days % WORK_DAYS_PER_FLOOR
    bar = "▰" * done + "▱" * (WORK_DAYS_PER_FLOOR - done)
    if stage == "completed":
        status = "완공"
    elif stage == "lot":
        status = "착공 전 · 첫 작업일을 기다려요"
    else:
        status = f"다음 층까지 {goal['next_floor_in']}일 · " + (
            "공사 중" if goal["crane_active"] else "최근 7일 작업 없음"
        )
    return (
        f"*{STAGE_ICON[stage]} {_mrkdwn(goal['title'])}*\n"
        f"`{bar}`  {floors}층 · 작업일 {work_days}일 · {status}"
    )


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
    web_url = settings.ringlog_web_url.strip()
    base = web_url.rstrip("/") + "/" if web_url else ""
    village_name = (user.village_name if user else None) or f"{name}의 마을"

    blocks: list[dict] = [
        {"type": "header", "text": _text(village_name)},
        {
            "type": "context",
            "elements": [
                _text(
                    f"{quarter.year}년 {quarter.quarter}분기 · 건물 {len(goals)}개"
                    if quarter
                    else "현재 진행 중인 분기가 없습니다."
                )
            ],
        },
    ]
    if base:
        picture = image_url(session, user, base) if user and quarter else None
        if picture:
            blocks.append(
                {"type": "image", "image_url": picture, "alt_text": f"{village_name} 그림"}
            )
        blocks.append(
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": _text("내 마을 열기"),
                        "url": base,
                        "style": "primary",
                    }
                ],
            }
        )

    if goals:
        blocks += [{"type": "divider"}, {"type": "header", "text": _text("목표별 진행 상황")}]
        for view in goal_views(session, goals[:MAX_GOALS], on=today):
            goal = view.as_dict()
            block: dict = {
                "type": "section",
                "text": {"type": "mrkdwn", "text": goal_progress(goal)},
            }
            if base:
                block["accessory"] = {
                    "type": "button",
                    "text": _text("자세히"),
                    "url": urljoin(base, f"goals/{goal['id']}"),
                }
            blocks.append(block)
        if len(goals) > MAX_GOALS:
            blocks.append(
                {"type": "context", "elements": [_text(f"외 {len(goals) - MAX_GOALS}개 목표")]}
            )
        blocks.append(
            {
                "type": "context",
                "elements": [
                    _text(
                        f"작업일 {WORK_DAYS_PER_FLOOR}일마다 한 층씩 올라가요. "
                        "▰ = 이번 층에 쌓인 작업일"
                    )
                ],
            }
        )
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
    mailbox: dict = {
        "type": "section",
        "text": _text(
            f"저장된 리포트 {report_count or 0}건 (안 읽음 {unread_count or 0}건) · "
            f"확인할 목표 연결 {pending_links or 0}건"
        ),
    }
    if base:
        mailbox["accessory"] = {
            "type": "button",
            "text": _text("우체통 열기"),
            "url": urljoin(base, "mailbox"),
        }
    blocks += [{"type": "divider"}, {"type": "header", "text": _text("우체통")}, mailbox]
    return {"type": "home", "blocks": blocks}


def without_images(view: dict) -> dict:
    return {**view, "blocks": [b for b in view["blocks"] if b["type"] != "image"]}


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
    try:
        client.views_publish(user_id=slack_user_id, view=view)
    except SlackApiError:
        # Slack이 마을 그림을 못 가져오면 뷰 전체가 거절된다. 그림 없이라도 보여 준다.
        if view == without_images(view):
            raise
        logger.warning("Slack 홈 마을 그림을 못 넣어 그림 없이 게시합니다", exc_info=True)
        client.views_publish(user_id=slack_user_id, view=without_images(view))

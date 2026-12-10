"""리포트 정기 생성 → 우체통(DB) 저장 → Slack DM.

    uv run python -m app.reports.scheduler --once          # 한 번만 확인 (cron, 운영 방식)
    uv run python -m app.reports.scheduler                 # 1분마다 확인하며 계속 실행
    uv run python -m app.reports.scheduler --once --no-slack --now 2026-12-07T09:00
    uv run python -m app.reports.scheduler --once --user 1   # 한 사람 것만 (시연·시험용)

운영은 API·봇과 같은 서버, 같은 .env(DATABASE_URL)로 cron에서 --once를 돌린다.
Windows에서도 돈다(잠금은 msvcrt). PDF를 만들려면 Pango가 필요하다(app/reports/render.py).
scripts/report-cron.sh와 crontab 예시 참고. 시각 판단은 서버 시간대가 아니라 settings.timezone
기준이라 cron은 10분마다 돌리면 된다. (월요일 09:00 주간 리포트는 09:10 전에 만들어진다)

언제 무엇을 만드나 (시간은 settings.timezone 기준)
- 매주 월요일 report_hour(09:00) 이후: 지난주(월~일) 개인 주간 리포트
- 분기 종료 다음 날 report_hour 이후: 그 분기 평가 근거 패키지.
  2분기·4분기가 끝나면 반기(상·하반기) 패키지도 만든다.
  report_catch_up_days가 지난 분기는 새로 만들지 않는다.
- 대상: 기간과 겹치는 목표의 참여자, 기간 중 일지를 쓴 사람
- 회사마다 따로 본다. 분기는 회사의 분기이고, 대상도 그 회사 사람만이다.

중복·실패 처리
- 사람·종류·기간마다 우체통 한 건(DB 유니크 제약). 여러 번, 여러 프로세스가 돌아도 한 번만 만든다.
- 우체통에 먼저 저장하고 DM은 따로 보낸다. DM이 실패하면 오류를 기록하고 다음 실행 때
  report_slack_max_attempts번까지 다시 보낸다. 보내기 전에 시도 횟수를 조건부로 올려서
  두 프로세스가 같은 DM을 동시에 보내지 않는다.
- LLM이 실패해도 숫자와 근거만으로 PDF를 만든다.
- --once는 DB 파일 옆 잠금 파일로 한 번에 하나만 돈다. 앞 실행(LLM 생성)이 길어져 다음 cron과
  겹치면 뒤 실행은 바로 끝난다. 생성·DM 중 실패가 있으면 종료 코드 1로 끝나 cron 로그에 남는다.
"""

import argparse
import logging
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import IO

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

from sqlalchemy import make_url, select, union, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    Company,
    Goal,
    GoalMember,
    Journal,
    MailboxItem,
    Quarter,
    ReportKind,
    User,
)
from app.reports.delivery import Deliverer, dm_text
from app.reports.periods import (
    Period,
    half_of,
    half_period,
    local_now,
    quarter_period,
    week_of,
)
from app.reports.render import render_pdf
from app.reports.service import KIND_OF, Renderer, build_report, to_mailbox
from app.services.llm import LLM

logger = logging.getLogger("ringlog.reports")

# 회사 id → 그 워크스페이스 주소 (리포트의 Slack 원문 링크)
BaseUrlFor = Callable[[int | None], str | None]


def _at(day: date) -> datetime:
    return datetime.combine(day, datetime.min.time()).replace(hour=settings.report_hour)


def due_periods(session: Session, now: datetime, company_id: int | None) -> list[Period]:
    """그 회사에서 지금 만들어야 하는 기간. 가장 최근 것만 본다.

    오래 꺼져 있었어도 옛 주를 몰아서 만들지 않는다.
    """
    monday = now.date() - timedelta(days=now.weekday())
    if now < _at(monday):
        monday -= timedelta(days=7)
    periods = [week_of(monday - timedelta(days=7))]

    catch_up = timedelta(days=settings.report_catch_up_days)
    quarters = select(Quarter).where(Quarter.company_id == company_id).order_by(Quarter.end_date)
    for q in session.scalars(quarters):
        due = _at(q.end_date + timedelta(days=1))
        if due <= now < due + catch_up:
            periods.append(quarter_period(q))
            if q.quarter in (2, 4):
                half = half_period(session, company_id, q.year, half_of(q.quarter))
                if half is not None:
                    periods.append(half)
    return periods


def users_for(session: Session, period: Period, company_id: int | None) -> list[int]:
    members = (
        select(GoalMember.user_id)
        .join(Goal, Goal.id == GoalMember.goal_id)
        .join(Quarter, Quarter.id == Goal.quarter_id)
        .where(
            Quarter.company_id == company_id,
            Quarter.start_date <= period.end,
            Quarter.end_date >= period.start,
        )
    )
    writers = select(Journal.user_id).where(
        Journal.work_date >= period.start, Journal.work_date <= period.end
    )
    # 업무일지 AI 분석에 동의한 사람에게만 리포트를 만든다. (리포트에 LLM 문장이 들어간다)
    # 그 기간이 끝나기 전에 동의(가입)한 사람만: 오늘 가입한 사람에게 지난주 리포트를 만들지 않는다.
    # (이번 분기 목표만 만들어도 지난주와 겹쳐서 가입 직후 빈 '주간 리포트'가 생기던 문제)
    candidates = set(session.scalars(union(members, writers)))
    period_over = datetime.combine(period.end + timedelta(days=1), datetime.min.time())
    agreed = session.scalars(
        select(User.id).where(
            User.id.in_(candidates),
            User.company_id == company_id,
            User.consented_at.is_not(None),
            User.consented_at < period_over,
        )
    )
    return sorted(agreed)


def _exists(session: Session, user_id: int, kind: ReportKind, period: Period) -> bool:
    return (
        session.scalar(
            select(MailboxItem.id).where(
                MailboxItem.user_id == user_id,
                MailboxItem.kind == kind,
                MailboxItem.period_start == period.start,
            )
        )
        is not None
    )


def company_ids(session: Session) -> list[int | None]:
    """리포트를 볼 회사들. 회사가 아직 정해지지 않은 분기·사용자(None)도 한 묶음으로 본다."""
    ids = set(session.scalars(select(Company.id)))
    ids |= set(session.scalars(select(Quarter.company_id).distinct()))
    ids |= set(session.scalars(select(User.company_id).distinct()))
    return sorted(ids, key=lambda i: (i is None, i or 0))


def _due(session: Session, now: datetime) -> list[tuple[int | None, Period]]:
    return [(c, p) for c in company_ids(session) for p in due_periods(session, now, c)]


@dataclass
class RunResult:
    created: list[int] = field(default_factory=list)  # 우체통 id
    skipped: int = 0  # 이미 있음
    failed: list[str] = field(default_factory=list)
    sent: list[int] = field(default_factory=list)
    send_failed: list[int] = field(default_factory=list)


def generate_due(
    session: Session,
    now: datetime,
    *,
    llm: LLM | None,
    slack_base_url: str | None = None,
    render: Renderer = render_pdf,
    result: RunResult | None = None,
    base_url_for: BaseUrlFor | None = None,
    only_user: int | None = None,
) -> RunResult:
    """base_url_for가 있으면 회사마다 Slack 원문 링크 주소를 거기서 얻는다.

    only_user가 있으면 그 사람 리포트만 만든다. (시연·시험용 --user)
    """
    result = result or RunResult()
    for company_id, period in _due(session, now):
        kind = KIND_OF[period.kind]
        url = base_url_for(company_id) if base_url_for else slack_base_url
        for user_id in users_for(session, period, company_id):
            if only_user is not None and user_id != only_user:
                continue
            if _exists(session, user_id, kind, period):
                result.skipped += 1
                continue
            try:
                report = build_report(
                    session, user_id, period, llm=llm, slack_base_url=url, now=now,
                    render=render,
                )  # fmt: skip
                item = to_mailbox(report, now)
                session.add(item)
                session.commit()
                result.created.append(item.id)
                logger.info("우체통 저장 id=%s user=%s %s", item.id, user_id, item.title)
            except IntegrityError:  # 다른 프로세스가 먼저 만들었다
                session.rollback()
                result.skipped += 1
            except Exception as e:
                session.rollback()
                result.failed.append(f"user={user_id} {period.label}: {e}")
                logger.exception("리포트 생성 실패 user=%s %s", user_id, period.label)
    return result


# DM을 보낸 Slack 사용자의 앱 홈을 다시 그린다. (우체통 숫자 갱신)
HomeRefresher = Callable[[str], None]


def deliver_pending(
    session: Session,
    deliverer: Deliverer,
    now: datetime,
    result: RunResult | None = None,
    refresh_home: HomeRefresher | None = None,
    only_user: int | None = None,
) -> RunResult:
    """아직 DM을 못 보낸 최근 우체통 항목을 보낸다. only_user가 있으면 그 사람 것만."""
    result = result or RunResult()
    delivered: list[str] = []
    query = (
        select(MailboxItem, User)
        .join(User, User.id == MailboxItem.user_id)
        .where(
            MailboxItem.slack_sent_at.is_(None),
            MailboxItem.slack_attempts < settings.report_slack_max_attempts,
            MailboxItem.created_at >= now - timedelta(days=settings.report_catch_up_days),
            User.slack_user_id.is_not(None),
        )
        .order_by(MailboxItem.id)
    )
    if only_user is not None:
        query = query.where(MailboxItem.user_id == only_user)
    rows = session.execute(query).all()
    for item, user in rows:
        claimed = session.execute(
            update(MailboxItem)
            .where(
                MailboxItem.id == item.id,
                MailboxItem.slack_sent_at.is_(None),
                MailboxItem.slack_attempts == item.slack_attempts,
            )
            .values(slack_attempts=item.slack_attempts + 1)
        )
        session.commit()
        if claimed.rowcount != 1:
            continue  # 다른 프로세스가 보내는 중
        session.refresh(item)
        try:
            deliverer.send(user.slack_user_id, dm_text(item, user.name), item.pdf, item.filename,
                           item.title)  # fmt: skip
        except Exception as e:
            item.slack_error = _error_text(e)
            session.commit()
            result.send_failed.append(item.id)
            logger.warning("Slack DM 실패 mailbox=%s (%s회): %s", item.id, item.slack_attempts, e)
            continue
        item.slack_sent_at = now
        item.slack_error = None
        session.commit()
        result.sent.append(item.id)
        delivered.append(user.slack_user_id)
        logger.info("Slack DM 보냄 mailbox=%s user=%s", item.id, user.id)
    if refresh_home is not None:
        for slack_user_id in dict.fromkeys(delivered):  # 한 사람에 한 번
            try:
                refresh_home(slack_user_id)
            except Exception as e:  # 홈 갱신 실패는 전달 결과에 영향을 주지 않는다
                logger.warning("앱 홈 갱신 실패 user=%s: %s", slack_user_id, _error_text(e))
    return result


def _error_text(e: Exception) -> str:
    """Slack 오류면 오류 코드(missing_scope 등)를 앞에 둔다."""
    response = getattr(e, "response", None)
    code = response.get("error") if hasattr(response, "get") else None
    return (f"{code}: {e}" if code else str(e))[:500]


def run_once(
    session: Session,
    now: datetime,
    *,
    llm: LLM | None,
    deliverer: Deliverer | None,
    slack_base_url: str | None = None,
    render: Renderer = render_pdf,
    refresh_home: HomeRefresher | None = None,
    base_url_for: BaseUrlFor | None = None,
    only_user: int | None = None,
) -> RunResult:
    result = generate_due(
        session, now, llm=llm, slack_base_url=slack_base_url, render=render,
        base_url_for=base_url_for, only_user=only_user,
    )  # fmt: skip
    if deliverer is not None:
        deliver_pending(session, deliverer, now, result, refresh_home, only_user=only_user)
    return result


def lock_path(database_url: str) -> Path:
    """같은 DB를 쓰는 실행끼리 공유하는 잠금 파일. SQLite면 DB 파일 옆에 둔다."""
    url = make_url(database_url)
    if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
        return Path(url.database).with_name(Path(url.database).name + ".report-lock")
    return Path(tempfile.gettempdir()) / "ringlog.report-lock"


@contextmanager
def single_run(path: Path) -> Iterator[bool]:
    """잠금을 잡으면 True. 다른 실행이 잡고 있으면 기다리지 않고 False."""
    with open(path, "a+") as f:
        if not _try_lock(f):
            yield False
            return
        try:
            yield True
        finally:
            _unlock(f)


def _try_lock(f: IO[str]) -> bool:
    """기다리지 않고 배타 잠금을 잡는다. Windows는 msvcrt, 그 밖은 fcntl."""
    if sys.platform == "win32":
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _unlock(f: IO[str]) -> None:
    if sys.platform == "win32":
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(f, fcntl.LOCK_UN)


def main() -> None:
    from app.core.db import SessionLocal
    from app.core.tracing import langfuse
    from app.reports.narrative import report_llm
    from app.slack.clients import WorkspaceClients, WorkspaceDeliverer

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="리포트 정기 생성·전달")
    parser.add_argument("--once", action="store_true", help="한 번만 확인하고 끝낸다")
    parser.add_argument("--now", type=datetime.fromisoformat, help="이 시각인 것처럼 실행 (시험용)")
    parser.add_argument("--no-slack", action="store_true", help="Slack DM을 보내지 않는다")
    parser.add_argument("--no-llm", action="store_true", help="LLM 없이 숫자와 근거만 넣는다")
    parser.add_argument("--interval", type=int, default=60, help="확인 간격(초)")
    parser.add_argument(
        "--user", type=int, help="이 사용자 id의 리포트만 만들고 보낸다 (시연·시험용)"
    )
    args = parser.parse_args()

    llm = None if args.no_llm else report_llm()
    # DM·앱 홈·원문 링크는 받는 사람 회사(워크스페이스)의 봇으로. (app/slack/clients.py)
    clients = WorkspaceClients(SessionLocal)
    deliverer = None if args.no_slack else WorkspaceDeliverer(clients)
    refresh_home: HomeRefresher | None = deliverer.refresh_home if deliverer else None
    base_url_for: BaseUrlFor | None = None if args.no_slack else clients.base_url

    def tick() -> bool:
        """한 번 확인한다. 실패가 없으면 True."""
        try:
            with SessionLocal() as session:
                r = run_once(
                    session, args.now or local_now(), llm=llm, deliverer=deliverer,
                    refresh_home=refresh_home, base_url_for=base_url_for, only_user=args.user,
                )  # fmt: skip
            if r.created or r.sent or r.failed or r.send_failed:
                logger.info(
                    "생성 %s건, 이미 있음 %s건, 실패 %s건, DM %s건, DM 실패 %s건",
                    len(r.created), r.skipped, len(r.failed), len(r.sent), len(r.send_failed),
                )  # fmt: skip
            ok = not (r.failed or r.send_failed)
        except Exception:
            logger.exception("정기 실행 실패")
            ok = False
        langfuse().flush()
        return ok

    if args.once:
        with single_run(lock_path(settings.database_url)) as acquired:
            if not acquired:
                logger.info("이전 실행이 아직 끝나지 않아 이번 실행은 건너뛴다.")
                return
            sys.exit(0 if tick() else 1)
    while True:
        tick()
        time.sleep(args.interval)


if __name__ == "__main__":
    main()

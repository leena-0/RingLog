"""시연용 데이터.

    uv run alembic upgrade head
    uv run python -m app.seed           # 비어 있는 DB에만 넣는다
    uv run python -m app.seed --reset   # 기존 데이터를 지우고 다시 넣는다

- 사용자 3명. 시연은 김민지(id=1) 기준으로 본다.
- 2026년 1~4분기. 1~3분기는 나이테(과거 분기), 4분기가 현재 분기다.
- 4분기에는 다음 상황이 모두 들어 있다.
  개인 목표, 공동 목표, 최근 7일 작업 없는 목표(크레인 멈춤),
  계획만 적은 항목, 우체통 확인 대상(PENDING), 목표 밖 업무.
"""

import argparse
import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.db import Base, SessionLocal
from app.models import (
    CompanyGoal,
    Goal,
    GoalLink,
    GoalMember,
    GoalStatus,
    ItemType,
    Journal,
    JournalItem,
    LinkSource,
    LinkStatus,
    Quarter,
    User,
)

# 시연 기준일. 4분기 일지는 이 날짜까지만 만든다.
TODAY = date(2026, 12, 4)
SEED = 42


# ---------- 일지 원문 만들기 ----------


@dataclass
class Line:
    text: str
    item_type: ItemType
    goals: list[Goal] = field(default_factory=list)
    status: LinkStatus = LinkStatus.CONFIRMED


def _build_raw(lines: list[Line], style: str) -> tuple[str, list[tuple[int, int]]]:
    """항목을 일지 원문으로 합치고, 각 항목의 원문 위치(start, end)를 돌려준다.

    형식이 있는 일지와 없는 일지를 섞어 실제 Slack 일지처럼 만든다.
    """
    done = [ln for ln in lines if ln.item_type != ItemType.PLAN]
    plan = [ln for ln in lines if ln.item_type == ItemType.PLAN]
    parts: list[str] = []
    order: list[Line] = []

    if style == "structured":
        parts.append("[오늘 한 일]")
        for ln in done:
            parts.append(f"- {ln.text}")
            order.append(ln)
        if plan:
            parts.append("[내일 할 일]")
            for ln in plan:
                parts.append(f"- {ln.text}")
                order.append(ln)
    else:  # 형식 없는 일지: 한 문단에 이어서 쓴다.
        sentences = [f"{ln.text}." for ln in done] + [f"내일은 {ln.text}." for ln in plan]
        order = done + plan
        parts.append(" ".join(sentences))

    raw = "\n".join(parts)
    spans: list[tuple[int, int]] = []
    cursor = 0
    for ln in order:
        start = raw.index(ln.text, cursor)
        end = start + len(ln.text)
        spans.append((start, end))
        cursor = end
    # 원문 순서와 lines 순서를 맞춘다.
    by_line = dict(zip(map(id, order), spans, strict=True))
    return raw, [by_line[id(ln)] for ln in lines]


def add_journal(
    session: Session, rng: random.Random, user: User, day: date, lines: list[Line]
) -> Journal:
    raw, spans = _build_raw(lines, rng.choice(["structured", "free"]))
    # 같은 사람이 같은 날 여러 번 써도 Slack ts가 겹치지 않도록 1분씩 늦춘다.
    n_today = session.info.setdefault("journal_count", {})
    nth = n_today.get((user.id, day), 0)
    n_today[(user.id, day)] = nth + 1
    sent_at = datetime(day.year, day.month, day.day, 18) + timedelta(minutes=nth)
    journal = Journal(
        user_id=user.id,
        slack_channel_id=f"D{user.id:04d}",
        slack_ts=f"{sent_at.timestamp():.6f}",
        raw_text=raw,
        work_date=day,
    )
    for seq, (ln, (start, end)) in enumerate(zip(lines, spans, strict=True)):
        item = JournalItem(
            seq=seq, text=ln.text, start_offset=start, end_offset=end, item_type=ln.item_type
        )
        for goal in ln.goals:
            item.links.append(
                GoalLink(
                    goal_id=goal.id,
                    status=ln.status,
                    source=LinkSource.AI,
                    confidence=round(
                        rng.uniform(0.85, 0.99)
                        if ln.status == LinkStatus.CONFIRMED
                        else rng.uniform(0.45, 0.65),
                        2,
                    ),
                )
            )
        journal.items.append(item)
    session.add(journal)
    return journal


# ---------- 기본 데이터 ----------


def weekdays(start: date, end: date) -> list[date]:
    days, d = [], start
    while d <= end:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def make_quarters(session: Session) -> list[Quarter]:
    quarters = []
    for q in range(1, 5):
        start = date(2026, 3 * q - 2, 1)
        end = (date(2026, 3 * q + 1, 1) if q < 4 else date(2027, 1, 1)) - timedelta(days=1)
        quarters.append(Quarter(year=2026, quarter=q, start_date=start, end_date=end))
    session.add_all(quarters)
    session.flush()
    return quarters


def make_goal(
    session: Session,
    quarter: Quarter,
    company: CompanyGoal,
    title: str,
    criteria: str,
    members: list[tuple[User, str]],
    *,
    completed: bool = False,
) -> Goal:
    goal = Goal(
        quarter_id=quarter.id,
        company_goal_id=company.id,
        title=title,
        done_criteria=criteria,
        is_shared=len(members) > 1,
        status=GoalStatus.COMPLETED if completed else GoalStatus.IN_PROGRESS,
        created_by_id=members[0][0].id,
        completed_at=datetime.combine(quarter.end_date, datetime.min.time()) if completed else None,
        members=[GoalMember(user_id=u.id, role=role) for u, role in members],
    )
    session.add(goal)
    session.flush()
    return goal


# 목표별 일지 문장. 같은 목표라도 문장을 섞어 쓴다.
DONE_TEXTS: dict[str, list[str]] = {
    "온보딩 가이드 리뉴얼": [
        "온보딩 가이드 1장 초안 작성",
        "신규 입사자 인터뷰 내용 정리해서 가이드 목차에 반영",
        "가이드 스크린샷 최신 화면으로 교체",
        "온보딩 체크리스트 항목 검토 후 중복 항목 정리",
        "가이드 피드백 반영해서 2장 수정",
    ],
    "결제 모듈 안정화": [
        "결제 실패 재시도 로직 수정",
        "PG사 타임아웃 로그 분석",
        "결제 승인 API 에러 코드 매핑 정리",
        "결제 모듈 통합 테스트 케이스 추가",
        "환불 처리 중복 호출 버그 수정",
    ],
    "고객 문의 자동 분류": [
        "고객 문의 카테고리 기준 정리",
        "지난달 문의 데이터 라벨링",
        "분류 결과 검수 화면 기획",
    ],
    "사내 디자인 시스템 정리": [
        "버튼 컴포넌트 variant 정리",
        "색상 토큰 이름 규칙 초안 작성",
    ],
    # 지난 분기
    "사내 위키 구조 개편": ["위키 카테고리 재분류", "오래된 위키 문서 정리", "위키 검색 태그 추가"],
    "FAQ 페이지 개선": ["FAQ 질문 수집", "FAQ 답변 초안 작성", "FAQ 검색 기능 피드백 반영"],
    "장애 대응 매뉴얼 작성": ["장애 유형 분류", "DB 장애 대응 절차 작성", "장애 훈련 결과 반영"],
}
PLAN_TEXTS = ["관련 문서 리뷰 요청 예정", "다음 스프린트 범위 논의 예정", "테스트 결과 공유 예정"]
OTHER_TEXTS = ["팀 주간 회의 참석", "신규 입사자 노트북 세팅 도와줌", "분기 워크숍 장소 알아봄"]
# 어느 목표인지 애매한 문장 → 우체통 확인 대상
AMBIGUOUS_TEXTS = ["가이드에 결제 오류 대응 방법 추가", "결제 화면 사용법 문서화"]


def fill_goal_days(
    session: Session,
    rng: random.Random,
    user: User,
    goal: Goal,
    days: list[date],
    *,
    plan_ratio: float = 0.3,
) -> None:
    """goal에 대해 days마다 일지를 하나씩 쓴다. 가끔 계획 항목이나 기타 업무를 섞는다."""
    for day in days:
        texts = DONE_TEXTS[goal.title]
        lines = [Line(rng.choice(texts), ItemType.DONE, [goal])]
        if rng.random() < 0.4:  # 같은 날 같은 목표에 여러 항목 → 작업일은 1일
            extra = rng.choice([t for t in texts if t != lines[0].text])
            lines.append(Line(extra, ItemType.DONE, [goal]))
        if rng.random() < plan_ratio:
            lines.append(Line(rng.choice(PLAN_TEXTS), ItemType.PLAN, [goal]))
        if rng.random() < 0.15:
            lines.append(Line(rng.choice(OTHER_TEXTS), ItemType.OTHER))  # 목표 밖 업무
        add_journal(session, rng, user, day, lines)


def pick(rng: random.Random, days: list[date], n: int) -> list[date]:
    return sorted(rng.sample(days, n))


def seed(session: Session) -> None:
    rng = random.Random(SEED)

    minji = User(name="김민지", email="minji@ringlog.dev", slack_user_id="U0000MINJI")
    junho = User(name="이준호", email="junho@ringlog.dev", slack_user_id="U0000JUNHO")
    seoyeon = User(name="박서연", email="seoyeon@ringlog.dev", slack_user_id="U00SEOYEON")
    session.add_all([minji, junho, seoyeon])
    session.flush()

    q1, q2, q3, q4 = make_quarters(session)

    # ----- 지난 분기 (나이테) -----
    past = [
        (q1, "업무 효율 개선", "사내 위키 구조 개편", "카테고리 3단계 이하로 정리", 18),
        (q2, "고객 경험 개선", "FAQ 페이지 개선", "자주 묻는 질문 30개 정리", 27),
        (q3, "운영 안정성 강화", "장애 대응 매뉴얼 작성", "주요 장애 유형 10개 대응 절차", 22),
    ]
    for quarter, company_title, goal_title, criteria, n_days in past:
        company = CompanyGoal(quarter_id=quarter.id, title=company_title)
        session.add(company)
        session.flush()
        goal = make_goal(
            session, quarter, company, goal_title, criteria, [(minji, "담당")], completed=True
        )
        days = pick(rng, weekdays(quarter.start_date, quarter.end_date), n_days)
        fill_goal_days(session, rng, minji, goal, days, plan_ratio=0.2)

    # ----- 현재 분기 -----
    onboarding_co = CompanyGoal(
        quarter_id=q4.id, title="신규 고객 온보딩 경험 개선", description="첫 30일 이탈률 낮추기"
    )
    payment_co = CompanyGoal(
        quarter_id=q4.id, title="결제 안정성 강화", description="결제 실패율 0.5% 이하"
    )
    session.add_all([onboarding_co, payment_co])
    session.flush()

    guide = make_goal(
        session,
        q4,
        onboarding_co,
        "온보딩 가이드 리뉴얼",
        "가이드 5장 완성 후 신규 입사자 3명 검토",
        [(minji, "가이드 작성 담당")],
    )
    payment = make_goal(
        session,
        q4,
        payment_co,
        "결제 모듈 안정화",
        "결제 실패율 0.5% 이하 2주 유지",
        [(minji, "에러 처리 개선"), (junho, "PG 연동 담당")],
    )
    inquiry = make_goal(
        session,
        q4,
        onboarding_co,
        "고객 문의 자동 분류",
        "문의 80% 자동 분류",
        [(seoyeon, "담당")],
    )
    design = make_goal(
        session,
        q4,
        onboarding_co,
        "사내 디자인 시스템 정리",
        "공통 컴포넌트 20개 문서화",
        [(minji, "담당")],
    )

    q4_days = weekdays(q4.start_date, TODAY)
    recent = [d for d in q4_days if d > TODAY - timedelta(days=7)]
    older = [d for d in q4_days if d not in recent]

    # 김민지: 온보딩 가이드 23일(4층), 결제 13일, 디자인 시스템 4일(10월 이후 멈춤)
    fill_goal_days(session, rng, minji, guide, pick(rng, older, 20) + recent[:3])
    minji_used = {j.work_date for j in session.new if isinstance(j, Journal)}
    payment_days = pick(rng, [d for d in older if d not in minji_used], 11) + recent[3:4]
    fill_goal_days(session, rng, minji, payment, payment_days)
    october = [d for d in older if d.month == 10 and d not in minji_used | set(payment_days)]
    fill_goal_days(session, rng, minji, design, pick(rng, october, 4))

    # 이준호: 결제 14일 → 공동 목표 합계 27일(5층)
    fill_goal_days(session, rng, junho, payment, pick(rng, older, 13) + recent[-1:])
    # 박서연: 문의 분류 8일
    fill_goal_days(session, rng, seoyeon, inquiry, pick(rng, older, 8))

    # 한 항목이 개인·공동 목표 둘 다에 연결되는 경우
    add_journal(
        session,
        rng,
        minji,
        recent[0],
        [Line("결제 오류 발생 시 고객 안내 문구를 가이드에 추가", ItemType.DONE, [guide, payment])],
    )
    # 애매한 연결 → 우체통 확인 대상
    for text, day in zip(AMBIGUOUS_TEXTS, recent[1:3], strict=True):
        add_journal(
            session,
            rng,
            minji,
            day,
            [Line(text, ItemType.DONE, [guide, payment], status=LinkStatus.PENDING)],
        )
    # 계획만 적은 날 → 작업일로 세지 않음
    add_journal(
        session,
        rng,
        minji,
        recent[-1],
        [Line("디자인 시스템 컴포넌트 목록 정리 예정", ItemType.PLAN, [design])],
    )

    session.commit()


def reset(session: Session) -> None:
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(delete(table))
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="RingLog 시연 데이터")
    parser.add_argument("--reset", action="store_true", help="기존 데이터를 지우고 다시 넣는다")
    args = parser.parse_args()

    with SessionLocal() as session:
        if args.reset:
            reset(session)
        elif session.scalar(select(User.id).limit(1)) is not None:
            raise SystemExit("이미 데이터가 있습니다. 다시 넣으려면 --reset 을 붙이세요.")
        seed(session)
        print("시연 데이터를 넣었습니다.")


if __name__ == "__main__":
    main()

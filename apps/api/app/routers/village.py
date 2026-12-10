"""마을·목표·회사 목표. API_CONTRACT의 '마을·목표'와 '회사 목표 현황' 부분.

응답 모양은 프론트 lib/api/types.ts의 Village, Goal, GoalDetail, CompanyGoal과 같다.
목표는 참여자만 볼 수 있고(404), 공동 목표여도 일지 근거는 본인 것만 보여 준다.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.db import get_db
from app.models import (
    CompanyGoal,
    Department,
    Flower,
    Goal,
    GoalAlias,
    GoalKpi,
    GoalLink,
    GoalMember,
    GoalStatus,
    HelpCard,
    ItemType,
    Journal,
    JournalItem,
    Kpi,
    KpiRole,
    LinkStatus,
    Quarter,
    User,
)
from app.reports.facts import slack_url
from app.services.notifications import unread_news_count
from app.services.village import (
    company_quarters,
    current_quarter,
    ensure_quarter,
    goal_views,
    my_goals,
    today,
)
from app.services.workdays import floor_completions
from app.slack import workspaces

router = APIRouter(prefix="/api", tags=["village"])

DB = Annotated[Session, Depends(get_db)]


# ---------- 응답 ----------


class QuarterOut(BaseModel):
    id: int
    label: str
    start_date: date
    end_date: date
    is_current: bool

    @classmethod
    def of(cls, q: Quarter, current: Quarter | None) -> "QuarterOut":
        return cls(
            id=q.id,
            label=q.label,
            start_date=q.start_date,
            end_date=q.end_date,
            is_current=current is not None and q.id == current.id,
        )


class MemberOut(BaseModel):
    user_id: int
    name: str
    person_id: str | None
    character_id: str | None
    outfit_id: str | None
    work_days: int


class GoalOut(BaseModel):
    id: int
    quarter_id: int
    company_goal_id: int
    company_goal_title: str
    title: str  # = 건물 이름
    done_criteria: str
    created_by_id: int  # 만든 사람. 목표 삭제는 이 사람만 할 수 있다
    is_shared: bool
    members: list[MemberOut]
    work_days: int  # 참여자 합계
    floors: int  # work_days // 5
    next_floor_in: int
    last_work_date: date | None
    crane_active: bool  # 완공 전이고 최근 7일 안에 작업일이 있다
    stage: Literal["lot", "frame", "building", "completed"]
    completed_at: date | None


class MyLinkOut(BaseModel):
    link_id: int
    item_id: int
    date: date
    text: str
    parent_text: str | None
    confidence: float
    status: LinkStatus
    slack_permalink: str | None


class FloorCompletionOut(BaseModel):
    floor: int
    date: date


class GoalDetailOut(GoalOut):
    my_links: list[MyLinkOut]  # 본인 일지만
    floor_completed_on: list[FloorCompletionOut]  # 층마다 완성된 날 (누가 일했는지는 없음)
    editable: bool  # 이번 분기 목표만 고치거나 지울 수 있다


class RingOut(BaseModel):
    quarter_id: int
    label: str
    goal_count: int
    completed_count: int


class FlowerOut(BaseModel):
    id: int
    date: date
    topic: str
    problem: str
    solution: str


class VillageOut(BaseModel):
    quarter: QuarterOut
    today: date
    goals: list[GoalOut]
    rings: list[RingOut]  # 올해 지난 분기 (최대 3개), 오래된 것 먼저
    flowers: list[FlowerOut]
    mailbox_count: int  # 확인이 필요한 항목 수 + 읽지 않은 소식(리포트·꽃) 수


class AlbumOut(BaseModel):
    quarter: QuarterOut
    goals: list[GoalOut]
    flowers: list[FlowerOut]


class CompanyGoalOut(BaseModel):
    id: int
    quarter_id: int
    title: str
    kpi: str | None
    source: Literal["lemonbase", "manual"]

    @classmethod
    def of(cls, c: CompanyGoal) -> "CompanyGoalOut":
        return cls(
            id=c.id, quarter_id=c.quarter_id, title=c.title, kpi=c.description, source="manual"
        )


class CompanyGoalSummaryOut(BaseModel):
    company_goal: CompanyGoalOut
    goal_count: int
    completed_count: int
    work_days_total: int


class CompanyGoalItemOut(BaseModel):
    """전체 목표 표에 필요한 공개 정보. 일지와 완료 기준은 포함하지 않는다."""

    id: int
    company_goal_id: int | None
    title: str
    owner_names: list[str]
    owner_outfit_ids: list[str | None]  # owner_names와 같은 순서. 담당자 아바타 색
    owner_person_ids: list[str | None]  # owner_names와 같은 순서
    owner_character_ids: list[str | None]  # owner_names와 같은 순서
    department_ids: list[int]
    department_names: list[str]
    work_days: int
    floors: int
    stage: Literal["lot", "frame", "building", "completed"]
    is_mine: bool


class GoalIn(BaseModel):
    company_goal_id: int
    title: str = Field(min_length=2, max_length=200)
    done_criteria: str = Field(min_length=2, max_length=2000)
    member_ids: list[int] = []  # 본인 외 공동 참여자


class GoalPatch(BaseModel):
    """목표 수정. 보낸 항목만 바꾼다. member_ids는 본인 외 참여자 전체 목록."""

    company_goal_id: int | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    done_criteria: str | None = Field(default=None, min_length=2, max_length=2000)
    member_ids: list[int] | None = None


# ---------- 도우미 ----------


def _quarter(db: Session, me: User) -> Quarter:
    """내 회사의 현재 분기. 분기가 하나도 없는 새 회사면 달력 분기를 만든다."""
    q = current_quarter(db, me.company_id)
    if q is None and me.company_id is not None:
        q = ensure_quarter(db, me.company_id)
        db.commit()
    if q is None:
        raise HTTPException(status_code=404, detail="분기 정보가 없어요")
    return q


def _goals_out(db: Session, goals: list[Goal]) -> list[GoalOut]:
    return [GoalOut(**v.as_dict()) for v in goal_views(db, goals)]


def _flowers(db: Session, user_id: int, start: date, end: date) -> list[FlowerOut]:
    rows = db.scalars(
        select(Flower)
        .where(
            Flower.owner_user_id == user_id,
            func.date(Flower.created_at) >= start,
            func.date(Flower.created_at) <= end,
        )
        .order_by(Flower.created_at)
    )
    return [
        FlowerOut(
            id=f.id,
            date=f.created_at.date(),
            topic=f.topic,
            problem=f.problem_text,
            solution=f.solution_text,
        )
        for f in rows
    ]


def pending_count(db: Session, user_id: int) -> int:
    """우체통 숫자: 확인이 필요한 연결이 있는 일지 항목 수."""
    return (
        db.scalar(
            select(func.count(func.distinct(GoalLink.journal_item_id)))
            .join(JournalItem, JournalItem.id == GoalLink.journal_item_id)
            .join(Journal, Journal.id == JournalItem.journal_id)
            .where(Journal.user_id == user_id, GoalLink.status == LinkStatus.PENDING)
        )
        or 0
    )


def _my_goal(db: Session, goal_id: int, me: User) -> Goal:
    goal = db.get(Goal, goal_id)
    if goal is None or db.get(GoalMember, (goal.id, me.id)) is None:
        raise HTTPException(status_code=404, detail="내 목표가 아니에요")
    return goal


# ---------- 마을 ----------


@router.get("/village", response_model=VillageOut)
def village(db: DB, me: CurrentUser) -> VillageOut:
    """현재 분기, 내 목표(건물), 지난 분기 나이테, 내 정원 꽃, 우체통 숫자."""
    return village_of(db, me)


class SnapshotProfileOut(BaseModel):
    user_id: int
    person_id: str | None
    character_id: str | None
    outfit_id: str | None
    land_id: str | None
    village_name: str


class VillageSnapshotOut(BaseModel):
    village: VillageOut
    profile: SnapshotProfileOut


def village_snapshot(db: Session, me: User) -> VillageSnapshotOut:
    """Slack 홈 탭 마을 그림에 필요한 것만. 그림에 안 쓰는 꽃 내용(문제·해결)은 비운다."""
    v = village_of(db, me)
    hidden = {"topic": "", "problem": "", "solution": ""}
    v.flowers = [f.model_copy(update=hidden) for f in v.flowers]
    return VillageSnapshotOut(
        village=v,
        profile=SnapshotProfileOut(
            user_id=me.id,
            person_id=me.person_id,
            character_id=me.character_id,
            outfit_id=me.outfit_id,
            land_id=me.land_id,
            village_name=me.village_name or f"{me.name}의 마을",
        ),
    )


@router.get("/slack/village-snapshot", response_model=VillageSnapshotOut)
def slack_village_snapshot(token: str, db: DB) -> VillageSnapshotOut:
    """웹 서버가 Slack 홈 탭 마을 그림을 그릴 때 부른다. 로그인 대신 홈 탭이 넣은 서명 token."""
    from app.slack.village_image import read_token

    user = db.get(User, read_token(token) or 0)
    if user is None:
        raise HTTPException(status_code=404, detail="마을을 찾을 수 없어요")
    return village_snapshot(db, user)


def year_rings(db: Session, user: User, q: Quarter) -> list[RingOut]:
    """올해 지난 분기마다 나이테 하나 (최대 3개). 회사가 지낸 분기만큼 생긴다.

    Q4가 끝나면 새해 마을이 새로 시작해 나이테가 다시 0개가 된다.
    지난해 분기 기록은 지우지 않는다 (나중에 '내 역사 박물관'에서 1년 단위로 본다).
    """
    past = db.scalars(
        company_quarters(user.company_id)
        .where(Quarter.year == q.year, Quarter.end_date < q.start_date)
        .order_by(Quarter.start_date)
    ).all()
    rings = []
    for pq in past:
        goals = my_goals(db, user.id, pq.id)
        rings.append(
            RingOut(
                quarter_id=pq.id,
                label=pq.label,
                goal_count=len(goals),
                completed_count=sum(g.status == GoalStatus.COMPLETED for g in goals),
            )
        )
    return rings


def village_of(db: Session, me: User) -> VillageOut:
    """현재 분기, 내 목표(건물), 올해 지난 분기 나이테, 내 정원 꽃, 우체통 숫자."""
    q = _quarter(db, me)
    return VillageOut(
        quarter=QuarterOut.of(q, q),
        today=today(),
        goals=_goals_out(db, my_goals(db, me.id, q.id)),
        rings=year_rings(db, me, q),
        flowers=_flowers(db, me.id, q.start_date, q.end_date),
        mailbox_count=pending_count(db, me.id) + unread_news_count(db, me.id),
    )


@router.get("/quarters/{quarter_id}/album", response_model=AlbumOut)
def album(quarter_id: int, db: DB, me: CurrentUser) -> AlbumOut:
    """나이테를 누르면 여는 지난 분기 앨범: 그 분기 내 목표와 꽃."""
    q = db.get(Quarter, quarter_id)
    if q is None or q.company_id != me.company_id:  # 다른 회사 분기는 없는 것처럼
        raise HTTPException(status_code=404, detail="없는 분기예요")
    return AlbumOut(
        quarter=QuarterOut.of(q, current_quarter(db, me.company_id)),
        goals=_goals_out(db, my_goals(db, me.id, q.id)),
        flowers=_flowers(db, me.id, q.start_date, q.end_date),
    )


# ---------- 목표 ----------


@router.get("/goals/{goal_id}", response_model=GoalDetailOut)
def goal_detail(goal_id: int, db: DB, me: CurrentUser) -> GoalDetailOut:
    """목표 상세. 공동 목표여도 근거 일지는 본인 것만 (확정된 '수행' 항목)."""
    goal = _my_goal(db, goal_id, me)
    rows = db.execute(
        select(GoalLink, JournalItem, Journal)
        .join(JournalItem, JournalItem.id == GoalLink.journal_item_id)
        .join(Journal, Journal.id == JournalItem.journal_id)
        .where(
            GoalLink.goal_id == goal.id,
            GoalLink.status == LinkStatus.CONFIRMED,
            JournalItem.item_type == ItemType.DONE,
            Journal.user_id == me.id,
        )
        .order_by(Journal.work_date.desc(), JournalItem.seq)
    ).all()
    base = workspaces.base_url_for_user(db, me.id)
    links = [
        MyLinkOut(
            link_id=link.id,
            item_id=item.id,
            date=journal.work_date,
            text=item.text,
            parent_text=item.parent_text,
            confidence=link.confidence if link.confidence is not None else 1.0,
            status=link.status,
            slack_permalink=slack_url(base, journal.slack_channel_id, journal.slack_ts),
        )
        for link, item, journal in rows
    ]
    [view] = goal_views(db, [goal])
    floors = [FloorCompletionOut(floor=f, date=d) for f, d in floor_completions(db, goal)]
    q = current_quarter(db, me.company_id)
    return GoalDetailOut(
        **view.as_dict(),
        my_links=links,
        floor_completed_on=floors,
        editable=q is not None and goal.quarter_id == q.id,
    )


def _kpis_for(db: Session, quarter: Quarter, me: User) -> list[Kpi]:
    """새 목표에 기여 대상으로 연결할 KPI: 이번 분기 내 부서 KPI와 전사 KPI.

    목표 등록 화면에 KPI 고르기가 생기기 전까지 쓰는 기본값이다. 없으면 이번 분기 KPI 전체.
    이번 분기 KPI가 하나도 없으면 빈 목록이고, 목표는 KPI 없이 정성 목표로 만든다.
    """
    base = select(Kpi).where(Kpi.quarter_id == quarter.id).order_by(Kpi.id)
    mine = db.scalars(
        base.where(or_(Kpi.department_id.is_(None), Kpi.department_id == me.department_id))
    ).all()
    return list(mine) or list(db.scalars(base))


@router.post("/goals", response_model=GoalOut, status_code=201)
def create_goal(body: GoalIn, db: DB, me: CurrentUser) -> GoalOut:
    """이번 분기 목표(하위 목표) 등록. 관리자가 정한 상위 목표 하나를 고르고 이름·완료 기준은
    사원이 직접 정한다. 동료를 넣으면 공동 목표가 된다."""
    q = _quarter(db, me)
    company = db.get(CompanyGoal, body.company_goal_id)
    if company is None or company.quarter_id != q.id:
        raise HTTPException(status_code=400, detail="이번 분기 상위 목표를 골라 주세요")
    member_ids = [me.id, *dict.fromkeys(i for i in body.member_ids if i != me.id)]
    found = set(
        db.scalars(select(User.id).where(User.id.in_(member_ids), User.company_id == me.company_id))
    )
    if found != set(member_ids):  # 없는 사람, 다른 회사 사람
        raise HTTPException(status_code=400, detail="없는 동료가 있어요")
    kpis = _kpis_for(db, q, me)
    goal = Goal(
        quarter_id=q.id,
        company_goal_id=company.id,
        title=" ".join(body.title.split()),
        done_criteria=body.done_criteria.strip(),
        is_shared=len(member_ids) > 1,
        created_by_id=me.id,
        members=[GoalMember(user_id=i) for i in member_ids],
        kpi_links=[GoalKpi(kpi_id=k.id, role=KpiRole.CONTRIBUTION) for k in kpis],
    )
    db.add(goal)
    db.commit()
    return _goals_out(db, [goal])[0]


@router.post("/goals/{goal_id}/complete", response_model=GoalOut)
def complete_goal(goal_id: int, db: DB, me: CurrentUser) -> GoalOut:
    """완료 신고 → 완공. 참여자 누구나 할 수 있다. 이미 완공이면 그대로 돌려준다."""
    goal = _my_goal(db, goal_id, me)
    if goal.status != GoalStatus.COMPLETED:
        goal.status = GoalStatus.COMPLETED
        goal.completed_at = datetime.now()
        db.commit()
    return _goals_out(db, [goal])[0]


def _editable(db: Session, goal_id: int, me: User) -> tuple[Goal, Quarter]:
    """이번 분기 내 목표만 고치거나 지울 수 있다. 지난 분기 목표는 나이테(기록)라 그대로 둔다."""
    goal = _my_goal(db, goal_id, me)
    q = _quarter(db, me)
    if goal.quarter_id != q.id:
        raise HTTPException(status_code=409, detail="지난 분기 목표는 고치거나 지울 수 없어요")
    return goal, q


def _linked_users(db: Session, goal_id: int) -> set[int]:
    """이 목표에 일지 연결(확정·대기)이 있는 사람."""
    return set(
        db.scalars(
            select(Journal.user_id)
            .join(JournalItem, JournalItem.journal_id == Journal.id)
            .join(GoalLink, GoalLink.journal_item_id == JournalItem.id)
            .where(GoalLink.goal_id == goal_id, GoalLink.status != LinkStatus.REJECTED)
        )
    )


@router.patch("/goals/{goal_id}", response_model=GoalOut)
def update_goal(goal_id: int, body: GoalPatch, db: DB, me: CurrentUser) -> GoalOut:
    """목표 수정. 참여자 누구나 이름·완료 기준·상위 목표·동료를 고칠 수 있다.

    이미 이 목표에 일지가 연결된 동료는 뺄 수 없다. (층수 계산에 들어가 있다)
    """
    goal, q = _editable(db, goal_id, me)
    if body.company_goal_id is not None and body.company_goal_id != goal.company_goal_id:
        company = db.get(CompanyGoal, body.company_goal_id)
        if company is None or company.quarter_id != q.id:
            raise HTTPException(status_code=400, detail="이번 분기 상위 목표를 골라 주세요")
        goal.company_goal_id = company.id
    if body.title is not None:
        goal.title = " ".join(body.title.split())
    if body.done_criteria is not None:
        goal.done_criteria = body.done_criteria.strip()
    if body.member_ids is not None:
        current = {m.user_id for m in goal.members}
        wanted = {me.id, *body.member_ids}  # 고치는 사람은 빠지지 않는다
        added, removed = wanted - current, current - wanted
        if added:
            found = set(
                db.scalars(
                    select(User.id).where(User.id.in_(added), User.company_id == me.company_id)
                )
            )
            if found != added:  # 없는 사람, 다른 회사 사람
                raise HTTPException(status_code=400, detail="없는 동료가 있어요")
        if removed & _linked_users(db, goal.id):
            raise HTTPException(
                status_code=409, detail="이 목표에 일지가 연결된 동료는 뺄 수 없어요"
            )
        goal.members = [m for m in goal.members if m.user_id not in removed] + [
            GoalMember(user_id=i) for i in sorted(added)
        ]
        goal.is_shared = len(wanted) > 1
    db.commit()
    db.refresh(goal)
    return _goals_out(db, [goal])[0]


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: int, db: DB, me: CurrentUser) -> Response:
    """목표 삭제. 만든 사람만 지울 수 있다. 공동 목표면 모든 참여자에게서 사라진다.

    일지는 남고 이 목표와의 연결만 지운다. (그 업무는 다시 '목표 밖 업무'가 된다)
    배운 별칭도 지우고, 이 목표로 만든 막힌 일 카드는 목표 없이 남는다.
    """
    goal, _ = _editable(db, goal_id, me)
    if goal.created_by_id != me.id:
        raise HTTPException(status_code=403, detail="목표를 만든 사람만 지울 수 있어요")
    db.execute(delete(GoalLink).where(GoalLink.goal_id == goal.id))
    db.execute(delete(GoalAlias).where(GoalAlias.goal_id == goal.id))
    db.execute(update(HelpCard).where(HelpCard.goal_id == goal.id).values(goal_id=None))
    db.delete(goal)
    db.commit()
    return Response(status_code=204)


# ---------- 회사 목표 ----------


@router.get("/company-goals", response_model=list[CompanyGoalOut])
def company_goals(
    db: DB,
    me: CurrentUser,
    quarter: Annotated[Literal["current"], Query()] = "current",
) -> list[CompanyGoalOut]:
    """이번 분기 상위 목표(관리자가 정한 회사 목표). 사원이 목표를 등록할 때 하나를 고른다."""
    q = _quarter(db, me)
    rows = db.scalars(
        select(CompanyGoal).where(CompanyGoal.quarter_id == q.id).order_by(CompanyGoal.id)
    )
    return [CompanyGoalOut.of(c) for c in rows]


@router.get("/company-goals/summary", response_model=list[CompanyGoalSummaryOut])
def company_summary(
    db: DB,
    me: CurrentUser,
    quarter: Annotated[Literal["current"], Query()] = "current",
) -> list[CompanyGoalSummaryOut]:
    """회사 목표 현황: 목표 수, 완공 수, 작업일 합계만. 개인 일지는 없다."""
    q = _quarter(db, me)
    out = []
    for c in db.scalars(
        select(CompanyGoal).where(CompanyGoal.quarter_id == q.id).order_by(CompanyGoal.id)
    ):
        goals = list(db.scalars(select(Goal).where(Goal.company_goal_id == c.id)))
        views = goal_views(db, goals)
        out.append(
            CompanyGoalSummaryOut(
                company_goal=CompanyGoalOut.of(c),
                goal_count=len(goals),
                completed_count=sum(v.completed for v in views),
                work_days_total=sum(v.work_days for v in views),
            )
        )
    return out


@router.get("/company-goals/items", response_model=list[CompanyGoalItemOut])
def company_goal_items(
    db: DB,
    me: CurrentUser,
    quarter: Annotated[Literal["current"], Query()] = "current",
) -> list[CompanyGoalItemOut]:
    """같은 회사 이번 분기의 하위 목표 제목·담당자·진행 상태만 공개한다."""
    q = _quarter(db, me)
    goals = list(db.scalars(select(Goal).where(Goal.quarter_id == q.id).order_by(Goal.id)))
    views = goal_views(db, goals)
    user_ids = {m.user_id for v in views for m in v.members}
    users = (
        {
            u.id: u
            for u in db.scalars(
                select(User).where(User.id.in_(user_ids), User.company_id == me.company_id)
            )
        }
        if user_ids
        else {}
    )
    department_ids = {u.department_id for u in users.values() if u.department_id is not None}
    departments = (
        {
            d.id: d.name
            for d in db.scalars(
                select(Department).where(
                    Department.id.in_(department_ids), Department.company_id == me.company_id
                )
            )
        }
        if department_ids
        else {}
    )
    out: list[CompanyGoalItemOut] = []
    for v in views:
        dept_ids = sorted(
            {
                users[m.user_id].department_id
                for m in v.members
                if m.user_id in users and users[m.user_id].department_id in departments
            }
        )
        out.append(
            CompanyGoalItemOut(
                id=v.goal.id,
                company_goal_id=v.goal.company_goal_id,
                title=v.goal.title,
                owner_names=[m.name for m in v.members],
                owner_outfit_ids=[m.outfit_id for m in v.members],
                owner_person_ids=[m.person_id for m in v.members],
                owner_character_ids=[m.character_id for m in v.members],
                department_ids=dept_ids,
                department_names=sorted(departments[d] for d in dept_ids),
                work_days=v.work_days,
                floors=v.work_days // 5,
                stage=v.as_dict()["stage"],
                is_mine=any(m.user_id == me.id for m in v.members),
            )
        )
    return out

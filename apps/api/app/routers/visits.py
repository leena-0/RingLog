"""Same-company village visits. Never return private goals, journal evidence or flowers."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app.core.auth import CurrentUser
from app.models import User
from app.models.guestbook import GuestbookEntry
from app.reports.periods import utc_from_db
from app.routers.me import UserOut
from app.routers.village import DB, QuarterOut, VillageOut, _goals_out, _quarter, year_rings
from app.services.village import my_goals, today

router = APIRouter(prefix="/api/visits", tags=["visits"])


class VisitOut(BaseModel):
    owner: UserOut
    village: VillageOut


class EntryIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class EntryOut(BaseModel):
    id: str
    author_name: str
    text: str
    created_at: datetime


class GuestbookNotificationsOut(BaseModel):
    unread_count: int
    latest_author_name: str | None


@router.get("/guestbook-notifications", response_model=GuestbookNotificationsOut)
def guestbook_notifications(db: DB, me: CurrentUser):
    unread = GuestbookEntry.owner_id == me.id, GuestbookEntry.read_at.is_(None)
    count = db.scalar(select(func.count()).select_from(GuestbookEntry).where(*unread)) or 0
    latest = db.execute(
        select(User.name)
        .join(GuestbookEntry, User.id == GuestbookEntry.author_id)
        .where(*unread)
        .order_by(GuestbookEntry.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    return GuestbookNotificationsOut(unread_count=count, latest_author_name=latest)


@router.post("/guestbook-notifications/read", status_code=204)
def read_guestbook_notifications(db: DB, me: CurrentUser):
    db.execute(
        update(GuestbookEntry)
        .where(GuestbookEntry.owner_id == me.id, GuestbookEntry.read_at.is_(None))
        .values(read_at=func.now())
    )
    db.commit()
    return Response(status_code=204)


def owner_of(db, me, user_id):
    """같은 회사에서 가입을 마친 사람의 마을. Slack 일지로만 생긴(가입 전) 사람은 마을이 없다."""
    owner = db.get(User, user_id)
    if (
        owner is None
        or not owner.is_active
        or owner.company_id != me.company_id
        or owner.signed_up_at is None
    ):
        raise HTTPException(404, "없는 마을이에요")
    return owner


@router.get("", response_model=list[UserOut])
def neighbors(db: DB, me: CurrentUser):
    """놀러 갈 수 있는 이웃: 나를 뺀 같은 회사에서 가입을 마친 사람."""
    users = db.scalars(
        select(User)
        .where(
            User.id != me.id,
            User.is_active.is_(True),
            User.company_id == me.company_id,
            User.signed_up_at.is_not(None),
        )
        .order_by(User.id)
    )
    return [UserOut.of(u).model_copy(update={"slack_user_id": None}) for u in users]


@router.get("/{user_id}", response_model=VisitOut)
def visit(user_id: int, db: DB, me: CurrentUser):
    owner = owner_of(db, me, user_id)
    q = _quarter(db, me)
    mine = {g.id for g in my_goals(db, me.id, q.id)}
    shared = [g for g in my_goals(db, owner.id, q.id) if g.id in mine]
    # 함께 세운 건물만 그린다. 이름은 둘 다 아는 공동 목표라 보여 주고, 다른 내용은 감춘다.
    goals = [
        g.model_copy(
            update={
                "done_criteria": "",
                "company_goal_title": "",
                "members": [],
                "work_days": 0,
                "last_work_date": None,
            }
        )
        for g in _goals_out(db, shared)
    ]
    public_owner = UserOut.of(owner).model_copy(update={"slack_user_id": None})
    return VisitOut(
        owner=public_owner,
        village=VillageOut(
            quarter=QuarterOut.of(q, q),
            today=today(),
            goals=goals,
            # 나이테 개수만 맞춘다 (같은 회사라 같은 분기 수). 친구의 분기별 목표 수는 감춘다.
            rings=[
                r.model_copy(update={"goal_count": 0, "completed_count": 0})
                for r in year_rings(db, owner, q)
            ],
            flowers=[],
            mailbox_count=0,
        ),
    )


@router.get("/{user_id}/guestbook", response_model=list[EntryOut])
def guestbook(user_id: int, db: DB, me: CurrentUser):
    owner_of(db, me, user_id)
    rows = db.execute(
        select(GuestbookEntry, User.name)
        .join(User, User.id == GuestbookEntry.author_id)
        .where(GuestbookEntry.owner_id == user_id)
        .order_by(GuestbookEntry.id.desc())
        .limit(100)
    ).all()
    return [
        EntryOut(id=str(e.id), author_name=name, text=e.text, created_at=utc_from_db(e.created_at))
        for e, name in rows
    ]


@router.post("/{user_id}/guestbook", status_code=204)
def sign_guestbook(user_id: int, body: EntryIn, db: DB, me: CurrentUser):
    owner_of(db, me, user_id)
    if user_id == me.id:
        raise HTTPException(400, "내 마을 방명록에는 글을 남길 수 없어요")
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "인사를 입력해 주세요")
    db.add(GuestbookEntry(owner_id=user_id, author_id=me.id, text=text))
    db.commit()
    return Response(status_code=204)

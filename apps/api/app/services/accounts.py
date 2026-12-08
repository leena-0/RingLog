"""회원가입·로그인 규칙. 라우터(app/routers/auth.py, me.py)는 이 함수들만 부른다.

가입은 Slack으로만 한다. 업무일지가 Slack 채널에서 들어오고, 회사도 Slack 워크스페이스로
정해지기 때문이다. 로그인도 Slack으로만 한다.

기존 업무일지 작성자와 계정을 잇는 규칙
- Slack 일지 봇은 메시지를 처음 받을 때 users 행을 만든다. 가입은 새 행을 만들지 않고
  그 행에 로그인 수단을 붙인다. 지난 일지·목표 연결·우체통이 그대로 이어진다.
- slack_user_id가 같은 사용자 → Slack에 아직 안 이어진 사용자 중 이메일이 같은 사용자
  (Slack이 인증한 이메일일 때만) → 없으면 새로 만든다.
- 이름이 같다는 이유만으로는 잇지 않는다.

회사: Slack 워크스페이스. 봇을 설치한 워크스페이스(또는 .env의 SLACK_TEAM_ID)만 가입할 수 있다.
역할: 로그인할 때마다 이메일이 ADMIN_EMAILS에 있거나 그 워크스페이스에 봇을 처음 설치한
사람이면 admin, 아니면 member로 맞춘다.
"""

from fastapi import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import auth
from app.core.config import settings
from app.models import Company, User, UserRole
from app.reports.periods import local_now
from app.slack import workspaces
from app.slack.oidc import SlackIdentity, SlackMember


class AccountError(Exception):
    """code는 프론트가 문구를 고르는 데 쓰고, message는 그대로 보여 줘도 되는 문장이다."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def normalize_email(email: str) -> str:
    return email.strip().lower()


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == normalize_email(email)))


def _email_taken(db: Session, email: str, by: User | None = None) -> bool:
    other = find_by_email(db, email)
    return other is not None and other is not by


# ---------- 세션 ----------


def sync_role(db: Session, user: User) -> None:
    """ADMIN_EMAILS에 있거나, 내 회사 워크스페이스에 봇을 처음 설치한 사람이면 admin."""
    is_admin = bool(user.email) and user.email.lower() in settings.admin_email_set
    if not is_admin and user.slack_user_id and user.company_id:
        company = db.get(Company, user.company_id)
        is_admin = company is not None and company.installed_by_slack_user_id == user.slack_user_id
    user.role = UserRole.ADMIN if is_admin else UserRole.MEMBER


def sign_in(db: Session, response: Response, user: User) -> None:
    """역할을 맞추고 세션 쿠키를 발급한다. 모든 로그인 방식이 여기를 거친다."""
    if not user.is_active:
        raise AccountError("inactive", "사용할 수 없는 계정이에요. 관리자에게 문의해 주세요.", 403)
    sync_role(db, user)
    user.last_login_at = local_now()
    db.commit()
    auth.login(response, user)


# ---------- Slack ----------


def company_for(db: Session, identity: SlackIdentity) -> Company:
    """워크스페이스(team_id)의 회사. 이름은 로그인할 때마다 워크스페이스 이름으로 맞춘다."""
    return workspaces.claim(db, identity.team_id, identity.team_name, identity.team_domain)


def slack_user(db: Session, identity: SlackIdentity, member: SlackMember | None) -> User:
    """Slack 로그인한 사람의 계정을 찾거나 잇거나 만든다. (커밋은 sign_in이 한다)"""
    if not workspaces.allowed_team(db, identity.team_id):
        raise AccountError(
            "other_workspace", "Ringtopia 봇이 설치된 워크스페이스의 계정이 아니에요.", 403
        )
    if member and (member.deleted or member.guest):
        raise AccountError("not_allowed", "게스트나 비활성 Slack 계정은 쓸 수 없어요.", 403)

    verified_email = identity.email if identity.email and identity.email_verified else None
    user = db.scalar(select(User).where(User.slack_user_id == identity.user_id))
    if user is None and verified_email:
        candidate = find_by_email(db, verified_email)
        if candidate is not None and candidate.slack_user_id is None:
            user = candidate  # 시드·미리 등록한 계정에 Slack을 잇는다
    if user is None:
        email = verified_email if verified_email and not _email_taken(db, verified_email) else None
        user = User(name=identity.name[:50], email=email, is_active=True)
        db.add(user)
    if not user.is_active:
        raise AccountError("inactive", "사용할 수 없는 계정이에요. 관리자에게 문의해 주세요.", 403)

    company = company_for(db, identity)
    if user.company_id is not None and user.company_id != company.id:
        raise AccountError("other_workspace", "다른 회사에 가입된 계정이에요.", 403)
    user.company_id = company.id
    user.slack_user_id = identity.user_id
    user.name = identity.name[:50] or user.name
    user.avatar_url = identity.picture or user.avatar_url
    # 이메일은 비어 있을 때만 채운다. (다른 계정이 쓰는 이메일이면 비워 둔다)
    if verified_email and not user.email and not _email_taken(db, verified_email, by=user):
        user.email = verified_email
    if verified_email and user.email and user.email.lower() == verified_email:
        user.email_verified_at = user.email_verified_at or local_now()
    if member and member.title and not user.job_title:
        user.job_title = member.title[:100]
    db.flush()
    return user

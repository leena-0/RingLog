"""회원가입·로그인 규칙. 라우터(app/routers/auth.py)는 이 함수들만 부른다.

기존 업무일지 작성자와 계정을 잇는 규칙
- Slack 일지 봇은 메시지를 처음 받을 때 users 행을 만든다. 가입은 새 행을 만들지 않고
  그 행에 로그인 수단(Slack, 이메일·비밀번호)을 붙인다.
  지난 일지·목표 연결·우체통이 그대로 이어진다.
- Slack 로그인: slack_user_id가 같은 사용자 → Slack에 아직 안 이어진 사용자 중 이메일이 같은 사용자
  (Slack이 인증한 이메일일 때만) → 없으면 새로 만든다.
- 이메일 가입: 메일 인증을 마친 뒤에만 같은 이메일의 사용자에 비밀번호를 붙인다.
  인증 전에는 users 행을 만들지 않는다. (AuthToken에 가입 정보를 둔다)
- 이름이 같다는 이유만으로는 잇지 않는다.

역할: 로그인할 때마다 이메일이 ADMIN_EMAILS에 있으면 admin, 아니면 member로 맞춘다.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core import auth, throttle
from app.core.config import settings
from app.core.passwords import DUMMY_HASH, hash_password, verify_password
from app.models import AuthToken, AuthTokenKind, Company, User, UserRole
from app.reports.periods import local_now
from app.slack.oidc import SlackIdentity, SlackMember

VERIFY_TTL = timedelta(hours=24)
RESET_TTL = timedelta(hours=1)


class AccountError(Exception):
    """code는 프론트가 문구를 고르는 데 쓰고, message는 그대로 보여 줘도 되는 문장이다."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    body: str


def normalize_email(email: str) -> str:
    return email.strip().lower()


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == normalize_email(email)))


def _email_taken(db: Session, email: str, by: User | None = None) -> bool:
    other = find_by_email(db, email)
    return other is not None and other is not by


# ---------- 세션 ----------


def sync_role(user: User) -> None:
    is_admin = bool(user.email) and user.email.lower() in settings.admin_email_set
    user.role = UserRole.ADMIN if is_admin else UserRole.MEMBER


def sign_in(db: Session, response: Response, user: User) -> None:
    """역할을 맞추고 세션 쿠키를 발급한다. 모든 로그인 방식이 여기를 거친다."""
    if not user.is_active:
        raise AccountError("inactive", "사용할 수 없는 계정이에요. 관리자에게 문의해 주세요.", 403)
    sync_role(user)
    user.last_login_at = local_now()
    db.commit()
    auth.login(response, user)


# ---------- Slack ----------


def company_for(db: Session, identity: SlackIdentity) -> Company:
    """워크스페이스(team_id)의 회사. 이름은 로그인할 때마다 워크스페이스 이름으로 맞춘다.

    처음이면, 워크스페이스가 아직 정해지지 않은 회사(시드, 마이그레이션이 만든 '우리 회사')가
    하나뿐일 때 그 회사를 이 워크스페이스로 삼는다. 이미 있는 부서·사용자를 그대로 쓰기 위해서다.
    """
    company = db.scalar(select(Company).where(Company.slack_team_id == identity.team_id))
    if company is None:
        companies = db.scalars(select(Company)).all()
        if len(companies) == 1 and companies[0].slack_team_id is None:
            company = companies[0]
            company.slack_team_id = identity.team_id
        else:
            company = Company(
                name=identity.team_name or identity.team_id, slack_team_id=identity.team_id
            )
            db.add(company)
    if identity.team_name:
        company.name = identity.team_name[:100]
    company.slack_team_domain = identity.team_domain or company.slack_team_domain
    db.flush()
    return company


def slack_user(db: Session, identity: SlackIdentity, member: SlackMember | None) -> User:
    """Slack 로그인한 사람의 계정을 찾거나 잇거나 만든다. (커밋은 sign_in이 한다)"""
    if identity.team_id != settings.slack_team_id:
        raise AccountError("other_workspace", "RingLog를 쓰는 워크스페이스의 계정이 아니에요.", 403)
    if member and (member.deleted or member.guest):
        raise AccountError("not_allowed", "게스트나 비활성 Slack 계정은 쓸 수 없어요.", 403)

    verified_email = identity.email if identity.email and identity.email_verified else None
    user = db.scalar(select(User).where(User.slack_user_id == identity.user_id))
    if user is None and verified_email:
        candidate = find_by_email(db, verified_email)
        if candidate is not None and candidate.slack_user_id is None:
            user = candidate  # 시드·이메일 가입 계정에 Slack을 잇는다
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
    # 이메일은 비어 있을 때만 채운다. 이메일 로그인 아이디가 Slack 쪽 변경으로 바뀌지 않게 한다.
    if verified_email and not user.email and not _email_taken(db, verified_email, by=user):
        user.email = verified_email
    if verified_email and user.email and user.email.lower() == verified_email:
        user.email_verified_at = user.email_verified_at or local_now()
    if member and member.title and not user.job_title:
        user.job_title = member.title[:100]
    db.flush()
    return user


# ---------- 일회용 토큰 ----------


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _new_token(db: Session, kind: AuthTokenKind, email: str, ttl: timedelta, **fields) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(
        AuthToken(
            kind=kind,
            token_hash=_hash_token(raw),
            email=email,
            expires_at=local_now() + ttl,
            **fields,
        )
    )
    db.commit()
    return raw


def _consume(db: Session, raw: str, kind: AuthTokenKind) -> AuthToken:
    token = db.scalar(select(AuthToken).where(AuthToken.token_hash == _hash_token(raw)))
    now = local_now()
    if token is None or token.kind != kind or token.used_at or token.expires_at < now:
        raise AccountError(
            "invalid_token", "링크가 만료됐거나 이미 사용됐어요. 다시 요청해 주세요."
        )
    token.used_at = now
    return token


def _expire_others(db: Session, kind: AuthTokenKind, email: str) -> None:
    db.execute(
        update(AuthToken)
        .where(AuthToken.kind == kind, AuthToken.email == email, AuthToken.used_at.is_(None))
        .values(used_at=local_now())
    )


def _link(path: str, raw: str) -> str:
    return f"{settings.web_base_url}{path}?token={raw}"


# ---------- 이메일 가입 ----------


def check_signup_domain(email: str) -> None:
    domains = settings.signup_domain_set
    if domains and email.rsplit("@", 1)[-1] not in domains:
        allowed = ", ".join(sorted(f"@{d}" for d in domains))
        raise AccountError("email_domain", f"회사 이메일({allowed})로만 가입할 수 있어요.")


def start_signup(db: Session, email: str, name: str, password: str) -> Mail | None:
    """인증 메일을 만든다.

    이미 가입된 이메일이어도 같은 응답을 주려고, 예외 대신 안내 메일을 보낸다.
    """
    email = normalize_email(email)
    check_signup_domain(email)
    if throttle.mail_by_email.blocked(email):
        return None
    throttle.mail_by_email.hit(email)

    user = find_by_email(db, email)
    if user is not None and not user.is_active:
        return None
    if user is not None and user.password_hash:
        return Mail(
            email,
            "[RingLog] 이미 가입된 이메일이에요",
            "이 이메일로 이미 RingLog에 가입되어 있어요.\n"
            f"로그인: {settings.web_base_url}/login\n"
            f"비밀번호가 기억나지 않으면: {settings.web_base_url}/forgot-password\n\n"
            "직접 요청하지 않았다면 이 메일은 무시해도 돼요.",
        )
    raw = _new_token(
        db,
        AuthTokenKind.VERIFY_EMAIL,
        email,
        VERIFY_TTL,
        name=" ".join(name.split())[:50],
        password_hash=hash_password(password),
    )
    return Mail(
        email,
        "[RingLog] 이메일을 인증해 주세요",
        f"아래 링크를 열면 가입이 끝나요. (24시간 안에)\n{_link('/verify-email', raw)}\n\n"
        "Slack 업무일지에 쓰는 계정과 같은 이메일이면 지난 일지도 함께 이어져요.\n"
        "직접 요청하지 않았다면 이 메일은 무시해도 돼요.",
    )


def verify_email(db: Session, raw: str) -> User:
    token = _consume(db, raw, AuthTokenKind.VERIFY_EMAIL)
    user = find_by_email(db, token.email)
    if user is not None and user.password_hash:
        db.commit()  # 토큰은 쓴 것으로 남긴다
        raise AccountError("already_registered", "이미 가입된 이메일이에요. 로그인해 주세요.", 409)
    if user is None:
        user = User(name=token.name or token.email.split("@")[0], email=token.email, is_active=True)
        db.add(user)
    elif not user.is_active:
        db.commit()
        raise AccountError("inactive", "사용할 수 없는 계정이에요. 관리자에게 문의해 주세요.", 403)
    # 이미 있는 사용자(Slack 일지 작성자, 미리 등록한 사원)면 이름은 그대로 두고 비밀번호만 붙인다.
    user.password_hash = token.password_hash
    user.email_verified_at = user.email_verified_at or local_now()
    _expire_others(db, AuthTokenKind.VERIFY_EMAIL, token.email)
    db.flush()
    return user


# ---------- 이메일 로그인 ----------


def password_login(db: Session, email: str, password: str, ip: str) -> User:
    email = normalize_email(email)
    if throttle.login_by_email.blocked(email) or throttle.login_by_ip.blocked(ip):
        raise AccountError(
            "too_many_attempts", "로그인 시도가 너무 많아요. 15분 뒤에 다시 해 주세요.", 429
        )
    user = find_by_email(db, email)
    stored = user.password_hash if user else None
    ok = verify_password(password, stored or DUMMY_HASH) and stored is not None
    if user is None or not ok:
        throttle.login_by_email.hit(email)
        throttle.login_by_ip.hit(ip)
        raise AccountError("invalid_credentials", "이메일 또는 비밀번호가 맞지 않아요.", 401)
    throttle.login_by_email.reset(email)
    return user


# ---------- 비밀번호 재설정 ----------


def start_reset(db: Session, email: str) -> Mail | None:
    """이메일이 있는 활성 사용자에게만 메일을 보낸다. 응답은 항상 같다."""
    email = normalize_email(email)
    if throttle.mail_by_email.blocked(email):
        return None
    throttle.mail_by_email.hit(email)
    user = find_by_email(db, email)
    if user is None or not user.is_active:
        return None
    raw = _new_token(db, AuthTokenKind.RESET_PASSWORD, email, RESET_TTL, user_id=user.id)
    return Mail(
        email,
        "[RingLog] 비밀번호 재설정",
        "아래 링크에서 새 비밀번호를 정해 주세요. (1시간 안에)\n"
        f"{_link('/reset-password', raw)}\n\n"
        "직접 요청하지 않았다면 이 메일은 무시해도 돼요. 비밀번호는 바뀌지 않아요.",
    )


def reset_password(db: Session, raw: str, password: str) -> User:
    token = _consume(db, raw, AuthTokenKind.RESET_PASSWORD)
    user = db.get(User, token.user_id) if token.user_id else None
    if user is None or not user.email or user.email.lower() != token.email:
        db.commit()
        raise AccountError(
            "invalid_token", "링크가 만료됐거나 이미 사용됐어요. 다시 요청해 주세요."
        )
    user.password_hash = hash_password(password)
    user.email_verified_at = user.email_verified_at or local_now()  # 메일을 열었으니 인증된 것
    # 이전 비밀번호로 로그인해 둔 세션(탈취됐을 수도 있는)을 모두 끊는다. 새 쿠키는 sign_in이 준다.
    user.session_version = (user.session_version or 0) + 1
    _expire_others(db, AuthTokenKind.RESET_PASSWORD, token.email)
    throttle.login_by_email.reset(token.email)
    db.flush()
    return user

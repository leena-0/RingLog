"""워크스페이스(회사)마다 다른 봇 토큰·업무일지 채널을 찾는다.

- /slack/install로 봇을 설치한 워크스페이스: DB(companies)에 암호화해 둔 토큰, 관리자가 정한 채널
- .env의 SLACK_TEAM_ID 워크스페이스: 설치하지 않았으면 .env의 SLACK_BOT_TOKEN,
  SLACK_JOURNAL_CHANNEL_ID를 쓴다. (처음부터 쓰던 10M_Heroes 설정이 그대로 돈다)
"""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import settings
from app.models import Company
from app.reports.periods import local_now
from app.slack.install import Installation

logger = logging.getLogger("ringlog.slack")


def is_env_team(team_id: str | None) -> bool:
    return bool(team_id) and team_id == settings.slack_team_id


def by_team(db: Session, team_id: str) -> Company | None:
    return db.scalar(select(Company).where(Company.slack_team_id == team_id))


def claim(db: Session, team_id: str, name: str | None, domain: str | None = None) -> Company:
    """워크스페이스의 회사. 없으면 만든다.

    .env의 기본 워크스페이스(SLACK_TEAM_ID)면, 워크스페이스가 아직 정해지지 않은 회사
    (시드·마이그레이션이 만든 회사)가 하나뿐일 때 그 회사를 이 워크스페이스로 삼는다.
    이미 있는 부서·사용자·분기를 그대로 쓰기 위해서다. 다른 워크스페이스는 늘 새 회사다.
    (아무 워크스페이스나 먼저 설치해 기존 회사 데이터를 가져가지 못하게)
    """
    company = by_team(db, team_id)
    if company is None:
        companies = db.scalars(select(Company)).all() if is_env_team(team_id) else []
        if len(companies) == 1 and companies[0].slack_team_id is None:
            company = companies[0]
            company.slack_team_id = team_id
        else:
            company = Company(name=(name or team_id)[:100], slack_team_id=team_id)
            db.add(company)
    if name:
        company.name = name[:100]
    company.slack_team_domain = domain or company.slack_team_domain
    db.flush()
    return company


def installed(company: Company) -> bool:
    return company.slack_bot_token_enc is not None


def allowed_team(db: Session, team_id: str) -> bool:
    """이 워크스페이스 사람이 로그인할 수 있나: 봇을 설치했거나 .env의 기본 워크스페이스."""
    if is_env_team(team_id):
        return True
    company = by_team(db, team_id)
    return company is not None and installed(company)


def bot_token(company: Company | None) -> str | None:
    if company is None:
        return None
    if company.slack_bot_token_enc:
        try:
            return crypto.decrypt(company.slack_bot_token_enc)
        except crypto.DecryptError as e:
            logger.error("회사 %s 봇 토큰: %s", company.id, e)
            return None
    if is_env_team(company.slack_team_id):
        return settings.slack_bot_token.get_secret_value() or None
    return None


def token_for_team(db: Session, team_id: str) -> str | None:
    company = by_team(db, team_id)
    if company is not None:
        return bot_token(company)
    if is_env_team(team_id):
        return settings.slack_bot_token.get_secret_value() or None
    return None


def journal_channel(company: Company | None) -> str | None:
    if company is None:
        return None
    if company.journal_channel_id:
        return company.journal_channel_id
    if is_env_team(company.slack_team_id):
        return settings.slack_journal_channel_id or None
    return None


def save_installation(db: Session, inst: Installation) -> Company:
    """설치 결과를 저장한다. 처음 설치한 사람이 이 회사의 관리자가 된다. (커밋은 부르는 쪽)

    다시 설치하면 토큰만 바뀌고 관리자는 그대로다. 남의 워크스페이스 관리자를 빼앗지 못하게.
    """
    company = claim(db, inst.team_id, inst.team_name)
    company.slack_bot_token_enc = crypto.encrypt(inst.bot_token)
    company.slack_bot_user_id = inst.bot_user_id
    company.installed_by_slack_user_id = (
        company.installed_by_slack_user_id or inst.installer_user_id
    )
    company.installed_at = local_now()
    db.flush()
    return company

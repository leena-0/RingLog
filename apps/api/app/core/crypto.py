"""DB에 넣는 비밀 값(워크스페이스 봇 토큰) 암호화. Fernet(AES-128-CBC + HMAC)."""

import base64
import hashlib
from functools import cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


class DecryptError(Exception):
    """키가 바뀌었거나 값이 망가졌다. 봇을 다시 설치해야 한다."""


@cache
def _fernet(key: str, fallback: str) -> Fernet:
    if key:
        return Fernet(key.encode())
    # 키를 따로 정하지 않았으면 세션 비밀 값에서 만든다. (용도를 붙여 세션 서명 키와 다르게)
    digest = hashlib.sha256(f"ringlog-token-key:{fallback}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _current() -> Fernet:
    return _fernet(
        settings.token_encryption_key.get_secret_value(),
        settings.session_secret.get_secret_value(),
    )


def encrypt(value: str) -> str:
    return _current().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _current().decrypt(value.encode()).decode()
    except InvalidToken as e:
        raise DecryptError("토큰을 풀 수 없어요. TOKEN_ENCRYPTION_KEY가 바뀌었나요?") from e

"""비밀번호 해시. 표준 라이브러리 scrypt를 써서 의존성을 늘리지 않는다.

저장 형식: scrypt$n$r$p$salt(hex)$hash(hex). 값이 바뀌어도 예전 해시를 검증할 수 있다.
"""

import hashlib
import hmac
import secrets

_N, _R, _P, _DKLEN = 2**14, 8, 1, 32
MIN_LENGTH = 8
MAX_LENGTH = 128


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_DKLEN)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    try:
        algo, n, r, p, salt, digest = (stored or "").split("$")
        if algo != "scrypt":
            return False
        expected = bytes.fromhex(digest)
        actual = hashlib.scrypt(
            password.encode(),
            salt=bytes.fromhex(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


# 비밀번호가 틀린 사용자와 없는 사용자의 응답 시간을 비슷하게 맞추는 데 쓴다.
DUMMY_HASH = hash_password(secrets.token_hex(8))

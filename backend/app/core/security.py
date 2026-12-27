from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import settings
from app.core.utils import now

ALGORITHM = "HS256"
TOKEN_TTL = timedelta(days=7)

ph = PasswordHasher()


def _get_secret() -> str:
    if not settings.secret_key:
        raise RuntimeError(
            "SECRET_KEY is not set. Add it to backend/.env or your environment."
        )
    return settings.secret_key


def hash_password(password: str) -> str:
    return ph.hash(password)


def verify_password(password: str, stored: str) -> bool:
    try:
        return ph.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


def create_token(user_id: str) -> str:
    payload = {"sub": user_id, "exp": now() + TOKEN_TTL}
    return jwt.encode(payload, _get_secret(), algorithm=ALGORITHM)


def decode_token(token: str) -> str:
    payload = jwt.decode(token, _get_secret(), algorithms=[ALGORITHM])
    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub:
        raise jwt.InvalidTokenError("Missing token subject")
    return sub

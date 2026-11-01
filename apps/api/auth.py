"""Password hashing and the signed tokens that carry the signed-in user's profile."""
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from settings import settings

TOKEN_LIFETIME = timedelta(hours=24)

password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def generate_token(claims: dict) -> str:
    """Signed token carrying the given profile claims, valid for TOKEN_LIFETIME."""
    expires = datetime.now(timezone.utc) + TOKEN_LIFETIME
    return jwt.encode({**claims, "exp": expires}, settings.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> Optional[dict]:
    """The token's claims, or None when it is expired, altered or malformed."""
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        return None

"""FastAPI dependencies shared by the routers: the MongoDB database and the signed-in user."""
from functools import lru_cache
from typing import Optional

from fastapi import Depends, Header, HTTPException
from pymongo import MongoClient
from pymongo.database import Database

from auth import decode_token
from settings import settings

ROLES = ("admin", "institution", "student", "verifier")


@lru_cache
def mongo_client() -> MongoClient:
    return MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=3000)


def get_db() -> Database:
    """The database named in MONGO_URI (artportal)."""
    return mongo_client().get_default_database()


def optional_user(authorization: Optional[str] = Header(None)) -> Optional[dict]:
    """Token payload ({"user_id", "role", ...}) when a valid Bearer token is sent, else None."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return decode_token(authorization.split(" ", 1)[1])


def current_user(user: Optional[dict] = Depends(optional_user)) -> dict:
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in required")
    return user


def require_roles(*roles: str):
    """Dependency that allows only the given profile roles, e.g. Depends(require_roles("institution", "admin"))."""
    def check(user: dict = Depends(current_user)) -> dict:
        if user.get("role") not in roles:
            raise HTTPException(status_code=403, detail=f"This action needs one of these profiles: {', '.join(roles)}")
        return user
    return check

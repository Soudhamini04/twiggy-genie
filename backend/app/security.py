"""Password hashing and server-side, revocable bearer token authentication."""
from datetime import timedelta
import hashlib
import secrets

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import TOKEN_TTL_HOURS
from .db import get_db
from .models import AuthToken, User, utc_now

password_hasher = PasswordHash.recommended()
# Login performs a hash check even when the email does not exist.
DUMMY_HASH = password_hasher.hash(secrets.token_urlsafe(32))
bearer = HTTPBearer(auto_error=False)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_token(db: Session, user_id: str) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(AuthToken(token_hash=hash_token(raw), user_id=user_id,
                     expires_at=utc_now() + timedelta(hours=TOKEN_TTL_HOURS)))
    return raw


def unauthorized():
    return HTTPException(status_code=401, detail="Invalid or expired credentials",
                         headers={"WWW-Authenticate": "Bearer"})


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise unauthorized()
    token = db.scalar(select(AuthToken).where(
        AuthToken.token_hash == hash_token(credentials.credentials),
        AuthToken.expires_at > utc_now(),
    ))
    if token is None:
        raise unauthorized()
    user = db.get(User, token.user_id)
    if user is None:
        raise unauthorized()
    return user

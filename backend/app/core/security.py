"""Password hashing (Argon2id via pwdlib) and signed tokens (JWT HS256).

Session tokens carry a short fingerprint of the user's password hash ("pv").
Changing or resetting the password changes the fingerprint, which invalidates
every existing session and any outstanding reset link at once.
"""

import hashlib
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from .config import get_settings

_hasher = PasswordHash.recommended()  # Argon2id


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(password, hashed)
    except Exception:
        return False


def password_fingerprint(password_hash: str) -> str:
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def create_token(user_id: int, org_id: int, role: str, minutes: int | None = None,
                 password_hash: str = "") -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "org": org_id, "role": role, "typ": "session",
               "pv": password_fingerprint(password_hash), "iat": now,
               "exp": now + timedelta(minutes=minutes or s.access_token_minutes)}
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def decode_token(token: str, typ: str = "session") -> dict | None:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return data if data.get("typ", "session") == typ else None


def create_reset_token(user_id: int, password_hash: str, minutes: int = 30) -> str:
    """Single-use password-reset token: becomes invalid as soon as the password changes."""
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "typ": "reset", "pv": password_fingerprint(password_hash),
               "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, get_settings().secret_key, algorithm="HS256")

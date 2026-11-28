"""Password hashing (Argon2id via pwdlib), password policy, and signed tokens (JWT HS256).

Session tokens carry:
* ``pv``  a fingerprint of the password hash: changing or resetting the
  password invalidates every session and outstanding reset link;
* ``se``  the user's session epoch: "sign out everywhere" bumps it;
* ``jti`` a random id: logout revokes that one token server-side.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from .config import get_settings

_hasher = PasswordHash.recommended()  # Argon2id

# A short deny-list of the most common passwords that satisfy the length and
# character rules; full breach-corpus checks would need an external service.
_COMMON = {
    "password1234", "password123!", "passw0rd1234", "qwerty123456", "qwertyuiop1",
    "welcome12345", "letmein12345", "admin1234567", "iloveyou1234", "pakistan1234",
    "pakistan123", "abcdefgh1234", "1234567890ab", "football1234", "changeme1234",
    "password2024", "password2025", "password2026", "optistock123", "multan123456",
}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(password, hashed)
    except Exception:
        return False


def password_problem(password: str, email: str = "") -> str | None:
    """Return a human-readable reason the password is too weak, or None."""
    if len(password) < 10:
        return "Password must be at least 10 characters"
    if not any(c.isupper() for c in password) or not any(c.isdigit() for c in password):
        return "Password must contain an uppercase letter and a digit"
    low = password.lower()
    if low in _COMMON or "password" in low or "qwerty" in low:
        return "This password is too common; choose another"
    local = email.split("@")[0].lower() if email else ""
    if len(local) >= 4 and local in low:
        return "Password must not contain your e-mail name"
    if len(set(low)) < 5:
        return "Password is too repetitive"
    return None


def password_fingerprint(password_hash: str) -> str:
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def create_token(user_id: int, org_id: int, role: str, minutes: int | None = None,
                 password_hash: str = "", session_epoch: int = 0) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "org": org_id, "role": role, "typ": "session",
               "pv": password_fingerprint(password_hash), "se": session_epoch,
               "jti": secrets.token_urlsafe(16), "iat": now,
               "exp": now + timedelta(minutes=minutes or s.access_token_minutes)}
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def decode_token(token: str, typ: str = "session") -> dict | None:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"],
                          options={"require": ["exp", "iat", "sub"]})
    except jwt.PyJWTError:
        return None
    return data if data.get("typ", "session") == typ else None


def create_reset_token(user_id: int, password_hash: str, minutes: int = 30) -> str:
    """Single-use password-reset token: becomes invalid as soon as the password changes."""
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "typ": "reset", "pv": password_fingerprint(password_hash),
               "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, get_settings().secret_key, algorithm="HS256")

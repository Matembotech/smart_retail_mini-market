"""Password hashing (Argon2id), JWT access/reauth tokens, and opaque refresh tokens."""

import hashlib
import re
import secrets
import uuid
from datetime import timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import Settings
from app.core.time import utc_now

_password_hasher = PasswordHasher()

_PHONE_CLEAN_RE = re.compile(r"[^\d+]")
_USERNAME_RE = re.compile(r"^[a-z][a-z0-9._-]{2,49}$")


def normalize_username(username: str) -> str:
    """Normalize and validate a login username (lowercase, 3-50 chars, starts with a letter)."""
    cleaned = username.strip().lower()
    if not _USERNAME_RE.fullmatch(cleaned):
        raise ValueError(
            "Username must be 3-50 characters, start with a letter, and contain only "
            "letters, digits, dots, underscores, or hyphens."
        )
    return cleaned


def normalize_email(email: str) -> str:
    return email.strip().lower()


def normalize_phone(phone: str) -> str:
    """Normalize phone numbers by stripping spaces, dashes, and parentheses."""
    cleaned = _PHONE_CLEAN_RE.sub("", phone.strip())
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    digits = cleaned.lstrip("+")
    if len(digits) < 7 or len(digits) > 15 or not digits.isdigit():
        raise ValueError("Phone number must contain between 7 and 15 digits.")
    return cleaned


def normalize_identifier(identifier: str) -> tuple[str, str]:
    """Return ('email' | 'phone' | 'username', normalized_value) for a login identifier."""
    raw = identifier.strip()
    if "@" in raw:
        return "email", normalize_email(raw)
    phone_like = raw.startswith("+") or raw.startswith("00") or raw[0:1].isdigit()
    if not phone_like:
        try:
            return "username", normalize_username(raw)
        except ValueError:
            pass
    return "phone", normalize_phone(raw)


def generate_temporary_password() -> str:
    """Generate a strong one-time password for owner-created/reset employee credentials."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%&*"
    while True:
        candidate = "".join(secrets.choice(alphabet) for _ in range(14))
        if (
            any(ch.islower() for ch in candidate)
            and any(ch.isupper() for ch in candidate)
            and any(ch.isdigit() for ch in candidate)
            and any(not ch.isalnum() for ch in candidate)
        ):
            return candidate


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def generate_refresh_token() -> tuple[str, str]:
    """Return (raw_opaque_token, sha256_hex_digest)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    session_id: uuid.UUID,
    settings: Settings,
) -> tuple[str, int]:
    """Create a short-lived signed JWT access token. Returns (token, expires_in_seconds)."""
    now = utc_now()
    ttl = timedelta(minutes=settings.access_token_expire_minutes)
    expires_at = now + ttl
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "sid": str(session_id),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, int(ttl.total_seconds())


def create_reauth_token(
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    settings: Settings,
) -> tuple[str, int]:
    """Create a very short-lived re-authentication token for sensitive operations (SDD §4.3)."""
    now = utc_now()
    ttl = timedelta(minutes=settings.reauth_token_expire_minutes)
    expires_at = now + ttl
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "type": "reauth",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, int(ttl.total_seconds())


def decode_token(
    token: str, settings: Settings, *, expected_type: str = "access"
) -> dict[str, Any]:
    """Decode and validate a JWT signature, expiry, and token type."""
    payload = jwt.decode(
        token,
        settings.secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "exp", "iat", "type", "sid"]},
    )
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Unexpected token type.")
    return payload

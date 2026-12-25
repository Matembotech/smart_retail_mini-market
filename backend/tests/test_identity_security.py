"""Unit tests for password hashing, JWT tokens, identifier normalization, and rate limiting."""

import uuid

import jwt
import pytest

from app.core.config import Settings
from app.modules.identity.rate_limit import SlidingWindowRateLimiter
from app.modules.identity.security import (
    create_access_token,
    create_reauth_token,
    decode_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    normalize_identifier,
    normalize_phone,
    verify_password,
)


def _settings() -> Settings:
    return Settings(
        app_env="test",
        secret_key="test-secret-key-for-jwt-unit-tests-123456",
        access_token_expire_minutes=15,
        reauth_token_expire_minutes=5,
        _env_file=None,
    )


def test_argon2_hash_and_verify() -> None:
    hashed = hash_password("StrongShopPass!2026")
    assert hashed != "StrongShopPass!2026"
    assert hashed.startswith("$argon2")
    assert verify_password("StrongShopPass!2026", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_identifier_and_phone_normalization() -> None:
    assert normalize_identifier("  Owner@Shop.co.tz ") == ("email", "owner@shop.co.tz")
    assert normalize_identifier("+255 712-345 678") == ("phone", "+255712345678")
    assert normalize_phone("00255 712 345 678") == "+255712345678"
    with pytest.raises(ValueError):
        normalize_phone("123")


def test_refresh_token_generation_and_hashing() -> None:
    raw, digest = generate_refresh_token()
    assert len(raw) >= 32
    assert digest == hash_refresh_token(raw)
    assert digest != raw


def test_access_and_reauth_tokens_validate_type() -> None:
    settings = _settings()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()

    access, ttl = create_access_token(
        user_id=user_id, role="owner", session_id=session_id, settings=settings
    )
    assert ttl == 900
    payload = decode_token(access, settings, expected_type="access")
    assert payload["sub"] == str(user_id)
    assert payload["sid"] == str(session_id)
    assert payload["role"] == "owner"

    with pytest.raises(jwt.InvalidTokenError):
        decode_token(access, settings, expected_type="reauth")

    reauth, reauth_ttl = create_reauth_token(
        user_id=user_id, session_id=session_id, settings=settings
    )
    assert reauth_ttl == 300
    assert decode_token(reauth, settings, expected_type="reauth")["type"] == "reauth"


def test_login_rate_limiter_blocks_after_threshold_and_resets() -> None:
    limiter = SlidingWindowRateLimiter(max_attempts=3, window_seconds=60)
    key = "127.0.0.1:owner@shop.co.tz"
    assert limiter.is_allowed(key) is True
    limiter.record_failure(key)
    limiter.record_failure(key)
    assert limiter.is_allowed(key) is True
    limiter.record_failure(key)
    assert limiter.is_allowed(key) is False
    limiter.reset(key)
    assert limiter.is_allowed(key) is True

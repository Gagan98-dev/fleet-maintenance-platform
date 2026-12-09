import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any


TOKEN_ISSUER = "ev-fastfleet"
TOKEN_AUDIENCE = "ev-fastfleet-api"
PASSWORD_ITERATIONS = 310_000


class TokenError(ValueError):
    pass


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    if len(password) < 12:
        raise ValueError("Passwords must contain at least 12 characters.")
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )
    return "$".join(
        ["pbkdf2_sha256", str(PASSWORD_ITERATIONS), _b64url_encode(salt), _b64url_encode(digest)]
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations_text, salt_text, digest_text = encoded.split("$", 3)
        iterations = int(iterations_text)
        if algorithm != "pbkdf2_sha256" or not 100_000 <= iterations <= 1_000_000:
            return False
        expected = _b64url_decode(digest_text)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), _b64url_decode(salt_text), iterations
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, UnicodeError):
        return False


def create_access_token(
    user_id: int,
    role: str,
    secret: str,
    *,
    ttl_seconds: int = 3600,
    now: int | None = None,
    token_id: str | None = None,
) -> tuple[str, dict[str, Any]]:
    issued_at = int(time.time()) if now is None else int(now)
    payload = {
        "iss": TOKEN_ISSUER,
        "aud": TOKEN_AUDIENCE,
        "sub": str(user_id),
        "role": role,
        "iat": issued_at,
        "exp": issued_at + int(ttl_seconds),
        "jti": token_id or secrets.token_urlsafe(24),
    }
    header = {"alg": "HS256", "typ": "JWT"}
    encoded_header = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
    encoded_payload = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{encoded_header}.{encoded_payload}".encode("ascii")
    signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{encoded_header}.{encoded_payload}.{_b64url_encode(signature)}", payload


def decode_access_token(
    token: str, secret: str, *, now: int | None = None
) -> dict[str, Any]:
    try:
        header_part, payload_part, signature_part = token.split(".")
        signing_input = f"{header_part}.{payload_part}".encode("ascii")
        expected_signature = hmac.new(
            secret.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(_b64url_decode(signature_part), expected_signature):
            raise TokenError("Invalid token signature.")
        header = json.loads(_b64url_decode(header_part))
        payload = json.loads(_b64url_decode(payload_part))
        if header != {"alg": "HS256", "typ": "JWT"}:
            raise TokenError("Unsupported token header.")
        if payload.get("iss") != TOKEN_ISSUER or payload.get("aud") != TOKEN_AUDIENCE:
            raise TokenError("Invalid token issuer or audience.")
        current = int(time.time()) if now is None else int(now)
        issued_at = int(payload["iat"])
        expires_at = int(payload["exp"])
        user_id = int(payload["sub"])
        if user_id <= 0 or issued_at > current + 60 or expires_at <= current:
            raise TokenError("Expired or invalid token.")
        if not isinstance(payload.get("jti"), str) or len(payload["jti"]) < 16:
            raise TokenError("Invalid token identifier.")
        if payload.get("role") not in {"Admin", "Manager", "Operator"}:
            raise TokenError("Invalid token role.")
        return payload
    except TokenError:
        raise
    except (ValueError, TypeError, KeyError, UnicodeError, json.JSONDecodeError) as exc:
        raise TokenError("Malformed access token.") from exc

"""Security utilities: symmetric encryption, HMAC, and secret redaction.

The goal is not to replace a full KMS, but to give the operator a clean,
well-tested primitive for encrypting Pocket Option SSIDs, broker tokens and
similar secrets at rest (e.g. inside SQLite rows, log bundles, or cached
Telegram credentials) without leaking sensitive material into logs.

Design:

* `SecretBox` wraps a cryptography `Fernet` key with safe defaults and
  derives the key deterministically from `Settings.encryption_key`.
* `hash_token()` uses HMAC-SHA256 with the configured `jwt_secret` to produce
  stable, non-reversible lookup keys (e.g. for rate-limiter buckets).
* `redact()` produces a short "prefix***suffix" form for log messages so we
  never emit full secrets.
* The module degrades gracefully when `cryptography` is not installed: it
  falls back to a clearly labeled base64 obfuscation that raises on
  decryption of malformed payloads.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
from typing import Optional

from .exceptions import SecretsError

try:  # optional heavy dep
    from cryptography.fernet import Fernet, InvalidToken
    _HAS_CRYPTOGRAPHY = True
except Exception:  # pragma: no cover - optional
    _HAS_CRYPTOGRAPHY = False
    Fernet = None  # type: ignore[assignment]
    InvalidToken = Exception  # type: ignore[assignment,misc]


_FALLBACK_PREFIX = "omega-b64::"


def _derive_fernet_key(raw_key: str) -> bytes:
    """Derive a 32-byte url-safe base64 key from an arbitrary secret string."""
    if not raw_key:
        raise SecretsError("Encryption key is empty; set ENCRYPTION_KEY.")
    digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


class SecretBox:
    """Symmetric encryption wrapper over Fernet with a safe fallback."""

    def __init__(self, key: str) -> None:
        self._raw_key = key
        self._fernet: Optional["Fernet"] = None
        if _HAS_CRYPTOGRAPHY:
            self._fernet = Fernet(_derive_fernet_key(key))

    # ---------------- public API ----------------

    def encrypt(self, plaintext: str) -> str:
        if not isinstance(plaintext, str):
            raise SecretsError("encrypt() expects a str input.")
        if self._fernet is not None:
            return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")
        # Fallback: XOR+base64 (clearly labelled so it cannot be confused with a real cipher).
        xored = _xor(plaintext.encode("utf-8"), self._raw_key.encode("utf-8"))
        return _FALLBACK_PREFIX + base64.urlsafe_b64encode(xored).decode("ascii")

    def decrypt(self, token: str) -> str:
        if not isinstance(token, str) or not token:
            raise SecretsError("decrypt() expects a non-empty str.")
        if token.startswith(_FALLBACK_PREFIX):
            try:
                blob = base64.urlsafe_b64decode(token[len(_FALLBACK_PREFIX):].encode("ascii"))
                return _xor(blob, self._raw_key.encode("utf-8")).decode("utf-8")
            except Exception as exc:  # pragma: no cover
                raise SecretsError(f"Malformed fallback token: {exc}") from exc
        if self._fernet is None:
            raise SecretsError("cryptography is not installed; cannot decrypt Fernet token.")
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise SecretsError("Invalid or tampered secret token.") from exc


# ---------------- module-level helpers ----------------

def _xor(data: bytes, key: bytes) -> bytes:
    if not key:
        return data
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(data))


def hash_token(value: str, secret: str) -> str:
    """Return a stable HMAC-SHA256 hex digest for `value` under `secret`."""
    if not secret:
        raise SecretsError("HMAC secret is empty; set JWT_SECRET.")
    return hmac.new(secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def redact(value: Optional[str], *, keep: int = 4) -> str:
    """Return a redacted representation safe for logs.

    Example:
        >>> redact("abcdef1234567890")
        'abcd***7890'
    """
    if not value:
        return "<empty>"
    if len(value) <= keep * 2:
        return "*" * len(value)
    return f"{value[:keep]}***{value[-keep:]}"


def generate_key() -> str:
    """Generate a fresh url-safe key suitable for `ENCRYPTION_KEY`."""
    return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")

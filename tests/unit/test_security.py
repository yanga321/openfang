"""Unit tests for :mod:`src.utils.security`."""

from __future__ import annotations

import pytest

from src.utils.exceptions import SecretsError
from src.utils.security import SecretBox, generate_key, hash_token, redact


def test_roundtrip_encryption():
    box = SecretBox(generate_key())
    token = box.encrypt("super-secret")
    assert token != "super-secret"
    assert box.decrypt(token) == "super-secret"


def test_encrypt_rejects_non_string():
    box = SecretBox(generate_key())
    with pytest.raises(SecretsError):
        box.encrypt(12345)  # type: ignore[arg-type]


def test_tampered_token_is_rejected():
    box = SecretBox(generate_key())
    token = box.encrypt("data")
    # Flip a character toward the end of the payload.
    bad = token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1]
    with pytest.raises(SecretsError):
        box.decrypt(bad)


def test_hash_token_is_deterministic_and_long():
    digest = hash_token("user-42", "secret")
    assert digest == hash_token("user-42", "secret")
    assert len(digest) == 64  # SHA-256 hex


def test_hash_token_requires_secret():
    with pytest.raises(SecretsError):
        hash_token("x", "")


@pytest.mark.parametrize(
    "value,expected",
    [
        ("", "<empty>"),
        ("short", "*****"),
        ("abcdefghij", "abcd***ghij"),
    ],
)
def test_redact(value, expected):
    assert redact(value) == expected

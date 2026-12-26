"""Named-user password hashing and role permission definitions."""
from __future__ import annotations

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


PASSWORD_HASHER = PasswordHasher(time_cost=3, memory_cost=65_536, parallelism=2)
_DUMMY_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": frozenset({
        "dashboard.read",
        "transaction.read", "transaction.create", "transaction.export",
        "case.read", "case.create", "case.update", "case.evidence",
        "audit.read", "audit.verify", "user.manage",
    }),
    "investigator": frozenset({
        "dashboard.read",
        "transaction.read", "transaction.create", "transaction.export",
        "case.read", "case.create", "case.update", "case.evidence",
        "audit.read", "audit.verify",
    }),
    "analyst": frozenset({
        "dashboard.read",
        "transaction.read", "transaction.create", "transaction.export",
        "case.read", "case.create", "case.update", "case.evidence",
    }),
    "viewer": frozenset({
        "dashboard.read",
        "transaction.read", "transaction.export",
        "case.read", "case.evidence",
    }),
}


def hash_password(password: str) -> str:
    """Hash a password with Argon2id using the current recommended parameters."""
    return PASSWORD_HASHER.hash(password)


def verify_password(password: str, encoded_hash: str | None) -> bool:
    """Verify an Argon2 password hash without leaking mismatch/format exceptions."""
    candidate = encoded_hash or _DUMMY_HASH
    try:
        valid = PASSWORD_HASHER.verify(candidate, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    return bool(valid and encoded_hash)

"""Argon2id with bounded input and a local common-password blocklist."""

from pathlib import Path

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError

HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, type=Type.ID)
COMMON = frozenset(Path(__file__).with_name("common-passwords.txt").read_text().splitlines())


def validate_password(value: str):
    if not 12 <= len(value) <= 128:
        raise ValueError("Use a password between 12 and 128 characters")
    if value.casefold() in COMMON:
        raise ValueError("Choose a less common password")


def hash_password(value: str) -> str:
    validate_password(value)
    return HASHER.hash(value)


def verify_password(encoded: str, value: str) -> bool:
    if len(value) > 128:
        return False
    try:
        return HASHER.verify(encoded, value)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(encoded: str) -> bool:
    return HASHER.check_needs_rehash(encoded)

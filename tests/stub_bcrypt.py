"""TEST-ONLY stand-in used when the real `bcrypt` package is not installed.

It mimics the bcrypt API (gensalt / hashpw / checkpw) with salted SHA-256 so
the application logic (lockout, sessions, registration...) can still be tested.
It is NOT secure and is never used by the application when bcrypt is
installed. Tests that need real bcrypt are skipped when this stub is active.
"""
import hashlib
import os

IS_STUB = True


def gensalt(rounds: int = 12) -> bytes:
    return b"$2b$%02d$" % rounds + os.urandom(8).hex().encode()


def hashpw(password: bytes, salt: bytes) -> bytes:
    head = salt[:len(b"$2b$12$") + 16]
    return head + hashlib.sha256(head + password).hexdigest().encode()


def checkpw(password: bytes, hashed: bytes) -> bool:
    head = hashed[:len(b"$2b$12$") + 16]
    return hashpw(password, head) == hashed

"""Field-level encryption (Feature 7) using Fernet from the `cryptography`
library: AES-128-CBC for confidentiality plus HMAC-SHA256 for integrity.

The key lives outside the database and outside the source code, either in the
SSRS_ENCRYPTION_KEY environment variable or in a key file that is excluded
from version control. The application refuses to run without it.
"""
import json
import os
from functools import lru_cache
from typing import Any, Optional

from cryptography.fernet import Fernet, InvalidToken

from .. import config


class KeyMissingError(RuntimeError):
    pass


class DecryptionError(RuntimeError):
    """Raised when stored data cannot be decrypted (wrong key or tampering)."""


def generate_key_file(path=None, overwrite: bool = False):
    path = path or config.key_file()
    if path.exists() and not overwrite:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(Fernet.generate_key())
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def _load_key() -> bytes:
    env = os.environ.get("SSRS_ENCRYPTION_KEY")
    if env:
        return env.encode()
    path = config.key_file()
    if path.exists():
        return path.read_bytes().strip()
    raise KeyMissingError(
        "Encryption key not found. Run `python scripts/setup_demo.py` or set "
        "SSRS_ENCRYPTION_KEY. The application will not start without a key."
    )


@lru_cache(maxsize=4)
def _fernet_for(key: bytes) -> Fernet:
    return Fernet(key)


def get_fernet() -> Fernet:
    return _fernet_for(_load_key())


def reset_cache() -> None:
    _fernet_for.cache_clear()


def encrypt_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    return get_fernet().encrypt(str(value).encode("utf-8")).decode("ascii")


def decrypt_text(token: Optional[str]) -> Optional[str]:
    if token is None:
        return None
    try:
        return get_fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError) as exc:
        raise DecryptionError("Stored value failed integrity check or key is wrong.") from exc


def encrypt_number(value: Optional[float]) -> Optional[str]:
    return None if value is None else encrypt_text(repr(float(value)))


def decrypt_number(token: Optional[str]) -> Optional[float]:
    text = decrypt_text(token)
    return None if text is None else float(text)


def encrypt_json(obj: Any) -> str:
    return encrypt_text(json.dumps(obj))


def decrypt_json(token: str) -> Any:
    return json.loads(decrypt_text(token))

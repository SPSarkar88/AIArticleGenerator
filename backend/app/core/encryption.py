from __future__ import annotations

import base64
import hashlib
import os
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class SecretStoreError(RuntimeError):
    pass


class SecretStore:
    """Small Fernet-backed secret store for local, single-user deployments.

    The encryption key comes from SECRET_KEY when set, otherwise a random key is
    generated once under the OS user's local application directory. Secrets are
    only decrypted server-side and are never included in API responses.
    """

    def __init__(self, key: bytes) -> None:
        self._fernet = Fernet(key)

    @classmethod
    def from_settings(cls) -> SecretStore:
        settings = get_settings()
        if settings.secret_key:
            digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
            return cls(base64.urlsafe_b64encode(digest))

        key_path = settings.secrets_path / "fernet.key"
        key_path.parent.mkdir(parents=True, exist_ok=True)
        if key_path.exists():
            key = key_path.read_bytes().strip()
        else:
            key = Fernet.generate_key()
            key_path.write_bytes(key + b"\n")
            try:
                os.chmod(key_path, 0o600)
            except OSError:
                pass
        return cls(key)

    def encrypt(self, value: str | None) -> str | None:
        if not value:
            return None
        return self._fernet.encrypt(value.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str | None) -> str | None:
        if not token:
            return None
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError) as exc:
            raise SecretStoreError("Unable to decrypt stored provider credential") from exc


@lru_cache
def get_secret_store() -> SecretStore:
    return SecretStore.from_settings()


def mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    return "••••" + value[-4:] if len(value) > 4 else "••••"

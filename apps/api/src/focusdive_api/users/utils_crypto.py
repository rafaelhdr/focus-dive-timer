"""Encryption of third-party tokens (e.g. the Slack user token) at rest.

Keys come from ``FOCUSDIVE_TOKEN_ENCRYPTION_KEYS``: a comma-separated list of
Fernet keys. The first key encrypts; every key can decrypt, so a new key can be
prepended to rotate without breaking existing ciphertexts.

Tokens written before this setting existed were encrypted with a key derived
from the JWT secret. That legacy key is kept as a decrypt-only fallback (unless
``FOCUSDIVE_TOKEN_ENCRYPTION_LEGACY_FALLBACK=false``) so existing users stay
connected. It is only used to encrypt when no dedicated key is configured.
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from focusdive_api.core.settings import settings

__all__ = ["InvalidToken", "decrypt_token", "encrypt_token", "get_fernet"]


def _legacy_fernet() -> Fernet:
    secret = settings.jwt_secret.get_secret_value().encode("utf-8")
    hashed = hashlib.sha256(secret).digest()[:32]
    return Fernet(base64.urlsafe_b64encode(hashed))


def get_fernet() -> MultiFernet:
    fernets = [Fernet(key) for key in settings.token_encryption_key_list()]
    if not fernets or settings.token_encryption_legacy_fallback:
        fernets.append(_legacy_fernet())
    return MultiFernet(fernets)


def encrypt_token(token: str) -> str:
    return get_fernet().encrypt(token.encode()).decode()


def decrypt_token(token: str) -> str:
    """Decrypt a stored token. Raises ``InvalidToken`` if no key matches."""
    return get_fernet().decrypt(token.encode()).decode()

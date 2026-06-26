import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_GCM_PREFIX = b"gcm:"


def _aes_key() -> bytes:
    return hashlib.sha256(settings.aes_encryption_key.encode()).digest()


def _fernet() -> Fernet:
    import base64
    return Fernet(base64.urlsafe_b64encode(_aes_key()))


def encrypt_pii(value: str) -> bytes:
    """AES-256-GCM encryption for PII at rest (NFR-06)."""
    nonce = os.urandom(12)
    ciphertext = AESGCM(_aes_key()).encrypt(nonce, value.encode(), None)
    return _GCM_PREFIX + nonce + ciphertext


def decrypt_pii(token: bytes) -> str:
    if token.startswith(_GCM_PREFIX):
        raw = token[len(_GCM_PREFIX):]
        nonce, ciphertext = raw[:12], raw[12:]
        return AESGCM(_aes_key()).decrypt(nonce, ciphertext, None).decode()
    return _fernet().decrypt(token).decode()


def hash_phone(phone: str) -> str:
    normalized = phone.strip().replace(" ", "")
    return hashlib.sha256(normalized.encode()).hexdigest()


def create_access_token(subject: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": subject, "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None


def generate_otp() -> str:
    return f"{secrets.randbelow(900000) + 100000:06d}"

"""Segurança, autenticação por sessão assinada, criptografia LGPD e auditoria imutável."""
import base64
import hashlib
import hmac
import json
import os
from typing import Any, Optional

from fastapi import Depends, HTTPException, Request, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from app.config import SECRET_KEY, SESSION_COOKIE_NAME, SESSION_MAX_AGE_SECONDS
from app.database import get_db
from app.models import AuditLog, User

_serializer = URLSafeTimedSerializer(SECRET_KEY, salt="pedagogico-session")


def hash_password(password: str) -> str:
    """Gera hash seguro PBKDF2-HMAC-SHA256 com salt aleatório."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica senha contra hash PBKDF2-HMAC-SHA256 em tempo constante."""
    try:
        algo, salt_b64, dk_b64 = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected_dk = base64.b64decode(dk_b64)
        actual_dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        return hmac.compare_digest(actual_dk, expected_dk)
    except Exception:
        return False


def _derive_key_stream(nonce: bytes, length: int) -> bytes:
    """Deriva stream pseudoaleatório autenticado via HMAC-SHA256 para proteção de campos sensíveis."""
    out = bytearray()
    counter = 0
    master = hashlib.sha256(SECRET_KEY.encode("utf-8")).digest()
    while len(out) < length:
        block = hmac.new(master, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_sensitive(plaintext: Optional[str]) -> Optional[str]:
    """Criptografa dados sensíveis (LGPD) com nonce + HMAC de integridade."""
    if not plaintext:
        return None
    raw = plaintext.encode("utf-8")
    nonce = os.urandom(16)
    stream = _derive_key_stream(nonce, len(raw))
    cipher = bytes(a ^ b for a, b in zip(raw, stream))
    mac = hmac.new(
        hashlib.sha256(SECRET_KEY.encode("utf-8")).digest(),
        nonce + cipher,
        hashlib.sha256,
    ).digest()
    payload = nonce + mac + cipher
    return "enc:" + base64.urlsafe_b64encode(payload).decode("ascii")


def decrypt_sensitive(ciphertext: Optional[str]) -> Optional[str]:
    """Descriptografa dados sensíveis verificando autenticidade."""
    if not ciphertext:
        return None
    if not ciphertext.startswith("enc:"):
        return ciphertext
    try:
        payload = base64.urlsafe_b64decode(ciphertext[4:].encode("ascii"))
        nonce, mac, cipher = payload[:16], payload[16:48], payload[48:]
        expected_mac = hmac.new(
            hashlib.sha256(SECRET_KEY.encode("utf-8")).digest(),
            nonce + cipher,
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(mac, expected_mac):
            return "[dado protegido]"
        stream = _derive_key_stream(nonce, len(cipher))
        raw = bytes(a ^ b for a, b in zip(cipher, stream))
        return raw.decode("utf-8")
    except Exception:
        return "[dado protegido]"


def create_session_token(user: User) -> str:
    return _serializer.dumps({"uid": user.id, "role": user.role})


def decode_session_token(token: str) -> Optional[dict]:
    try:
        return _serializer.loads(token, max_age=SESSION_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Autenticação necessária.")
    data = decode_session_token(token)
    if not data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sessão expirada ou inválida.")
    user = db.query(User).filter(User.id == data.get("uid"), User.active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuário inativo ou não encontrado.")
    return user


def require_roles(*allowed_roles: str):
    """Dependência para controle de acesso baseado em perfil (RBAC)."""
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Você não possui permissão para realizar esta operação.",
            )
        return current_user

    return _checker


def log_audit(
    db: Session,
    actor: Optional[User],
    action: str,
    entity_type: str,
    entity_id: Any = None,
    details: Optional[dict] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    """Registra evento imutável na trilha de auditoria."""
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_name=actor.name if actor else "Sistema",
        actor_role=actor.role if actor else "sistema",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details_json=json.dumps(details or {}, ensure_ascii=False, default=str),
        ip_address=ip_address,
    )
    db.add(entry)
    db.flush()
    return entry

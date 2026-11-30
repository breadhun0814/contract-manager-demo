import hashlib
import hmac
import secrets
import time

from fastapi import HTTPException
from sqlalchemy import and_, select

from store import access, contracts, sessions, users


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{digest.hex()}"


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def login(connection, name, password):
    user = connection.execute(select(users).where(users.c.name == name)).mappings().first()
    stored = user["password"] if user else "00" * 16 + ":invalid"
    if not hmac.compare_digest(stored, password_hash(password, stored.split(":")[0])):
        raise HTTPException(401, "계정 또는 비밀번호를 확인하세요.")
    token = secrets.token_urlsafe(32)
    connection.execute(sessions.insert().values(user_id=user["id"], digest=digest(token),
                                                expires=int(time.time()) + 12 * 3600))
    return {"token": token, "name": user["name"], "role": user["role"]}


def identity(connection, request):
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        query = select(users.c.id, users.c.name, users.c.role).join(sessions).where(
            sessions.c.digest == digest(header[7:]), sessions.c.expires > int(time.time()))
        user = connection.execute(query).mappings().first()
        if user:
            return user
    raise HTTPException(401, "로그인이 필요합니다.")


def scope(user):
    if user["role"] == "admin":
        return True
    shared = select(access.c.contract_id).where(access.c.user_id == user["id"])
    return (contracts.c.owner == user["id"]) | contracts.c.id.in_(shared)


def require_contract(connection, user, identifier, lock=False):
    query = select(contracts).where(and_(contracts.c.id == identifier, scope(user)))
    row = connection.execute(query.with_for_update() if lock else query).mappings().first()
    if not row:
        raise HTTPException(404, "계약을 찾을 수 없습니다.")
    return row


def require_role(user, *roles):
    if user["role"] not in ("admin", *roles):
        raise HTTPException(403, "이 작업을 할 권한이 없습니다.")


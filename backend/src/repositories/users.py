from sqlalchemy import select, update

from src.constants import Action, Role
from src.database import engine
from src.models import users
from src.repositories.audit import record
from src.security.passwords import hash_password


def get_user(email: str):
    with engine.connect() as connection:
        return connection.execute(select(users).where(users.c.email == email)).mappings().first()


def list_users():
    query = select(users.c.email, users.c.role, users.c.institution, users.c.can_audit).order_by(
        users.c.email,
    )
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(query).mappings()]


def create_user(email: str, role: Role, institution: str | None, password: str, actor: str):
    with engine.begin() as connection:
        connection.execute(users.insert().values(
            email=email, role=role, institution=institution, can_audit=True,
            password_hash=hash_password(password),
        ))
        record(connection, actor, Action.USER_UPDATED, email)
    return {"email": email, "role": role, "institution": institution, "can_audit": True}


def set_audit_access(email: str, enabled: bool, actor: str):
    """Grant or revoke a user's difference-sheet access.

    The flag is checked on every request, so revoking it also blocks evidence
    that was generated before the revocation.
    """
    with engine.begin() as connection:
        row = connection.execute(select(users).where(users.c.email == email)).mappings().first()
        if row is None:
            return None
        connection.execute(update(users).where(users.c.email == email).values(can_audit=enabled))
        record(connection, actor, Action.USER_UPDATED, email)
        return {"email": email, "role": Role(row["role"]), "can_audit": enabled,
                "institution": row["institution"]}

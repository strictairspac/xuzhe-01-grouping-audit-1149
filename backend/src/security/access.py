from dataclasses import dataclass

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError

from src.constants import BATCH_READERS, Role, WRITERS
from src.repositories.users import get_user
from src.security.tokens import subject


@dataclass(frozen=True)
class Actor:
    email: str
    role: Role
    institution: str | None
    can_audit: bool


bearer = HTTPBearer(auto_error=False)


def actor(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Actor:
    try:
        username = subject(credentials.credentials) if credentials else None
    except InvalidTokenError:
        username = None
    user = get_user(username) if username else None
    if user is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    return Actor(user["email"], Role(user["role"]), user["institution"], bool(user["can_audit"]))


def can_write(current: Actor = Depends(actor)) -> Actor:
    if current.role not in WRITERS:
        raise HTTPException(403, "Operator or admin role required")
    return current


def can_audit(current: Actor = Depends(actor)) -> Actor:
    """Required for reading difference sheets and exporting evidence.

    Revoking the flag takes effect immediately, including for evidence that was
    generated while the user still had access. Accounts not bound to an
    institution only see the whole batch when finance or admin; everyone else
    must be scoped to a single institution.
    """
    if not current.can_audit:
        raise HTTPException(403, "Difference-sheet access has been revoked")
    if current.institution is None and current.role not in BATCH_READERS:
        raise HTTPException(403, "Institution account required for difference sheets")
    return current


def is_admin(current: Actor = Depends(can_audit)) -> Actor:
    if current.role != Role.ADMIN:
        raise HTTPException(403, "Admin role required")
    return current

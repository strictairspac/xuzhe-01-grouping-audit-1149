from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError

from src.repositories.users import create_user, list_users, set_audit_access
from src.security.access import Actor, is_admin
from src.constants import Role, WRITERS


router = APIRouter(prefix="/api/users", tags=["users"])


class AccessUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=160, pattern=r"^[^\s@]+@[^\s@]+$")
    can_audit: bool


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=160, pattern=r"^[^\s@]+@[^\s@]+$")
    role: Role
    institution: str | None = Field(default=None, min_length=1, max_length=40)
    password: str = Field(min_length=8, max_length=256)


@router.get("", dependencies=[Depends(is_admin)])
def users():
    return {"items": list_users()}


@router.post("", status_code=201)
def add(body: UserCreate, current: Actor = Depends(is_admin)):
    if body.role in WRITERS or body.role == Role.FINANCE:
        if body.institution is not None:
            raise HTTPException(422, "Batch-level roles cannot be bound to an institution")
    try:
        return create_user(body.email, body.role, body.institution, body.password, current.email)
    except IntegrityError as error:
        raise HTTPException(409, "User already exists") from error


@router.post("/access")
def update_access(body: AccessUpdate, current: Actor = Depends(is_admin)):
    updated = set_audit_access(body.email, body.can_audit, current.email)
    if updated is None:
        raise HTTPException(404, "User not found")
    return updated

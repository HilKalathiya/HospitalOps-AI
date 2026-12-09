"""
HospitalOps AI — User administration endpoints.

Admins can list users, create accounts, change roles and deactivate
accounts. Password hashes never leave the server. An admin cannot
demote or deactivate their own account, so the system always keeps at
least the admin who is making the change.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from app.api.dependencies import get_user_repository, require_permission
from app.core.security import get_password_hash, get_permissions_for_role
from app.models.user import Role, UserCreate, UserDocument, UserRead
from app.repositories.users import UserRepository

router = APIRouter()


class UserUpdate(BaseModel):
    role: Role | None = None
    department_id: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None


def _to_read(user: UserDocument) -> UserRead:
    data = user.model_dump()
    data["permissions"] = get_permissions_for_role(user.role)
    return UserRead(**data)


@router.get("", response_model=list[UserRead], summary="List all users")
async def list_users(
    _: Annotated[UserDocument, Depends(require_permission("users.read"))],
    repo: Annotated[UserRepository, Depends(get_user_repository)],
) -> list[UserRead]:
    return [_to_read(u) for u in await repo.list_users()]


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED, summary="Create a user")
async def create_user(
    body: UserCreate,
    _: Annotated[UserDocument, Depends(require_permission("users.manage"))],
    repo: Annotated[UserRepository, Depends(get_user_repository)],
) -> UserRead:
    email = body.email.strip().lower()
    if await repo.find_by_email(email):
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists.")
    user = UserDocument(
        user_id=str(uuid.uuid4()),
        email=email,
        name=body.name.strip(),
        password_hash=get_password_hash(body.password),
        role=body.role,
        department_id=body.department_id,
    )
    try:
        await repo.create_user(user)
    except DuplicateKeyError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists.") from exc
    return _to_read(user)


@router.patch("/{user_id}", response_model=UserRead, summary="Change a user's role, department or status")
async def update_user(
    user_id: str,
    body: UserUpdate,
    admin: Annotated[UserDocument, Depends(require_permission("users.manage"))],
    repo: Annotated[UserRepository, Depends(get_user_repository)],
) -> UserRead:
    target = await repo.find_by_user_id(user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")
    fields = body.model_dump(exclude_unset=True)
    if user_id == admin.user_id and (
        fields.get("is_active") is False or ("role" in fields and fields["role"] != admin.role)
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot demote or deactivate your own account.")
    if "role" in fields and fields["role"] is not None:
        fields["role"] = fields["role"].value
    updated = await repo.update_fields(user_id, fields)
    assert updated is not None
    return _to_read(updated)

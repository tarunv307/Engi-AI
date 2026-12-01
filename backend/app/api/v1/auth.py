from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    create_token,
    decode_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.models import AuditEvent, Organization, User

router = APIRouter(prefix="/auth", tags=["Authentication & Users"])

VALID_ROLES = [
    "Administrator",
    "Lead Engineer",
    "Mechanical Engineer",
    "Reviewer",
    "Procurement Officer",
    "Viewer",
]

SELF_REGISTER_ROLES = [
    "Mechanical Engineer",
    "Reviewer",
    "Procurement Officer",
    "Viewer",
]


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str
    password: str
    role_name: str = "Mechanical Engineer"
    organization_name: Optional[str] = "Default Engineering Org"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    if payload.role_name not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Choose from: {SELF_REGISTER_ROLES}")
    if payload.role_name not in SELF_REGISTER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Self-registration is not permitted for privileged role '{payload.role_name}'.",
        )
    if len(payload.password or "") < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters long")

    org = db.query(Organization).filter(Organization.name == payload.organization_name).first()
    if not org:
        slug = (payload.organization_name or "default").lower().replace(" ", "-")[:60]
        org = Organization(name=payload.organization_name or "Default Engineering Org", slug=slug)
        db.add(org)
        db.flush()

    user = User(
        organization_id=org.id,
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role_name=payload.role_name,
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(
        AuditEvent(
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role_name,
            action="USER_REGISTERED",
            entity_type="User",
            entity_id=user.id,
            details=f"Registered account as {user.role_name}",
        )
    )
    db.commit()
    db.refresh(user)

    access_token = create_token(str(user.id), user.role_name, "access")
    refresh_token = create_token(str(user.id), user.role_name, "refresh")
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role_name": user.role_name,
        },
    }


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    db.add(
        AuditEvent(
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role_name,
            action="USER_LOGIN",
            entity_type="User",
            entity_id=user.id,
            details="JWT login succeeded",
        )
    )
    db.commit()

    return {
        "access_token": create_token(str(user.id), user.role_name, "access"),
        "refresh_token": create_token(str(user.id), user.role_name, "refresh"),
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role_name": user.role_name,
        },
    }


@router.post("/refresh")
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    data = decode_token(payload.refresh_token)
    if data.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = db.query(User).filter(User.id == int(data["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return {
        "access_token": create_token(str(user.id), user.role_name, "access"),
        "refresh_token": create_token(str(user.id), user.role_name, "refresh"),
        "token_type": "bearer",
    }


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role_name": current_user.role_name,
        "organization_id": current_user.organization_id,
    }


@router.post("/logout")
def logout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.add(
        AuditEvent(
            actor_id=current_user.id,
            actor_email=current_user.email,
            actor_role=current_user.role_name,
            action="USER_LOGOUT",
            entity_type="User",
            entity_id=current_user.id,
            details="User logged out",
        )
    )
    db.commit()
    return {"status": "logged_out"}


@router.get("/users")
def list_users(
    current_user: User = Depends(require_roles(["Administrator", "Lead Engineer"])),
    db: Session = Depends(get_db),
):
    q = db.query(User)
    if current_user.organization_id is not None:
        q = q.filter(User.organization_id == current_user.organization_id)
    users = q.all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role_name": u.role_name,
            "is_active": u.is_active,
        }
        for u in users
    ]

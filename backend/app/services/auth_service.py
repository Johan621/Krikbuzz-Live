from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import User
from app.schemas.schemas import AuthResponse, LoginRequest, SignupRequest, UserOut
from app.services.audit_service import log_audit


def register_user(db: Session, payload: SignupRequest) -> AuthResponse:
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=normalized_email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        role="fan",  # Always assign fan role on public signup; never trust client role
    )
    db.add(user)
    db.flush()
    log_audit(db, action="auth.signup", user_id=user.id, details=f"email={normalized_email}")
    db.commit()
    db.refresh(user)

    token = create_access_token(user_id=user.id, email=user.email, role=user.role, name=user.name)
    return AuthResponse(token=token, user=UserOut.model_validate(user))


def authenticate_user(db: Session, payload: LoginRequest) -> AuthResponse:
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    log_audit(db, action="auth.login", user_id=user.id)
    db.commit()

    token = create_access_token(user_id=user.id, email=user.email, role=user.role, name=user.name)
    return AuthResponse(token=token, user=UserOut.model_validate(user))


def ensure_seed_admin(db: Session, email: str, password: str, name: str) -> User:
    from sqlalchemy.exc import IntegrityError

    normalized = email.strip().lower()
    existing = db.query(User).filter(User.email == normalized).first()
    if existing:
        return existing
    admin = User(
        email=normalized,
        name=name,
        password_hash=hash_password(password),
        role="admin",
    )
    db.add(admin)
    try:
        db.commit()
        db.refresh(admin)
        return admin
    except IntegrityError:
        db.rollback()
        return db.query(User).filter(User.email == normalized).first()

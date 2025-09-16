"""Authentication utilities and routes for the API.

This module provides password hashing/verification, JWT token creation and
validation, user authentication helpers, and FastAPI routes for registration,
login, and token refresh. It also exposes dependencies to fetch the current
user and to restrict routes to admin users only.
"""

import os
from datetime import datetime, timedelta
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, APIRouter
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jwt.exceptions import InvalidTokenError
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .schemas import UserCreate, TokenResponse, RefreshTokenRequest
from .logging_config import security_logger


SECRET_KEY = os.getenv("JWT_SECRET")
if SECRET_KEY is None:
    raise RuntimeError("JWT_SECRET environment variable not set!")


ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a hashed password.

    Parameters:
        plain_password: The user-provided plaintext password.
        hashed_password: The stored password hash.

    Returns:
        bool: True if the password matches, False otherwise.
    """
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Generate a secure hash for a plaintext password.

    Parameters:
        password: The plaintext password to hash.

    Returns:
        str: The hashed password.
    """
    return pwd_context.hash(password)


def create_token(data: dict, expires_delta: timedelta, token_type: str) -> str:
    """Create a signed JWT with an expiration and type.

    Parameters:
        data: Claims to include in the token payload.
        expires_delta: How long until the token expires.
        token_type: Token type label (e.g., "access" or "refresh").

    Returns:
        str: Encoded JWT string.
    """
    to_encode = data.copy()
    expire = datetime.utcnow() + expires_delta
    to_encode.update({"exp": expire, "type": token_type})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def create_access_token(subject: str) -> str:
    """Create a short-lived access token for the given subject."""
    return create_token({"sub": subject}, timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES), token_type="access")


def create_refresh_token(subject: str) -> str:
    """Create a longer-lived refresh token for the given subject."""
    return create_token({"sub": subject}, timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS), token_type="refresh")


def get_user_by_username(db: Session, username: str) -> Optional[User]:
    """Retrieve a user by username.

    Parameters:
        db: SQLAlchemy session.
        username: The username to search for.

    Returns:
        Optional[User]: The matching user or None.
    """
    return db.query(User).filter(User.username == username).first()


def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
    """Authenticate a user by verifying credentials and active status.

    Parameters:
        db: SQLAlchemy session.
        username: The username to authenticate.
        password: The plaintext password to verify.

    Returns:
        Optional[User]: The authenticated active user, or None on failure.
    """
    user = get_user_by_username(db, username)
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    if not user.is_active:
        return None
    return user


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    """Dependency that returns the current authenticated user from a Bearer token.

    Parameters:
        token: OAuth2 Bearer token extracted from the Authorization header.
        db: SQLAlchemy session provided by dependency.

    Returns:
        User: The current active user.

    Raises:
        HTTPException: 401 for invalid, missing, or non-access tokens, or if the
        user does not exist or is inactive.
    """
    credentials_exception = HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        token_type = payload.get("type")
        if token_type != "access":
            raise credentials_exception
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception
    user = get_user_by_username(db, username)
    if user is None or not user.is_active:
        raise credentials_exception
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Dependency that ensures the current user has admin privileges.

    Parameters:
        current_user: Injected current user.

    Returns:
        User: The same user if they are an admin.

    Raises:
        HTTPException: 403 if the user lacks admin privileges.
    """
    if not getattr(current_user, "is_admin", 0):
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return current_user


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201)
def register_user(user: UserCreate, db: Session = Depends(get_db)):
    """Register a new user account.

    Parameters:
        user: Request body validated by `UserCreate`.
        db: SQLAlchemy session provided by dependency.

    Returns:
        dict: The created user's basic information (`id`, `username`, `created_at`).

    Raises:
        HTTPException: 400 if the username is already registered.
    """
    existing = get_user_by_username(db, user.username)
    if existing:
        raise HTTPException(status_code=400, detail="Username already registered")
    db_user = User(
        username=user.username,
        hashed_password=get_password_hash(user.password),
        is_admin=False,  # Prevent setting admin status on public registration
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return {"id": db_user.id, "username": db_user.username, "created_at": db_user.created_at}


@router.post("/login", response_model=TokenResponse)
def login_for_tokens(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Authenticate a user and return access and refresh tokens.

    Parameters:
        form_data: OAuth2 username/password form.
        db: SQLAlchemy session provided by dependency.

    Returns:
        TokenResponse: Access and refresh JWTs.

    Raises:
        HTTPException: 400 if credentials are invalid.
    """
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        security_logger.warning(f"Failed login attempt for username: {form_data.username}")
        raise HTTPException(status_code=400, detail="Incorrect username or password")
    access_token = create_access_token(user.username)
    refresh_token = create_refresh_token(user.username)
    security_logger.info({"message": "User logged in successfully", "username": user.username})
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    """Refresh access and refresh tokens using a valid refresh token.

    Parameters:
        payload: Request body containing `refresh_token`.
        db: SQLAlchemy session provided by dependency.

    Returns:
        TokenResponse: New access and refresh JWTs.

    Raises:
        HTTPException: 401 if the token is invalid, wrong type, or the user
        does not exist/is inactive.
    """
    try:
        decoded = jwt.decode(payload.refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
        if decoded.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Invalid token type")
        username = decoded.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="Invalid token payload")
    except InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = get_user_by_username(db, username)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    access_token = create_access_token(username)
    refresh_token = create_refresh_token(username)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)

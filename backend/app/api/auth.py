from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import (
    end_session,
    get_current_user,
    hash_password,
    start_session,
    verify_password,
)
from ..database import get_db
from ..models import User
from ..schemas import Credentials

router = APIRouter(
    prefix="/auth",
    tags=["Accounts"],
)

MIN_PASSWORD_LENGTH = 8

def _clean_email(email):
    """Lowercase and trim the email, and do a basic format check."""
    email = email.strip().lower()

    # Basic check: something@something.something (no spaces)
    name, at, domain = email.partition("@")
    if not name or not at or "." not in domain or " " in email:
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return email

def _user_info(user):
    """Only send safe fields to the browser (never the password hash)."""
    return {"id": user.id, "email": user.email, "role": user.role}

# Create a consumer account and log the user in right away
@router.post("/register", status_code=201)
def register(
    body: Credentials,
    response: Response,
    db: Session = Depends(get_db),
):
    # Check the email and password
    email = _clean_email(body.email)
    if len(body.password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Password must be at least {MIN_PASSWORD_LENGTH} characters.",
        )

    # Each email can only have one account
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists. Please log in.",
        )

    # Save the user (always a consumer) with a hashed password
    user = User(email=email, password_hash=hash_password(body.password), role="consumer")
    db.add(user)
    db.commit()

    # Log them in by setting the session cookie
    start_session(db, user, response)
    return _user_info(user)


# Check the password and set the session cookie
@router.post("/login")
def login(
    body: Credentials,
    response: Response,
    db: Session = Depends(get_db),
):
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))

    # Error message
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")

    start_session(db, user, response)
    return _user_info(user)

# Delete this browser's session
@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    end_session(db, request, response)
    return {"status": "logged out"}

# Return the logged-in user
@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return _user_info(user)

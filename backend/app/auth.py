# Authentication for password hashing, login sessions, and the 
# get_current_user / require_admin checks used to protect endpoints

import hashlib
import hmac
import os
import secrets

from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from .database import get_db
from .models import User, UserSession

# Name of the cookie that holds the session token
SESSION_COOKIE = "session_token" 

# How long a login lasts before the user has to log in again
SESSION_DAYS = 7

# Secure cookies only sent over HTTPS
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

# Repeating the hash many times makes guessing slow
HASH_ITERATIONS = 600_000

# Passwords
def hash_password(password):
    """Return a string like "pbkdf2_sha256$600000$<salt>$<hash>"."""
    
    # A random salt makes two users with the same password get different hashes
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt, HASH_ITERATIONS
    )
    
    # Store everything needed to check the password later in one string
    return f"pbkdf2_sha256${HASH_ITERATIONS}${salt.hex()}${digest.hex()}"

def verify_password(password, stored_hash):
    """Hash the typed password the same way and compare."""

    # Split the stored string back into its parts
    _, iterations, salt_hex, digest_hex = stored_hash.split("$")
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations)
    )
    
    return hmac.compare_digest(digest.hex(), digest_hex)

# Sessions
def _hash_token(token):
    """Only a hash of the token is stored in the database."""
    return hashlib.sha256(token.encode()).hexdigest()

def start_session(db, user, response):
    """Create a session row and send its token to the browser as a cookie."""
    
    # Step 1: make a long random token
    token = secrets.token_urlsafe(32)

    # Step 2: save its hash with an expiry time
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    db.add(UserSession(
        user_id=user.id,
        token_hash=_hash_token(token),
        expires_at=expires_at,
    ))
    db.commit()

    # Step 3: give the browser the real token in a cookie
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 60 * 60,
        httponly=True, # Can't be read by JS
        samesite="lax", # Other sites can't use it
        secure=COOKIE_SECURE,
    )

def end_session(db, request, response):
    """Delete this browser's session (log out) and clear its cookie."""
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        session = db.scalar(
            select(UserSession).where(UserSession.token_hash == _hash_token(token))
        )
        if session:
            db.delete(session)
            db.commit()
    response.delete_cookie(SESSION_COOKIE)

# Endpoint protection
def get_current_user(request: Request, db: Session = Depends(get_db)):
    """Return the logged-in user, or stop the request with 401.

    Add `user: User = Depends(get_current_user)` to any endpoint to protect it.
    """

    # Step 1: browser sends the cookie automatically
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Please log in.")

    # Step 2: find the matching session
    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == _hash_token(token))
    )

    # Step 3: reject missing or expired sessions
    if session is None or session.expires_at < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=401,
            detail="Your session has expired. Please log in again.",
        )

    # Step 4: return the user who owns the session
    user = db.get(User, session.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Please log in.")
    return user

def require_admin(user: User = Depends(get_current_user)):
    """Like get_current_user, but only lets admins through (403 otherwise)."""
    if user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only administrators can do this.",
        )
    return user

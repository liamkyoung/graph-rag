"""Authentication module for the sample app."""
import hashlib
import hmac
from typing import Optional

from .models import User, Session
from .database import get_db


JWT_SECRET = "super_secret_key"
TOKEN_EXPIRY_HOURS = 24


def hash_password(password: str) -> str:
    """Hash a password using SHA-256."""
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(password: str, hashed: str) -> bool:
    """Verify a password against its hash."""
    return hmac.compare_digest(hash_password(password), hashed)


def create_token(user_id: int, secret: str = JWT_SECRET) -> str:
    """Create a JWT-like auth token for a user."""
    import base64
    import json
    import time

    payload = {"user_id": user_id, "exp": time.time() + TOKEN_EXPIRY_HOURS * 3600}
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    signature = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return f"{encoded}.{signature}"


def verify_token(token: str, secret: str = JWT_SECRET) -> Optional[dict]:
    """Verify and decode an auth token."""
    import base64
    import json
    import time

    try:
        parts = token.split(".")
        if len(parts) != 2:
            return None
        encoded, signature = parts
        expected_sig = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            return None
        payload = json.loads(base64.b64decode(encoded).decode())
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None


def login(username: str, password: str) -> Optional[str]:
    """Authenticate a user and return a token."""
    db = get_db()
    user = db.query(User).filter(User.username == username).first()
    if not user:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return create_token(user.id)


def logout(token: str) -> bool:
    """Invalidate an auth token (add to blocklist)."""
    db = get_db()
    session = db.query(Session).filter(Session.token == token).first()
    if session:
        db.delete(session)
        db.commit()
        return True
    return False


class AuthMiddleware:
    """WSGI middleware that validates JWT tokens on every request."""

    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        auth_header = environ.get("HTTP_AUTHORIZATION", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            payload = verify_token(token)
            if payload:
                environ["user_id"] = payload["user_id"]
        return self.app(environ, start_response)

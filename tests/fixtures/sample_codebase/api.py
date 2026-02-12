"""FastAPI route handlers for the sample app."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from .auth import login, verify_token
from .models import User, Post
from .database import get_db

router = APIRouter(prefix="/api/v1")


def get_current_user(token: str, db=Depends(get_db)):
    """Dependency: validate token and return current user."""
    payload = verify_token(token)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user = db.query(User).filter(User.id == payload["user_id"]).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.post("/auth/login")
async def login_endpoint(username: str, password: str):
    """Login endpoint — returns auth token."""
    token = login(username, password)
    if not token:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {"access_token": token, "token_type": "bearer"}


@router.get("/users/me")
async def get_profile(current_user: User = Depends(get_current_user)):
    """Get the authenticated user's profile."""
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
    }


@router.get("/posts", response_model=List[dict])
async def list_posts(
    skip: int = 0,
    limit: int = 20,
    author_id: Optional[int] = None,
    db=Depends(get_db),
):
    """List all posts with optional author filter."""
    query = db.query(Post)
    if author_id:
        query = query.filter(Post.author_id == author_id)
    return query.offset(skip).limit(limit).all()


@router.post("/posts")
async def create_post(
    title: str,
    body: str,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Create a new post as the authenticated user."""
    post = Post(title=title, body=body, author_id=current_user.id)
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


@router.delete("/posts/{post_id}")
async def delete_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Delete a post — only the author may delete."""
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if post.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Permission denied")
    db.delete(post)
    db.commit()
    return {"status": "deleted"}

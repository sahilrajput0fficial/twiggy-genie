"""Eval routes for running intents end-to-end."""
from fastapi import APIRouter, Depends
from app.core.security import create_token, hash_password
from app.schemas.auth import Profile
from app.core.db import get_db
from app.core.tables import User
from sqlmodel import Session
from app.core.utils import uid


router = APIRouter(prefix="/eval", tags=["eval"])
@router.post("/token")
def eval_token(body: Profile, db: Session = Depends(get_db)):
    user = User(email=f"eval-{uid()}@test.local",
                password_hash=hash_password(uid()[:6]),
                **body.model_dump())
    db.add(user)
    db.commit()
    return {"token": create_token(user.id)}
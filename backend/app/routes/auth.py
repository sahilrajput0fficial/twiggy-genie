from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select
from app.core.rate_limit import rate_limiter
from app.core.security import create_token, hash_password, verify_password
from app.schemas.auth import Login, Profile, Signup
from app.services.auth import current_user
from app.core.db import get_db
from app.core.tables import User

router = APIRouter(tags=["auth"])


@router.post("/auth/signup", status_code=status.HTTP_201_CREATED , dependencies=[Depends(rate_limiter(bucket="auth", max_req=10 , window_sec=60))])
def signup(body: Signup, session: Session = Depends(get_db)):
    email = body.email.strip().lower()
    existing = session.exec(select(User).where(User.email == email)).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    password_hash = hash_password(body.password)
    user = User(
        email=email,
        password_hash=password_hash,
        **body.model_dump(exclude={"email", "password"}),
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return {"token": create_token(user.id)}


@router.post("/auth/login"  , dependencies=[Depends(rate_limiter(bucket="auth", max_req=10 , window_sec=60))])
def login(body: Login, session: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = session.exec(select(User).where(User.email == email)).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Wrong email or password",
        )
    return {"token": create_token(user.id)}


@router.get("/me", response_model=Profile)
def me(user: User = Depends(current_user)):
    return Profile.model_validate(user)


@router.put("/me", response_model=Profile)
def update_me(
    body: Profile,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
):
    for key, value in body.model_dump().items():
        setattr(user, key, value)
    session.add(user)
    session.commit()
    session.refresh(user)
    return Profile.model_validate(user)
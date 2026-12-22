"""Account creation and profile APIs. Eval users are fresh, isolated accounts."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuthToken, Cart, Profile, User
from ..schemas import CITY_CENTERS, Credentials, ProfileInput, ProfileOutput, SignupInput, TokenOutput
from ..commerce_schemas import ProfileUpdateOutput
from ..services.commerce import lock_cart, clear_cart, cart_summary
from ..security import DUMMY_HASH, bearer, current_user, hash_token, issue_token, password_hasher, unauthorized

router = APIRouter(prefix="/api", tags=["auth"])


def profile_values(body: ProfileInput) -> dict:
    supplied = body.lat is not None
    lat, lng = (body.lat, body.lng) if supplied else CITY_CENTERS[body.city]
    return {
        "city": body.city, "address": body.address.strip(), "lat": lat, "lng": lng,
        "location_source": "provided" if supplied else "city_center",
        "diet": body.diet, "allergens": body.allergens, "budget_paise": body.budget * 100,
    }


def add_account(db: Session, user: User, body: ProfileInput) -> str:
    db.add(user)
    db.flush()  # Generate the user id before creating its related records.
    db.add(Profile(user_id=user.id, **profile_values(body)))
    db.add(Cart(user_id=user.id))
    raw_token = issue_token(db, user.id)
    db.commit()
    return raw_token


@router.post("/auth/signup", response_model=TokenOutput, status_code=201)
def signup(body: SignupInput, db: Session = Depends(get_db)):
    try:
        raw = add_account(db, User(email=body.email,
                                  password_hash=password_hasher.hash(body.password)),
                          body.profile)
    except IntegrityError:
        db.rollback()
        if db.scalar(select(User.id).where(User.email == body.email)):
            raise HTTPException(409, "Email already registered") from None
        raise
    return TokenOutput(token=raw)


@router.post("/auth/login", response_model=TokenOutput)
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email))
    valid = password_hasher.verify(body.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not valid:
        raise unauthorized()
    raw = issue_token(db, user.id)
    db.commit()
    return TokenOutput(token=raw)


@router.post("/eval/token", response_model=TokenOutput)
def eval_token(body: ProfileInput, db: Session = Depends(get_db)):
    # Competition's public evaluation contract. No caller-supplied user ID.
    raw = add_account(db, User(is_eval=True), body)
    return TokenOutput(token=raw)


@router.get("/profile", response_model=ProfileOutput)
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    profile = db.get(Profile, user.id)
    return ProfileOutput(
        user_id=profile.user_id, version=profile.version, city=profile.city,
        address=profile.address, lat=profile.lat, lng=profile.lng,
        location_source=profile.location_source, diet=profile.diet,
        allergens=profile.allergens, budget=profile.budget_paise // 100,
    )


@router.put("/profile", response_model=ProfileUpdateOutput)
def update_profile(body: ProfileInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.is_eval and not body.address.strip():
        raise HTTPException(422, "Delivery address is required")
    cart = lock_cart(db, user.id)
    profile = db.get(Profile, user.id, populate_existing=True)
    for key, value in profile_values(body).items():
        setattr(profile, key, value)
    profile.version += 1
    summary = cart_summary(db, cart, profile)
    cleared = bool(summary.violations)
    if cleared:
        clear_cart(db, cart)
    db.commit()
    return ProfileUpdateOutput(**get_profile(user, db).model_dump(), cart_cleared=cleared)


@router.post("/auth/logout", status_code=204)
def logout(credentials=Depends(bearer),
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    record = db.get(AuthToken, hash_token(credentials.credentials))
    if record:
        db.delete(record)
        db.commit()

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
import requests
import secrets
import string
from db.database import get_db
from db.models import User, Profile
from schemas.auth import UserCreate, Token, UserResponse, GoogleAuthRequest
from core.security import verify_password, get_password_hash, create_access_token, create_refresh_token
from core.config import settings
from jose import jwt, JWTError
from pydantic import BaseModel

class RefreshRequest(BaseModel):
    refresh_token: str

router = APIRouter()

@router.post("/google", response_model=Token)
def google_auth(req: GoogleAuthRequest, db: Session = Depends(get_db)):
    user_info = None
    
    # 1. Try validating as an OAuth2 access token
    try:
        headers = {'Authorization': f'Bearer {req.token}'}
        resp = requests.get('https://www.googleapis.com/oauth2/v3/userinfo', headers=headers, timeout=10)
        if resp.ok:
            user_info = resp.json()
    except Exception:
        pass
        
    # 2. If access token check failed, try validating as an OpenID Connect ID token
    if not user_info:
        try:
            id_resp = requests.get(f'https://oauth2.googleapis.com/tokeninfo?id_token={req.token}', timeout=10)
            if id_resp.ok:
                user_info = id_resp.json()
        except Exception:
            pass

    if not user_info:
        raise HTTPException(status_code=400, detail="Invalid Google token")
    
    email = user_info.get("email")
    name = user_info.get("name") or user_info.get("given_name", "Google User")
    
    if not email:
        raise HTTPException(status_code=400, detail="Email not provided by Google")
        
    user = db.query(User).filter(User.email == email).first()
    
    if not user:
        random_pwd = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(16))
        hashed_password = get_password_hash(random_pwd)
        
        user = User(
            email=email,
            name=name,
            hashed_password=hashed_password,
            role=req.role if req.role in ('client', 'freelancer') else 'freelancer',
            onboarding_status="NOT_STARTED",
            onboarding_step=1,
            is_active=True
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        
        db_profile = Profile(user_id=user.id)
        db.add(db_profile)
        db.commit()
    else:
        # Ensure existing user has a profile record
        if not user.profile:
            db_profile = Profile(user_id=user.id)
            db.add(db_profile)
            db.commit()
        
    access_token = create_access_token(data={"sub": user.email, "role": user.role})
    refresh_token = create_refresh_token(data={"sub": user.email})
    
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer"
    }

@router.post("/register", response_model=UserResponse)
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == user_in.email).first()
    if user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    hashed_password = get_password_hash(user_in.password)
    db_user = User(
        email=user_in.email,
        name=user_in.full_name,
        hashed_password=hashed_password,
        # Admin accounts are never created through public sign-up.
        role=user_in.role if user_in.role in ("client", "freelancer") else "freelancer",
        onboarding_status="NOT_STARTED",
        onboarding_step=1,
        is_active=True
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)

    # Create profile
    db_profile = Profile(user_id=db_user.id)
    db.add(db_profile)
    db.commit()
    
    return db_user

@router.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    
    access_token = create_access_token(data={"sub": user.email, "role": user.role})
    refresh_token = create_refresh_token(data={"sub": user.email})
    
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer"
    }

@router.post("/refresh", response_model=Token)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token",
    )
    try:
        decoded = jwt.decode(payload.refresh_token, settings.JWT_REFRESH_SECRET, algorithms=["HS256"])
        email = decoded.get("sub")
        if not email:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active:
        raise credentials_exception

    access_token = create_access_token(data={"sub": user.email, "role": user.role})
    refresh_token = create_refresh_token(data={"sub": user.email})
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }

@router.post("/logout")
def logout():
    pass

@router.post("/verify-email")
def verify_email():
    pass

@router.post("/resend-verification")
def resend_verification():
    pass

@router.post("/forgot-password")
def forgot_password():
    pass

@router.post("/reset-password")
def reset_password():
    pass

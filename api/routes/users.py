from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from typing import Optional
import cloudinary
import cloudinary.uploader
from core.config import settings

from schemas.auth import UserResponse, OnboardingStatusResponse, OnboardingStepUpdate
from api.deps import get_current_active_user
from db.database import get_db
from db.models import User, Profile, Contract, Review, Proposal, Project
from sqlalchemy import func as sql_func

router = APIRouter()

# Configure Cloudinary
cloudinary.config(
    cloud_name=settings.CLOUDINARY_CLOUD_NAME,
    api_key=settings.CLOUDINARY_API_KEY,
    api_secret=settings.CLOUDINARY_API_SECRET
)

@router.get("/me", response_model=UserResponse)
def get_current_user(current_user: User = Depends(get_current_active_user)):
    return current_user

@router.get("/onboarding/status", response_model=OnboardingStatusResponse)
def get_onboarding_status(current_user: User = Depends(get_current_active_user)):
    """Fetch the authenticated user's current onboarding lifecycle state and saved progress."""
    return current_user

@router.post("/onboarding/start", response_model=OnboardingStatusResponse)
def start_onboarding(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Transitions state from NOT_STARTED to IN_PROGRESS when user begins onboarding."""
    if current_user.onboarding_status == "NOT_STARTED":
        current_user.onboarding_status = "IN_PROGRESS"
        if not current_user.onboarding_step or current_user.onboarding_step < 1:
            current_user.onboarding_step = 1
        db.commit()
        db.refresh(current_user)
    return current_user

@router.put("/onboarding/step", response_model=OnboardingStatusResponse)
def update_onboarding_step(
    payload: OnboardingStepUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Save an individual step's progress and update persisted step state."""
    if payload.step < 1:
        raise HTTPException(status_code=400, detail="Step number must be at least 1")
    
    # Ensure profile exists
    profile = current_user.profile
    if not profile:
        profile = Profile(user_id=current_user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)

    # Update only fields provided
    update_data = payload.model_dump(exclude={"step"}, exclude_unset=True)
    for key, value in update_data.items():
        if hasattr(profile, key) and value is not None:
            setattr(profile, key, value)

    # State transition: NOT_STARTED -> IN_PROGRESS
    if current_user.onboarding_status == "NOT_STARTED":
        current_user.onboarding_status = "IN_PROGRESS"

    # Persist progress step (advance to next step, capped at 7)
    next_step = min(max(payload.step + 1, current_user.onboarding_step), 7)
    current_user.onboarding_step = next_step

    db.commit()
    db.refresh(current_user)
    return current_user

@router.post("/onboarding/complete", response_model=OnboardingStatusResponse)
def complete_onboarding(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Validates that required profile data is saved before marking onboarding as COMPLETED.
    Never trusts frontend flags; performs server-side verification in a database transaction.
    """
    # If already completed, idempotent return
    if current_user.onboarding_status == "COMPLETED":
        return current_user

    profile = current_user.profile
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot complete onboarding: profile has not been created."
        )

    # Server-side validation of required profile data per role
    user_role = (current_user.role or "").lower()
    if user_role == "freelancer":
        missing = []
        if not profile.title or not str(profile.title).strip():
            missing.append("title")
        if not profile.skills or len(profile.skills) == 0:
            missing.append("skills")
        if not profile.location or not str(profile.location).strip():
            missing.append("location")
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Incomplete freelancer onboarding. Missing required fields: {', '.join(missing)}."
            )
    elif user_role == "client":
        missing = []
        if not profile.company_name and not profile.client_type:
            missing.append("company_name or client_type")
        if not profile.location or not str(profile.location).strip():
            missing.append("location")
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Incomplete client onboarding. Missing required fields: {', '.join(missing)}."
            )

    # Atomic transaction for completion update
    current_user.onboarding_status = "COMPLETED"
    current_user.onboarding_step = 7
    current_user.onboarding_completed_at = func.now()
    db.commit()
    db.refresh(current_user)

    return current_user

@router.put("/profile")
async def update_profile(
    title: Optional[str] = Form(None),
    bio: Optional[str] = Form(None),
    experience_years: Optional[int] = Form(None),
    employment_status: Optional[str] = Form(None),
    portfolio_url: Optional[str] = Form(None),
    linkedin_url: Optional[str] = Form(None),
    github_url: Optional[str] = Form(None),
    skills: list[str] = Form([]),
    services_offered: Optional[str] = Form(None),
    preferred_project_type: Optional[str] = Form(None),
    min_budget: Optional[float] = Form(None),
    hourly_rate: Optional[float] = Form(None),
    availability: Optional[str] = Form(None),
    expected_hours: Optional[str] = Form(None),
    location: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    timezone: Optional[str] = Form(None),
    client_type: Optional[str] = Form(None),
    company_name: Optional[str] = Form(None),
    is_company_public: Optional[bool] = Form(None),
    industry: Optional[str] = Form(None),
    company_size: Optional[str] = Form(None),
    website: Optional[str] = Form(None),
    company_description: Optional[str] = Form(None),
    project_duration: Optional[str] = Form(None),
    freelancers_needed: Optional[int] = Form(None),
    preferred_experience_level: Optional[str] = Form(None),
    freelancer_location_pref: Optional[str] = Form(None),
    communication_pref: Optional[str] = Form(None),
    country: Optional[str] = Form(None),
    currency: Optional[str] = Form(None),
    payment_method: Optional[str] = Form(None),
    profile_picture: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    # Upload image to Cloudinary if provided
    image_url = None
    if profile_picture:
        try:
            result = cloudinary.uploader.upload(profile_picture.file)
            image_url = result.get("secure_url")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Image upload failed: {str(e)}")

    # Update or create profile
    profile = current_user.profile
    if not profile:
        profile = Profile(user_id=current_user.id)
        db.add(profile)
    
    if title is not None: profile.title = title
    if bio is not None: profile.bio = bio
    if experience_years is not None: profile.experience_years = experience_years
    if employment_status is not None: profile.employment_status = employment_status
    if portfolio_url is not None: profile.portfolio_url = portfolio_url
    if linkedin_url is not None: profile.linkedin_url = linkedin_url
    if github_url is not None: profile.github_url = github_url
    if skills: profile.skills = skills
    if services_offered is not None: profile.services_offered = services_offered
    if preferred_project_type is not None: profile.preferred_project_type = preferred_project_type
    if min_budget is not None: profile.min_budget = min_budget
    if hourly_rate is not None: profile.hourly_rate = hourly_rate
    if availability is not None: profile.availability = availability
    if expected_hours is not None: profile.expected_hours = expected_hours
    if location is not None: profile.location = location
    if phone is not None: profile.phone = phone
    if timezone is not None: profile.timezone = timezone
    if client_type is not None: profile.client_type = client_type
    if company_name is not None: profile.company_name = company_name
    if is_company_public is not None: profile.is_company_public = is_company_public
    if industry is not None: profile.industry = industry
    if company_size is not None: profile.company_size = company_size
    if website is not None: profile.website = website
    if company_description is not None: profile.company_description = company_description
    if project_duration is not None: profile.project_duration = project_duration
    if freelancers_needed is not None: profile.freelancers_needed = freelancers_needed
    if preferred_experience_level is not None: profile.preferred_experience_level = preferred_experience_level
    if freelancer_location_pref is not None: profile.freelancer_location_pref = freelancer_location_pref
    if communication_pref is not None: profile.communication_pref = communication_pref
    if country is not None: profile.country = country
    if currency is not None: profile.currency = currency
    if payment_method is not None: profile.payment_method = payment_method
    if image_url: profile.profile_image = image_url

    db.commit()
    db.refresh(profile)
    return {"message": "Profile updated successfully", "profile_image": image_url}


@router.get("/freelancers/{freelancer_id}/public")
def get_public_freelancer_profile(
    freelancer_id: int,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == freelancer_id, User.role == "freelancer", User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=404, detail="Freelancer profile not found")

    profile = user.profile
    completed_count = (
        db.query(sql_func.count(Contract.id))
        .filter(Contract.freelancer_id == user.id, Contract.status == "completed")
        .scalar()
        or 0
    )
    active_count = (
        db.query(sql_func.count(Contract.id))
        .filter(Contract.freelancer_id == user.id, Contract.status == "active")
        .scalar()
        or 0
    )
    review_stats = (
        db.query(sql_func.avg(Review.rating), sql_func.count(Review.id))
        .filter(Review.reviewee_id == user.id)
        .first()
    )
    review_count = int(review_stats[1] or 0) if review_stats else 0
    avg_rating = round(float(review_stats[0]), 1) if review_count > 0 and review_stats[0] is not None else None

    return {
        "id": user.id,
        "name": user.name,
        "role": user.role,
        "isVerified": bool(user.is_verified),
        "memberSince": str(user.created_at.year) if user.created_at else None,
        "title": profile.title if profile else "Independent Specialist",
        "bio": profile.bio if profile else "",
        "location": (profile.location or profile.country) if profile else None,
        "hourlyRate": profile.hourly_rate if profile else None,
        "experienceYears": profile.experience_years if profile else None,
        "availability": profile.availability if profile else None,
        "expectedHours": profile.expected_hours if profile else None,
        "skills": list(profile.skills or []) if profile and profile.skills else [],
        "servicesOffered": profile.services_offered if profile else None,
        "portfolioUrl": profile.portfolio_url if profile else None,
        "githubUrl": profile.github_url if profile else None,
        "linkedinUrl": profile.linkedin_url if profile else None,
        "avatar": profile.profile_image if profile else None,
        "completedProjectsCount": int(completed_count),
        "activeContractsCount": int(active_count),
        "rating": avg_rating,
        "reviewCount": review_count,
    }

from pydantic import BaseModel, EmailStr
from typing import Optional

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    role: str # client or freelancer

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str

class ProfileResponse(BaseModel):
    profile_image: Optional[str] = None
    bio: Optional[str] = None
    location: Optional[str] = None
    hourly_rate: Optional[float] = None
    experience_years: Optional[int] = None
    title: Optional[str] = None
    employment_status: Optional[str] = None
    portfolio_url: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    skills: Optional[list[str]] = None
    services_offered: Optional[str] = None
    preferred_project_type: Optional[str] = None
    min_budget: Optional[float] = None
    availability: Optional[str] = None
    expected_hours: Optional[str] = None
    phone: Optional[str] = None
    timezone: Optional[str] = None
    client_type: Optional[str] = None
    company_name: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None
    website: Optional[str] = None
    company_description: Optional[str] = None
    project_duration: Optional[str] = None
    freelancers_needed: Optional[int] = None
    preferred_experience_level: Optional[str] = None
    freelancer_location_pref: Optional[str] = None
    communication_pref: Optional[str] = None
    country: Optional[str] = None
    currency: Optional[str] = None
    payment_method: Optional[str] = None
    
    class Config:
        from_attributes = True

class SkillResponse(BaseModel):
    id: int
    name: str

    class Config:
        from_attributes = True

class UserResponse(BaseModel):
    id: int
    email: EmailStr
    name: str
    role: str
    is_active: bool
    profile: Optional[ProfileResponse] = None
    skills: list[SkillResponse] = []

    class Config:
        from_attributes = True

class GoogleAuthRequest(BaseModel):
    token: str
    role: Optional[str] = 'freelancer'

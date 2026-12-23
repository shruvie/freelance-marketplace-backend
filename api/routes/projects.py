from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from db.database import get_db
from db.models import Project, User, Profile, Proposal, Contract, Payment, Review, ProjectReport
from api.deps import get_current_active_user, get_current_onboarded_user
from services.suitability import check_suitability
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

router = APIRouter()

class ProjectCreate(BaseModel):
    title: str
    description: str
    category: str
    budget: float
    budget_type: str = "fixed"
    hourly_min: Optional[float] = None
    hourly_max: Optional[float] = None
    experience_level: Optional[str] = None
    estimated_duration: Optional[str] = None
    skills: Optional[List[str]] = None
    mandatory_skills: Optional[List[str]] = None
    is_company_confidential: bool = False
    deadline: Optional[datetime] = None

class ProjectReportCreate(BaseModel):
    reason: str
    details: Optional[str] = None

class PublicClientInfo(BaseModel):
    id: int
    display_name: str
    client_type: Optional[str] = None
    is_individual: bool = False
    is_verified: bool = False
    company_name: Optional[str] = None
    company_visibility: str = "individual"  # public | individual | confidential
    location: Optional[str] = None
    industry: Optional[str] = None
    website: Optional[str] = None
    member_since: Optional[str] = None
    jobs_posted_count: int = 0
    hires_count: int = 0
    rating: Optional[float] = None
    review_count: int = 0
    total_spent: Optional[float] = None

class ProjectPublicResponse(BaseModel):
    id: int
    client_id: int
    title: str
    description: str
    category: str
    budget: float
    budget_type: str = "fixed"
    hourly_min: Optional[float] = None
    hourly_max: Optional[float] = None
    experience_level: Optional[str] = None
    estimated_duration: Optional[str] = None
    skills: List[str] = []
    mandatory_skills: List[str] = []
    status: str
    deadline: Optional[datetime] = None
    created_at: Optional[datetime] = None
    proposal_count: int = 0
    client: PublicClientInfo

def _serialize_project(project: Project, db: Session) -> ProjectPublicResponse:
    client_user: User = project.client
    profile: Optional[Profile] = client_user.profile if client_user else None

    raw_client_type = profile.client_type if profile else None
    is_individual = (
        (raw_client_type or "").lower() == "individual"
        or (not raw_client_type and not (profile and profile.company_name))
    )
    is_confidential = bool(project.is_company_confidential) or (
        profile is not None and profile.is_company_public is False
    )

    if is_confidential:
        public_company_name = None
        visibility = "confidential"
    elif not is_individual and profile and profile.company_name:
        public_company_name = profile.company_name
        visibility = "public"
    else:
        public_company_name = None
        visibility = "individual"

    proposal_count = db.query(func.count(Proposal.id)).filter(Proposal.project_id == project.id).scalar() or 0
    jobs_posted_count = db.query(func.count(Project.id)).filter(Project.client_id == project.client_id).scalar() or 0
    hires_count = db.query(func.count(Contract.id)).filter(Contract.client_id == project.client_id).scalar() or 0
    review_row = db.query(func.avg(Review.rating), func.count(Review.id)).filter(Review.reviewee_id == project.client_id).first()
    review_count = int(review_row[1] or 0) if review_row else 0
    avg_rating = round(float(review_row[0]), 1) if review_count > 0 and review_row[0] is not None else None
    total_spent = (
        db.query(func.coalesce(func.sum(Payment.amount), 0.0))
        .join(Contract, Payment.contract_id == Contract.id)
        .filter(Contract.client_id == project.client_id, Payment.status == "completed")
        .scalar()
        or 0.0
    )

    return ProjectPublicResponse(
        id=project.id,
        client_id=project.client_id,
        title=project.title,
        description=project.description,
        category=project.category,
        budget=project.budget,
        budget_type=project.budget_type or "fixed",
        hourly_min=project.hourly_min,
        hourly_max=project.hourly_max,
        experience_level=project.experience_level,
        estimated_duration=project.estimated_duration,
        skills=list(project.skills or []),
        # Not set (older projects): every listed skill is treated as mandatory.
        mandatory_skills=list(project.skills or []) if project.mandatory_skills is None else list(project.mandatory_skills),
        status=project.status,
        deadline=project.deadline,
        created_at=project.created_at,
        proposal_count=int(proposal_count),
        client=PublicClientInfo(
            id=client_user.id if client_user else project.client_id,
            display_name=client_user.name if client_user else "Client",
            client_type=raw_client_type or ("Individual" if is_individual else "Company"),
            is_individual=is_individual,
            is_verified=bool(client_user and client_user.is_verified),
            company_name=public_company_name,
            company_visibility=visibility,
            location=(profile.location or profile.country) if profile else None,
            industry=None if is_confidential else (profile.industry if profile else None),
            website=None if is_confidential else (profile.website if profile else None),
            member_since=str(client_user.created_at.year) if client_user and client_user.created_at else None,
            jobs_posted_count=int(jobs_posted_count),
            hires_count=int(hires_count),
            rating=avg_rating,
            review_count=review_count,
            total_spent=float(total_spent) if total_spent > 0 else None,
        ),
    )

@router.get("/", response_model=List[ProjectPublicResponse])
def get_projects(db: Session = Depends(get_db), skip: int = 0, limit: int = 100):
    projects = db.query(Project).filter(Project.status == "open").order_by(Project.id.desc()).offset(skip).limit(limit).all()
    return [_serialize_project(p, db) for p in projects]

@router.get("/{project_id}", response_model=ProjectPublicResponse)
def get_project_detail(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return _serialize_project(project, db)

@router.post("/", response_model=ProjectPublicResponse)
def create_project(project_in: ProjectCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_onboarded_user)):
    if current_user.role != 'client':
        raise HTTPException(status_code=403, detail="Only clients can create projects")
    
    db_project = Project(
        client_id=current_user.id,
        title=project_in.title,
        description=project_in.description,
        category=project_in.category,
        budget=project_in.budget,
        budget_type=project_in.budget_type,
        hourly_min=project_in.hourly_min,
        hourly_max=project_in.hourly_max,
        experience_level=project_in.experience_level,
        estimated_duration=project_in.estimated_duration,
        skills=project_in.skills,
        # Only skills that are also job skills can be mandatory
        mandatory_skills=[
            s for s in (project_in.mandatory_skills or [])
            if s and s.strip().lower() in {k.strip().lower() for k in (project_in.skills or [])}
        ],
        is_company_confidential=project_in.is_company_confidential,
        deadline=project_in.deadline,
    )
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    return _serialize_project(db_project, db)

@router.get("/{project_id}/eligibility")
def check_project_eligibility(project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    """Rule-based suitability check of the signed-in freelancer for one project."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    result = check_suitability(
        mandatory_skills=project.mandatory_skills,
        experience_level=project.experience_level,
        freelancer_skills=profile.skills if profile else None,
        experience_years=profile.experience_years if profile else None,
        project_skills=project.skills,
        work_experience=profile.work_experience if profile else None,
    )
    return {"projectId": project_id, **result}

@router.post("/{project_id}/report")
def report_project(project_id: int, payload: ProjectReportCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    report = ProjectReport(
        project_id=project_id,
        reporter_id=current_user.id,
        reason=payload.reason,
        details=payload.details,
    )
    db.add(report)
    db.commit()
    return {"success": True, "message": "Project report recorded for safety review."}

@router.post("/{project_id}/proposals", status_code=201)
def submit_project_proposal(
    project_id: int,
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from api.routes.proposals import ProposalCreate, create_proposal_record

    data = ProposalCreate(**{**payload, "project_id": project_id})
    return create_proposal_record(db, project_id, data, current_user)

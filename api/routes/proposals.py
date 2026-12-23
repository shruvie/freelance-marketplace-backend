from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from pydantic import BaseModel
from typing import Optional
from db.database import get_db
from db.models import Project, Proposal, User, Notification, Offer, Contract, Profile
from api.deps import get_current_active_user
from services.workflow_helpers import create_notification
from services.suitability import check_suitability

router = APIRouter()


class ProposalCreate(BaseModel):
    project_id: Optional[int] = None
    cover_letter: Optional[str] = None
    proposed_price: Optional[float] = None
    estimated_delivery: Optional[str] = None
    freelancer_id: Optional[int] = None


class ShortlistToggleRequest(BaseModel):
    is_shortlisted: bool
    client_id: Optional[int] = None


def create_proposal_record(
    db: Session,
    project_id: int,
    payload: ProposalCreate,
    current_user: User,
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.client_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot submit a proposal to your own project")
    if project.status and project.status != "open":
        raise HTTPException(status_code=400, detail="This project is no longer accepting new proposals")

    existing = (
        db.query(Proposal)
        .filter(Proposal.freelancer_id == current_user.id, Proposal.project_id == project_id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="You have already submitted a proposal for this project")

    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    suitability = check_suitability(
        mandatory_skills=project.mandatory_skills,
        experience_level=project.experience_level,
        freelancer_skills=profile.skills if profile else None,
        experience_years=profile.experience_years if profile else None,
        project_skills=project.skills,
        work_experience=profile.work_experience if profile else None,
    )
    if not suitability["eligible"]:
        raise HTTPException(
            status_code=403,
            detail="You do not meet this project's requirements: " + "; ".join(suitability["missing"]),
        )

    price = payload.proposed_price if payload.proposed_price and payload.proposed_price > 0 else float(project.budget or 400)
    cover = (payload.cover_letter or "").strip() or "I am excited to submit my proposal for this project."
    delivery = (payload.estimated_delivery or "").strip() or "2 weeks"

    proposal = Proposal(
        freelancer_id=current_user.id,
        project_id=project_id,
        cover_letter=cover,
        proposed_price=price,
        estimated_delivery=delivery,
        status="pending",
    )
    db.add(proposal)
    db.flush()

    notif = Notification(
        user_id=project.client_id,
        title="New Proposal Received",
        content=f"{current_user.name or 'A freelancer'} submitted a ${price:,.0f} proposal for \"{project.title}\".",
        type="proposal",
        is_read=False,
    )
    db.add(notif)
    db.commit()
    db.refresh(proposal)

    return {
        "message": "Proposal submitted successfully",
        "proposal": {
            "id": proposal.id,
            "freelancer_id": proposal.freelancer_id,
            "project_id": proposal.project_id,
            "proposed_price": proposal.proposed_price,
            "estimated_delivery": proposal.estimated_delivery,
            "status": proposal.status,
            "created_at": proposal.created_at,
        },
    }


@router.post("/", status_code=201)
def submit_proposal_direct(
    payload: ProposalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if not payload.project_id:
        raise HTTPException(status_code=400, detail="project_id is required")
    return create_proposal_record(db, payload.project_id, payload, current_user)


@router.patch("/{proposal_id}/shortlist")
def toggle_proposal_shortlist(
    proposal_id: int,
    payload: ShortlistToggleRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    proposal = db.query(Proposal).filter(Proposal.id == proposal_id).first()
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    project = db.query(Project).filter(Project.id == proposal.project_id).first()
    if not project or project.client_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the project client can shortlist proposals")

    was_shortlisted = bool(proposal.is_shortlisted)
    next_val = bool(payload.is_shortlisted)
    proposal.is_shortlisted = next_val

    if next_val:
        proposal.shortlisted_at = func.now()
        if proposal.status in (None, "pending", "shortlisted"):
            proposal.status = "shortlisted"
        if not was_shortlisted:
            create_notification(
                db,
                user_id=proposal.freelancer_id,
                title="Proposal Shortlisted",
                content=(
                    f'Your proposal for "{project.title}" has been shortlisted by the client. '
                    "Please note: shortlisting opens pre-contract discussion and does not mean you have been hired yet."
                ),
                notif_type="proposal_shortlisted",
                link_url=f"/projects/{project.id}/discussion?proposal_id={proposal.id}",
                project_id=project.id,
                proposal_id=proposal.id,
            )
    else:
        if proposal.status == "shortlisted":
            proposal.status = "pending"

    db.commit()
    db.refresh(proposal)
    return {
        "success": True,
        "id": proposal.id,
        "status": proposal.status,
        "isShortlisted": bool(proposal.is_shortlisted),
    }


@router.get("/")
def list_my_proposals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    rows = (
        db.query(Proposal)
        .filter(Proposal.freelancer_id == current_user.id)
        .order_by(Proposal.id.desc())
        .all()
    )
    out = []
    for r in rows:
        project = r.project
        offer = (
            db.query(Offer)
            .filter(Offer.project_id == r.project_id, Offer.freelancer_id == current_user.id)
            .order_by(Offer.id.desc())
            .first()
        )
        contract = (
            db.query(Contract)
            .filter(Contract.project_id == r.project_id, Contract.freelancer_id == current_user.id)
            .order_by(Contract.id.desc())
            .first()
        )
        if r.status == "accepted":
            label = "Accepted"
        elif r.status == "rejected":
            label = "Rejected"
        elif r.status == "shortlisted" or r.is_shortlisted:
            label = "Shortlisted"
        else:
            label = "In Review"

        out.append(
            {
                "id": r.id,
                "freelancerId": r.freelancer_id,
                "projectId": r.project_id,
                "projectTitle": project.title if project else f"Project #{r.project_id}",
                "clientId": project.client_id if project else None,
                "clientName": project.client.name if (project and project.client) else "Client",
                "coverLetter": r.cover_letter,
                "bidAmount": r.proposed_price,
                "delivery": r.estimated_delivery,
                "status": label,
                "rawStatus": r.status,
                "isShortlisted": bool(r.is_shortlisted),
                "offerId": offer.id if offer else None,
                "offerStatus": offer.status if offer else None,
                "contractId": contract.id if contract else None,
                "contractStatus": contract.status if contract else None,
                "appliedDate": r.created_at.date().isoformat() if r.created_at else None,
            }
        )
    return out

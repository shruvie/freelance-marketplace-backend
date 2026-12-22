import json
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from db.database import get_db
from db.models import (
    User,
    Project,
    Proposal,
    ProjectConversation,
    Message,
    Offer,
    OfferVersion,
    Contract,
)
from api.deps import get_current_active_user
from services.workflow_helpers import (
    assert_project_participant,
    ensure_project_conversation,
    serialize_user_summary,
    create_notification,
)

router = APIRouter()


class DiscussionMessageCreate(BaseModel):
    message: str
    proposal_id: Optional[int] = None
    freelancer_id: Optional[int] = None


def _serialize_message(m: Message, users_by_id: dict[int, User]) -> dict:
    sender = users_by_id.get(m.sender_id)
    meta = None
    if m.metadata_json:
        try:
            meta = json.loads(m.metadata_json)
        except Exception:
            meta = None
    return {
        "id": m.id,
        "conversationId": m.conversation_id,
        "projectId": m.project_id,
        "proposalId": m.proposal_id,
        "contractId": m.contract_id,
        "senderId": m.sender_id,
        "senderName": sender.name if sender else "User",
        "senderRole": sender.role if sender else "user",
        "receiverId": m.receiver_id,
        "messageType": m.message_type or "user",
        "eventType": m.event_type,
        "metadata": meta,
        "message": m.message,
        "isRead": bool(m.is_read),
        "createdAt": m.created_at.isoformat() if m.created_at else None,
    }


def _serialize_offer_brief(offer: Offer | None, db: Session) -> dict | None:
    if not offer:
        return None
    versions = (
        db.query(OfferVersion)
        .filter(OfferVersion.offer_id == offer.id)
        .order_by(OfferVersion.version_number.desc())
        .all()
    )
    user_ids = {v.author_id for v in versions} | {v.recipient_id for v in versions}
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}

    def _ser_ver(v: OfferVersion) -> dict:
        author = users.get(v.author_id)
        return {
            "id": v.id,
            "versionNumber": v.version_number,
            "status": v.status,
            "authorId": v.author_id,
            "authorName": author.name if author else "User",
            "authorRole": author.role if author else "user",
            "recipientId": v.recipient_id,
            "scopeSummary": v.scope_summary,
            "deliverables": v.deliverables,
            "totalPrice": float(v.total_price),
            "currency": v.currency,
            "estimatedStartDate": v.estimated_start_date.isoformat() if v.estimated_start_date else None,
            "completionDeadline": v.completion_deadline.isoformat() if v.completion_deadline else None,
            "revisionPolicy": v.revision_policy,
            "paymentArrangement": v.payment_arrangement,
            "additionalTerms": v.additional_terms,
            "changeSummary": v.change_summary,
            "sentAt": v.sent_at.isoformat() if v.sent_at else None,
            "respondedAt": v.responded_at.isoformat() if v.responded_at else None,
            "createdAt": v.created_at.isoformat() if v.created_at else None,
            "milestones": [
                {
                    "id": ms.id,
                    "sortOrder": ms.sort_order,
                    "title": ms.title,
                    "description": ms.description,
                    "deliverables": ms.deliverables,
                    "amount": float(ms.amount),
                    "dueDate": ms.due_date.isoformat() if ms.due_date else None,
                }
                for ms in v.milestones
            ],
        }

    current_v = next((v for v in versions if v.id == offer.current_version_id), versions[0] if versions else None)
    return {
        "id": offer.id,
        "status": offer.status,
        "latestVersionNumber": offer.latest_version_number,
        "currentVersionId": offer.current_version_id,
        "acceptedVersionId": offer.accepted_version_id,
        "currentVersion": _ser_ver(current_v) if current_v else None,
        "versions": [_ser_ver(v) for v in versions],
    }


@router.get("/my")
def list_my_project_discussions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    is_client = (current_user.role or "").lower() == "client"
    if is_client:
        props = (
            db.query(Proposal)
            .join(Project, Proposal.project_id == Project.id)
            .filter(Project.client_id == current_user.id)
            .order_by(Proposal.is_shortlisted.desc(), Proposal.id.desc())
            .all()
        )
    else:
        props = (
            db.query(Proposal)
            .filter(Proposal.freelancer_id == current_user.id)
            .order_by(Proposal.is_shortlisted.desc(), Proposal.id.desc())
            .all()
        )

    items = []
    for p in props:
        proj = p.project
        if not proj:
            continue
        conv = (
            db.query(ProjectConversation)
            .filter(
                ProjectConversation.project_id == proj.id,
                ProjectConversation.client_id == proj.client_id,
                ProjectConversation.freelancer_id == p.freelancer_id,
            )
            .first()
        )
        offer = (
            db.query(Offer)
            .filter(
                Offer.project_id == proj.id,
                Offer.client_id == proj.client_id,
                Offer.freelancer_id == p.freelancer_id,
            )
            .order_by(Offer.id.desc())
            .first()
        )
        contract = (
            db.query(Contract)
            .filter(
                Contract.project_id == proj.id,
                Contract.client_id == proj.client_id,
                Contract.freelancer_id == p.freelancer_id,
            )
            .order_by(Contract.id.desc())
            .first()
        )
        last_msg = (
            db.query(Message)
            .filter(Message.conversation_id == conv.id)
            .order_by(Message.id.desc())
            .first()
            if conv
            else None
        )
        unread = (
            db.query(Message)
            .filter(
                Message.conversation_id == conv.id,
                Message.receiver_id == current_user.id,
                Message.is_read == False,
            )
            .count()
            if conv
            else 0
        )
        partner_id = p.freelancer_id if is_client else proj.client_id
        partner = db.query(User).filter(User.id == partner_id).first()
        items.append(
            {
                "projectId": proj.id,
                "projectTitle": proj.title,
                "projectStatus": proj.status,
                "proposalId": p.id,
                "proposalStatus": "shortlisted" if (p.status == "shortlisted" or (p.is_shortlisted and p.status == "pending")) else p.status,
                "isShortlisted": bool(p.is_shortlisted),
                "conversationId": conv.id if conv else None,
                "partner": serialize_user_summary(partner),
                "offerId": offer.id if offer else None,
                "offerStatus": offer.status if offer else None,
                "contractId": contract.id if contract else None,
                "contractStatus": contract.status if contract else None,
                "lastMessage": last_msg.message if last_msg else None,
                "lastMessageAt": last_msg.created_at.isoformat() if (last_msg and last_msg.created_at) else None,
                "unreadCount": unread,
            }
        )
    return items


@router.get("/projects/{project_id}")
def get_project_discussion(
    project_id: int,
    proposal_id: Optional[int] = Query(None),
    freelancer_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    project, proposal, target_freelancer_id = assert_project_participant(
        db,
        project_id=project_id,
        user=current_user,
        freelancer_id=freelancer_id,
        proposal_id=proposal_id,
    )

    is_client = project.client_id == current_user.id
    client_user = db.query(User).filter(User.id == project.client_id).first()

    # For clients, also return candidate list so they can switch between applicants/shortlisted candidates
    candidates = []
    if is_client:
        all_props = (
            db.query(Proposal)
            .filter(Proposal.project_id == project.id)
            .order_by(Proposal.is_shortlisted.desc(), Proposal.id.desc())
            .all()
        )
        for pr in all_props:
            fl = db.query(User).filter(User.id == pr.freelancer_id).first()
            candidates.append(
                {
                    "proposalId": pr.id,
                    "freelancerId": pr.freelancer_id,
                    "freelancerName": fl.name if fl else "Freelancer",
                    "freelancerTitle": fl.profile.title if (fl and fl.profile) else None,
                    "freelancerAvatar": fl.profile.profile_image if (fl and fl.profile) else None,
                    "proposedPrice": float(pr.proposed_price),
                    "estimatedDelivery": pr.estimated_delivery,
                    "status": "shortlisted" if (pr.status == "shortlisted" or (pr.is_shortlisted and pr.status == "pending")) else pr.status,
                    "isShortlisted": bool(pr.is_shortlisted),
                }
            )

    prop_counts = (
        db.query(Proposal).filter(Proposal.project_id == project.id).all()
    )
    total_props = len(prop_counts)
    shortlisted_props = sum(1 for pr in prop_counts if bool(pr.is_shortlisted) or pr.status == "shortlisted")
    project_obj = {
        "id": project.id,
        "title": project.title,
        "category": project.category,
        "budget": float(project.budget),
        "budgetType": project.budget_type or "fixed",
        "hourlyMin": project.hourly_min,
        "hourlyMax": project.hourly_max,
        "experienceLevel": project.experience_level,
        "skills": list(project.skills or []),
        "createdAt": project.created_at.isoformat() if project.created_at else None,
        "proposalCount": total_props,
        "shortlistedCount": shortlisted_props if is_client else None,
        "estimatedDuration": project.estimated_duration,
        "deadline": project.deadline.isoformat() if project.deadline else None,
        "status": project.status,
        "description": project.description,
    }

    if not target_freelancer_id:
        return {
            "project": project_obj,
            "client": serialize_user_summary(client_user),
            "freelancer": None,
            "proposal": None,
            "conversationId": None,
            "messages": [],
            "offer": None,
            "contract": None,
            "candidates": candidates,
        }

    freelancer_user = db.query(User).filter(User.id == target_freelancer_id).first()
    conv = ensure_project_conversation(
        db,
        project_id=project.id,
        client_id=project.client_id,
        freelancer_id=target_freelancer_id,
        proposal_id=proposal.id if proposal else None,
    )

    # Mark incoming user messages as read
    db.query(Message).filter(
        Message.conversation_id == conv.id,
        Message.receiver_id == current_user.id,
        Message.is_read == False,
    ).update({"is_read": True}, synchronize_session=False)
    db.commit()

    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )
    users_by_id = {u.id: u for u in [client_user, freelancer_user] if u}

    offer = (
        db.query(Offer)
        .filter(
            Offer.project_id == project.id,
            Offer.client_id == project.client_id,
            Offer.freelancer_id == target_freelancer_id,
        )
        .order_by(Offer.id.desc())
        .first()
    )
    contract = (
        db.query(Contract)
        .filter(
            Contract.project_id == project.id,
            Contract.client_id == project.client_id,
            Contract.freelancer_id == target_freelancer_id,
        )
        .order_by(Contract.id.desc())
        .first()
    )

    prop_status = None
    if proposal:
        prop_status = (
            "shortlisted"
            if (proposal.status == "shortlisted" or (proposal.is_shortlisted and proposal.status == "pending"))
            else proposal.status
        )

    return {
        "project": project_obj,
        "client": serialize_user_summary(client_user),
        "freelancer": serialize_user_summary(freelancer_user),
        "proposal": {
            "id": proposal.id,
            "proposedPrice": float(proposal.proposed_price),
            "estimatedDelivery": proposal.estimated_delivery,
            "coverLetter": proposal.cover_letter,
            "status": prop_status,
            "isShortlisted": bool(proposal.is_shortlisted),
            "isHired": proposal.status == "accepted" or (contract is not None and contract.status == "active"),
            "createdAt": proposal.created_at.isoformat() if proposal.created_at else None,
        }
        if proposal
        else None,
        "conversationId": conv.id,
        "messages": [_serialize_message(m, users_by_id) for m in msgs],
        "offer": _serialize_offer_brief(offer, db),
        "contract": {
            "id": contract.id,
            "status": contract.status,
            "currentVersionId": contract.current_version_id,
            "latestVersionNumber": contract.latest_version_number,
        }
        if contract
        else None,
        "candidates": candidates,
    }


@router.post("/projects/{project_id}/messages", status_code=201)
def send_project_discussion_message(
    project_id: int,
    payload: DiscussionMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    text = (payload.message or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    project, proposal, target_freelancer_id = assert_project_participant(
        db,
        project_id=project_id,
        user=current_user,
        freelancer_id=payload.freelancer_id,
        proposal_id=payload.proposal_id,
    )
    if not target_freelancer_id:
        raise HTTPException(status_code=400, detail="Select a freelancer participant to message")

    conv = ensure_project_conversation(
        db,
        project_id=project.id,
        client_id=project.client_id,
        freelancer_id=target_freelancer_id,
        proposal_id=proposal.id if proposal else None,
    )
    receiver_id = target_freelancer_id if current_user.id == project.client_id else project.client_id

    msg = Message(
        sender_id=current_user.id,
        receiver_id=receiver_id,
        project_id=project.id,
        proposal_id=proposal.id if proposal else None,
        conversation_id=conv.id,
        contract_id=conv.contract_id,
        message_type="user",
        message=text,
        is_read=False,
    )
    db.add(msg)
    db.flush()

    create_notification(
        db,
        user_id=receiver_id,
        title=f"New message on {project.title}",
        content=f"{current_user.name}: {text[:140]}",
        notif_type="discussion_message",
        link_url=f"/projects/{project.id}/discussion?freelancer_id={target_freelancer_id}",
        project_id=project.id,
        proposal_id=proposal.id if proposal else None,
    )

    db.commit()
    db.refresh(msg)
    return _serialize_message(msg, {current_user.id: current_user})

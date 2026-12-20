import json
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from db.models import (
    User,
    Project,
    Proposal,
    ProjectConversation,
    Message,
    Notification,
    ActivityLog,
    Contract,
    Offer,
)


def parse_dt(val, field_name: str = "date") -> datetime:
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    if not val:
        raise HTTPException(status_code=400, detail=f"{field_name} is required")
    s = str(val).strip()
    try:
        if len(s) == 10:
            dt = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return dt
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        raise HTTPException(status_code=400, detail=f"Invalid {field_name}: '{val}'")


def validate_offer_terms(
    *,
    scope_summary: str,
    deliverables: str,
    total_price: float,
    estimated_start_date,
    completion_deadline,
    revision_policy: str,
    payment_arrangement: str,
    milestones: list[dict],
):
    if not (scope_summary or "").strip():
        raise HTTPException(status_code=400, detail="Project scope is required")
    if not (deliverables or "").strip():
        raise HTTPException(status_code=400, detail="Project deliverables are required")
    if not (revision_policy or "").strip():
        raise HTTPException(status_code=400, detail="Revision policy is required")
    if not (payment_arrangement or "").strip():
        raise HTTPException(status_code=400, detail="Payment arrangement is required")

    try:
        total = float(total_price)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Total agreed price must be a valid number")

    if total <= 0:
        raise HTTPException(status_code=400, detail="Total agreed price must be greater than 0")

    start_dt = parse_dt(estimated_start_date, "estimated_start_date")
    end_dt = parse_dt(completion_deadline, "completion_deadline")
    if end_dt < start_dt:
        raise HTTPException(status_code=400, detail="Completion deadline cannot be earlier than estimated start date")

    if not milestones or len(milestones) == 0:
        raise HTTPException(status_code=400, detail="At least one milestone is required")

    ms_sum = 0.0
    parsed_milestones = []
    for idx, m in enumerate(milestones, start=1):
        title = str(m.get("title") or "").strip()
        ms_deliv = str(m.get("deliverables") or m.get("description") or "").strip()
        if not title:
            raise HTTPException(status_code=400, detail=f"Milestone #{idx} title is required")
        if not ms_deliv:
            raise HTTPException(status_code=400, detail=f"Milestone '{title}' deliverables are required")

        try:
            amt = float(m.get("amount"))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail=f"Milestone '{title}' amount must be a valid number")
        if amt < 0:
            raise HTTPException(status_code=400, detail=f"Milestone '{title}' amount cannot be negative")

        due_dt = parse_dt(m.get("due_date") or m.get("deadline"), f"milestone '{title}' due_date")
        if due_dt < start_dt:
            raise HTTPException(
                status_code=400,
                detail=f"Milestone '{title}' due date cannot be earlier than the estimated start date",
            )
        if due_dt > end_dt:
            raise HTTPException(
                status_code=400,
                detail=f"Milestone '{title}' due date cannot be later than the completion deadline",
            )

        ms_sum += amt
        parsed_milestones.append(
            {
                "sort_order": idx,
                "title": title,
                "description": str(m.get("description") or ms_deliv).strip(),
                "deliverables": ms_deliv,
                "amount": round(amt, 2),
                "due_date": due_dt,
            }
        )

    if abs(round(ms_sum, 2) - round(total, 2)) > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"Milestone amounts (${ms_sum:,.2f}) must add up exactly to total agreed price (${total:,.2f})",
        )

    return round(total, 2), start_dt, end_dt, parsed_milestones


def ensure_project_conversation(
    db: Session,
    *,
    project_id: int,
    client_id: int,
    freelancer_id: int,
    proposal_id: int | None = None,
    contract_id: int | None = None,
) -> ProjectConversation:
    conv = (
        db.query(ProjectConversation)
        .filter(
            ProjectConversation.project_id == project_id,
            ProjectConversation.client_id == client_id,
            ProjectConversation.freelancer_id == freelancer_id,
        )
        .first()
    )
    if not conv:
        conv = ProjectConversation(
            project_id=project_id,
            proposal_id=proposal_id,
            client_id=client_id,
            freelancer_id=freelancer_id,
            contract_id=contract_id,
        )
        db.add(conv)
        db.flush()
    else:
        if proposal_id and not conv.proposal_id:
            conv.proposal_id = proposal_id
        if contract_id and not conv.contract_id:
            conv.contract_id = contract_id
    return conv


def create_notification(
    db: Session,
    *,
    user_id: int,
    title: str,
    content: str,
    notif_type: str,
    link_url: str | None = None,
    project_id: int | None = None,
    proposal_id: int | None = None,
    offer_id: int | None = None,
    contract_id: int | None = None,
    milestone_id: int | None = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        title=title,
        content=content,
        type=notif_type,
        link_url=link_url,
        project_id=project_id,
        proposal_id=proposal_id,
        offer_id=offer_id,
        contract_id=contract_id,
        milestone_id=milestone_id,
        is_read=False,
    )
    db.add(notif)
    db.flush()
    return notif


def log_activity(
    db: Session,
    *,
    project_id: int | None = None,
    proposal_id: int | None = None,
    conversation_id: int | None = None,
    offer_id: int | None = None,
    contract_id: int | None = None,
    milestone_id: int | None = None,
    actor_id: int | None = None,
    event_type: str,
    title: str,
    description: str | None = None,
    metadata: dict | None = None,
    post_system_message: bool = True,
    client_id: int | None = None,
    freelancer_id: int | None = None,
) -> ActivityLog:
    meta_str = json.dumps(metadata) if metadata is not None else None
    entry = ActivityLog(
        project_id=project_id,
        proposal_id=proposal_id,
        conversation_id=conversation_id,
        offer_id=offer_id,
        contract_id=contract_id,
        milestone_id=milestone_id,
        actor_id=actor_id,
        event_type=event_type,
        title=title,
        description=description,
        metadata_json=meta_str,
    )
    db.add(entry)

    if post_system_message and conversation_id and client_id and freelancer_id:
        sender = actor_id or client_id
        receiver = freelancer_id if sender == client_id else client_id
        msg_text = f"{title}: {description}" if description else title
        sys_msg = Message(
            sender_id=sender,
            receiver_id=receiver,
            project_id=project_id,
            proposal_id=proposal_id,
            conversation_id=conversation_id,
            contract_id=contract_id,
            message_type="system_event",
            event_type=event_type,
            metadata_json=meta_str,
            message=msg_text,
            is_read=False,
        )
        db.add(sys_msg)

    db.flush()
    return entry


def assert_project_participant(
    db: Session,
    *,
    project_id: int,
    user: User,
    freelancer_id: int | None = None,
    proposal_id: int | None = None,
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    is_client = project.client_id == user.id
    proposal = None

    if proposal_id:
        proposal = db.query(Proposal).filter(Proposal.id == proposal_id, Proposal.project_id == project_id).first()
        if not proposal:
            raise HTTPException(status_code=404, detail="Proposal not found for this project")
        target_freelancer_id = proposal.freelancer_id
    elif is_client:
        if freelancer_id:
            target_freelancer_id = freelancer_id
            proposal = (
                db.query(Proposal)
                .filter(Proposal.project_id == project_id, Proposal.freelancer_id == freelancer_id)
                .first()
            )
        else:
            # Find default shortlisted / offered / latest applicant
            proposal = (
                db.query(Proposal)
                .filter(Proposal.project_id == project_id)
                .order_by(Proposal.is_shortlisted.desc(), Proposal.id.desc())
                .first()
            )
            target_freelancer_id = proposal.freelancer_id if proposal else None
    else:
        target_freelancer_id = user.id
        proposal = (
            db.query(Proposal)
            .filter(Proposal.project_id == project_id, Proposal.freelancer_id == user.id)
            .first()
        )
        has_offer = (
            db.query(Offer)
            .filter(Offer.project_id == project_id, Offer.freelancer_id == user.id)
            .first()
        )
        has_contract = (
            db.query(Contract)
            .filter(Contract.project_id == project_id, Contract.freelancer_id == user.id)
            .first()
        )
        if not proposal and not has_offer and not has_contract:
            raise HTTPException(
                status_code=403,
                detail="Only the project client or participating freelancers can access this workspace",
            )

    if not is_client and freelancer_id and int(freelancer_id) != user.id:
        raise HTTPException(status_code=403, detail="Unauthorized access to another freelancer's thread")

    return project, proposal, target_freelancer_id


def assert_contract_participant(db: Session, contract_id: int, user: User, required_role: str | None = None) -> Contract:
    contract = db.query(Contract).filter(Contract.id == contract_id).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")

    if user.id not in (contract.client_id, contract.freelancer_id):
        raise HTTPException(status_code=403, detail="Only contract participants may access or modify this contract")

    if required_role == "client" and user.id != contract.client_id:
        raise HTTPException(status_code=403, detail="Only the contract client can perform this action")
    if required_role == "freelancer" and user.id != contract.freelancer_id:
        raise HTTPException(status_code=403, detail="Only the contracted freelancer can perform this action")

    return contract


def serialize_user_summary(user: User | None) -> dict:
    if not user:
        return {"id": None, "name": "Marketplace User", "email": "", "role": "user"}
    prof = user.profile
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_verified": bool(user.is_verified),
        "title": prof.title if prof else None,
        "company_name": prof.company_name if (prof and prof.is_company_public is not False) else None,
        "location": (prof.location or prof.country) if prof else None,
        "avatar": prof.profile_image if prof else None,
        "hourly_rate": prof.hourly_rate if prof else None,
    }


def build_contract_clauses(project: Project, client_user: User, freelancer_user: User, offer_version) -> dict:
    is_conf = bool(project.is_company_confidential) or (
        client_user.profile is not None and client_user.profile.is_company_public is False
    )
    confidentiality_terms = (
        "Both parties agree to treat all non-public project briefs, source code, datasets, credentials, and "
        "commercial discussions as strictly confidential during the engagement and for 24 months following closure. "
        + (
            "Additionally, client company identity is marked confidential on this project and must not be disclosed publicly without written consent."
            if is_conf
            else "Portfolio showcase of non-confidential completed work requires mutual written permission."
        )
    )
    cancellation_terms = (
        "Either party may request contract termination before completion with written notice recorded in the workspace. "
        "Work completed and approved up to the cancellation date remains payable per agreed milestone values; "
        "undelivered or unstarted milestones are cancelled without further liability."
    )
    dispute_terms = (
        "In the event of a deliverable or payment discrepancy, both parties agree to first attempt good-faith resolution "
        "using written milestone feedback and activity logs within 7 business days before escalating to platform dispute review."
    )
    ip_ownership_terms = (
        "Upon full payment confirmation for an approved milestone or final contract deliverable, all intellectual property "
        "rights in the custom deliverables created specifically for this engagement transfer to the Client, excluding pre-existing "
        "open-source libraries or freelancer background tools disclosed in writing."
    )
    acceptance_mechanism_note = (
        "Explicit Platform Acceptance Record: Clicking 'Accept Contract Version' records the accepting user's ID, "
        "contract version number, UTC timestamp, and acknowledgment status in the platform audit ledger. "
        "This mutual record establishes agreed workspace terms and does NOT automatically constitute a regulated "
        "electronic signature (such as eSign or qualified digital signature) under local statutory law."
    )
    return {
        "client_details": serialize_user_summary(client_user),
        "freelancer_details": serialize_user_summary(freelancer_user),
        "cancellation_terms": cancellation_terms,
        "dispute_terms": dispute_terms,
        "ip_ownership_terms": ip_ownership_terms,
        "confidentiality_terms": confidentiality_terms,
        "acceptance_mechanism_note": acceptance_mechanism_note,
    }

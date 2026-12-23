from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from pydantic import BaseModel
from typing import Optional, List
from db.database import get_db
from db.models import User, Project, Proposal, Offer, OfferVersion, OfferMilestone, Contract
from api.deps import get_current_active_user
from services.workflow_helpers import (
    assert_project_participant,
    ensure_project_conversation,
    validate_offer_terms,
    create_notification,
    log_activity,
    serialize_user_summary,
)

router = APIRouter()


class OfferMilestoneIn(BaseModel):
    title: str
    description: Optional[str] = None
    deliverables: str
    amount: float
    due_date: str


class OfferPayload(BaseModel):
    project_id: int
    proposal_id: Optional[int] = None
    freelancer_id: Optional[int] = None
    scope_summary: str
    deliverables: str
    total_price: float
    currency: str = "INR"
    estimated_start_date: str
    completion_deadline: str
    revision_policy: Optional[str] = ""
    payment_arrangement: str
    additional_terms: Optional[str] = None
    change_summary: Optional[str] = None
    milestones: List[OfferMilestoneIn]
    save_as_draft: bool = False


class OfferResponsePayload(BaseModel):
    note: Optional[str] = None


def _assert_offer_participant(db: Session, offer_id: int, user: User) -> Offer:
    offer = db.query(Offer).filter(Offer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    if user.id not in (offer.client_id, offer.freelancer_id):
        raise HTTPException(status_code=403, detail="Only authorized project participants can access or respond to offers")
    return offer


def _serialize_offer(offer: Offer, db: Session) -> dict:
    project = db.query(Project).filter(Project.id == offer.project_id).first()
    client_user = db.query(User).filter(User.id == offer.client_id).first()
    freelancer_user = db.query(User).filter(User.id == offer.freelancer_id).first()
    versions = (
        db.query(OfferVersion)
        .filter(OfferVersion.offer_id == offer.id)
        .order_by(OfferVersion.version_number.desc())
        .all()
    )
    users = {u.id: u for u in [client_user, freelancer_user] if u}
    contract = db.query(Contract).filter(Contract.offer_id == offer.id).order_by(Contract.id.desc()).first()

    def ser_v(v: OfferVersion) -> dict:
        author = users.get(v.author_id)
        recipient = users.get(v.recipient_id)
        responder = users.get(v.responded_by_id) if v.responded_by_id else None
        return {
            "id": v.id,
            "offerId": v.offer_id,
            "versionNumber": v.version_number,
            "parentVersionId": v.parent_version_id,
            "authorId": v.author_id,
            "authorName": author.name if author else "User",
            "authorRole": author.role if author else "user",
            "recipientId": v.recipient_id,
            "recipientName": recipient.name if recipient else "User",
            "status": v.status,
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
            "respondedById": v.responded_by_id,
            "respondedByName": responder.name if responder else None,
            "respondedAt": v.responded_at.isoformat() if v.responded_at else None,
            "responseNote": v.response_note,
            "sentAt": v.sent_at.isoformat() if v.sent_at else None,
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
        "projectId": offer.project_id,
        "projectTitle": project.title if project else f"Project #{offer.project_id}",
        "proposalId": offer.proposal_id,
        "conversationId": offer.conversation_id,
        "client": serialize_user_summary(client_user),
        "freelancer": serialize_user_summary(freelancer_user),
        "status": offer.status,
        "latestVersionNumber": offer.latest_version_number,
        "currentVersionId": offer.current_version_id,
        "acceptedVersionId": offer.accepted_version_id,
        "contractId": contract.id if contract else None,
        "contractStatus": contract.status if contract else None,
        "currentVersion": ser_v(current_v) if current_v else None,
        "versions": [ser_v(v) for v in versions],
        "createdAt": offer.created_at.isoformat() if offer.created_at else None,
        "updatedAt": offer.updated_at.isoformat() if offer.updated_at else None,
    }


def _compute_change_summary(prev: OfferVersion, total_price: float, milestones_count: int, deadline_dt, user_note: str | None) -> str:
    diffs = []
    if abs(float(prev.total_price) - float(total_price)) > 0.01:
        diffs.append(f"Price ${float(prev.total_price):,.2f} -> ${float(total_price):,.2f}")
    if len(prev.milestones) != milestones_count:
        diffs.append(f"Milestones {len(prev.milestones)} -> {milestones_count}")
    if prev.completion_deadline and prev.completion_deadline.date() != deadline_dt.date():
        diffs.append(f"Deadline {prev.completion_deadline.date().isoformat()} -> {deadline_dt.date().isoformat()}")
    auto = "; ".join(diffs) if diffs else "Terms updated"
    if user_note and user_note.strip():
        return f"{user_note.strip()} ({auto})"
    return auto


@router.get("/projects/{project_id}")
def list_project_offers(
    project_id: int,
    freelancer_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    project, _, target_fl_id = assert_project_participant(
        db, project_id=project_id, user=current_user, freelancer_id=freelancer_id
    )
    q = db.query(Offer).filter(Offer.project_id == project.id)
    if project.client_id != current_user.id:
        q = q.filter(Offer.freelancer_id == current_user.id)
    elif freelancer_id or target_fl_id:
        q = q.filter(Offer.freelancer_id == (freelancer_id or target_fl_id))
    offers = q.order_by(Offer.id.desc()).all()
    return [_serialize_offer(o, db) for o in offers]


@router.get("/{offer_id}")
def get_offer_detail(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    offer = _assert_offer_participant(db, offer_id, current_user)
    return _serialize_offer(offer, db)


@router.post("/", status_code=201)
def create_offer(
    payload: OfferPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    project, proposal, target_freelancer_id = assert_project_participant(
        db,
        project_id=payload.project_id,
        user=current_user,
        freelancer_id=payload.freelancer_id,
        proposal_id=payload.proposal_id,
    )
    if not target_freelancer_id:
        raise HTTPException(status_code=400, detail="Freelancer participant is required to propose terms")

    total, start_dt, end_dt, parsed_ms = validate_offer_terms(
        scope_summary=payload.scope_summary,
        deliverables=payload.deliverables,
        total_price=payload.total_price,
        estimated_start_date=payload.estimated_start_date,
        completion_deadline=payload.completion_deadline,
        revision_policy=payload.revision_policy or "",
        payment_arrangement=payload.payment_arrangement,
        milestones=[m.model_dump() for m in payload.milestones],
    )

    conv = ensure_project_conversation(
        db,
        project_id=project.id,
        client_id=project.client_id,
        freelancer_id=target_freelancer_id,
        proposal_id=proposal.id if proposal else None,
    )

    existing_offer = (
        db.query(Offer)
        .filter(
            Offer.project_id == project.id,
            Offer.client_id == project.client_id,
            Offer.freelancer_id == target_freelancer_id,
        )
        .order_by(Offer.id.desc())
        .first()
    )

    recipient_id = target_freelancer_id if current_user.id == project.client_id else project.client_id
    initial_status = "Draft" if payload.save_as_draft else "Pending Response"

    if existing_offer:
        # Cannot silently overwrite accepted or active-pending offer; if accepted & contract revision requested, allow creating new counteroffer version!
        if existing_offer.status == "Pending Response":
            raise HTTPException(
                status_code=409,
                detail="An offer is already pending response. Counteroffer or withdraw it instead of creating a duplicate.",
            )
        if existing_offer.status == "Accepted":
            # Only allow new offer version if a linked contract has status revision_requested!
            linked_contract = (
                db.query(Contract).filter(Contract.offer_id == existing_offer.id).order_by(Contract.id.desc()).first()
            )
            if not linked_contract or linked_contract.status != "revision_requested":
                raise HTTPException(
                    status_code=409,
                    detail="An accepted offer cannot be silently modified. Request contract changes or use an amendment.",
                )
        offer = existing_offer
        prev_v = (
            db.query(OfferVersion).filter(OfferVersion.id == offer.current_version_id).first()
            if offer.current_version_id
            else None
        )
        if prev_v and prev_v.status == "Draft":
            prev_v.status = "Superseded"
        next_ver_num = int(offer.latest_version_number or 0) + 1
        offer.latest_version_number = next_ver_num
        offer.status = initial_status
        parent_id = prev_v.id if prev_v else None
        change_sum = (
            _compute_change_summary(prev_v, total, len(parsed_ms), end_dt, payload.change_summary)
            if prev_v
            else (payload.change_summary or "Initial offer proposed")
        )
    else:
        offer = Offer(
            project_id=project.id,
            proposal_id=proposal.id if proposal else None,
            conversation_id=conv.id,
            client_id=project.client_id,
            freelancer_id=target_freelancer_id,
            created_by_id=current_user.id,
            latest_version_number=1,
            status=initial_status,
        )
        db.add(offer)
        db.flush()
        next_ver_num = 1
        parent_id = None
        change_sum = payload.change_summary or "Initial offer terms proposed"

    ver = OfferVersion(
        offer_id=offer.id,
        version_number=next_ver_num,
        parent_version_id=parent_id,
        author_id=current_user.id,
        recipient_id=recipient_id,
        status=initial_status,
        scope_summary=payload.scope_summary.strip(),
        deliverables=payload.deliverables.strip(),
        total_price=total,
        currency=(payload.currency or "INR").upper(),
        estimated_start_date=start_dt,
        completion_deadline=end_dt,
        revision_policy=(payload.revision_policy or "").strip(),
        payment_arrangement=payload.payment_arrangement.strip(),
        additional_terms=(payload.additional_terms or "").strip() or None,
        change_summary=change_sum,
        sent_at=None if payload.save_as_draft else func.now(),
    )
    db.add(ver)
    db.flush()

    for m in parsed_ms:
        db.add(OfferMilestone(offer_version_id=ver.id, **m))

    offer.current_version_id = ver.id
    db.flush()

    if not payload.save_as_draft:
        ev_type = "offer_proposed" if next_ver_num == 1 else "offer_countered"
        ev_title = f"Offer v{next_ver_num} Proposed" if next_ver_num == 1 else f"Offer Revised (v{next_ver_num})"
        log_activity(
            db,
            project_id=project.id,
            proposal_id=offer.proposal_id,
            conversation_id=conv.id,
            offer_id=offer.id,
            actor_id=current_user.id,
            event_type=ev_type,
            title=ev_title,
            description=f"{current_user.name} proposed {ver.currency} {total:,.2f} across {len(parsed_ms)} milestone(s). {change_sum}",
            metadata={
                "offer_id": offer.id,
                "version_number": next_ver_num,
                "total_price": total,
                "currency": ver.currency,
                "milestones_count": len(parsed_ms),
                "estimated_start_date": start_dt.isoformat(),
                "completion_deadline": end_dt.isoformat(),
                "scope_summary": ver.scope_summary,
                "payment_arrangement": ver.payment_arrangement,
                "revision_policy": ver.revision_policy,
            },
            client_id=offer.client_id,
            freelancer_id=offer.freelancer_id,
        )
        create_notification(
            db,
            user_id=recipient_id,
            title=ev_title,
            content=f'{current_user.name} sent structured offer terms (v{next_ver_num}, {ver.currency} {total:,.2f}) for "{project.title}".',
            notif_type="offer_proposed",
            link_url=f"/projects/{project.id}/offers?offer_id={offer.id}",
            project_id=project.id,
            proposal_id=offer.proposal_id,
            offer_id=offer.id,
        )

    db.commit()
    db.refresh(offer)
    return _serialize_offer(offer, db)


@router.put("/{offer_id}/draft")
def update_draft_offer(
    offer_id: int,
    payload: OfferPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    offer = _assert_offer_participant(db, offer_id, current_user)
    ver = db.query(OfferVersion).filter(OfferVersion.id == offer.current_version_id).first()
    if not ver or ver.status != "Draft":
        raise HTTPException(status_code=409, detail="Only a Draft offer version can be edited directly. Create a counteroffer instead.")
    if ver.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the draft author can edit this draft")

    total, start_dt, end_dt, parsed_ms = validate_offer_terms(
        scope_summary=payload.scope_summary,
        deliverables=payload.deliverables,
        total_price=payload.total_price,
        estimated_start_date=payload.estimated_start_date,
        completion_deadline=payload.completion_deadline,
        revision_policy=payload.revision_policy or "",
        payment_arrangement=payload.payment_arrangement,
        milestones=[m.model_dump() for m in payload.milestones],
    )

    ver.scope_summary = payload.scope_summary.strip()
    ver.deliverables = payload.deliverables.strip()
    ver.total_price = total
    ver.currency = (payload.currency or "INR").upper()
    ver.estimated_start_date = start_dt
    ver.completion_deadline = end_dt
    ver.revision_policy = (payload.revision_policy or "").strip()
    ver.payment_arrangement = payload.payment_arrangement.strip()
    ver.additional_terms = (payload.additional_terms or "").strip() or None
    if payload.change_summary is not None:
        ver.change_summary = payload.change_summary.strip() or ver.change_summary

    db.query(OfferMilestone).filter(OfferMilestone.offer_version_id == ver.id).delete(synchronize_session=False)
    for m in parsed_ms:
        db.add(OfferMilestone(offer_version_id=ver.id, **m))

    db.commit()
    return _serialize_offer(offer, db)


@router.post("/{offer_id}/send")
def send_draft_offer(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    offer = _assert_offer_participant(db, offer_id, current_user)
    ver = db.query(OfferVersion).filter(OfferVersion.id == offer.current_version_id).first()
    if not ver or ver.status != "Draft":
        raise HTTPException(status_code=400, detail="Only a Draft offer can be finalized and sent")
    if ver.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the draft author can send this offer")

    project = db.query(Project).filter(Project.id == offer.project_id).first()
    ver.status = "Pending Response"
    ver.sent_at = func.now()
    offer.status = "Pending Response"

    conv = ensure_project_conversation(
        db,
        project_id=offer.project_id,
        client_id=offer.client_id,
        freelancer_id=offer.freelancer_id,
        proposal_id=offer.proposal_id,
    )
    offer.conversation_id = conv.id

    log_activity(
        db,
        project_id=offer.project_id,
        proposal_id=offer.proposal_id,
        conversation_id=conv.id,
        offer_id=offer.id,
        actor_id=current_user.id,
        event_type="offer_proposed",
        title=f"Offer v{ver.version_number} Proposed",
        description=f"{current_user.name} sent offer v{ver.version_number} for {ver.currency} {ver.total_price:,.2f}.",
        metadata={
            "offer_id": offer.id,
            "version_number": ver.version_number,
            "total_price": ver.total_price,
            "currency": ver.currency,
            "milestones_count": len(ver.milestones),
            "estimated_start_date": ver.estimated_start_date.isoformat() if ver.estimated_start_date else None,
            "completion_deadline": ver.completion_deadline.isoformat() if ver.completion_deadline else None,
            "scope_summary": ver.scope_summary,
            "payment_arrangement": ver.payment_arrangement,
            "revision_policy": ver.revision_policy,
        },
        client_id=offer.client_id,
        freelancer_id=offer.freelancer_id,
    )
    create_notification(
        db,
        user_id=ver.recipient_id,
        title=f"Offer v{ver.version_number} Received",
        content=f'{current_user.name} sent formal offer terms for "{project.title if project else "Project"}".',
        notif_type="offer_proposed",
        link_url=f"/projects/{offer.project_id}/offers?offer_id={offer.id}",
        project_id=offer.project_id,
        proposal_id=offer.proposal_id,
        offer_id=offer.id,
    )
    db.commit()
    return _serialize_offer(offer, db)


@router.post("/{offer_id}/counteroffer", status_code=201)
def counteroffer(
    offer_id: int,
    payload: OfferPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    offer = _assert_offer_participant(db, offer_id, current_user)
    prev_v = db.query(OfferVersion).filter(OfferVersion.id == offer.current_version_id).first()
    if not prev_v:
        raise HTTPException(status_code=404, detail="No base offer version found")

    if offer.status == "Accepted":
        linked_contract = db.query(Contract).filter(Contract.offer_id == offer.id).order_by(Contract.id.desc()).first()
        if not linked_contract or linked_contract.status != "revision_requested":
            raise HTTPException(
                status_code=409,
                detail="This offer is already accepted and locked. Request contract changes or use an amendment.",
            )
    elif prev_v.status == "Pending Response":
        if prev_v.recipient_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Wait for the recipient to respond or withdraw your pending offer before proposing new terms.",
            )
    elif prev_v.status not in ("Declined", "Withdrawn", "Counteroffered", "Accepted"):
        raise HTTPException(status_code=400, detail=f"Cannot counteroffer from status '{prev_v.status}'")

    total, start_dt, end_dt, parsed_ms = validate_offer_terms(
        scope_summary=payload.scope_summary,
        deliverables=payload.deliverables,
        total_price=payload.total_price,
        estimated_start_date=payload.estimated_start_date,
        completion_deadline=payload.completion_deadline,
        revision_policy=payload.revision_policy or "",
        payment_arrangement=payload.payment_arrangement,
        milestones=[m.model_dump() for m in payload.milestones],
    )

    if prev_v.status == "Pending Response":
        prev_v.status = "Counteroffered"
        prev_v.responded_by_id = current_user.id
        prev_v.responded_at = func.now()
    elif prev_v.status == "Accepted":
        # Preserve accepted version, mark superseded only after new offer is generated? Keep Accepted or Superseded cleanly:
        prev_v.status = "Superseded"

    next_num = int(offer.latest_version_number or prev_v.version_number) + 1
    recipient_id = offer.freelancer_id if current_user.id == offer.client_id else offer.client_id
    new_status = "Draft" if payload.save_as_draft else "Pending Response"
    change_sum = _compute_change_summary(prev_v, total, len(parsed_ms), end_dt, payload.change_summary)

    new_v = OfferVersion(
        offer_id=offer.id,
        version_number=next_num,
        parent_version_id=prev_v.id,
        author_id=current_user.id,
        recipient_id=recipient_id,
        status=new_status,
        scope_summary=payload.scope_summary.strip(),
        deliverables=payload.deliverables.strip(),
        total_price=total,
        currency=(payload.currency or "INR").upper(),
        estimated_start_date=start_dt,
        completion_deadline=end_dt,
        revision_policy=(payload.revision_policy or "").strip(),
        payment_arrangement=payload.payment_arrangement.strip(),
        additional_terms=(payload.additional_terms or "").strip() or None,
        change_summary=change_sum,
        sent_at=None if payload.save_as_draft else func.now(),
    )
    db.add(new_v)
    db.flush()

    for m in parsed_ms:
        db.add(OfferMilestone(offer_version_id=new_v.id, **m))

    offer.latest_version_number = next_num
    offer.current_version_id = new_v.id
    offer.status = new_status

    conv = ensure_project_conversation(
        db,
        project_id=offer.project_id,
        client_id=offer.client_id,
        freelancer_id=offer.freelancer_id,
        proposal_id=offer.proposal_id,
    )
    project = db.query(Project).filter(Project.id == offer.project_id).first()

    if not payload.save_as_draft:
        log_activity(
            db,
            project_id=offer.project_id,
            proposal_id=offer.proposal_id,
            conversation_id=conv.id,
            offer_id=offer.id,
            actor_id=current_user.id,
            event_type="offer_countered",
            title=f"Counteroffer v{next_num} Proposed",
            description=f"{current_user.name} counteroffered {new_v.currency} {total:,.2f}. Changes: {change_sum}",
            metadata={
                "offer_id": offer.id,
                "version_number": next_num,
                "total_price": total,
                "currency": new_v.currency,
                "milestones_count": len(parsed_ms),
                "estimated_start_date": start_dt.isoformat(),
                "completion_deadline": end_dt.isoformat(),
                "scope_summary": new_v.scope_summary,
                "payment_arrangement": new_v.payment_arrangement,
                "revision_policy": new_v.revision_policy,
            },
            client_id=offer.client_id,
            freelancer_id=offer.freelancer_id,
        )
        create_notification(
            db,
            user_id=recipient_id,
            title=f"Counteroffer v{next_num} Received",
            content=f'{current_user.name} sent a counteroffer (v{next_num}, {new_v.currency} {total:,.2f}) on "{project.title if project else "Project"}".',
            notif_type="offer_countered",
            link_url=f"/projects/{offer.project_id}/offers?offer_id={offer.id}",
            project_id=offer.project_id,
            proposal_id=offer.proposal_id,
            offer_id=offer.id,
        )

    db.commit()
    return _serialize_offer(offer, db)


@router.post("/{offer_id}/accept")
def accept_offer(
    offer_id: int,
    payload: Optional[OfferResponsePayload] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    offer = _assert_offer_participant(db, offer_id, current_user)
    ver = db.query(OfferVersion).filter(OfferVersion.id == offer.current_version_id).first()
    if not ver:
        raise HTTPException(status_code=404, detail="Offer version not found")
    if ver.status == "Accepted":
        raise HTTPException(status_code=409, detail="This offer version has already been accepted")
    if ver.status != "Pending Response":
        raise HTTPException(status_code=400, detail=f"Cannot accept an offer in '{ver.status}' state")
    if ver.recipient_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the offer recipient can accept this offer version")

    ver.status = "Accepted"
    ver.responded_by_id = current_user.id
    ver.responded_at = func.now()
    ver.response_note = payload.note.strip() if (payload and payload.note) else None

    # Mark any earlier non-accepted versions that were superseded
    db.query(OfferVersion).filter(
        OfferVersion.offer_id == offer.id,
        OfferVersion.id != ver.id,
        OfferVersion.status == "Draft",
    ).update({"status": "Superseded"}, synchronize_session=False)

    offer.status = "Accepted"
    offer.accepted_version_id = ver.id

    conv = ensure_project_conversation(
        db,
        project_id=offer.project_id,
        client_id=offer.client_id,
        freelancer_id=offer.freelancer_id,
        proposal_id=offer.proposal_id,
    )
    project = db.query(Project).filter(Project.id == offer.project_id).first()

    # Explicitly do NOT activate any contract here — contract generation & dual acceptance follow!
    log_activity(
        db,
        project_id=offer.project_id,
        proposal_id=offer.proposal_id,
        conversation_id=conv.id,
        offer_id=offer.id,
        actor_id=current_user.id,
        event_type="offer_accepted",
        title=f"Offer v{ver.version_number} Accepted",
        description=(
            f"{current_user.name} accepted Offer v{ver.version_number} ({ver.currency} {ver.total_price:,.2f}). "
            "Ready to generate contract draft for formal review and acceptance."
        ),
        metadata={"offer_id": offer.id, "version_number": ver.version_number},
        client_id=offer.client_id,
        freelancer_id=offer.freelancer_id,
    )
    create_notification(
        db,
        user_id=ver.author_id,
        title=f"Offer v{ver.version_number} Accepted",
        content=(
            f'{current_user.name} accepted Offer v{ver.version_number} for "{project.title if project else "Project"}". '
            "Next step: generate and review the formal contract draft before activation."
        ),
        notif_type="offer_accepted",
        link_url=f"/projects/{offer.project_id}/offers?offer_id={offer.id}",
        project_id=offer.project_id,
        proposal_id=offer.proposal_id,
        offer_id=offer.id,
    )

    db.commit()
    return _serialize_offer(offer, db)


@router.post("/{offer_id}/decline")
def decline_offer(
    offer_id: int,
    payload: Optional[OfferResponsePayload] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    offer = _assert_offer_participant(db, offer_id, current_user)
    ver = db.query(OfferVersion).filter(OfferVersion.id == offer.current_version_id).first()
    if not ver or ver.status != "Pending Response":
        raise HTTPException(status_code=400, detail="Only a Pending Response offer can be declined")
    if ver.recipient_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the offer recipient can decline this offer")

    ver.status = "Declined"
    ver.responded_by_id = current_user.id
    ver.responded_at = func.now()
    ver.response_note = payload.note.strip() if (payload and payload.note) else None
    offer.status = "Declined"

    conv = ensure_project_conversation(
        db,
        project_id=offer.project_id,
        client_id=offer.client_id,
        freelancer_id=offer.freelancer_id,
        proposal_id=offer.proposal_id,
    )
    project = db.query(Project).filter(Project.id == offer.project_id).first()

    log_activity(
        db,
        project_id=offer.project_id,
        proposal_id=offer.proposal_id,
        conversation_id=conv.id,
        offer_id=offer.id,
        actor_id=current_user.id,
        event_type="offer_declined",
        title=f"Offer v{ver.version_number} Declined",
        description=f"{current_user.name} declined Offer v{ver.version_number}."
        + (f" Note: {ver.response_note}" if ver.response_note else ""),
        metadata={"offer_id": offer.id, "version_number": ver.version_number},
        client_id=offer.client_id,
        freelancer_id=offer.freelancer_id,
    )
    create_notification(
        db,
        user_id=ver.author_id,
        title=f"Offer v{ver.version_number} Declined",
        content=f'{current_user.name} declined Offer v{ver.version_number} on "{project.title if project else "Project"}".',
        notif_type="offer_declined",
        link_url=f"/projects/{offer.project_id}/offers?offer_id={offer.id}",
        project_id=offer.project_id,
        proposal_id=offer.proposal_id,
        offer_id=offer.id,
    )

    db.commit()
    return _serialize_offer(offer, db)


@router.post("/{offer_id}/withdraw")
def withdraw_offer(
    offer_id: int,
    payload: Optional[OfferResponsePayload] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    offer = _assert_offer_participant(db, offer_id, current_user)
    ver = db.query(OfferVersion).filter(OfferVersion.id == offer.current_version_id).first()
    if not ver or ver.status not in ("Pending Response", "Draft"):
        raise HTTPException(status_code=400, detail="Only a Draft or Pending Response offer can be withdrawn")
    if ver.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the offer sender can withdraw this offer")

    was_pending = ver.status == "Pending Response"
    ver.status = "Withdrawn"
    ver.responded_by_id = current_user.id
    ver.responded_at = func.now()
    ver.response_note = payload.note.strip() if (payload and payload.note) else None
    offer.status = "Withdrawn"

    if was_pending:
        conv = ensure_project_conversation(
            db,
            project_id=offer.project_id,
            client_id=offer.client_id,
            freelancer_id=offer.freelancer_id,
            proposal_id=offer.proposal_id,
        )
        project = db.query(Project).filter(Project.id == offer.project_id).first()
        log_activity(
            db,
            project_id=offer.project_id,
            proposal_id=offer.proposal_id,
            conversation_id=conv.id,
            offer_id=offer.id,
            actor_id=current_user.id,
            event_type="offer_withdrawn",
            title=f"Offer v{ver.version_number} Withdrawn",
            description=f"{current_user.name} withdrew Offer v{ver.version_number}.",
            metadata={"offer_id": offer.id, "version_number": ver.version_number},
            client_id=offer.client_id,
            freelancer_id=offer.freelancer_id,
        )
        create_notification(
            db,
            user_id=ver.recipient_id,
            title=f"Offer v{ver.version_number} Withdrawn",
            content=f'{current_user.name} withdrew Offer v{ver.version_number} on "{project.title if project else "Project"}".',
            notif_type="offer_withdrawn",
            link_url=f"/projects/{offer.project_id}/offers?offer_id={offer.id}",
            project_id=offer.project_id,
            proposal_id=offer.proposal_id,
            offer_id=offer.id,
        )

    db.commit()
    return _serialize_offer(offer, db)

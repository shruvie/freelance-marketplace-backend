import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from pydantic import BaseModel
from typing import Optional, List
from db.database import get_db
from db.models import (
    User,
    Project,
    Contract,
    Milestone,
    MilestoneSubmission,
    MilestoneReview,
    Payment,
)
from api.deps import get_current_active_user
from services.workflow_helpers import (
    assert_contract_participant,
    create_notification,
    ensure_project_conversation,
    log_activity,
    parse_dt,
    serialize_user_summary,
)

router = APIRouter()


class LinkItem(BaseModel):
    label: str
    url: str


class AttachmentItem(BaseModel):
    name: str
    url: str
    size: Optional[str] = None
    type: Optional[str] = None


class MilestoneSubmitPayload(BaseModel):
    notes: str
    links: List[LinkItem] = []
    attachments: List[AttachmentItem] = []


class MilestoneReviewPayload(BaseModel):
    decision: str  # approved | revision_requested
    feedback: Optional[str] = None


class PaymentRecordPayload(BaseModel):
    milestone_id: Optional[int] = None
    amount: float
    currency: str = "USD"
    payment_method: str  # upi | bank_transfer | other
    payment_reference: str
    payment_date: str
    proof_url: Optional[str] = None
    notes: Optional[str] = None


class PaymentConfirmPayload(BaseModel):
    action: str  # confirm | dispute
    note: Optional[str] = None


def _parse_json(raw: str | None, fallback):
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _norm_status(raw_status: str | None) -> str:
    if raw_status == "pending":
        return "not_started"
    if raw_status == "paid":
        return "completed"
    return raw_status or "not_started"


def _serialize_milestone_detail(ms: Milestone, contract: Contract, current_user: User, db: Session) -> dict:
    project = db.query(Project).filter(Project.id == contract.project_id).first()
    client_u = db.query(User).filter(User.id == contract.client_id).first()
    fl_u = db.query(User).filter(User.id == contract.freelancer_id).first()
    users = {u.id: u for u in [client_u, fl_u] if u}

    submissions = (
        db.query(MilestoneSubmission)
        .filter(MilestoneSubmission.milestone_id == ms.id)
        .order_by(MilestoneSubmission.version_number.desc())
        .all()
    )
    reviews = (
        db.query(MilestoneReview)
        .filter(MilestoneReview.milestone_id == ms.id)
        .order_by(MilestoneReview.created_at.desc())
        .all()
    )
    payments = (
        db.query(Payment)
        .filter(Payment.milestone_id == ms.id)
        .order_by(Payment.created_at.desc())
        .all()
    )

    norm_status = _norm_status(ms.status)
    pay_status = ms.payment_status or ("confirmed" if ms.status == "paid" else "unpaid")

    return {
        "milestone": {
            "id": ms.id,
            "contractId": ms.contract_id,
            "projectId": contract.project_id,
            "projectTitle": project.title if project else f"Project #{contract.project_id}",
            "sortOrder": ms.sort_order or 1,
            "title": ms.title,
            "description": ms.description,
            "deliverables": ms.deliverables or ms.description,
            "amount": float(ms.amount or 0),
            "currency": contract.currency or "USD",
            "paymentArrangement": contract.payment_arrangement,
            "deadline": ms.deadline.isoformat() if ms.deadline else None,
            "status": norm_status,
            "paymentStatus": pay_status,
            "revisionCount": int(ms.revision_count or 0),
            "submittedAt": ms.submitted_at.isoformat() if ms.submitted_at else None,
            "approvedAt": ms.approved_at.isoformat() if ms.approved_at else None,
            "completedAt": ms.completed_at.isoformat() if ms.completed_at else None,
        },
        "contract": {
            "id": contract.id,
            "status": contract.status,
            "agreedPrice": float(contract.agreed_price or 0),
            "currency": contract.currency or "USD",
            "paymentArrangement": contract.payment_arrangement,
            "revisionPolicy": contract.revision_policy,
            "latestVersionNumber": contract.latest_version_number or 1,
            "client": serialize_user_summary(client_u),
            "freelancer": serialize_user_summary(fl_u),
            "viewerRole": "client" if current_user.id == contract.client_id else "freelancer",
        },
        "submissions": [
            {
                "id": s.id,
                "versionNumber": s.version_number,
                "submittedById": s.submitted_by_id,
                "submittedByName": users[s.submitted_by_id].name if s.submitted_by_id in users else "Freelancer",
                "notes": s.notes,
                "links": _parse_json(s.links_json, []),
                "attachments": _parse_json(s.attachments_json, []),
                "status": s.status,
                "createdAt": s.created_at.isoformat() if s.created_at else None,
                "reviews": [
                    {
                        "id": r.id,
                        "decision": r.decision,
                        "feedback": r.feedback,
                        "reviewerId": r.reviewer_id,
                        "reviewerName": users[r.reviewer_id].name if r.reviewer_id in users else "Client",
                        "createdAt": r.created_at.isoformat() if r.created_at else None,
                    }
                    for r in reviews
                    if r.submission_id == s.id
                ],
            }
            for s in submissions
        ],
        "revisionHistory": [
            {
                "id": r.id,
                "submissionId": r.submission_id,
                "decision": r.decision,
                "feedback": r.feedback,
                "reviewerName": users[r.reviewer_id].name if r.reviewer_id in users else "Client",
                "createdAt": r.created_at.isoformat() if r.created_at else None,
            }
            for r in reviews
            if r.decision == "revision_requested"
        ],
        "approvalHistory": [
            {
                "id": r.id,
                "submissionId": r.submission_id,
                "decision": r.decision,
                "feedback": r.feedback,
                "reviewerName": users[r.reviewer_id].name if r.reviewer_id in users else "Client",
                "createdAt": r.created_at.isoformat() if r.created_at else None,
            }
            for r in reviews
            if r.decision == "approved"
        ],
        "payments": [
            {
                "id": p.id,
                "amount": float(p.amount or 0),
                "currency": p.currency or contract.currency or "USD",
                "paymentMethod": p.payment_method or p.provider or "bank_transfer",
                "paymentReference": p.payment_reference or p.provider_tx_id,
                "paymentDate": p.payment_date.isoformat() if p.payment_date else (p.created_at.isoformat() if p.created_at else None),
                "proofUrl": p.proof_url,
                "notes": p.notes,
                "paymentArrangement": p.payment_arrangement or contract.payment_arrangement,
                "status": p.status,
                "confirmationStatus": p.confirmation_status or ("confirmed" if p.status == "completed" else "pending_confirmation"),
                "confirmedAt": p.confirmed_at.isoformat() if p.confirmed_at else None,
                "confirmationNote": p.confirmation_note,
                "createdAt": p.created_at.isoformat() if p.created_at else None,
            }
            for p in payments
        ],
    }


def _assert_milestone_participant(db: Session, milestone_id: int, user: User, required_role: str | None = None):
    ms = db.query(Milestone).filter(Milestone.id == milestone_id).first()
    if not ms:
        raise HTTPException(status_code=404, detail="Milestone not found")
    contract = assert_contract_participant(db, ms.contract_id, user, required_role=required_role)
    return ms, contract


@router.get("/milestones/{milestone_id}")
def get_milestone_detail(
    milestone_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ms, contract = _assert_milestone_participant(db, milestone_id, current_user)
    return _serialize_milestone_detail(ms, contract, current_user, db)


@router.post("/milestones/{milestone_id}/start")
def start_milestone_work(
    milestone_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ms, contract = _assert_milestone_participant(db, milestone_id, current_user, required_role="freelancer")
    if contract.status != "active":
        raise HTTPException(status_code=409, detail="Contract must be active before starting milestone work")

    cur = _norm_status(ms.status)
    if cur not in ("not_started", "revision_requested"):
        raise HTTPException(status_code=400, detail=f"Cannot start work when milestone is '{cur}'")

    ms.status = "in_progress"
    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )
    log_activity(
        db,
        project_id=contract.project_id,
        conversation_id=conv.id,
        contract_id=contract.id,
        milestone_id=ms.id,
        actor_id=current_user.id,
        event_type="milestone_started",
        title=f"Milestone Started: {ms.title}",
        description=f"{current_user.name} moved milestone '{ms.title}' to In Progress.",
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
    )
    db.commit()
    return _serialize_milestone_detail(ms, contract, current_user, db)


@router.post("/milestones/{milestone_id}/submit", status_code=201)
def submit_milestone_deliverables(
    milestone_id: int,
    payload: MilestoneSubmitPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ms, contract = _assert_milestone_participant(db, milestone_id, current_user, required_role="freelancer")
    if contract.status != "active":
        raise HTTPException(status_code=409, detail="Contract must be active before submitting deliverables")
    if not (payload.notes or "").strip():
        raise HTTPException(status_code=400, detail="Submission notes are required")

    cur = _norm_status(ms.status)
    if cur not in ("not_started", "in_progress", "revision_requested"):
        raise HTTPException(status_code=400, detail=f"Cannot submit deliverables when milestone status is '{cur}'")

    last_ver = (
        db.query(func.max(MilestoneSubmission.version_number))
        .filter(MilestoneSubmission.milestone_id == ms.id)
        .scalar()
        or 0
    )
    next_ver = int(last_ver) + 1

    sub = MilestoneSubmission(
        milestone_id=ms.id,
        contract_id=contract.id,
        submitted_by_id=current_user.id,
        version_number=next_ver,
        notes=payload.notes.strip(),
        links_json=json.dumps([l.model_dump() for l in payload.links if l.url.strip()]),
        attachments_json=json.dumps([a.model_dump() for a in payload.attachments if a.url.strip() or a.name.strip()]),
        status="submitted",
    )
    db.add(sub)
    db.flush()

    ms.status = "submitted"
    ms.submitted_at = func.now()

    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )
    log_activity(
        db,
        project_id=contract.project_id,
        conversation_id=conv.id,
        contract_id=contract.id,
        milestone_id=ms.id,
        actor_id=current_user.id,
        event_type="milestone_submitted",
        title=f"Deliverable v{next_ver} Submitted: {ms.title}",
        description=f"{current_user.name} submitted deliverables for '{ms.title}'.",
        metadata={"milestone_id": ms.id, "submission_id": sub.id, "version_number": next_ver},
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
    )
    create_notification(
        db,
        user_id=contract.client_id,
        title=f"Deliverable Submitted: {ms.title}",
        content=f"{current_user.name} submitted work (v{next_ver}) for '{ms.title}'. Review and approve or request revisions.",
        notif_type="milestone_submitted",
        link_url=f"/contracts/{contract.id}/milestones/{ms.id}",
        project_id=contract.project_id,
        contract_id=contract.id,
        milestone_id=ms.id,
    )

    db.commit()
    return _serialize_milestone_detail(ms, contract, current_user, db)


@router.post("/milestones/{milestone_id}/review")
def review_milestone_submission(
    milestone_id: int,
    payload: MilestoneReviewPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ms, contract = _assert_milestone_participant(db, milestone_id, current_user, required_role="client")
    if contract.status != "active":
        raise HTTPException(status_code=409, detail="Contract must be active to review submissions")

    cur = _norm_status(ms.status)
    if cur != "submitted":
        raise HTTPException(status_code=400, detail="Only a 'submitted' milestone can be reviewed")

    decision = (payload.decision or "").lower().strip()
    if decision not in ("approved", "revision_requested"):
        raise HTTPException(status_code=400, detail="Decision must be 'approved' or 'revision_requested'")
    if decision == "revision_requested" and not (payload.feedback or "").strip():
        raise HTTPException(status_code=400, detail="Written feedback is required when requesting a revision")

    latest_sub = (
        db.query(MilestoneSubmission)
        .filter(MilestoneSubmission.milestone_id == ms.id)
        .order_by(MilestoneSubmission.version_number.desc())
        .first()
    )
    if not latest_sub:
        raise HTTPException(status_code=400, detail="No submission found for this milestone")

    rev = MilestoneReview(
        milestone_id=ms.id,
        submission_id=latest_sub.id,
        reviewer_id=current_user.id,
        decision=decision,
        feedback=(payload.feedback or "").strip() or None,
    )
    db.add(rev)

    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )

    if decision == "approved":
        latest_sub.status = "approved"
        ms.status = "approved"
        ms.approved_at = func.now()
        # CRITICAL: Do NOT change ms.payment_status here! Approval does NOT mark payment as completed.
        log_activity(
            db,
            project_id=contract.project_id,
            conversation_id=conv.id,
            contract_id=contract.id,
            milestone_id=ms.id,
            actor_id=current_user.id,
            event_type="milestone_approved",
            title=f"Milestone Approved: {ms.title}",
            description=(
                f"{current_user.name} approved submission v{latest_sub.version_number} for '{ms.title}'. "
                "Payment tracking remains separate until external payment is recorded and confirmed."
            ),
            metadata={"milestone_id": ms.id, "submission_id": latest_sub.id},
            client_id=contract.client_id,
            freelancer_id=contract.freelancer_id,
        )
        create_notification(
            db,
            user_id=contract.freelancer_id,
            title=f"Milestone Approved: {ms.title}",
            content=f"{current_user.name} approved '{ms.title}' (payment status: {ms.payment_status or 'unpaid'}).",
            notif_type="milestone_approved",
            link_url=f"/contracts/{contract.id}/milestones/{ms.id}",
            project_id=contract.project_id,
            contract_id=contract.id,
            milestone_id=ms.id,
        )
    else:
        latest_sub.status = "revision_requested"
        ms.status = "revision_requested"
        ms.revision_count = int(ms.revision_count or 0) + 1
        log_activity(
            db,
            project_id=contract.project_id,
            conversation_id=conv.id,
            contract_id=contract.id,
            milestone_id=ms.id,
            actor_id=current_user.id,
            event_type="milestone_revision_requested",
            title=f"Revision Requested: {ms.title}",
            description=f"{current_user.name} requested revisions on submission v{latest_sub.version_number}: {payload.feedback.strip()}",
            metadata={"milestone_id": ms.id, "submission_id": latest_sub.id},
            client_id=contract.client_id,
            freelancer_id=contract.freelancer_id,
        )
        create_notification(
            db,
            user_id=contract.freelancer_id,
            title=f"Revision Requested: {ms.title}",
            content=f"{current_user.name} requested changes on '{ms.title}': {payload.feedback.strip()}",
            notif_type="milestone_revision_requested",
            link_url=f"/contracts/{contract.id}/milestones/{ms.id}",
            project_id=contract.project_id,
            contract_id=contract.id,
            milestone_id=ms.id,
        )

    db.commit()
    return _serialize_milestone_detail(ms, contract, current_user, db)


@router.post("/milestones/{milestone_id}/complete")
def complete_milestone(
    milestone_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ms, contract = _assert_milestone_participant(db, milestone_id, current_user, required_role="client")
    cur = _norm_status(ms.status)
    if cur != "approved":
        raise HTTPException(status_code=400, detail="Only an 'approved' milestone can be marked Completed")

    ms.status = "completed"
    ms.completed_at = func.now()
    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )
    log_activity(
        db,
        project_id=contract.project_id,
        conversation_id=conv.id,
        contract_id=contract.id,
        milestone_id=ms.id,
        actor_id=current_user.id,
        event_type="milestone_completed",
        title=f"Milestone Completed: {ms.title}",
        description=f"{current_user.name} marked milestone '{ms.title}' as Completed.",
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
    )
    db.commit()
    return _serialize_milestone_detail(ms, contract, current_user, db)


@router.post("/contracts/{contract_id}/payments", status_code=201)
def record_external_payment(
    contract_id: int,
    payload: PaymentRecordPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contract = assert_contract_participant(db, contract_id, current_user, required_role="client")
    if contract.status not in ("active", "completed"):
        raise HTTPException(status_code=409, detail="Payments can only be recorded for active contracts")

    method = (payload.payment_method or "").lower().strip()
    if method not in ("upi", "bank_transfer", "other"):
        raise HTTPException(status_code=400, detail="payment_method must be 'upi', 'bank_transfer', or 'other'")
    if not (payload.payment_reference or "").strip():
        raise HTTPException(status_code=400, detail="Payment reference / UTR / transaction ID is required")
    if payload.amount is None or float(payload.amount) <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be greater than 0")

    pay_dt = parse_dt(payload.payment_date, "payment_date")

    ms = None
    if payload.milestone_id:
        ms = (
            db.query(Milestone)
            .filter(Milestone.id == payload.milestone_id, Milestone.contract_id == contract.id)
            .first()
        )
        if not ms:
            raise HTTPException(status_code=404, detail="Milestone not found on this contract")

    pay = Payment(
        contract_id=contract.id,
        milestone_id=ms.id if ms else None,
        amount=round(float(payload.amount), 2),
        currency=(payload.currency or contract.currency or "USD").upper(),
        provider=method,
        provider_tx_id=payload.payment_reference.strip(),
        status="recorded",
        payment_method=method,
        payment_reference=payload.payment_reference.strip(),
        payment_date=pay_dt,
        proof_url=(payload.proof_url or "").strip() or None,
        notes=(payload.notes or "").strip() or None,
        payment_arrangement=contract.payment_arrangement,
        recorded_by_id=current_user.id,
        confirmation_status="pending_confirmation",
    )
    db.add(pay)
    db.flush()

    if ms:
        ms.payment_status = "pending_confirmation"

    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )
    label = f"milestone '{ms.title}'" if ms else f"Contract #{contract.id}"
    log_activity(
        db,
        project_id=contract.project_id,
        conversation_id=conv.id,
        contract_id=contract.id,
        milestone_id=ms.id if ms else None,
        actor_id=current_user.id,
        event_type="payment_recorded",
        title="External Payment Recorded",
        description=(
            f"{current_user.name} recorded an external {method.upper()} payment of {pay.currency} {pay.amount:,.2f} "
            f"for {label} (Ref: {pay.payment_reference}). Pending freelancer receipt confirmation."
        ),
        metadata={"payment_id": pay.id, "amount": pay.amount, "reference": pay.payment_reference},
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
    )
    create_notification(
        db,
        user_id=contract.freelancer_id,
        title="External Payment Recorded — Confirm Receipt",
        content=(
            f"{current_user.name} recorded {pay.currency} {pay.amount:,.2f} via {method.upper()} "
            f"(Ref: {pay.payment_reference}). Please confirm once received."
        ),
        notif_type="payment_recorded",
        link_url=f"/contracts/{contract.id}?tab=payments",
        project_id=contract.project_id,
        contract_id=contract.id,
        milestone_id=ms.id if ms else None,
    )

    db.commit()
    db.refresh(pay)
    return {
        "id": pay.id,
        "contractId": pay.contract_id,
        "milestoneId": pay.milestone_id,
        "amount": float(pay.amount),
        "currency": pay.currency,
        "paymentMethod": pay.payment_method,
        "paymentReference": pay.payment_reference,
        "paymentDate": pay.payment_date.isoformat() if pay.payment_date else None,
        "proofUrl": pay.proof_url,
        "notes": pay.notes,
        "status": pay.status,
        "confirmationStatus": pay.confirmation_status,
    }


@router.patch("/payments/{payment_id}/confirm")
def confirm_external_payment(
    payment_id: int,
    payload: PaymentConfirmPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    pay = db.query(Payment).filter(Payment.id == payment_id).first()
    if not pay:
        raise HTTPException(status_code=404, detail="Payment record not found")

    contract = assert_contract_participant(db, pay.contract_id, current_user, required_role="freelancer")
    action = (payload.action or "").lower().strip()
    if action not in ("confirm", "dispute"):
        raise HTTPException(status_code=400, detail="Action must be 'confirm' or 'dispute'")
    if action == "dispute" and not (payload.note or "").strip():
        raise HTTPException(status_code=400, detail="Please explain why this payment record is disputed")
    if pay.confirmation_status == "confirmed":
        raise HTTPException(status_code=409, detail="This payment has already been confirmed")

    ms = db.query(Milestone).filter(Milestone.id == pay.milestone_id).first() if pay.milestone_id else None
    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )

    if action == "confirm":
        pay.status = "completed"
        pay.confirmation_status = "confirmed"
        pay.confirmed_by_id = current_user.id
        pay.confirmed_at = func.now()
        pay.confirmation_note = (payload.note or "").strip() or None

        if ms:
            ms_payments = db.query(Payment).filter(Payment.milestone_id == ms.id).all()
            confirmed_sum = sum(
                float(p.amount or 0)
                for p in ms_payments
                if p.id == pay.id or p.confirmation_status == "confirmed" or p.status == "completed"
            )
            ms.payment_status = "confirmed" if confirmed_sum + 0.01 >= float(ms.amount or 0) else "pending_confirmation"

        log_activity(
            db,
            project_id=contract.project_id,
            conversation_id=conv.id,
            contract_id=contract.id,
            milestone_id=ms.id if ms else None,
            actor_id=current_user.id,
            event_type="payment_confirmed",
            title="Payment Receipt Confirmed",
            description=f"{current_user.name} confirmed receipt of {pay.currency} {pay.amount:,.2f} (Ref: {pay.payment_reference}).",
            metadata={"payment_id": pay.id, "amount": pay.amount},
            client_id=contract.client_id,
            freelancer_id=contract.freelancer_id,
        )
        create_notification(
            db,
            user_id=contract.client_id,
            title="Payment Confirmed by Freelancer",
            content=f"{current_user.name} confirmed receipt of {pay.currency} {pay.amount:,.2f} (Ref: {pay.payment_reference}).",
            notif_type="payment_confirmed",
            link_url=f"/contracts/{contract.id}?tab=payments",
            project_id=contract.project_id,
            contract_id=contract.id,
            milestone_id=ms.id if ms else None,
        )
    else:
        pay.status = "disputed"
        pay.confirmation_status = "disputed"
        pay.confirmation_note = payload.note.strip()
        if ms:
            ms.payment_status = "disputed"

        log_activity(
            db,
            project_id=contract.project_id,
            conversation_id=conv.id,
            contract_id=contract.id,
            milestone_id=ms.id if ms else None,
            actor_id=current_user.id,
            event_type="payment_disputed",
            title="Payment Record Disputed",
            description=f"{current_user.name} flagged payment Ref {pay.payment_reference}: {payload.note.strip()}",
            metadata={"payment_id": pay.id},
            client_id=contract.client_id,
            freelancer_id=contract.freelancer_id,
        )
        create_notification(
            db,
            user_id=contract.client_id,
            title="Payment Record Flagged",
            content=f"{current_user.name} flagged payment Ref {pay.payment_reference}: {payload.note.strip()}",
            notif_type="payment_disputed",
            link_url=f"/contracts/{contract.id}?tab=payments",
            project_id=contract.project_id,
            contract_id=contract.id,
            milestone_id=ms.id if ms else None,
        )

    db.commit()
    return {
        "id": pay.id,
        "status": pay.status,
        "confirmationStatus": pay.confirmation_status,
        "confirmedAt": pay.confirmed_at.isoformat() if pay.confirmed_at else None,
    }

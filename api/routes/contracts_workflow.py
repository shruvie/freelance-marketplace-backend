import json
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from pydantic import BaseModel
from typing import Optional, List
from db.database import get_db
from db.models import (
    User,
    Project,
    Proposal,
    Offer,
    OfferVersion,
    Contract,
    ContractVersion,
    ContractAcceptance,
    ContractAmendment,
    ContractAmendmentAcceptance,
    Milestone,
    MilestoneSubmission,
    MilestoneReview,
    Payment,
    ActivityLog,
    Message,
    Notification,
)
from api.deps import get_current_active_user
from services.workflow_helpers import (
    assert_contract_participant,
    build_contract_clauses,
    create_notification,
    ensure_project_conversation,
    log_activity,
    parse_dt,
    serialize_user_summary,
    validate_offer_terms,
)
from services.pdf_service import generate_contract_pdf

router = APIRouter()


class GenerateContractRequest(BaseModel):
    offer_id: int
    contract_id: Optional[int] = None


class RequestChangesPayload(BaseModel):
    reason: str


class AcceptContractPayload(BaseModel):
    contract_version_id: Optional[int] = None
    acknowledgment_accepted: bool = True
    acceptance_note: Optional[str] = None


class AmendmentMilestoneIn(BaseModel):
    id: Optional[int] = None
    title: str
    description: Optional[str] = None
    deliverables: str
    amount: float
    due_date: str


class AmendmentCreatePayload(BaseModel):
    reason: str
    scope_summary: str
    deliverables: str
    total_price: float
    currency: str = "INR"
    estimated_start_date: str
    completion_deadline: str
    revision_policy: Optional[str] = ""
    payment_arrangement: str
    additional_terms: Optional[str] = None
    milestones: List[AmendmentMilestoneIn]


class AmendmentRespondPayload(BaseModel):
    action: str  # accept | decline
    note: Optional[str] = None


class CloseContractPayload(BaseModel):
    closure_notes: Optional[str] = None


def _parse_json(raw: str | None, fallback):
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _compute_closure_summary(contract: Contract, db: Session) -> dict:
    milestones = db.query(Milestone).filter(Milestone.contract_id == contract.id).order_by(Milestone.sort_order.asc(), Milestone.id.asc()).all()
    payments = db.query(Payment).filter(Payment.contract_id == contract.id).all()
    pending_amendments = (
        db.query(ContractAmendment)
        .filter(ContractAmendment.contract_id == contract.id, ContractAmendment.status == "pending_acceptance")
        .count()
    )

    total_ms = len(milestones)
    completed_or_approved = [m for m in milestones if m.status in ("approved", "completed", "paid")]
    outstanding_submissions = [m for m in milestones if m.status == "submitted"]
    outstanding_revisions = [m for m in milestones if m.status == "revision_requested"]
    unfinished_ms = [m for m in milestones if m.status not in ("approved", "completed", "paid")]

    agreed_amount = float(contract.agreed_price or sum(float(m.amount or 0) for m in milestones) or 0)
    confirmed_amount = sum(
        float(p.amount or 0)
        for p in payments
        if p.confirmation_status == "confirmed" or p.status == "completed"
    )
    recorded_amount = sum(
        float(p.amount or 0)
        for p in payments
        if p.confirmation_status != "disputed" and p.status != "failed"
    )
    disputed_payments = [p for p in payments if p.confirmation_status == "disputed"]
    unconfirmed_payments = [
        p for p in payments if p.confirmation_status == "pending_confirmation" and p.status != "completed"
    ]
    outstanding_amount = max(0.0, round(agreed_amount - confirmed_amount, 2))

    blocking_reasons = []
    if contract.status not in ("active", "completed"):
        blocking_reasons.append(f"Contract is currently '{contract.status}' and must be active before closure.")
    if pending_amendments > 0:
        blocking_reasons.append(f"{pending_amendments} pending contract amendment(s) must be resolved.")
    if unfinished_ms:
        blocking_reasons.append(f"{len(unfinished_ms)} milestone(s) are not yet approved or completed.")
    if outstanding_submissions:
        blocking_reasons.append(f"{len(outstanding_submissions)} milestone submission(s) await client review.")
    if outstanding_revisions:
        blocking_reasons.append(f"{len(outstanding_revisions)} milestone(s) have open revision requests.")
    if disputed_payments:
        blocking_reasons.append(f"{len(disputed_payments)} payment record(s) are marked disputed.")
    if unconfirmed_payments:
        blocking_reasons.append(f"{len(unconfirmed_payments)} payment record(s) await freelancer confirmation.")
    if outstanding_amount > 0.01:
        blocking_reasons.append(f"{contract.currency or 'INR'} {outstanding_amount:,.2f} remains unpaid or unconfirmed.")

    return {
        "totalMilestones": total_ms,
        "completedMilestones": len(completed_or_approved),
        "outstandingSubmissions": len(outstanding_submissions),
        "outstandingRevisions": len(outstanding_revisions),
        "unfinishedMilestones": len(unfinished_ms),
        "agreedAmount": round(agreed_amount, 2),
        "recordedAmount": round(recorded_amount, 2),
        "confirmedAmount": round(confirmed_amount, 2),
        "outstandingAmount": outstanding_amount,
        "unconfirmedPaymentsCount": len(unconfirmed_payments),
        "disputedPaymentsCount": len(disputed_payments),
        "pendingAmendmentsCount": pending_amendments,
        "finalContractVersion": contract.latest_version_number,
        "canClose": len(blocking_reasons) == 0 and contract.status == "active",
        "blockingReasons": blocking_reasons,
    }


def _serialize_contract_version(ver: ContractVersion, users_by_id: dict[int, User], acceptances: list[ContractAcceptance]) -> dict:
    ver_accs = [a for a in acceptances if a.contract_version_id == ver.id]
    return {
        "id": ver.id,
        "contractId": ver.contract_id,
        "versionNumber": ver.version_number,
        "sourceOfferVersionId": ver.source_offer_version_id,
        "amendmentId": ver.amendment_id,
        "status": ver.status,
        "isLocked": bool(ver.is_locked),
        "projectTitle": ver.project_title,
        "clientDetails": _parse_json(ver.client_details_json, {}),
        "freelancerDetails": _parse_json(ver.freelancer_details_json, {}),
        "scopeSummary": ver.scope_summary,
        "deliverables": ver.deliverables,
        "totalPrice": float(ver.total_price),
        "currency": ver.currency,
        "estimatedStartDate": ver.estimated_start_date.isoformat() if ver.estimated_start_date else None,
        "completionDeadline": ver.completion_deadline.isoformat() if ver.completion_deadline else None,
        "milestones": _parse_json(ver.milestones_snapshot_json, []),
        "revisionPolicy": ver.revision_policy,
        "paymentArrangement": ver.payment_arrangement,
        "additionalTerms": ver.additional_terms,
        "cancellationTerms": ver.cancellation_terms,
        "disputeTerms": ver.dispute_terms,
        "ipOwnershipTerms": ver.ip_ownership_terms,
        "confidentialityTerms": ver.confidentiality_terms,
        "acceptanceMechanismNote": ver.acceptance_mechanism_note,
        "changeRequestNote": ver.change_request_note,
        "changeRequestedById": ver.change_requested_by_id,
        "changeRequestedAt": ver.change_requested_at.isoformat() if ver.change_requested_at else None,
        "createdAt": ver.created_at.isoformat() if ver.created_at else None,
        "acceptances": [
            {
                "id": a.id,
                "userId": a.user_id,
                "userName": users_by_id[a.user_id].name if a.user_id in users_by_id else "User",
                "role": a.role,
                "status": a.status,
                "acknowledgmentText": a.acknowledgment_text,
                "acceptanceNote": a.acceptance_note,
                "acceptedAt": a.accepted_at.isoformat() if a.accepted_at else None,
            }
            for a in ver_accs
        ],
    }


def _serialize_contract_workspace(contract: Contract, current_user: User, db: Session) -> dict:
    project = db.query(Project).filter(Project.id == contract.project_id).first()
    client_user = db.query(User).filter(User.id == contract.client_id).first()
    freelancer_user = db.query(User).filter(User.id == contract.freelancer_id).first()
    users_by_id = {u.id: u for u in [client_user, freelancer_user] if u}

    versions = (
        db.query(ContractVersion)
        .filter(ContractVersion.contract_id == contract.id)
        .order_by(ContractVersion.version_number.desc())
        .all()
    )
    acceptances = db.query(ContractAcceptance).filter(ContractAcceptance.contract_id == contract.id).all()
    ser_versions = [_serialize_contract_version(v, users_by_id, acceptances) for v in versions]
    current_v = next((v for v in ser_versions if v["id"] == contract.current_version_id), ser_versions[0] if ser_versions else None)

    cur_accs = current_v["acceptances"] if current_v else []
    client_accepted = any(a["userId"] == contract.client_id and a["status"] == "accepted" for a in cur_accs)
    freelancer_accepted = any(a["userId"] == contract.freelancer_id and a["status"] == "accepted" for a in cur_accs)
    accepted_by_me = any(a["userId"] == current_user.id and a["status"] == "accepted" for a in cur_accs)

    milestones = (
        db.query(Milestone)
        .filter(Milestone.contract_id == contract.id)
        .order_by(Milestone.sort_order.asc(), Milestone.id.asc())
        .all()
    )
    submissions = (
        db.query(MilestoneSubmission)
        .filter(MilestoneSubmission.contract_id == contract.id)
        .order_by(MilestoneSubmission.created_at.desc(), MilestoneSubmission.id.desc())
        .all()
    )
    reviews = (
        db.query(MilestoneReview)
        .join(Milestone, MilestoneReview.milestone_id == Milestone.id)
        .filter(Milestone.contract_id == contract.id)
        .order_by(MilestoneReview.created_at.desc())
        .all()
    )
    payments = (
        db.query(Payment)
        .filter(Payment.contract_id == contract.id)
        .order_by(Payment.created_at.desc(), Payment.id.desc())
        .all()
    )
    amendments = (
        db.query(ContractAmendment)
        .filter(ContractAmendment.contract_id == contract.id)
        .order_by(ContractAmendment.amendment_number.desc())
        .all()
    )
    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )
    logs = (
        db.query(ActivityLog)
        .filter((ActivityLog.contract_id == contract.id) | (ActivityLog.conversation_id == conv.id))
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        .all()
    )
    notifs = (
        db.query(Notification)
        .filter(
            Notification.user_id == current_user.id,
            (Notification.contract_id == contract.id) | (Notification.project_id == contract.project_id),
        )
        .order_by(Notification.created_at.desc())
        .limit(20)
        .all()
    )

    ms_title_map = {m.id: m.title for m in milestones}
    ser_milestones = []
    for m in milestones:
        m_subs = [s for s in submissions if s.milestone_id == m.id]
        m_revs = [r for r in reviews if r.milestone_id == m.id]
        m_pays = [p for p in payments if p.milestone_id == m.id]
        norm_status = "not_started" if m.status == "pending" else ("completed" if m.status == "paid" else (m.status or "not_started"))
        pay_status = m.payment_status or ("confirmed" if m.status == "paid" else "unpaid")
        ser_milestones.append(
            {
                "id": m.id,
                "contractId": m.contract_id,
                "sortOrder": m.sort_order or 1,
                "title": m.title,
                "description": m.description,
                "deliverables": m.deliverables or m.description,
                "amount": float(m.amount or 0),
                "deadline": m.deadline.isoformat() if m.deadline else None,
                "status": norm_status,
                "rawStatus": m.status,
                "paymentStatus": pay_status,
                "revisionCount": int(m.revision_count or 0),
                "submissionCount": len(m_subs),
                "latestFeedback": m_revs[0].feedback if m_revs else None,
                "submittedAt": m.submitted_at.isoformat() if m.submitted_at else None,
                "approvedAt": m.approved_at.isoformat() if m.approved_at else None,
                "completedAt": m.completed_at.isoformat() if m.completed_at else None,
                "paymentsCount": len(m_pays),
            }
        )

    ser_submissions = []
    for s in submissions:
        sub_author = users_by_id.get(s.submitted_by_id)
        sub_revs = [r for r in reviews if r.submission_id == s.id]
        ser_submissions.append(
            {
                "id": s.id,
                "milestoneId": s.milestone_id,
                "milestoneTitle": ms_title_map.get(s.milestone_id, f"Milestone #{s.milestone_id}"),
                "contractId": s.contract_id,
                "versionNumber": s.version_number,
                "submittedById": s.submitted_by_id,
                "submittedByName": sub_author.name if sub_author else "Freelancer",
                "notes": s.notes,
                "links": _parse_json(s.links_json, []),
                "attachments": _parse_json(s.attachments_json, []),
                "status": s.status,
                "reviews": [
                    {
                        "id": r.id,
                        "decision": r.decision,
                        "feedback": r.feedback,
                        "reviewerId": r.reviewer_id,
                        "reviewerName": users_by_id[r.reviewer_id].name if r.reviewer_id in users_by_id else "Client",
                        "createdAt": r.created_at.isoformat() if r.created_at else None,
                    }
                    for r in sub_revs
                ],
                "createdAt": s.created_at.isoformat() if s.created_at else None,
            }
        )

    ser_payments = []
    for p in payments:
        ser_payments.append(
            {
                "id": p.id,
                "contractId": p.contract_id,
                "milestoneId": p.milestone_id,
                "milestoneTitle": ms_title_map.get(p.milestone_id, "Contract Payment") if p.milestone_id else "Contract Payment",
                "amount": float(p.amount or 0),
                "currency": p.currency or contract.currency or "INR",
                "provider": p.provider,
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
        )

    ser_amendments = []
    for am in amendments:
        am_accs = db.query(ContractAmendmentAcceptance).filter(ContractAmendmentAcceptance.amendment_id == am.id).all()
        proposer = users_by_id.get(am.proposed_by_id)
        ser_amendments.append(
            {
                "id": am.id,
                "contractId": am.contract_id,
                "baseVersionId": am.base_version_id,
                "amendmentNumber": am.amendment_number,
                "proposedById": am.proposed_by_id,
                "proposedByName": proposer.name if proposer else "User",
                "reason": am.reason,
                "changes": _parse_json(am.changes_json, {}),
                "status": am.status,
                "resultingVersionId": am.resulting_version_id,
                "createdAt": am.created_at.isoformat() if am.created_at else None,
                "resolvedAt": am.resolved_at.isoformat() if am.resolved_at else None,
                "acceptances": [
                    {
                        "userId": aa.user_id,
                        "userName": users_by_id[aa.user_id].name if aa.user_id in users_by_id else "User",
                        "role": aa.role,
                        "status": aa.status,
                        "note": aa.note,
                        "acceptedAt": aa.accepted_at.isoformat() if aa.accepted_at else None,
                    }
                    for aa in am_accs
                ],
            }
        )

    closure = _compute_closure_summary(contract, db)
    next_ms = next((m for m in ser_milestones if m["status"] not in ("approved", "completed")), None)
    done_ms_count = sum(1 for m in ser_milestones if m["status"] in ("approved", "completed"))
    progress_pct = int(round((done_ms_count / len(ser_milestones)) * 100)) if ser_milestones else 0

    return {
        "contract": {
            "id": contract.id,
            "projectId": contract.project_id,
            "projectTitle": project.title if project else f"Project #{contract.project_id}",
            "projectCategory": project.category if project else None,
            "projectStatus": project.status if project else None,
            "proposalId": contract.proposal_id,
            "offerId": contract.offer_id,
            "conversationId": conv.id,
            "status": contract.status,
            "agreedPrice": float(contract.agreed_price or (current_v["totalPrice"] if current_v else 0)),
            "currency": contract.currency or "INR",
            "paymentArrangement": contract.payment_arrangement or (current_v["paymentArrangement"] if current_v else None),
            "revisionPolicy": contract.revision_policy or (current_v["revisionPolicy"] if current_v else None),
            "currentVersionId": contract.current_version_id,
            "latestVersionNumber": contract.latest_version_number or 1,
            "startDate": contract.start_date.isoformat() if contract.start_date else None,
            "expectedCompletionDate": contract.expected_completion_date.isoformat() if contract.expected_completion_date else None,
            "activatedAt": contract.activated_at.isoformat() if contract.activated_at else None,
            "closedAt": contract.closed_at.isoformat() if contract.closed_at else None,
            "closureNotes": contract.closure_notes,
            "client": serialize_user_summary(client_user),
            "freelancer": serialize_user_summary(freelancer_user),
            "viewerRole": "client" if current_user.id == contract.client_id else "freelancer",
            "progressPct": progress_pct,
            "nextMilestone": next_ms,
        },
        "acceptanceState": {
            "clientAccepted": client_accepted,
            "freelancerAccepted": freelancer_accepted,
            "acceptedByCurrentUser": accepted_by_me,
            "bothAccepted": client_accepted and freelancer_accepted,
            "records": cur_accs,
        },
        "currentVersion": current_v,
        "versions": ser_versions,
        "amendments": ser_amendments,
        "milestones": ser_milestones,
        "submissions": ser_submissions,
        "payments": ser_payments,
        "messages": [
            {
                "id": m.id,
                "senderId": m.sender_id,
                "senderName": users_by_id[m.sender_id].name if m.sender_id in users_by_id else "User",
                "senderRole": users_by_id[m.sender_id].role if m.sender_id in users_by_id else "user",
                "messageType": m.message_type or "user",
                "eventType": m.event_type,
                "message": m.message,
                "createdAt": m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
        ],
        "activityHistory": [
            {
                "id": l.id,
                "eventType": l.event_type,
                "title": l.title,
                "description": l.description,
                "actorId": l.actor_id,
                "actorName": users_by_id[l.actor_id].name if (l.actor_id and l.actor_id in users_by_id) else "System",
                "metadata": _parse_json(l.metadata_json, None),
                "createdAt": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ],
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "content": n.content,
                "type": n.type,
                "linkUrl": n.link_url,
                "isRead": bool(n.is_read),
                "createdAt": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notifs
        ],
        "closureSummary": closure,
    }


@router.get("/")
def list_my_contracts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contracts = (
        db.query(Contract)
        .filter((Contract.client_id == current_user.id) | (Contract.freelancer_id == current_user.id))
        .order_by(Contract.id.desc())
        .all()
    )
    items = []
    for c in contracts:
        proj = db.query(Project).filter(Project.id == c.project_id).first()
        client_u = db.query(User).filter(User.id == c.client_id).first()
        fl_u = db.query(User).filter(User.id == c.freelancer_id).first()
        ms_list = db.query(Milestone).filter(Milestone.contract_id == c.id).all()
        pays = db.query(Payment).filter(Payment.contract_id == c.id).all()
        cur_v = (
            db.query(ContractVersion).filter(ContractVersion.id == c.current_version_id).first()
            if c.current_version_id
            else None
        )
        accs = (
            db.query(ContractAcceptance).filter(ContractAcceptance.contract_version_id == cur_v.id).all()
            if cur_v
            else []
        )
        done_ms = sum(1 for m in ms_list if m.status in ("approved", "completed", "paid"))
        confirmed_val = sum(
            float(p.amount or 0) for p in pays if p.confirmation_status == "confirmed" or p.status == "completed"
        )
        agreed = float(c.agreed_price or (cur_v.total_price if cur_v else 0) or sum(float(m.amount or 0) for m in ms_list))
        items.append(
            {
                "id": c.id,
                "projectId": c.project_id,
                "projectTitle": proj.title if proj else f"Project #{c.project_id}",
                "status": c.status,
                "agreedPrice": round(agreed, 2),
                "currency": c.currency or "INR",
                "confirmedValue": round(confirmed_val, 2),
                "milestoneCount": len(ms_list),
                "completedMilestoneCount": done_ms,
                "latestVersionNumber": c.latest_version_number or 1,
                "viewerRole": "client" if current_user.id == c.client_id else "freelancer",
                "acceptedByMe": any(a.user_id == current_user.id and a.status == "accepted" for a in accs),
                "clientAccepted": any(a.user_id == c.client_id and a.status == "accepted" for a in accs),
                "freelancerAccepted": any(a.user_id == c.freelancer_id and a.status == "accepted" for a in accs),
                "client": serialize_user_summary(client_u),
                "freelancer": serialize_user_summary(fl_u),
                "startDate": c.start_date.isoformat() if c.start_date else None,
                "expectedCompletionDate": c.expected_completion_date.isoformat() if c.expected_completion_date else None,
                "activatedAt": c.activated_at.isoformat() if c.activated_at else None,
                "closedAt": c.closed_at.isoformat() if c.closed_at else None,
            }
        )
    return items


@router.post("/generate-from-offer", status_code=201)
def generate_contract_from_offer(
    payload: GenerateContractRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    offer = db.query(Offer).filter(Offer.id == payload.offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    if current_user.id not in (offer.client_id, offer.freelancer_id):
        raise HTTPException(status_code=403, detail="Unauthorized to generate contract for this offer")
    if offer.status != "Accepted" or not offer.accepted_version_id:
        raise HTTPException(
            status_code=400,
            detail="Offer terms must be formally accepted before generating a contract draft.",
        )

    offer_ver = db.query(OfferVersion).filter(OfferVersion.id == offer.accepted_version_id).first()
    if not offer_ver:
        raise HTTPException(status_code=404, detail="Accepted offer version not found")

    project = db.query(Project).filter(Project.id == offer.project_id).first()
    client_user = db.query(User).filter(User.id == offer.client_id).first()
    freelancer_user = db.query(User).filter(User.id == offer.freelancer_id).first()
    clauses = build_contract_clauses(project, client_user, freelancer_user, offer_ver)

    ms_snapshot = [
        {
            "sort_order": m.sort_order,
            "title": m.title,
            "description": m.description,
            "deliverables": m.deliverables,
            "amount": float(m.amount),
            "due_date": m.due_date.isoformat() if m.due_date else None,
        }
        for m in offer_ver.milestones
    ]

    existing = (
        db.query(Contract).filter(Contract.id == payload.contract_id).first()
        if payload.contract_id
        else db.query(Contract).filter(Contract.offer_id == offer.id).order_by(Contract.id.desc()).first()
    )

    if existing:
        if current_user.id not in (existing.client_id, existing.freelancer_id):
            raise HTTPException(status_code=403, detail="Unauthorized")
        if existing.status in ("active", "completed"):
            raise HTTPException(
                status_code=409,
                detail="This contract is already active or completed. Use the formal amendment workflow for changes.",
            )
        cur_v = (
            db.query(ContractVersion).filter(ContractVersion.id == existing.current_version_id).first()
            if existing.current_version_id
            else None
        )
        if cur_v and cur_v.source_offer_version_id == offer_ver.id and cur_v.status == "pending_acceptance":
            return _serialize_contract_workspace(existing, current_user, db)

        if cur_v and cur_v.status == "pending_acceptance":
            cur_v.status = "superseded"

        next_num = int(existing.latest_version_number or 1) + 1
        contract = existing
        contract.latest_version_number = next_num
        contract.status = "pending_acceptance"
        contract.agreed_price = float(offer_ver.total_price)
        contract.currency = offer_ver.currency
        contract.payment_arrangement = offer_ver.payment_arrangement
        contract.revision_policy = offer_ver.revision_policy
        contract.start_date = offer_ver.estimated_start_date
        contract.expected_completion_date = offer_ver.completion_deadline
    else:
        next_num = 1
        contract = Contract(
            client_id=offer.client_id,
            freelancer_id=offer.freelancer_id,
            project_id=offer.project_id,
            proposal_id=offer.proposal_id,
            offer_id=offer.id,
            latest_version_number=1,
            agreed_price=float(offer_ver.total_price),
            currency=offer_ver.currency,
            payment_arrangement=offer_ver.payment_arrangement,
            revision_policy=offer_ver.revision_policy,
            status="pending_acceptance",
            start_date=offer_ver.estimated_start_date,
            expected_completion_date=offer_ver.completion_deadline,
        )
        db.add(contract)
        db.flush()

    ver = ContractVersion(
        contract_id=contract.id,
        version_number=next_num,
        source_offer_version_id=offer_ver.id,
        created_by_id=current_user.id,
        status="pending_acceptance",
        is_locked=False,
        project_title=project.title if project else f"Project #{offer.project_id}",
        client_details_json=json.dumps(clauses["client_details"]),
        freelancer_details_json=json.dumps(clauses["freelancer_details"]),
        scope_summary=offer_ver.scope_summary,
        deliverables=offer_ver.deliverables,
        total_price=float(offer_ver.total_price),
        currency=offer_ver.currency,
        estimated_start_date=offer_ver.estimated_start_date,
        completion_deadline=offer_ver.completion_deadline,
        milestones_snapshot_json=json.dumps(ms_snapshot),
        revision_policy=offer_ver.revision_policy,
        payment_arrangement=offer_ver.payment_arrangement,
        additional_terms=offer_ver.additional_terms,
        cancellation_terms=clauses["cancellation_terms"],
        dispute_terms=clauses["dispute_terms"],
        ip_ownership_terms=clauses["ip_ownership_terms"],
        confidentiality_terms=clauses["confidentiality_terms"],
        acceptance_mechanism_note=clauses["acceptance_mechanism_note"],
    )
    db.add(ver)
    db.flush()

    contract.current_version_id = ver.id
    conv = ensure_project_conversation(
        db,
        project_id=offer.project_id,
        client_id=offer.client_id,
        freelancer_id=offer.freelancer_id,
        proposal_id=offer.proposal_id,
        contract_id=contract.id,
    )

    log_activity(
        db,
        project_id=contract.project_id,
        proposal_id=contract.proposal_id,
        conversation_id=conv.id,
        offer_id=offer.id,
        contract_id=contract.id,
        actor_id=current_user.id,
        event_type="contract_draft_generated",
        title=f"Contract Draft v{next_num} Generated",
        description=f"Contract v{next_num} generated from accepted Offer v{offer_ver.version_number} for formal review and dual acceptance.",
        metadata={"contract_id": contract.id, "version_number": next_num},
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
    )

    for uid in (contract.client_id, contract.freelancer_id):
        create_notification(
            db,
            user_id=uid,
            title=f"Contract Draft v{next_num} Ready for Review",
            content=f'Review and accept Contract v{next_num} for "{project.title if project else "Project"}" before work begins.',
            notif_type="contract_draft_ready",
            link_url=f"/contracts/{contract.id}/review",
            project_id=contract.project_id,
            proposal_id=contract.proposal_id,
            offer_id=offer.id,
            contract_id=contract.id,
        )

    db.commit()
    return _serialize_contract_workspace(contract, current_user, db)


@router.get("/{contract_id}")
def get_contract_workspace(
    contract_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contract = assert_contract_participant(db, contract_id, current_user)
    return _serialize_contract_workspace(contract, current_user, db)


@router.get("/{contract_id}/pdf")
def download_contract_pdf(
    contract_id: int,
    version_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contract = assert_contract_participant(db, contract_id, current_user)
    target_vid = version_id or contract.current_version_id
    ver = (
        db.query(ContractVersion)
        .filter(ContractVersion.id == target_vid, ContractVersion.contract_id == contract.id)
        .first()
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Contract version not found")

    client_u = db.query(User).filter(User.id == contract.client_id).first()
    fl_u = db.query(User).filter(User.id == contract.freelancer_id).first()
    users_by_id = {u.id: u for u in [client_u, fl_u] if u}
    accs = db.query(ContractAcceptance).filter(ContractAcceptance.contract_version_id == ver.id).all()
    ser_v = _serialize_contract_version(ver, users_by_id, accs)

    pdf_bytes = generate_contract_pdf(
        {
            "contract_id": contract.id,
            "version_number": ser_v["versionNumber"],
            "status": ser_v["status"],
            "project_title": ser_v["projectTitle"],
            "created_at": ser_v["createdAt"],
            "client_details": ser_v["clientDetails"],
            "freelancer_details": ser_v["freelancerDetails"],
            "scope_summary": ser_v["scopeSummary"],
            "deliverables": ser_v["deliverables"],
            "total_price": ser_v["totalPrice"],
            "currency": ser_v["currency"],
            "estimated_start_date": ser_v["estimatedStartDate"],
            "completion_deadline": ser_v["completionDeadline"],
            "payment_arrangement": ser_v["paymentArrangement"],
            "revision_policy": ser_v["revisionPolicy"],
            "milestones": ser_v["milestones"],
            "cancellation_terms": ser_v["cancellationTerms"],
            "dispute_terms": ser_v["disputeTerms"],
            "ip_ownership_terms": ser_v["ipOwnershipTerms"],
            "confidentiality_terms": ser_v["confidentialityTerms"],
            "additional_terms": ser_v["additionalTerms"],
            "acceptance_mechanism_note": ser_v["acceptanceMechanismNote"],
            "acceptances": [
                {
                    "role": a["role"],
                    "user_id": a["userId"],
                    "user_name": a["userName"],
                    "status": a["status"],
                    "accepted_at": a["acceptedAt"],
                }
                for a in ser_v["acceptances"]
            ],
        }
    )
    filename = f"contract-{contract.id}-v{ver.version_number}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{contract_id}/request-changes")
def request_contract_changes(
    contract_id: int,
    payload: RequestChangesPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contract = assert_contract_participant(db, contract_id, current_user)
    if not (payload.reason or "").strip():
        raise HTTPException(status_code=400, detail="Please explain the requested changes")

    ver = db.query(ContractVersion).filter(ContractVersion.id == contract.current_version_id).first()
    if not ver:
        raise HTTPException(status_code=404, detail="Current contract version not found")
    if ver.is_locked or contract.status in ("active", "completed", "closed"):
        raise HTTPException(
            status_code=409,
            detail="Active or locked contracts cannot be changed via draft revision. Propose a formal contract amendment instead.",
        )

    ver.status = "revision_requested"
    ver.change_request_note = payload.reason.strip()
    ver.change_requested_by_id = current_user.id
    ver.change_requested_at = func.now()
    contract.status = "revision_requested"

    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )
    other_id = contract.freelancer_id if current_user.id == contract.client_id else contract.client_id

    log_activity(
        db,
        project_id=contract.project_id,
        proposal_id=contract.proposal_id,
        conversation_id=conv.id,
        offer_id=contract.offer_id,
        contract_id=contract.id,
        actor_id=current_user.id,
        event_type="contract_revision_requested",
        title=f"Changes Requested on Contract v{ver.version_number}",
        description=f"{current_user.name}: {payload.reason.strip()}",
        metadata={"contract_id": contract.id, "version_number": ver.version_number},
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
    )
    create_notification(
        db,
        user_id=other_id,
        title=f"Changes Requested on Contract v{ver.version_number}",
        content=f"{current_user.name} requested changes before acceptance: {payload.reason.strip()}",
        notif_type="contract_revision_requested",
        link_url=f"/projects/{contract.project_id}/offers?offer_id={contract.offer_id or ''}&contract_id={contract.id}",
        project_id=contract.project_id,
        proposal_id=contract.proposal_id,
        offer_id=contract.offer_id,
        contract_id=contract.id,
    )

    db.commit()
    return _serialize_contract_workspace(contract, current_user, db)


@router.post("/{contract_id}/accept")
def accept_contract_version(
    contract_id: int,
    payload: Optional[AcceptContractPayload] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contract = (
        db.query(Contract)
        .filter(Contract.id == contract_id)
        .with_for_update()
        .first()
    )
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
    if current_user.id not in (contract.client_id, contract.freelancer_id):
        raise HTTPException(status_code=403, detail="Only contract participants may accept this contract")

    if payload and not payload.acknowledgment_accepted:
        raise HTTPException(status_code=400, detail="You must confirm that you have read and agree to this contract version")

    target_version_id = (payload.contract_version_id if payload and payload.contract_version_id else contract.current_version_id)
    if not target_version_id or target_version_id != contract.current_version_id:
        raise HTTPException(
            status_code=409,
            detail="You can only accept the current active draft version of this contract.",
        )

    ver = (
        db.query(ContractVersion)
        .filter(ContractVersion.id == target_version_id, ContractVersion.contract_id == contract.id)
        .with_for_update()
        .first()
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Contract version not found")
    if ver.is_locked or contract.status == "active":
        raise HTTPException(status_code=409, detail="This contract version is already active and locked.")
    if ver.status != "pending_acceptance" or contract.status not in ("pending_acceptance", "draft_review"):
        raise HTTPException(
            status_code=400,
            detail=f"Contract version v{ver.version_number} cannot be accepted in '{ver.status}' state.",
        )

    existing_acc = (
        db.query(ContractAcceptance)
        .filter(ContractAcceptance.contract_version_id == ver.id, ContractAcceptance.user_id == current_user.id)
        .first()
    )
    if existing_acc:
        raise HTTPException(status_code=409, detail="You have already recorded your acceptance for this contract version.")

    role = "client" if current_user.id == contract.client_id else "freelancer"
    ack_text = (
        f"I ({current_user.name}, {role}) have reviewed Contract v{ver.version_number}, including milestones and payment terms, "
        "and record my platform acceptance of these exact terms."
    )
    acc = ContractAcceptance(
        contract_id=contract.id,
        contract_version_id=ver.id,
        user_id=current_user.id,
        role=role,
        status="accepted",
        acknowledgment_text=ack_text,
        acceptance_note=(payload.acceptance_note.strip() if payload and payload.acceptance_note else None),
    )
    db.add(acc)
    db.flush()

    all_accs = (
        db.query(ContractAcceptance)
        .filter(ContractAcceptance.contract_version_id == ver.id, ContractAcceptance.status == "accepted")
        .all()
    )
    accepted_user_ids = {a.user_id for a in all_accs}
    both_accepted = contract.client_id in accepted_user_ids and contract.freelancer_id in accepted_user_ids

    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )
    project = db.query(Project).filter(Project.id == contract.project_id).first()
    other_id = contract.freelancer_id if role == "client" else contract.client_id

    if both_accepted:
        ver.is_locked = True
        ver.status = "active"
        contract.status = "active"
        contract.activated_at = func.now()
        contract.agreed_price = float(ver.total_price)
        contract.currency = ver.currency
        contract.payment_arrangement = ver.payment_arrangement
        contract.revision_policy = ver.revision_policy
        contract.expected_completion_date = ver.completion_deadline

        # Materialize milestones if not yet materialized
        existing_ms_count = db.query(Milestone).filter(Milestone.contract_id == contract.id).count()
        if existing_ms_count == 0:
            ms_list = _parse_json(ver.milestones_snapshot_json, [])
            for idx, m in enumerate(ms_list, start=1):
                due_dt = parse_dt(m["due_date"], "due_date") if m.get("due_date") else None
                db.add(
                    Milestone(
                        contract_id=contract.id,
                        sort_order=m.get("sort_order", idx),
                        title=m["title"],
                        description=m.get("description") or m.get("deliverables") or m["title"],
                        deliverables=m.get("deliverables") or m.get("description") or m["title"],
                        amount=float(m["amount"]),
                        deadline=due_dt,
                        status="not_started",
                        payment_status="unpaid",
                    )
                )

        if project and project.status == "open":
            project.status = "in_progress"
        if contract.proposal_id:
            prop = db.query(Proposal).filter(Proposal.id == contract.proposal_id).first()
            if prop:
                prop.status = "accepted"

        log_activity(
            db,
            project_id=contract.project_id,
            proposal_id=contract.proposal_id,
            conversation_id=conv.id,
            offer_id=contract.offer_id,
            contract_id=contract.id,
            actor_id=current_user.id,
            event_type="contract_activated",
            title=f"Contract v{ver.version_number} Activated & Locked",
            description=f"Both parties accepted Contract v{ver.version_number}. Workspace and milestones are now active.",
            metadata={"contract_id": contract.id, "version_number": ver.version_number},
            client_id=contract.client_id,
            freelancer_id=contract.freelancer_id,
        )
        for uid in (contract.client_id, contract.freelancer_id):
            create_notification(
                db,
                user_id=uid,
                title=f"Contract v{ver.version_number} Is Now Active",
                content=f'Both parties accepted Contract v{ver.version_number} for "{project.title if project else "Project"}". The active contract workspace is unlocked.',
                notif_type="contract_activated",
                link_url=f"/contracts/{contract.id}",
                project_id=contract.project_id,
                proposal_id=contract.proposal_id,
                offer_id=contract.offer_id,
                contract_id=contract.id,
            )
    else:
        log_activity(
            db,
            project_id=contract.project_id,
            proposal_id=contract.proposal_id,
            conversation_id=conv.id,
            offer_id=contract.offer_id,
            contract_id=contract.id,
            actor_id=current_user.id,
            event_type="contract_accepted",
            title=f"Contract v{ver.version_number} Accepted by {role.title()}",
            description=f"{current_user.name} accepted Contract v{ver.version_number}. Waiting for the other party to review and accept.",
            metadata={"contract_id": contract.id, "version_number": ver.version_number},
            client_id=contract.client_id,
            freelancer_id=contract.freelancer_id,
        )
        create_notification(
            db,
            user_id=other_id,
            title=f"{role.title()} Accepted Contract v{ver.version_number}",
            content=f'{current_user.name} accepted Contract v{ver.version_number} for "{project.title if project else "Project"}". Review and accept to activate.',
            notif_type="contract_accepted",
            link_url=f"/contracts/{contract.id}/review",
            project_id=contract.project_id,
            proposal_id=contract.proposal_id,
            offer_id=contract.offer_id,
            contract_id=contract.id,
        )

    db.commit()
    return _serialize_contract_workspace(contract, current_user, db)


@router.post("/{contract_id}/amendments", status_code=201)
def propose_contract_amendment(
    contract_id: int,
    payload: AmendmentCreatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contract = assert_contract_participant(db, contract_id, current_user)
    if contract.status != "active":
        raise HTTPException(status_code=409, detail="Amendments can only be proposed for active locked contracts")
    if not (payload.reason or "").strip():
        raise HTTPException(status_code=400, detail="Amendment reason is required")

    open_am = (
        db.query(ContractAmendment)
        .filter(ContractAmendment.contract_id == contract.id, ContractAmendment.status == "pending_acceptance")
        .first()
    )
    if open_am:
        raise HTTPException(status_code=409, detail="Resolve the existing pending amendment before proposing another")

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

    last_num = (
        db.query(func.max(ContractAmendment.amendment_number))
        .filter(ContractAmendment.contract_id == contract.id)
        .scalar()
        or 0
    )
    changes_obj = {
        "scope_summary": payload.scope_summary.strip(),
        "deliverables": payload.deliverables.strip(),
        "total_price": total,
        "currency": (payload.currency or contract.currency or "INR").upper(),
        "estimated_start_date": start_dt.isoformat(),
        "completion_deadline": end_dt.isoformat(),
        "revision_policy": (payload.revision_policy or "").strip(),
        "payment_arrangement": payload.payment_arrangement.strip(),
        "additional_terms": (payload.additional_terms or "").strip() or None,
        "milestones": [
            {
                "id": payload.milestones[i].id,
                "sort_order": m["sort_order"],
                "title": m["title"],
                "description": m["description"],
                "deliverables": m["deliverables"],
                "amount": m["amount"],
                "due_date": m["due_date"].isoformat(),
            }
            for i, m in enumerate(parsed_ms)
        ],
    }

    am = ContractAmendment(
        contract_id=contract.id,
        base_version_id=contract.current_version_id,
        amendment_number=int(last_num) + 1,
        proposed_by_id=current_user.id,
        reason=payload.reason.strip(),
        changes_json=json.dumps(changes_obj),
        status="pending_acceptance",
    )
    db.add(am)
    db.flush()

    proposer_role = "client" if current_user.id == contract.client_id else "freelancer"
    db.add(
        ContractAmendmentAcceptance(
            amendment_id=am.id,
            user_id=current_user.id,
            role=proposer_role,
            status="accepted",
            note="Proposed amendment",
        )
    )

    other_id = contract.freelancer_id if proposer_role == "client" else contract.client_id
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
        proposal_id=contract.proposal_id,
        conversation_id=conv.id,
        contract_id=contract.id,
        actor_id=current_user.id,
        event_type="amendment_proposed",
        title=f"Contract Amendment #{am.amendment_number} Proposed",
        description=f"{current_user.name} proposed an amendment: {am.reason}",
        metadata={"contract_id": contract.id, "amendment_id": am.id},
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
    )
    create_notification(
        db,
        user_id=other_id,
        title=f"Contract Amendment #{am.amendment_number} Proposed",
        content=f"{current_user.name} proposed a formal amendment requiring your acceptance.",
        notif_type="contract_amended",
        link_url=f"/contracts/{contract.id}",
        project_id=contract.project_id,
        contract_id=contract.id,
    )

    db.commit()
    return _serialize_contract_workspace(contract, current_user, db)


@router.post("/{contract_id}/amendments/{amendment_id}/respond")
def respond_to_amendment(
    contract_id: int,
    amendment_id: int,
    payload: AmendmentRespondPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contract = db.query(Contract).filter(Contract.id == contract_id).with_for_update().first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
    if current_user.id not in (contract.client_id, contract.freelancer_id):
        raise HTTPException(status_code=403, detail="Unauthorized")

    am = (
        db.query(ContractAmendment)
        .filter(ContractAmendment.id == amendment_id, ContractAmendment.contract_id == contract.id)
        .with_for_update()
        .first()
    )
    if not am or am.status != "pending_acceptance":
        raise HTTPException(status_code=400, detail="Amendment not found or no longer pending acceptance")

    action = (payload.action or "").lower().strip()
    if action not in ("accept", "decline"):
        raise HTTPException(status_code=400, detail="Action must be 'accept' or 'decline'")

    existing = (
        db.query(ContractAmendmentAcceptance)
        .filter(ContractAmendmentAcceptance.amendment_id == am.id, ContractAmendmentAcceptance.user_id == current_user.id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="You have already responded to this amendment")

    role = "client" if current_user.id == contract.client_id else "freelancer"
    other_id = contract.freelancer_id if role == "client" else contract.client_id
    conv = ensure_project_conversation(
        db,
        project_id=contract.project_id,
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
        proposal_id=contract.proposal_id,
        contract_id=contract.id,
    )

    if action == "decline":
        db.add(
            ContractAmendmentAcceptance(
                amendment_id=am.id,
                user_id=current_user.id,
                role=role,
                status="declined",
                note=payload.note,
            )
        )
        am.status = "declined"
        am.resolved_at = func.now()
        log_activity(
            db,
            project_id=contract.project_id,
            conversation_id=conv.id,
            contract_id=contract.id,
            actor_id=current_user.id,
            event_type="amendment_declined",
            title=f"Contract Amendment #{am.amendment_number} Declined",
            description=f"{current_user.name} declined Amendment #{am.amendment_number}. Original locked contract remains unchanged.",
            client_id=contract.client_id,
            freelancer_id=contract.freelancer_id,
        )
        create_notification(
            db,
            user_id=other_id,
            title=f"Amendment #{am.amendment_number} Declined",
            content=f"{current_user.name} declined Amendment #{am.amendment_number}.",
            notif_type="contract_amended",
            link_url=f"/contracts/{contract.id}",
            project_id=contract.project_id,
            contract_id=contract.id,
        )
        db.commit()
        return _serialize_contract_workspace(contract, current_user, db)

    db.add(
        ContractAmendmentAcceptance(
            amendment_id=am.id,
            user_id=current_user.id,
            role=role,
            status="accepted",
            note=payload.note,
        )
    )
    db.flush()

    all_accs = (
        db.query(ContractAmendmentAcceptance)
        .filter(ContractAmendmentAcceptance.amendment_id == am.id, ContractAmendmentAcceptance.status == "accepted")
        .all()
    )
    accepted_ids = {a.user_id for a in all_accs}
    if contract.client_id in accepted_ids and contract.freelancer_id in accepted_ids:
        base_ver = db.query(ContractVersion).filter(ContractVersion.id == contract.current_version_id).first()
        if base_ver:
            base_ver.status = "superseded"
        changes = _parse_json(am.changes_json, {})
        next_num = int(contract.latest_version_number or 1) + 1
        new_ver = ContractVersion(
            contract_id=contract.id,
            version_number=next_num,
            source_offer_version_id=base_ver.source_offer_version_id if base_ver else None,
            amendment_id=am.id,
            created_by_id=current_user.id,
            status="active",
            is_locked=True,
            project_title=base_ver.project_title if base_ver else f"Contract #{contract.id}",
            client_details_json=base_ver.client_details_json if base_ver else "{}",
            freelancer_details_json=base_ver.freelancer_details_json if base_ver else "{}",
            scope_summary=changes["scope_summary"],
            deliverables=changes["deliverables"],
            total_price=float(changes["total_price"]),
            currency=changes["currency"],
            estimated_start_date=parse_dt(changes["estimated_start_date"]),
            completion_deadline=parse_dt(changes["completion_deadline"]),
            milestones_snapshot_json=json.dumps(changes["milestones"]),
            revision_policy=changes["revision_policy"],
            payment_arrangement=changes["payment_arrangement"],
            additional_terms=changes.get("additional_terms"),
            cancellation_terms=base_ver.cancellation_terms if base_ver else "",
            dispute_terms=base_ver.dispute_terms if base_ver else "",
            ip_ownership_terms=base_ver.ip_ownership_terms if base_ver else "",
            confidentiality_terms=base_ver.confidentiality_terms if base_ver else "",
            acceptance_mechanism_note=base_ver.acceptance_mechanism_note if base_ver else "",
        )
        db.add(new_ver)
        db.flush()

        contract.current_version_id = new_ver.id
        contract.latest_version_number = next_num
        contract.agreed_price = float(changes["total_price"])
        contract.currency = changes["currency"]
        contract.payment_arrangement = changes["payment_arrangement"]
        contract.revision_policy = changes["revision_policy"]
        contract.expected_completion_date = parse_dt(changes["completion_deadline"])

        # Sync milestones cleanly: update existing by id if still editable, create any new ones
        existing_ms = {m.id: m for m in db.query(Milestone).filter(Milestone.contract_id == contract.id).all()}
        for m in changes["milestones"]:
            mid = m.get("id")
            if mid and int(mid) in existing_ms:
                em = existing_ms[int(mid)]
                if em.status not in ("approved", "completed", "paid") and em.payment_status != "confirmed":
                    em.title = m["title"]
                    em.description = m.get("description") or m["deliverables"]
                    em.deliverables = m["deliverables"]
                    em.amount = float(m["amount"])
                    em.deadline = parse_dt(m["due_date"])
                    em.sort_order = m["sort_order"]
            else:
                db.add(
                    Milestone(
                        contract_id=contract.id,
                        sort_order=m["sort_order"],
                        title=m["title"],
                        description=m.get("description") or m["deliverables"],
                        deliverables=m["deliverables"],
                        amount=float(m["amount"]),
                        deadline=parse_dt(m["due_date"]),
                        status="not_started",
                        payment_status="unpaid",
                    )
                )

        am.status = "accepted"
        am.resulting_version_id = new_ver.id
        am.resolved_at = func.now()

        log_activity(
            db,
            project_id=contract.project_id,
            conversation_id=conv.id,
            contract_id=contract.id,
            actor_id=current_user.id,
            event_type="amendment_accepted",
            title=f"Amendment #{am.amendment_number} Accepted — Contract v{next_num} Active",
            description=f"Both parties accepted Amendment #{am.amendment_number}. Locked Contract v{next_num} is now active.",
            metadata={"contract_id": contract.id, "version_number": next_num, "amendment_id": am.id},
            client_id=contract.client_id,
            freelancer_id=contract.freelancer_id,
        )
        for uid in (contract.client_id, contract.freelancer_id):
            create_notification(
                db,
                user_id=uid,
                title=f"Contract Updated to v{next_num}",
                content=f"Amendment #{am.amendment_number} was accepted by both parties.",
                notif_type="contract_amended",
                link_url=f"/contracts/{contract.id}",
                project_id=contract.project_id,
                contract_id=contract.id,
            )

    db.commit()
    return _serialize_contract_workspace(contract, current_user, db)


@router.get("/{contract_id}/closure-summary")
def get_contract_closure_summary(
    contract_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contract = assert_contract_participant(db, contract_id, current_user)
    return _compute_closure_summary(contract, db)


@router.post("/{contract_id}/close")
def close_contract(
    contract_id: int,
    payload: Optional[CloseContractPayload] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    contract = assert_contract_participant(db, contract_id, current_user, required_role="client")
    if contract.status == "completed":
        return _serialize_contract_workspace(contract, current_user, db)

    summary = _compute_closure_summary(contract, db)
    if not summary["canClose"]:
        raise HTTPException(
            status_code=400,
            detail="Cannot close contract yet: " + "; ".join(summary["blockingReasons"]),
        )

    contract.status = "completed"
    contract.closed_at = func.now()
    contract.closed_by_id = current_user.id
    contract.closure_notes = payload.closure_notes.strip() if (payload and payload.closure_notes) else None

    if contract.current_version_id:
        ver = db.query(ContractVersion).filter(ContractVersion.id == contract.current_version_id).first()
        if ver:
            ver.status = "closed"

    project = db.query(Project).filter(Project.id == contract.project_id).first()
    if project:
        project.status = "completed"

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
        proposal_id=contract.proposal_id,
        conversation_id=conv.id,
        contract_id=contract.id,
        actor_id=current_user.id,
        event_type="contract_closed",
        title="Contract & Project Closed",
        description=f"{current_user.name} closed Contract #{contract.id} (v{contract.latest_version_number}) with all milestones and payments resolved.",
        metadata={"contract_id": contract.id, "final_version": contract.latest_version_number},
        client_id=contract.client_id,
        freelancer_id=contract.freelancer_id,
    )
    for uid in (contract.client_id, contract.freelancer_id):
        create_notification(
            db,
            user_id=uid,
            title="Contract Completed & Closed",
            content=f'Contract #{contract.id} for "{project.title if project else "Project"}" has been closed. All history remains preserved.',
            notif_type="contract_closed",
            link_url=f"/contracts/{contract.id}",
            project_id=contract.project_id,
            contract_id=contract.id,
        )

    db.commit()
    return _serialize_contract_workspace(contract, current_user, db)

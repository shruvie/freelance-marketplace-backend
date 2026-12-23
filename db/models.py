from sqlalchemy import Column, Integer, String, Boolean, DateTime, Float, ForeignKey, Text, Table, ARRAY, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from db.database import Base

# Association tables
freelancer_skills = Table(
    'freelancer_skills',
    Base.metadata,
    Column('user_id', Integer, ForeignKey('users.id'), primary_key=True),
    Column('skill_id', Integer, ForeignKey('skills.id'), primary_key=True)
)

project_skills = Table(
    'project_skills',
    Base.metadata,
    Column('project_id', Integer, ForeignKey('projects.id'), primary_key=True),
    Column('skill_id', Integer, ForeignKey('skills.id'), primary_key=True)
)

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, nullable=False) # client, freelancer, admin
    is_verified = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Onboarding lifecycle state model
    onboarding_status = Column(String, default="NOT_STARTED", nullable=False) # NOT_STARTED, IN_PROGRESS, COMPLETED
    onboarding_step = Column(Integer, default=1, nullable=False)
    onboarding_completed_at = Column(DateTime(timezone=True), nullable=True)
    email_verified_at = Column(DateTime(timezone=True), nullable=True)

    profile = relationship("Profile", back_populates="user", uselist=False)
    skills = relationship("Skill", secondary=freelancer_skills, back_populates="freelancers")
    
    projects_as_client = relationship("Project", back_populates="client")
    proposals_as_freelancer = relationship("Proposal", back_populates="freelancer")

class Profile(Base):
    __tablename__ = "profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    profile_image = Column(String, nullable=True)
    bio = Column(Text, nullable=True)
    location = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    hourly_rate = Column(Float, nullable=True)
    experience_years = Column(Integer, nullable=True)
    
    # New Onboarding Fields
    title = Column(String, nullable=True)
    employment_status = Column(String, nullable=True)
    portfolio_url = Column(String, nullable=True)
    linkedin_url = Column(String, nullable=True)
    github_url = Column(String, nullable=True)
    skills = Column(ARRAY(String), nullable=True)
    services_offered = Column(String, nullable=True)
    preferred_project_type = Column(String, nullable=True)
    min_budget = Column(Float, nullable=True)
    availability = Column(String, nullable=True)
    expected_hours = Column(String, nullable=True)
    timezone = Column(String, nullable=True)
    client_type = Column(String, nullable=True)
    company_name = Column(String, nullable=True)
    is_company_public = Column(Boolean, default=True, nullable=False)
    industry = Column(String, nullable=True)
    company_size = Column(String, nullable=True)
    website = Column(String, nullable=True)
    company_description = Column(Text, nullable=True)
    project_duration = Column(String, nullable=True)
    freelancers_needed = Column(Integer, nullable=True)
    preferred_experience_level = Column(String, nullable=True)
    freelancer_location_pref = Column(String, nullable=True)
    communication_pref = Column(String, nullable=True)
    country = Column(String, nullable=True)
    currency = Column(String, nullable=True)
    payment_method = Column(String, nullable=True)
    # Profile showcase (edited on the freelancer profile page)
    work_experience = Column(JSONB, nullable=True)
    past_projects = Column(JSONB, nullable=True)
    banner_image = Column(String, nullable=True)
    portfolio_label = Column(String(60), nullable=True)
    # Cashfree Easy Split vendor (freelancer payout account); bank details stay with Cashfree
    cashfree_vendor_id = Column(String(50), nullable=True)
    cashfree_vendor_status = Column(String(40), nullable=True)
    
    user = relationship("User", back_populates="profile")

class Skill(Base):
    __tablename__ = "skills"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)

    freelancers = relationship("User", secondary=freelancer_skills, back_populates="skills")
    projects = relationship("Project", secondary=project_skills, back_populates="required_skills")

class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    client_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String, nullable=False)
    budget = Column(Float, nullable=False)
    budget_type = Column(String, default="fixed", nullable=False) # fixed, hourly
    hourly_min = Column(Float, nullable=True)
    hourly_max = Column(Float, nullable=True)
    experience_level = Column(String, nullable=True) # Beginner, Intermediate, Expert
    estimated_duration = Column(String, nullable=True)
    skills = Column(ARRAY(String), nullable=True)
    # Subset of skills the freelancer must have to submit a proposal (suitability checker)
    mandatory_skills = Column(ARRAY(String), nullable=True)
    is_company_confidential = Column(Boolean, default=False, nullable=False)
    deadline = Column(DateTime(timezone=True), nullable=True)
    status = Column(String, default="open") # open, in_progress, completed, cancelled
    attachments = Column(Text, nullable=True) # JSON string of URLs
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    client = relationship("User", back_populates="projects_as_client")
    required_skills = relationship("Skill", secondary=project_skills, back_populates="projects")
    proposals = relationship("Proposal", back_populates="project")
    contracts = relationship("Contract", back_populates="project")

class Proposal(Base):
    __tablename__ = "proposals"

    id = Column(Integer, primary_key=True, index=True)
    freelancer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    cover_letter = Column(Text, nullable=False)
    proposed_price = Column(Float, nullable=False)
    estimated_delivery = Column(String, nullable=False)
    status = Column(String, default="pending") # pending, shortlisted, accepted, rejected
    is_shortlisted = Column(Boolean, default=False, nullable=False)
    shortlisted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    freelancer = relationship("User", back_populates="proposals_as_freelancer")
    project = relationship("Project", back_populates="proposals")
    contract = relationship("Contract", back_populates="proposal", uselist=False)
    offers = relationship("Offer", back_populates="proposal")

class Contract(Base):
    __tablename__ = "contracts"

    id = Column(Integer, primary_key=True, index=True)
    client_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    freelancer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    proposal_id = Column(Integer, ForeignKey("proposals.id"), nullable=True)
    offer_id = Column(Integer, ForeignKey("offers.id"), nullable=True)
    current_version_id = Column(Integer, nullable=True)
    latest_version_number = Column(Integer, default=1, nullable=False)
    agreed_price = Column(Float, nullable=True)
    currency = Column(String, default="INR", nullable=False)
    payment_arrangement = Column(String, nullable=True)
    revision_policy = Column(Text, nullable=True)
    status = Column(String, default="active") # draft_review, pending_acceptance, revision_requested, active, completed, cancelled
    start_date = Column(DateTime(timezone=True), server_default=func.now())
    expected_completion_date = Column(DateTime(timezone=True), nullable=True)
    activated_at = Column(DateTime(timezone=True), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    closed_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    closure_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    project = relationship("Project", back_populates="contracts")
    proposal = relationship("Proposal", back_populates="contract")
    milestones = relationship("Milestone", back_populates="contract")
    payments = relationship("Payment", back_populates="contract")
    versions = relationship("ContractVersion", back_populates="contract", order_by="ContractVersion.version_number")
    acceptances = relationship("ContractAcceptance", back_populates="contract")
    amendments = relationship("ContractAmendment", back_populates="contract")

class ProjectReport(Base):
    __tablename__ = "project_reports"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    reporter_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reason = Column(String, nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Milestone(Base):
    __tablename__ = "milestones"

    id = Column(Integer, primary_key=True, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    deliverables = Column(Text, nullable=True)
    sort_order = Column(Integer, default=1, nullable=False)
    amount = Column(Float, nullable=False)
    deadline = Column(DateTime(timezone=True), nullable=True)
    status = Column(String, default="pending") # not_started, in_progress, submitted, revision_requested, approved, completed (legacy: pending, paid)
    payment_status = Column(String, default="unpaid", nullable=False) # unpaid, pending_confirmation, confirmed, disputed
    revision_count = Column(Integer, default=0, nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    contract = relationship("Contract", back_populates="milestones")
    payments = relationship("Payment", back_populates="milestone")
    submissions = relationship("MilestoneSubmission", back_populates="milestone", order_by="MilestoneSubmission.version_number")
    reviews = relationship("MilestoneReview", back_populates="milestone", order_by="MilestoneReview.created_at")

class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id"), nullable=False)
    milestone_id = Column(Integer, ForeignKey("milestones.id"), nullable=True)
    amount = Column(Float, nullable=False)
    currency = Column(String, default="INR")
    provider = Column(String, nullable=True)
    provider_tx_id = Column(String, nullable=True)
    status = Column(String, default="pending") # pending, recorded, completed, failed, disputed
    payment_method = Column(String, nullable=True) # upi, bank_transfer, other
    payment_reference = Column(String, nullable=True)
    payment_date = Column(DateTime(timezone=True), nullable=True)
    proof_url = Column(String, nullable=True)
    notes = Column(Text, nullable=True)
    payment_arrangement = Column(String, nullable=True)
    recorded_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    confirmation_status = Column(String, default="pending_confirmation", nullable=False) # pending_confirmation, confirmed, disputed
    confirmed_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    confirmation_note = Column(Text, nullable=True)
    # Split of a gateway payment: platform keeps platform_fee, freelancer_amount goes to the vendor
    platform_fee = Column(Float, nullable=True)
    freelancer_amount = Column(Float, nullable=True)
    split_status = Column(String(30), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    contract = relationship("Contract", back_populates="payments")
    milestone = relationship("Milestone", back_populates="payments")

class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewee_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    contract_id = Column(Integer, ForeignKey("contracts.id"), nullable=False)
    rating = Column(Integer, nullable=False)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class ProjectConversation(Base):
    __tablename__ = "project_conversations"
    __table_args__ = (
        UniqueConstraint("project_id", "client_id", "freelancer_id", name="uq_project_conversation_participants"),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    proposal_id = Column(Integer, ForeignKey("proposals.id", ondelete="SET NULL"), nullable=True)
    client_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    freelancer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    receiver_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    contract_id = Column(Integer, ForeignKey("contracts.id"), nullable=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True, index=True)
    proposal_id = Column(Integer, ForeignKey("proposals.id"), nullable=True)
    conversation_id = Column(Integer, ForeignKey("project_conversations.id"), nullable=True, index=True)
    message_type = Column(String, default="user", nullable=False) # user | system_event
    event_type = Column(String, nullable=True)
    metadata_json = Column(Text, nullable=True)
    message = Column(Text, nullable=False)
    attachments = Column(Text, nullable=True)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    type = Column(String, nullable=False)
    link_url = Column(String, nullable=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    proposal_id = Column(Integer, ForeignKey("proposals.id"), nullable=True)
    offer_id = Column(Integer, nullable=True)
    contract_id = Column(Integer, nullable=True)
    milestone_id = Column(Integer, nullable=True)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Offer(Base):
    __tablename__ = "offers"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    proposal_id = Column(Integer, ForeignKey("proposals.id", ondelete="SET NULL"), nullable=True, index=True)
    conversation_id = Column(Integer, ForeignKey("project_conversations.id", ondelete="SET NULL"), nullable=True)
    client_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    freelancer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    current_version_id = Column(Integer, nullable=True)
    accepted_version_id = Column(Integer, nullable=True)
    latest_version_number = Column(Integer, default=1, nullable=False)
    status = Column(String, default="Draft", nullable=False) # Draft, Pending Response, Counteroffered, Accepted, Declined, Withdrawn, Superseded
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    proposal = relationship("Proposal", back_populates="offers")
    versions = relationship("OfferVersion", back_populates="offer", order_by="OfferVersion.version_number")

class OfferVersion(Base):
    __tablename__ = "offer_versions"
    __table_args__ = (
        UniqueConstraint("offer_id", "version_number", name="uq_offer_version_number"),
    )

    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(Integer, ForeignKey("offers.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    parent_version_id = Column(Integer, ForeignKey("offer_versions.id", ondelete="SET NULL"), nullable=True)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    recipient_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(String, default="Draft", nullable=False)
    scope_summary = Column(Text, nullable=False)
    deliverables = Column(Text, nullable=False)
    total_price = Column(Float, nullable=False)
    currency = Column(String, default="INR", nullable=False)
    estimated_start_date = Column(DateTime(timezone=True), nullable=False)
    completion_deadline = Column(DateTime(timezone=True), nullable=False)
    revision_policy = Column(Text, nullable=False)
    payment_arrangement = Column(String, nullable=False)
    additional_terms = Column(Text, nullable=True)
    change_summary = Column(Text, nullable=True)
    responded_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    responded_at = Column(DateTime(timezone=True), nullable=True)
    response_note = Column(Text, nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    offer = relationship("Offer", back_populates="versions")
    milestones = relationship("OfferMilestone", back_populates="offer_version", order_by="OfferMilestone.sort_order")

class OfferMilestone(Base):
    __tablename__ = "offer_milestones"

    id = Column(Integer, primary_key=True, index=True)
    offer_version_id = Column(Integer, ForeignKey("offer_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    sort_order = Column(Integer, default=1, nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    deliverables = Column(Text, nullable=False)
    amount = Column(Float, nullable=False)
    due_date = Column(DateTime(timezone=True), nullable=False)

    offer_version = relationship("OfferVersion", back_populates="milestones")

class ContractVersion(Base):
    __tablename__ = "contract_versions"
    __table_args__ = (
        UniqueConstraint("contract_id", "version_number", name="uq_contract_version_number"),
    )

    id = Column(Integer, primary_key=True, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    source_offer_version_id = Column(Integer, ForeignKey("offer_versions.id", ondelete="SET NULL"), nullable=True)
    amendment_id = Column(Integer, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(String, default="pending_acceptance", nullable=False)
    is_locked = Column(Boolean, default=False, nullable=False)
    project_title = Column(String, nullable=False)
    client_details_json = Column(Text, nullable=False)
    freelancer_details_json = Column(Text, nullable=False)
    scope_summary = Column(Text, nullable=False)
    deliverables = Column(Text, nullable=False)
    total_price = Column(Float, nullable=False)
    currency = Column(String, default="INR", nullable=False)
    estimated_start_date = Column(DateTime(timezone=True), nullable=True)
    completion_deadline = Column(DateTime(timezone=True), nullable=True)
    milestones_snapshot_json = Column(Text, nullable=False)
    revision_policy = Column(Text, nullable=False)
    payment_arrangement = Column(String, nullable=False)
    additional_terms = Column(Text, nullable=True)
    cancellation_terms = Column(Text, nullable=False)
    dispute_terms = Column(Text, nullable=False)
    ip_ownership_terms = Column(Text, nullable=False)
    confidentiality_terms = Column(Text, nullable=False)
    acceptance_mechanism_note = Column(Text, nullable=False)
    change_request_note = Column(Text, nullable=True)
    change_requested_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    change_requested_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    contract = relationship("Contract", back_populates="versions")
    acceptances = relationship("ContractAcceptance", back_populates="contract_version")

class ContractAcceptance(Base):
    __tablename__ = "contract_acceptances"
    __table_args__ = (
        UniqueConstraint("contract_version_id", "user_id", name="uq_contract_version_user_acceptance"),
    )

    id = Column(Integer, primary_key=True, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False, index=True)
    contract_version_id = Column(Integer, ForeignKey("contract_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    role = Column(String, nullable=False) # client | freelancer
    status = Column(String, default="accepted", nullable=False) # accepted | revoked
    acknowledgment_text = Column(Text, nullable=False)
    acceptance_note = Column(Text, nullable=True)
    accepted_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    contract = relationship("Contract", back_populates="acceptances")
    contract_version = relationship("ContractVersion", back_populates="acceptances")

class ContractAmendment(Base):
    __tablename__ = "contract_amendments"

    id = Column(Integer, primary_key=True, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False, index=True)
    base_version_id = Column(Integer, ForeignKey("contract_versions.id", ondelete="CASCADE"), nullable=False)
    amendment_number = Column(Integer, nullable=False)
    proposed_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reason = Column(Text, nullable=False)
    changes_json = Column(Text, nullable=False)
    status = Column(String, default="pending_acceptance", nullable=False) # pending_acceptance, accepted, declined, withdrawn
    resulting_version_id = Column(Integer, ForeignKey("contract_versions.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    contract = relationship("Contract", back_populates="amendments")
    acceptances = relationship("ContractAmendmentAcceptance", back_populates="amendment")

class ContractAmendmentAcceptance(Base):
    __tablename__ = "contract_amendment_acceptances"
    __table_args__ = (
        UniqueConstraint("amendment_id", "user_id", name="uq_amendment_user_acceptance"),
    )

    id = Column(Integer, primary_key=True, index=True)
    amendment_id = Column(Integer, ForeignKey("contract_amendments.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    role = Column(String, nullable=False)
    status = Column(String, default="accepted", nullable=False) # accepted | declined
    note = Column(Text, nullable=True)
    accepted_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    amendment = relationship("ContractAmendment", back_populates="acceptances")

class MilestoneSubmission(Base):
    __tablename__ = "milestone_submissions"

    id = Column(Integer, primary_key=True, index=True)
    milestone_id = Column(Integer, ForeignKey("milestones.id", ondelete="CASCADE"), nullable=False, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False, index=True)
    submitted_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    version_number = Column(Integer, nullable=False)
    notes = Column(Text, nullable=False)
    links_json = Column(Text, nullable=True)
    attachments_json = Column(Text, nullable=True)
    status = Column(String, default="submitted", nullable=False) # submitted, revision_requested, approved
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    milestone = relationship("Milestone", back_populates="submissions")
    reviews = relationship("MilestoneReview", back_populates="submission")

class MilestoneReview(Base):
    __tablename__ = "milestone_reviews"

    id = Column(Integer, primary_key=True, index=True)
    milestone_id = Column(Integer, ForeignKey("milestones.id", ondelete="CASCADE"), nullable=False, index=True)
    submission_id = Column(Integer, ForeignKey("milestone_submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    decision = Column(String, nullable=False) # approved | revision_requested
    feedback = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    milestone = relationship("Milestone", back_populates="reviews")
    submission = relationship("MilestoneSubmission", back_populates="reviews")

class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    proposal_id = Column(Integer, ForeignKey("proposals.id", ondelete="SET NULL"), nullable=True)
    conversation_id = Column(Integer, ForeignKey("project_conversations.id", ondelete="SET NULL"), nullable=True, index=True)
    offer_id = Column(Integer, ForeignKey("offers.id", ondelete="SET NULL"), nullable=True, index=True)
    contract_id = Column(Integer, ForeignKey("contracts.id", ondelete="SET NULL"), nullable=True, index=True)
    milestone_id = Column(Integer, ForeignKey("milestones.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    event_type = Column(String, nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class AiConversation(Base):
    __tablename__ = "ai_conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    messages = relationship("AiMessage", back_populates="conversation")

class AiMessage(Base):
    __tablename__ = "ai_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("ai_conversations.id"), nullable=False)
    role = Column(String, nullable=False) # user, assistant
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    conversation = relationship("AiConversation", back_populates="messages")

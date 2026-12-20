"""add_post_proposal_workflow_tables

Revision ID: b4c9d2e1f3a5
Revises: a3b8c9d1e2f4
Create Date: 2026-12-19 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4c9d2e1f3a5'
down_revision: Union[str, Sequence[str], None] = 'a3b8c9d1e2f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add post-proposal workflow tables and fields idempotently."""
    op.execute("""
        ALTER TABLE proposals
        ADD COLUMN IF NOT EXISTS is_shortlisted BOOLEAN NOT NULL DEFAULT FALSE,
        ADD COLUMN IF NOT EXISTS shortlisted_at TIMESTAMPTZ NULL;

        ALTER TABLE notifications
        ADD COLUMN IF NOT EXISTS link_url VARCHAR NULL,
        ADD COLUMN IF NOT EXISTS project_id INTEGER NULL REFERENCES projects(id) ON DELETE SET NULL,
        ADD COLUMN IF NOT EXISTS proposal_id INTEGER NULL REFERENCES proposals(id) ON DELETE SET NULL,
        ADD COLUMN IF NOT EXISTS offer_id INTEGER NULL,
        ADD COLUMN IF NOT EXISTS contract_id INTEGER NULL,
        ADD COLUMN IF NOT EXISTS milestone_id INTEGER NULL;

        CREATE TABLE IF NOT EXISTS project_conversations (
            id SERIAL PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            proposal_id INTEGER NULL REFERENCES proposals(id) ON DELETE SET NULL,
            client_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            freelancer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            contract_id INTEGER NULL REFERENCES contracts(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            CONSTRAINT uq_project_conversation_participants UNIQUE (project_id, client_id, freelancer_id)
        );
        CREATE INDEX IF NOT EXISTS ix_project_conversations_project_id ON project_conversations(project_id);
        CREATE INDEX IF NOT EXISTS ix_project_conversations_client_id ON project_conversations(client_id);
        CREATE INDEX IF NOT EXISTS ix_project_conversations_freelancer_id ON project_conversations(freelancer_id);

        ALTER TABLE messages
        ADD COLUMN IF NOT EXISTS project_id INTEGER NULL REFERENCES projects(id) ON DELETE SET NULL,
        ADD COLUMN IF NOT EXISTS proposal_id INTEGER NULL REFERENCES proposals(id) ON DELETE SET NULL,
        ADD COLUMN IF NOT EXISTS conversation_id INTEGER NULL REFERENCES project_conversations(id) ON DELETE CASCADE,
        ADD COLUMN IF NOT EXISTS message_type VARCHAR NOT NULL DEFAULT 'user',
        ADD COLUMN IF NOT EXISTS event_type VARCHAR NULL,
        ADD COLUMN IF NOT EXISTS metadata_json TEXT NULL;
        CREATE INDEX IF NOT EXISTS ix_messages_project_id ON messages(project_id);
        CREATE INDEX IF NOT EXISTS ix_messages_conversation_id ON messages(conversation_id);

        CREATE TABLE IF NOT EXISTS offers (
            id SERIAL PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            proposal_id INTEGER NULL REFERENCES proposals(id) ON DELETE SET NULL,
            conversation_id INTEGER NULL REFERENCES project_conversations(id) ON DELETE SET NULL,
            client_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            freelancer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_by_id INTEGER NOT NULL REFERENCES users(id),
            current_version_id INTEGER NULL,
            accepted_version_id INTEGER NULL,
            latest_version_number INTEGER NOT NULL DEFAULT 1,
            status VARCHAR NOT NULL DEFAULT 'Draft',
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_offers_project_id ON offers(project_id);
        CREATE INDEX IF NOT EXISTS ix_offers_proposal_id ON offers(proposal_id);
        CREATE INDEX IF NOT EXISTS ix_offers_client_id ON offers(client_id);
        CREATE INDEX IF NOT EXISTS ix_offers_freelancer_id ON offers(freelancer_id);

        CREATE TABLE IF NOT EXISTS offer_versions (
            id SERIAL PRIMARY KEY,
            offer_id INTEGER NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
            version_number INTEGER NOT NULL,
            parent_version_id INTEGER NULL REFERENCES offer_versions(id) ON DELETE SET NULL,
            author_id INTEGER NOT NULL REFERENCES users(id),
            recipient_id INTEGER NOT NULL REFERENCES users(id),
            status VARCHAR NOT NULL DEFAULT 'Draft',
            scope_summary TEXT NOT NULL,
            deliverables TEXT NOT NULL,
            total_price DOUBLE PRECISION NOT NULL,
            currency VARCHAR NOT NULL DEFAULT 'USD',
            estimated_start_date TIMESTAMPTZ NOT NULL,
            completion_deadline TIMESTAMPTZ NOT NULL,
            revision_policy TEXT NOT NULL,
            payment_arrangement VARCHAR NOT NULL,
            additional_terms TEXT NULL,
            change_summary TEXT NULL,
            responded_by_id INTEGER NULL REFERENCES users(id),
            responded_at TIMESTAMPTZ NULL,
            response_note TEXT NULL,
            sent_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            CONSTRAINT uq_offer_version_number UNIQUE (offer_id, version_number)
        );
        CREATE INDEX IF NOT EXISTS ix_offer_versions_offer_id ON offer_versions(offer_id);

        CREATE TABLE IF NOT EXISTS offer_milestones (
            id SERIAL PRIMARY KEY,
            offer_version_id INTEGER NOT NULL REFERENCES offer_versions(id) ON DELETE CASCADE,
            sort_order INTEGER NOT NULL DEFAULT 1,
            title VARCHAR NOT NULL,
            description TEXT NULL,
            deliverables TEXT NOT NULL,
            amount DOUBLE PRECISION NOT NULL,
            due_date TIMESTAMPTZ NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_offer_milestones_offer_version_id ON offer_milestones(offer_version_id);

        ALTER TABLE contracts ALTER COLUMN proposal_id DROP NOT NULL;
        ALTER TABLE contracts
        ADD COLUMN IF NOT EXISTS offer_id INTEGER NULL REFERENCES offers(id) ON DELETE SET NULL,
        ADD COLUMN IF NOT EXISTS current_version_id INTEGER NULL,
        ADD COLUMN IF NOT EXISTS latest_version_number INTEGER NOT NULL DEFAULT 1,
        ADD COLUMN IF NOT EXISTS agreed_price DOUBLE PRECISION NULL,
        ADD COLUMN IF NOT EXISTS currency VARCHAR NOT NULL DEFAULT 'USD',
        ADD COLUMN IF NOT EXISTS payment_arrangement VARCHAR NULL,
        ADD COLUMN IF NOT EXISTS revision_policy TEXT NULL,
        ADD COLUMN IF NOT EXISTS activated_at TIMESTAMPTZ NULL,
        ADD COLUMN IF NOT EXISTS closed_at TIMESTAMPTZ NULL,
        ADD COLUMN IF NOT EXISTS closed_by_id INTEGER NULL REFERENCES users(id),
        ADD COLUMN IF NOT EXISTS closure_notes TEXT NULL,
        ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW(),
        ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

        CREATE TABLE IF NOT EXISTS contract_versions (
            id SERIAL PRIMARY KEY,
            contract_id INTEGER NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
            version_number INTEGER NOT NULL,
            source_offer_version_id INTEGER NULL REFERENCES offer_versions(id) ON DELETE SET NULL,
            amendment_id INTEGER NULL,
            created_by_id INTEGER NOT NULL REFERENCES users(id),
            status VARCHAR NOT NULL DEFAULT 'pending_acceptance',
            is_locked BOOLEAN NOT NULL DEFAULT FALSE,
            project_title VARCHAR NOT NULL,
            client_details_json TEXT NOT NULL,
            freelancer_details_json TEXT NOT NULL,
            scope_summary TEXT NOT NULL,
            deliverables TEXT NOT NULL,
            total_price DOUBLE PRECISION NOT NULL,
            currency VARCHAR NOT NULL DEFAULT 'USD',
            estimated_start_date TIMESTAMPTZ NULL,
            completion_deadline TIMESTAMPTZ NULL,
            milestones_snapshot_json TEXT NOT NULL,
            revision_policy TEXT NOT NULL,
            payment_arrangement VARCHAR NOT NULL,
            additional_terms TEXT NULL,
            cancellation_terms TEXT NOT NULL,
            dispute_terms TEXT NOT NULL,
            ip_ownership_terms TEXT NOT NULL,
            confidentiality_terms TEXT NOT NULL,
            acceptance_mechanism_note TEXT NOT NULL,
            change_request_note TEXT NULL,
            change_requested_by_id INTEGER NULL REFERENCES users(id),
            change_requested_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            CONSTRAINT uq_contract_version_number UNIQUE (contract_id, version_number)
        );
        CREATE INDEX IF NOT EXISTS ix_contract_versions_contract_id ON contract_versions(contract_id);

        CREATE TABLE IF NOT EXISTS contract_acceptances (
            id SERIAL PRIMARY KEY,
            contract_id INTEGER NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
            contract_version_id INTEGER NOT NULL REFERENCES contract_versions(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id),
            role VARCHAR NOT NULL,
            status VARCHAR NOT NULL DEFAULT 'accepted',
            acknowledgment_text TEXT NOT NULL,
            acceptance_note TEXT NULL,
            accepted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_contract_version_user_acceptance UNIQUE (contract_version_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS ix_contract_acceptances_contract_id ON contract_acceptances(contract_id);
        CREATE INDEX IF NOT EXISTS ix_contract_acceptances_version_id ON contract_acceptances(contract_version_id);

        CREATE TABLE IF NOT EXISTS contract_amendments (
            id SERIAL PRIMARY KEY,
            contract_id INTEGER NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
            base_version_id INTEGER NOT NULL REFERENCES contract_versions(id) ON DELETE CASCADE,
            amendment_number INTEGER NOT NULL,
            proposed_by_id INTEGER NOT NULL REFERENCES users(id),
            reason TEXT NOT NULL,
            changes_json TEXT NOT NULL,
            status VARCHAR NOT NULL DEFAULT 'pending_acceptance',
            resulting_version_id INTEGER NULL REFERENCES contract_versions(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            resolved_at TIMESTAMPTZ NULL
        );
        CREATE INDEX IF NOT EXISTS ix_contract_amendments_contract_id ON contract_amendments(contract_id);

        CREATE TABLE IF NOT EXISTS contract_amendment_acceptances (
            id SERIAL PRIMARY KEY,
            amendment_id INTEGER NOT NULL REFERENCES contract_amendments(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id),
            role VARCHAR NOT NULL,
            status VARCHAR NOT NULL DEFAULT 'accepted',
            note TEXT NULL,
            accepted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_amendment_user_acceptance UNIQUE (amendment_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS ix_contract_amendment_acceptances_amendment_id ON contract_amendment_acceptances(amendment_id);

        ALTER TABLE milestones
        ADD COLUMN IF NOT EXISTS deliverables TEXT NULL,
        ADD COLUMN IF NOT EXISTS sort_order INTEGER NOT NULL DEFAULT 1,
        ADD COLUMN IF NOT EXISTS payment_status VARCHAR NOT NULL DEFAULT 'unpaid',
        ADD COLUMN IF NOT EXISTS revision_count INTEGER NOT NULL DEFAULT 0,
        ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ NULL,
        ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

        UPDATE milestones
        SET payment_status = 'confirmed'
        WHERE status = 'paid' AND (payment_status IS NULL OR payment_status = 'unpaid');

        CREATE TABLE IF NOT EXISTS milestone_submissions (
            id SERIAL PRIMARY KEY,
            milestone_id INTEGER NOT NULL REFERENCES milestones(id) ON DELETE CASCADE,
            contract_id INTEGER NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
            submitted_by_id INTEGER NOT NULL REFERENCES users(id),
            version_number INTEGER NOT NULL,
            notes TEXT NOT NULL,
            links_json TEXT NULL,
            attachments_json TEXT NULL,
            status VARCHAR NOT NULL DEFAULT 'submitted',
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_milestone_submissions_milestone_id ON milestone_submissions(milestone_id);
        CREATE INDEX IF NOT EXISTS ix_milestone_submissions_contract_id ON milestone_submissions(contract_id);

        CREATE TABLE IF NOT EXISTS milestone_reviews (
            id SERIAL PRIMARY KEY,
            milestone_id INTEGER NOT NULL REFERENCES milestones(id) ON DELETE CASCADE,
            submission_id INTEGER NOT NULL REFERENCES milestone_submissions(id) ON DELETE CASCADE,
            reviewer_id INTEGER NOT NULL REFERENCES users(id),
            decision VARCHAR NOT NULL,
            feedback TEXT NULL,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_milestone_reviews_milestone_id ON milestone_reviews(milestone_id);
        CREATE INDEX IF NOT EXISTS ix_milestone_reviews_submission_id ON milestone_reviews(submission_id);

        ALTER TABLE payments
        ADD COLUMN IF NOT EXISTS payment_method VARCHAR NULL,
        ADD COLUMN IF NOT EXISTS payment_reference VARCHAR NULL,
        ADD COLUMN IF NOT EXISTS payment_date TIMESTAMPTZ NULL,
        ADD COLUMN IF NOT EXISTS proof_url VARCHAR NULL,
        ADD COLUMN IF NOT EXISTS notes TEXT NULL,
        ADD COLUMN IF NOT EXISTS payment_arrangement VARCHAR NULL,
        ADD COLUMN IF NOT EXISTS recorded_by_id INTEGER NULL REFERENCES users(id),
        ADD COLUMN IF NOT EXISTS confirmation_status VARCHAR NOT NULL DEFAULT 'pending_confirmation',
        ADD COLUMN IF NOT EXISTS confirmed_by_id INTEGER NULL REFERENCES users(id),
        ADD COLUMN IF NOT EXISTS confirmed_at TIMESTAMPTZ NULL,
        ADD COLUMN IF NOT EXISTS confirmation_note TEXT NULL;

        UPDATE payments
        SET confirmation_status = 'confirmed',
            confirmed_at = COALESCE(confirmed_at, created_at),
            payment_method = COALESCE(payment_method, provider),
            payment_reference = COALESCE(payment_reference, provider_tx_id),
            payment_date = COALESCE(payment_date, created_at)
        WHERE status = 'completed' AND confirmation_status = 'pending_confirmation';

        CREATE TABLE IF NOT EXISTS activity_logs (
            id SERIAL PRIMARY KEY,
            project_id INTEGER NULL REFERENCES projects(id) ON DELETE CASCADE,
            proposal_id INTEGER NULL REFERENCES proposals(id) ON DELETE SET NULL,
            conversation_id INTEGER NULL REFERENCES project_conversations(id) ON DELETE SET NULL,
            offer_id INTEGER NULL REFERENCES offers(id) ON DELETE SET NULL,
            contract_id INTEGER NULL REFERENCES contracts(id) ON DELETE SET NULL,
            milestone_id INTEGER NULL REFERENCES milestones(id) ON DELETE SET NULL,
            actor_id INTEGER NULL REFERENCES users(id) ON DELETE SET NULL,
            event_type VARCHAR NOT NULL,
            title VARCHAR NOT NULL,
            description TEXT NULL,
            metadata_json TEXT NULL,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_activity_logs_project_id ON activity_logs(project_id);
        CREATE INDEX IF NOT EXISTS ix_activity_logs_conversation_id ON activity_logs(conversation_id);
        CREATE INDEX IF NOT EXISTS ix_activity_logs_offer_id ON activity_logs(offer_id);
        CREATE INDEX IF NOT EXISTS ix_activity_logs_contract_id ON activity_logs(contract_id);
        CREATE INDEX IF NOT EXISTS ix_activity_logs_milestone_id ON activity_logs(milestone_id);
    """)


def downgrade() -> None:
    """Revert post-proposal workflow schema changes."""
    op.execute("""
        DROP TABLE IF EXISTS activity_logs;
        ALTER TABLE payments
        DROP COLUMN IF EXISTS confirmation_note,
        DROP COLUMN IF EXISTS confirmed_at,
        DROP COLUMN IF EXISTS confirmed_by_id,
        DROP COLUMN IF EXISTS confirmation_status,
        DROP COLUMN IF EXISTS recorded_by_id,
        DROP COLUMN IF EXISTS payment_arrangement,
        DROP COLUMN IF EXISTS notes,
        DROP COLUMN IF EXISTS proof_url,
        DROP COLUMN IF EXISTS payment_date,
        DROP COLUMN IF EXISTS payment_reference,
        DROP COLUMN IF EXISTS payment_method;

        DROP TABLE IF EXISTS milestone_reviews;
        DROP TABLE IF EXISTS milestone_submissions;
        ALTER TABLE milestones
        DROP COLUMN IF EXISTS updated_at,
        DROP COLUMN IF EXISTS completed_at,
        DROP COLUMN IF EXISTS revision_count,
        DROP COLUMN IF EXISTS payment_status,
        DROP COLUMN IF EXISTS sort_order,
        DROP COLUMN IF EXISTS deliverables;

        DROP TABLE IF EXISTS contract_amendment_acceptances;
        DROP TABLE IF EXISTS contract_amendments;
        DROP TABLE IF EXISTS contract_acceptances;
        DROP TABLE IF EXISTS contract_versions;
        ALTER TABLE contracts
        DROP COLUMN IF EXISTS updated_at,
        DROP COLUMN IF EXISTS created_at,
        DROP COLUMN IF EXISTS closure_notes,
        DROP COLUMN IF EXISTS closed_by_id,
        DROP COLUMN IF EXISTS closed_at,
        DROP COLUMN IF EXISTS activated_at,
        DROP COLUMN IF EXISTS revision_policy,
        DROP COLUMN IF EXISTS payment_arrangement,
        DROP COLUMN IF EXISTS currency,
        DROP COLUMN IF EXISTS agreed_price,
        DROP COLUMN IF EXISTS latest_version_number,
        DROP COLUMN IF EXISTS current_version_id,
        DROP COLUMN IF EXISTS offer_id;

        DROP TABLE IF EXISTS offer_milestones;
        DROP TABLE IF EXISTS offer_versions;
        DROP TABLE IF EXISTS offers;

        ALTER TABLE messages
        DROP COLUMN IF EXISTS metadata_json,
        DROP COLUMN IF EXISTS event_type,
        DROP COLUMN IF EXISTS message_type,
        DROP COLUMN IF EXISTS conversation_id,
        DROP COLUMN IF EXISTS proposal_id,
        DROP COLUMN IF EXISTS project_id;

        DROP TABLE IF EXISTS project_conversations;

        ALTER TABLE notifications
        DROP COLUMN IF EXISTS milestone_id,
        DROP COLUMN IF EXISTS contract_id,
        DROP COLUMN IF EXISTS offer_id,
        DROP COLUMN IF EXISTS proposal_id,
        DROP COLUMN IF EXISTS project_id,
        DROP COLUMN IF EXISTS link_url;

        ALTER TABLE proposals
        DROP COLUMN IF EXISTS shortlisted_at;
    """)

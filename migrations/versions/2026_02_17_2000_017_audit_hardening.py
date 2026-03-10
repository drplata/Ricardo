"""Audit hardening: webhook persistence, idempotency keys, dead letter queue

Revision ID: 017_audit_hardening
Revises: 016
Create Date: 2026-02-17 20:00:00.000000

Adds three tables for production reliability:
- webhook_event_log: Persistent webhook event storage (Audit #4)
- idempotency_keys: Idempotency key cache (Audit #5)
- dead_letter_queue: Failed task storage (Audit #6)
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic
revision = "017_audit_hardening"
down_revision = "016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Webhook Event Log (Audit #4) ────────────────────────────────
    op.create_table(
        "webhook_event_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source", sa.String(50), nullable=False, index=True),
        sa.Column("event_type", sa.String(100), nullable=False, index=True),
        sa.Column("event_id", sa.String(255), nullable=True, unique=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("received_at", sa.DateTime(), nullable=False, server_default=sa.func.now(), index=True),
        sa.Column("processed", sa.Boolean(), nullable=False, server_default=sa.text("false"), index=True),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.create_index("idx_webhook_source_type", "webhook_event_log", ["source", "event_type"])
    op.create_index("idx_webhook_unprocessed", "webhook_event_log", ["processed", "received_at"])

    # ── Idempotency Keys (Audit #5) ─────────────────────────────────
    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("key", sa.String(255), nullable=False, unique=True, index=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("request_path", sa.String(500), nullable=False),
        sa.Column("request_method", sa.String(10), nullable=False, server_default="POST"),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_body", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )
    op.create_index("idx_idempotency_user_key", "idempotency_keys", ["user_id", "key"])
    op.create_index("idx_idempotency_expires", "idempotency_keys", ["expires_at"])

    # ── Dead Letter Queue (Audit #6) ────────────────────────────────
    op.create_table(
        "dead_letter_queue",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("task_name", sa.String(255), nullable=False, index=True),
        sa.Column("task_id", sa.String(255), nullable=False, unique=True),
        sa.Column("args", sa.JSON(), nullable=True),
        sa.Column("kwargs", sa.JSON(), nullable=True),
        sa.Column("exception_type", sa.String(255), nullable=True),
        sa.Column("exception_message", sa.Text(), nullable=True),
        sa.Column("traceback", sa.Text(), nullable=True),
        sa.Column("failed_at", sa.DateTime(), nullable=False, server_default=sa.func.now(), index=True),
        sa.Column("retried", sa.Boolean(), nullable=False, server_default=sa.text("false"), index=True),
        sa.Column("retried_at", sa.DateTime(), nullable=True),
        sa.Column("resolved_by", sa.String(255), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
    )
    op.create_index("idx_dlq_task_failed", "dead_letter_queue", ["task_name", "failed_at"])
    op.create_index("idx_dlq_unresolved", "dead_letter_queue", ["retried", "failed_at"])


def downgrade() -> None:
    op.drop_table("dead_letter_queue")
    op.drop_table("idempotency_keys")
    op.drop_table("webhook_event_log")

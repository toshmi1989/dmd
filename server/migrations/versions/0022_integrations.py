"""integrations: outbox of messages to external systems, adapter availability

Revision ID: 0022
Revises: 0021
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS integrations")
    op.create_table('outbox', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('adapter', sa.String(length=20), nullable=False), sa.Column('kind', sa.String(length=40), nullable=False),
                    sa.Column('obj', sa.String(length=80), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=True), sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('state', sa.String(length=8), nullable=False), sa.Column('attempts', sa.Integer(), nullable=False), sa.Column('next_at', TS, nullable=False),
                    sa.Column('last_error', sa.String(length=300), nullable=False), sa.Column('created_at', TS, nullable=False), sa.Column('sent_at', TS, nullable=True), sa.PrimaryKeyConstraint('id'), schema='integrations')
    for c in ('adapter', 'obj', 'node_id', 'state', 'next_at'):
        op.create_index(op.f(f'ix_integrations_outbox_{c}'), 'outbox', [c], unique=False, schema='integrations')
    op.create_table('setting', sa.Column('adapter', sa.String(length=20), nullable=False), sa.Column('online', sa.Boolean(), nullable=False), sa.PrimaryKeyConstraint('adapter'), schema='integrations')


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS integrations CASCADE")

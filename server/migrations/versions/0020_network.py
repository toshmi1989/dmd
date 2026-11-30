"""network: referrals between institutions, transition history, card access journal

Revision ID: 0020
Revises: 0019
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS network")
    op.create_table('referral', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('kind', sa.String(length=10), nullable=False), sa.Column('route_code', sa.String(length=80), nullable=False),
                    sa.Column('route_version', sa.Integer(), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False), sa.Column('from_node_id', sa.String(length=36), nullable=False),
                    sa.Column('to_node_id', sa.String(length=36), nullable=False), sa.Column('state', sa.String(length=20), nullable=False), sa.Column('urgent', sa.Boolean(), nullable=False),
                    sa.Column('reason', sa.String(length=1000), nullable=False), sa.Column('package', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('conclusion', postgresql.JSONB(astext_type=sa.Text()), nullable=True), sa.Column('decline', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
                    sa.Column('epicrisis', postgresql.JSONB(astext_type=sa.Text()), nullable=True), sa.Column('due_at', TS, nullable=True), sa.Column('created_at', TS, nullable=False),
                    sa.Column('created_by', sa.String(length=36), nullable=True), sa.Column('updated_at', TS, nullable=False), sa.PrimaryKeyConstraint('id'), schema='network')
    for c in ('kind', 'patient_id', 'from_node_id', 'to_node_id', 'state', 'due_at'):
        op.create_index(op.f(f'ix_network_referral_{c}'), 'referral', [c], unique=False, schema='network')
    op.create_table('step', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('seq', sa.BigInteger(), sa.Identity(always=False), nullable=False), sa.Column('referral_id', sa.String(length=36), nullable=False),
                    sa.Column('frm', sa.String(length=20), nullable=True), sa.Column('to', sa.String(length=20), nullable=False), sa.Column('by', sa.String(length=36), nullable=True),
                    sa.Column('role_code', sa.String(length=60), nullable=True), sa.Column('at', TS, nullable=False), sa.PrimaryKeyConstraint('id'), sa.UniqueConstraint('seq'), schema='network')
    op.create_index(op.f('ix_network_step_referral_id'), 'step', ['referral_id'], unique=False, schema='network')
    op.create_table('card_access', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('referral_id', sa.String(length=36), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False),
                    sa.Column('account_id', sa.String(length=36), nullable=True), sa.Column('node_id', sa.String(length=36), nullable=False), sa.Column('documents', sa.Integer(), nullable=False),
                    sa.Column('at', TS, nullable=False), sa.PrimaryKeyConstraint('id'), schema='network')
    op.create_index(op.f('ix_network_card_access_referral_id'), 'card_access', ['referral_id'], unique=False, schema='network')
    op.create_index(op.f('ix_network_card_access_patient_id'), 'card_access', ['patient_id'], unique=False, schema='network')


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS network CASCADE")

"""pilot: remarks, weekly survey, transfer timing, pilot settings

Revision ID: 0019
Revises: 0018
"""
from alembic import op
import sqlalchemy as sa

revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS pilot")
    op.create_table('config', sa.Column('id', sa.Integer(), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=True), sa.Column('started_on', sa.Date(), nullable=True),
                    sa.Column('baseline_nurse_min', sa.Float(), nullable=True), sa.Column('baseline_doctor_min', sa.Float(), nullable=True), sa.Column('transfer_limit_s', sa.Integer(), nullable=False),
                    sa.Column('freeze_until', sa.Date(), nullable=True), sa.Column('updated_at', TS, nullable=True), sa.PrimaryKeyConstraint('id'), schema='pilot')
    op.create_table('remark', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('created_at', TS, nullable=False), sa.Column('account_id', sa.String(length=36), nullable=True),
                    sa.Column('node_id', sa.String(length=36), nullable=True), sa.Column('role_code', sa.String(length=60), nullable=True), sa.Column('kind', sa.String(length=10), nullable=False),
                    sa.Column('severity', sa.String(length=10), nullable=False), sa.Column('text', sa.String(length=2000), nullable=False), sa.Column('where', sa.String(length=200), nullable=False),
                    sa.Column('data_loss', sa.Boolean(), server_default='false', nullable=False), sa.Column('status', sa.String(length=10), nullable=False), sa.Column('resolution', sa.String(length=500), nullable=False),
                    sa.Column('closed_at', TS, nullable=True), sa.PrimaryKeyConstraint('id'), schema='pilot')
    for c in ('created_at', 'account_id', 'node_id', 'status'):
        op.create_index(op.f(f'ix_pilot_remark_{c}'), 'remark', [c], unique=False, schema='pilot')
    op.create_table('survey', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('account_id', sa.String(length=36), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=True),
                    sa.Column('week', sa.String(length=8), nullable=False), sa.Column('score', sa.Integer(), nullable=False), sa.Column('comment', sa.String(length=500), nullable=False),
                    sa.Column('created_at', TS, nullable=False), sa.PrimaryKeyConstraint('id'), sa.UniqueConstraint('account_id', 'week'), schema='pilot')
    op.create_index(op.f('ix_pilot_survey_account_id'), 'survey', ['account_id'], unique=False, schema='pilot')
    op.create_index(op.f('ix_pilot_survey_node_id'), 'survey', ['node_id'], unique=False, schema='pilot')
    op.create_table('transfer', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('visit_id', sa.String(length=36), nullable=False), sa.Column('account_id', sa.String(length=36), nullable=True),
                    sa.Column('node_id', sa.String(length=36), nullable=True), sa.Column('seconds', sa.Integer(), nullable=False), sa.Column('created_at', TS, nullable=False), sa.PrimaryKeyConstraint('id'), schema='pilot')
    for c in ('visit_id', 'node_id', 'created_at'):
        op.create_index(op.f(f'ix_pilot_transfer_{c}'), 'transfer', [c], unique=False, schema='pilot')


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS pilot CASCADE")

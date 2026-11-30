"""patient cabinet: accounts of patients and notices

Revision ID: 0016
Revises: 0015
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS cabinet")
    op.create_table('patient_account',
    sa.Column('account_id', sa.String(length=36), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False), sa.Column('pinfl', sa.String(length=14), nullable=False),
    sa.Column('birth_date', sa.Date(), nullable=False), sa.Column('phone', sa.String(length=30), nullable=False), sa.Column('lang', sa.String(length=2), nullable=False),
    sa.Column('tg_chat_id', sa.String(length=30), nullable=True), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('account_id'), sa.UniqueConstraint('patient_id'), sa.UniqueConstraint('pinfl'), schema='cabinet')
    op.create_table('notice',
    sa.Column('id', sa.String(length=36), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False), sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('kind', sa.String(length=30), nullable=False), sa.Column('text', postgresql.JSONB(astext_type=sa.Text()), nullable=False), sa.Column('read', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id'), schema='cabinet')
    op.create_index(op.f('ix_cabinet_notice_patient_id'), 'notice', ['patient_id'], unique=False, schema='cabinet')
    op.create_index(op.f('ix_cabinet_notice_at'), 'notice', ['at'], unique=False, schema='cabinet')


def downgrade() -> None:
    op.drop_table('notice', schema='cabinet')
    op.drop_table('patient_account', schema='cabinet')

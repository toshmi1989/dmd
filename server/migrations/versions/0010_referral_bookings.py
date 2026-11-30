"""bookings to the specialist by a referral

Revision ID: 0010
Revises: 0009
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('referral_booking',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('visit_id', sa.String(length=36), nullable=False),
    sa.Column('patient_id', sa.String(length=36), nullable=False),
    sa.Column('code', sa.String(length=60), nullable=False),
    sa.Column('doctor_id', sa.String(length=60), nullable=False),
    sa.Column('doctor_name', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('room', sa.String(length=20), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('time', sa.String(length=5), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['visit_id'], ['visits.visit.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('visit_id', 'code'),
    schema='visits'
    )
    for c in ('visit_id', 'patient_id', 'doctor_id', 'day'):
        op.create_index(op.f(f'ix_visits_referral_booking_{c}'), 'referral_booking', [c], unique=False, schema='visits')


def downgrade() -> None:
    op.drop_table('referral_booking', schema='visits')

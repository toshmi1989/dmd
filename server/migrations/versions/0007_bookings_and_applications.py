"""bookings and the patient's application

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('booking',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('patient_id', sa.String(length=36), nullable=False),
    sa.Column('node_id', sa.String(length=36), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('time', sa.String(length=5), nullable=False),
    sa.Column('source', sa.String(length=12), nullable=False),
    sa.Column('state', sa.String(length=12), nullable=False),
    sa.Column('application', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('urgent', sa.Boolean(), nullable=False),
    sa.Column('visit_id', sa.String(length=36), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_by', sa.String(length=36), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='visits'
    )
    for c in ('patient_id', 'node_id', 'day', 'state'):
        op.create_index(op.f(f'ix_visits_booking_{c}'), 'booking', [c], unique=False, schema='visits')
    op.add_column('visit', sa.Column('booking_id', sa.String(length=36), nullable=True), schema='visits')
    op.add_column('visit', sa.Column('application', postgresql.JSONB(astext_type=sa.Text()), nullable=True), schema='visits')
    op.add_column('visit_form', sa.Column('source', sa.String(length=12), nullable=True), schema='visits')


def downgrade() -> None:
    op.drop_column('visit_form', 'source', schema='visits')
    op.drop_column('visit', 'application', schema='visits')
    op.drop_column('visit', 'booking_id', schema='visits')
    op.drop_table('booking', schema='visits')

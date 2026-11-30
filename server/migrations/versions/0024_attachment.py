"""patients: applications for a change of attachment

Revision ID: 0024
Revises: 0023
"""
from alembic import op
import sqlalchemy as sa

revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table('attachment', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False), sa.Column('from_node_id', sa.String(length=36), nullable=False),
                    sa.Column('to_node_id', sa.String(length=36), nullable=False), sa.Column('state', sa.String(length=10), nullable=False), sa.Column('reason', sa.String(length=500), nullable=False),
                    sa.Column('decision', sa.String(length=500), nullable=False), sa.Column('due_at', TS, nullable=False), sa.Column('created_at', TS, nullable=False), sa.Column('created_by', sa.String(length=36), nullable=True),
                    sa.Column('decided_at', TS, nullable=True), sa.Column('decided_by', sa.String(length=36), nullable=True), sa.PrimaryKeyConstraint('id'), schema='patients')
    for c in ('patient_id', 'to_node_id', 'state'):
        op.create_index(op.f(f'ix_patients_attachment_{c}'), 'attachment', [c], unique=False, schema='patients')


def downgrade() -> None:
    op.drop_table('attachment', schema='patients')

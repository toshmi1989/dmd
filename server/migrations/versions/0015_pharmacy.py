"""pharmacy: stock by batches, movements, electronic prescriptions, requisitions

Revision ID: 0015
Revises: 0014
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS pharmacy")
    op.create_table('batch',
    sa.Column('id', sa.String(length=36), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=False), sa.Column('drug', sa.String(length=40), nullable=False),
    sa.Column('batch', sa.String(length=40), nullable=False), sa.Column('qty', sa.Integer(), nullable=False), sa.Column('expiry', sa.Date(), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=False), sa.PrimaryKeyConstraint('id'), schema='pharmacy')
    op.create_index(op.f('ix_pharmacy_batch_node_id'), 'batch', ['node_id'], unique=False, schema='pharmacy')
    op.create_index(op.f('ix_pharmacy_batch_drug'), 'batch', ['drug'], unique=False, schema='pharmacy')
    op.create_table('move',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=False), sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('kind', sa.String(length=12), nullable=False), sa.Column('drug', sa.String(length=40), nullable=False), sa.Column('batch', sa.String(length=40), nullable=False),
    sa.Column('qty', sa.Integer(), nullable=False), sa.Column('ref', sa.String(length=40), nullable=False), sa.Column('by', sa.String(length=36), nullable=True),
    sa.Column('reimb', sa.Boolean(), nullable=False), sa.Column('amount', sa.Integer(), nullable=False), sa.Column('note', sa.String(length=200), nullable=False),
    sa.PrimaryKeyConstraint('id'), schema='pharmacy')
    op.create_index(op.f('ix_pharmacy_move_node_id'), 'move', ['node_id'], unique=False, schema='pharmacy')
    op.create_index(op.f('ix_pharmacy_move_at'), 'move', ['at'], unique=False, schema='pharmacy')
    op.create_table('rx',
    sa.Column('id', sa.String(length=36), nullable=False), sa.Column('visit_id', sa.String(length=36), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False),
    sa.Column('node_id', sa.String(length=36), nullable=False), sa.Column('drug', sa.String(length=40), nullable=False), sa.Column('line', sa.String(length=300), nullable=False),
    sa.Column('dose', sa.String(length=40), nullable=False), sa.Column('packs_needed', sa.Integer(), nullable=False), sa.Column('packs_given', sa.Integer(), nullable=False),
    sa.Column('state', sa.String(length=12), nullable=False), sa.Column('reimb', sa.Boolean(), nullable=False), sa.Column('issued_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('dispensed_at', sa.DateTime(timezone=True), nullable=True), sa.Column('dispensed_by', sa.String(length=36), nullable=True), sa.PrimaryKeyConstraint('id'), schema='pharmacy')
    for c in ('visit_id', 'patient_id', 'node_id', 'drug', 'state'):
        op.create_index(op.f(f'ix_pharmacy_rx_{c}'), 'rx', [c], unique=False, schema='pharmacy')
    op.create_table('requisition',
    sa.Column('id', sa.String(length=36), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=False), sa.Column('cabinet', sa.String(length=80), nullable=False),
    sa.Column('items', postgresql.JSONB(astext_type=sa.Text()), nullable=False), sa.Column('state', sa.String(length=12), nullable=False), sa.Column('note', sa.String(length=300), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.Column('created_by', sa.String(length=36), nullable=True), sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decided_by', sa.String(length=36), nullable=True), sa.Column('issued_at', sa.DateTime(timezone=True), nullable=True), sa.Column('issued_by', sa.String(length=36), nullable=True),
    sa.PrimaryKeyConstraint('id'), schema='pharmacy')
    op.create_index(op.f('ix_pharmacy_requisition_node_id'), 'requisition', ['node_id'], unique=False, schema='pharmacy')
    op.create_index(op.f('ix_pharmacy_requisition_state'), 'requisition', ['state'], unique=False, schema='pharmacy')


def downgrade() -> None:
    for t in ('requisition', 'rx', 'move', 'batch'):
        op.drop_table(t, schema='pharmacy')

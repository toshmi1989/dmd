"""traceability of the sample: barcode, steps, transfers, rejection, quality control

Revision ID: 0014
Revises: 0013
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('order', sa.Column('attempt', sa.Integer(), server_default='1', nullable=False), schema='orders')
    op.add_column('order', sa.Column('redirect_of', sa.String(length=36), nullable=True), schema='orders')
    op.add_column('order', sa.Column('perform_node_id', sa.String(length=36), nullable=True), schema='orders')
    op.add_column('order', sa.Column('barcode', sa.String(length=20), nullable=True), schema='orders')
    op.add_column('order', sa.Column('rejection', postgresql.JSONB(astext_type=sa.Text()), nullable=True), schema='orders')
    op.create_index(op.f('ix_orders_order_perform_node_id'), 'order', ['perform_node_id'], unique=False, schema='orders')
    op.create_unique_constraint('order_barcode_key', 'order', ['barcode'], schema='orders')
    op.drop_constraint('order_visit_id_kind_code_key', 'order', schema='orders', type_='unique')
    op.create_unique_constraint('order_visit_id_kind_code_attempt_key', 'order', ['visit_id', 'kind', 'code', 'attempt'], schema='orders')
    op.create_table('sample_event',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('seq', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('order_id', sa.String(length=36), nullable=False),
    sa.Column('step', sa.String(length=20), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('by', sa.String(length=36), nullable=True),
    sa.Column('node_id', sa.String(length=36), nullable=True),
    sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('seq'),
    schema='orders'
    )
    op.create_index(op.f('ix_orders_sample_event_order_id'), 'sample_event', ['order_id'], unique=False, schema='orders')
    op.create_table('transfer',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('from_node_id', sa.String(length=36), nullable=False),
    sa.Column('to_node_id', sa.String(length=36), nullable=False),
    sa.Column('courier_id', sa.String(length=36), nullable=True),
    sa.Column('order_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('urgent', sa.Boolean(), nullable=False),
    sa.Column('temp_sent', sa.Float(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('received_by', sa.String(length=36), nullable=True),
    sa.Column('temp_received', sa.Float(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='orders'
    )
    op.create_index(op.f('ix_orders_transfer_from_node_id'), 'transfer', ['from_node_id'], unique=False, schema='orders')
    op.create_index(op.f('ix_orders_transfer_to_node_id'), 'transfer', ['to_node_id'], unique=False, schema='orders')
    op.create_table('qc_record',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('node_id', sa.String(length=36), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('kind', sa.String(length=12), nullable=False),
    sa.Column('ok', sa.Boolean(), nullable=False),
    sa.Column('note', sa.String(length=300), nullable=False),
    sa.Column('by', sa.String(length=36), nullable=True),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    schema='orders'
    )
    op.create_index(op.f('ix_orders_qc_record_node_id'), 'qc_record', ['node_id'], unique=False, schema='orders')
    op.create_index(op.f('ix_orders_qc_record_day'), 'qc_record', ['day'], unique=False, schema='orders')


def downgrade() -> None:
    op.drop_table('qc_record', schema='orders')
    op.drop_table('transfer', schema='orders')
    op.drop_table('sample_event', schema='orders')
    op.drop_constraint('order_visit_id_kind_code_attempt_key', 'order', schema='orders', type_='unique')
    op.create_unique_constraint('order_visit_id_kind_code_key', 'order', ['visit_id', 'kind', 'code'], schema='orders')
    for c in ('rejection', 'barcode', 'perform_node_id', 'redirect_of', 'attempt'):
        op.drop_column('order', c, schema='orders')

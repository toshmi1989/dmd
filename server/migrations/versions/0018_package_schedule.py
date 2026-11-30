"""constructor: publication at a scheduled time with a notice period

Revision ID: 0018
Revises: 0017
"""
from alembic import op
import sqlalchemy as sa

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('package', sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=True), schema='registry')
    op.add_column('package', sa.Column('scheduled_by', sa.String(length=36), nullable=True), schema='registry')
    op.add_column('package', sa.Column('notice_minutes', sa.Integer(), server_default='10', nullable=False), schema='registry')
    op.add_column('package', sa.Column('schedule_comment', sa.String(length=300), server_default='', nullable=False), schema='registry')
    op.add_column('package', sa.Column('schedule_error', sa.String(length=500), server_default='', nullable=False), schema='registry')
    op.create_index(op.f('ix_registry_package_scheduled_at'), 'package', ['scheduled_at'], unique=False, schema='registry')


def downgrade() -> None:
    op.drop_index(op.f('ix_registry_package_scheduled_at'), table_name='package', schema='registry')
    for c in ('schedule_error', 'schedule_comment', 'notice_minutes', 'scheduled_by', 'scheduled_at'):
        op.drop_column('package', c, schema='registry')

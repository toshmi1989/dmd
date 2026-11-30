"""constructor: packages of changes, drafts, the comment of a publication

Revision ID: 0017
Revises: 0016
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('description', sa.Column('package_id', sa.String(length=36), nullable=True), schema='registry')
    op.add_column('description', sa.Column('comment', sa.String(length=300), server_default='', nullable=False), schema='registry')
    op.create_index(op.f('ix_registry_description_package_id'), 'description', ['package_id'], unique=False, schema='registry')
    op.create_table('package',
    sa.Column('id', sa.String(length=36), nullable=False), sa.Column('title', sa.String(length=200), nullable=False), sa.Column('state', sa.String(length=12), nullable=False),
    sa.Column('comment', sa.String(length=300), nullable=False), sa.Column('created_by', sa.String(length=36), nullable=True), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('published_by', sa.String(length=36), nullable=True), sa.Column('published_at', sa.DateTime(timezone=True), nullable=True), sa.Column('rolled_back_by', sa.String(length=36), nullable=True),
    sa.Column('rolled_back_at', sa.DateTime(timezone=True), nullable=True), sa.Column('rollback_of', sa.String(length=36), nullable=True), sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.PrimaryKeyConstraint('id'), schema='registry')
    op.create_index(op.f('ix_registry_package_state'), 'package', ['state'], unique=False, schema='registry')
    op.create_table('draft',
    sa.Column('id', sa.String(length=36), nullable=False), sa.Column('package_id', sa.String(length=36), nullable=False), sa.Column('code', sa.String(length=120), nullable=False),
    sa.Column('base_version', sa.Integer(), nullable=True), sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), nullable=False), sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'), sa.UniqueConstraint('package_id', 'code'), schema='registry')
    op.create_index(op.f('ix_registry_draft_package_id'), 'draft', ['package_id'], unique=False, schema='registry')


def downgrade() -> None:
    op.drop_table('draft', schema='registry')
    op.drop_table('package', schema='registry')
    op.drop_column('description', 'comment', schema='registry')
    op.drop_column('description', 'package_id', schema='registry')

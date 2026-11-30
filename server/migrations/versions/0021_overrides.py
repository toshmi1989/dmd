"""registry: overrides of descriptions by institution type and institution

Revision ID: 0021
Revises: 0020
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('override', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('code', sa.String(length=120), nullable=False), sa.Column('level', sa.String(length=6), nullable=False),
                    sa.Column('target', sa.String(length=60), nullable=False), sa.Column('patch', postgresql.JSONB(astext_type=sa.Text()), nullable=False), sa.Column('base_hashes', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('acknowledged', sa.Boolean(), server_default='false', nullable=False), sa.Column('updated_by', sa.String(length=36), nullable=True), sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.PrimaryKeyConstraint('id'), sa.UniqueConstraint('code', 'level', 'target'), schema='registry')
    op.create_index(op.f('ix_registry_override_code'), 'override', ['code'], unique=False, schema='registry')


def downgrade() -> None:
    op.drop_table('override', schema='registry')

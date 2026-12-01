"""pilot: drop the weekly survey (customer decision 01.12.2026)

Revision ID: 0029
Revises: 0028
"""
from alembic import op
import sqlalchemy as sa

revision = '0029'
down_revision = '0028'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table('survey', schema='pilot')


def downgrade() -> None:
    op.create_table('survey', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('account_id', sa.String(length=36), nullable=False),
                    sa.Column('node_id', sa.String(length=36), nullable=True), sa.Column('week', sa.String(length=8), nullable=False),
                    sa.Column('score', sa.Integer(), nullable=False), sa.Column('comment', sa.String(length=500), nullable=False),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.PrimaryKeyConstraint('id'), sa.UniqueConstraint('account_id', 'week'), schema='pilot')
    op.create_index(op.f('ix_pilot_survey_account_id'), 'survey', ['account_id'], unique=False, schema='pilot')
    op.create_index(op.f('ix_pilot_survey_node_id'), 'survey', ['node_id'], unique=False, schema='pilot')

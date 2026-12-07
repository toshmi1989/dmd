"""care: дистанционный опрос планового скрининга через бота Telegram и коды привязки (ТЗ 7.3, шаг 4 — пилот)

Revision ID: 0032
Revises: 0031
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0032'
down_revision = '0031'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('remote_survey',
                    sa.Column('id', sa.String(length=36), nullable=False),
                    sa.Column('patient_id', sa.String(length=36), nullable=False),
                    sa.Column('node_id', sa.String(length=36), nullable=False),
                    sa.Column('channel', sa.String(length=12), nullable=False),
                    sa.Column('chat_id', sa.String(length=30), nullable=False),
                    sa.Column('lang', sa.String(length=2), nullable=False),
                    sa.Column('state', sa.String(length=10), nullable=False),
                    sa.Column('programs', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('forms', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('pos', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('answers', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('skipped', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('log', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('alarm', sa.Boolean(), nullable=False),
                    sa.Column('created_by', sa.String(length=36), nullable=True),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.PrimaryKeyConstraint('id'), schema='care')
    for col in ('patient_id', 'node_id', 'chat_id', 'state', 'created_at'):
        op.create_index(op.f(f'ix_care_remote_survey_{col}'), 'remote_survey', [col], unique=False, schema='care')
    op.create_table('tg_link',
                    sa.Column('code', sa.String(length=16), nullable=False),
                    sa.Column('patient_id', sa.String(length=36), nullable=False),
                    sa.Column('created_by', sa.String(length=36), nullable=True),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
                    sa.PrimaryKeyConstraint('code'), schema='care')
    op.create_index(op.f('ix_care_tg_link_patient_id'), 'tg_link', ['patient_id'], unique=False, schema='care')


def downgrade() -> None:
    op.drop_index(op.f('ix_care_tg_link_patient_id'), table_name='tg_link', schema='care')
    op.drop_table('tg_link', schema='care')
    for col in ('patient_id', 'node_id', 'chat_id', 'state', 'created_at'):
        op.drop_index(op.f(f'ix_care_remote_survey_{col}'), table_name='remote_survey', schema='care')
    op.drop_table('remote_survey', schema='care')

"""care: настройки голосового помощника и бота Telegram — в базе, правит администратор (ТЗ 7.3, шаг 4)

Revision ID: 0033
Revises: 0032
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0033'
down_revision = '0032'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('voice_setting',
                    sa.Column('id', sa.String(length=16), nullable=False),
                    sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
                    sa.Column('updated_by', sa.String(length=36), nullable=True),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.PrimaryKeyConstraint('id'), schema='care')


def downgrade() -> None:
    op.drop_table('voice_setting', schema='care')

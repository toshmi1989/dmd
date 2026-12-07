"""care: фразы робота, записанные живым голосом — звучат вместо синтеза (ТЗ 7.3, шаг 4)

Revision ID: 0034
Revises: 0033
"""
from alembic import op
import sqlalchemy as sa

revision = '0034'
down_revision = '0033'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('voice_recording',
                    sa.Column('id', sa.String(length=36), nullable=False),
                    sa.Column('lang', sa.String(length=4), nullable=False),
                    sa.Column('key', sa.String(length=40), nullable=False),
                    sa.Column('text', sa.String(length=1000), nullable=False),
                    sa.Column('audio', sa.LargeBinary(), nullable=False),
                    sa.Column('seconds', sa.Float(), nullable=False),
                    sa.Column('created_by', sa.String(length=36), nullable=True),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.PrimaryKeyConstraint('id'), sa.UniqueConstraint('lang', 'key'), schema='care')


def downgrade() -> None:
    op.drop_table('voice_recording', schema='care')

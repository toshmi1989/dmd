"""care: scheduled contacts, pregnancies, dispensary registry, vaccinations, outreach trips

Revision ID: 0026
Revises: 0025
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0026'
down_revision = '0025'
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)
JB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS care")
    op.create_table('event', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=False),
                    sa.Column('kind', sa.String(length=14), nullable=False), sa.Column('code', sa.String(length=40), nullable=False), sa.Column('label', sa.String(length=160), nullable=False), sa.Column('due_date', sa.Date(), nullable=False),
                    sa.Column('state', sa.String(length=10), nullable=False), sa.Column('source_id', sa.String(length=36), nullable=True), sa.Column('risk', sa.String(length=8), nullable=True), sa.Column('record', JB, nullable=True),
                    sa.Column('done_at', TS, nullable=True), sa.Column('done_by', sa.String(length=36), nullable=True), sa.Column('created_at', TS, nullable=False), sa.PrimaryKeyConstraint('id'),
                    sa.UniqueConstraint('patient_id', 'kind', 'code', 'due_date'), schema='care')
    for c in ('patient_id', 'node_id', 'kind', 'due_date', 'state', 'source_id'):
        op.create_index(op.f(f'ix_care_event_{c}'), 'event', [c], unique=False, schema='care')
    op.create_table('pregnancy', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=False),
                    sa.Column('registered_on', sa.Date(), nullable=False), sa.Column('edd', sa.Date(), nullable=False), sa.Column('weeks_at_reg', sa.Integer(), nullable=False), sa.Column('late', sa.Boolean(), nullable=False),
                    sa.Column('risk', sa.String(length=8), nullable=False), sa.Column('factors', JB, nullable=False), sa.Column('state', sa.String(length=10), nullable=False), sa.Column('ended_on', sa.Date(), nullable=True),
                    sa.Column('outcome', sa.String(length=200), nullable=False), sa.Column('child_patient_id', sa.String(length=36), nullable=True), sa.Column('created_by', sa.String(length=36), nullable=True), sa.PrimaryKeyConstraint('id'), schema='care')
    for c in ('patient_id', 'node_id', 'state'):
        op.create_index(op.f(f'ix_care_pregnancy_{c}'), 'pregnancy', [c], unique=False, schema='care')
    op.create_table('dispensary', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=False),
                    sa.Column('nosology', sa.String(length=20), nullable=False), sa.Column('icd', sa.String(length=12), nullable=False), sa.Column('per_year', sa.Integer(), nullable=False), sa.Column('started_on', sa.Date(), nullable=False),
                    sa.Column('basis', sa.String(length=300), nullable=False), sa.Column('state', sa.String(length=8), nullable=False), sa.Column('exited_on', sa.Date(), nullable=True), sa.Column('exit_reason', sa.String(length=300), nullable=False),
                    sa.Column('owner', sa.String(length=36), nullable=True), sa.Column('created_by', sa.String(length=36), nullable=True), sa.PrimaryKeyConstraint('id'), schema='care')
    for c in ('patient_id', 'node_id', 'state'):
        op.create_index(op.f(f'ix_care_dispensary_{c}'), 'dispensary', [c], unique=False, schema='care')
    op.create_table('vaccination', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('patient_id', sa.String(length=36), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=False),
                    sa.Column('vaccine', sa.String(length=20), nullable=False), sa.Column('dose_no', sa.Integer(), nullable=False), sa.Column('state', sa.String(length=8), nullable=False), sa.Column('given_on', sa.Date(), nullable=True),
                    sa.Column('series', sa.String(length=40), nullable=False), sa.Column('expiry', sa.Date(), nullable=True), sa.Column('site', sa.String(length=40), nullable=False), sa.Column('route', sa.String(length=40), nullable=False),
                    sa.Column('reaction', sa.String(length=300), nullable=False), sa.Column('reason', sa.String(length=300), nullable=False), sa.Column('review_on', sa.Date(), nullable=True), sa.Column('consent', sa.Boolean(), nullable=False),
                    sa.Column('performer', sa.String(length=36), nullable=True), sa.Column('created_at', TS, nullable=False), sa.PrimaryKeyConstraint('id'), schema='care')
    for c in ('patient_id', 'node_id', 'vaccine', 'state'):
        op.create_index(op.f(f'ix_care_vaccination_{c}'), 'vaccination', [c], unique=False, schema='care')
    op.create_table('outreach', sa.Column('id', sa.String(length=36), nullable=False), sa.Column('node_id', sa.String(length=36), nullable=False), sa.Column('day', sa.Date(), nullable=False), sa.Column('mahalla', sa.String(length=120), nullable=False),
                    sa.Column('time_from', sa.String(length=5), nullable=False), sa.Column('time_to', sa.String(length=5), nullable=False), sa.Column('staff', JB, nullable=False), sa.Column('services', JB, nullable=False),
                    sa.Column('reason', sa.String(length=20), nullable=False), sa.Column('order_no', sa.String(length=60), nullable=False), sa.Column('state', sa.String(length=10), nullable=False), sa.Column('report', JB, nullable=True),
                    sa.Column('created_by', sa.String(length=36), nullable=True), sa.PrimaryKeyConstraint('id'), schema='care')
    for c in ('node_id', 'day', 'state'):
        op.create_index(op.f(f'ix_care_outreach_{c}'), 'outreach', [c], unique=False, schema='care')


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS care CASCADE")

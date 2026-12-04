"""patients: участок — семейный врач и семейная (патронажная) медсестра пациента (приказ № 175, прил. 1; приказ № 352, п. 3)

Revision ID: 0030
Revises: 0029
"""
from alembic import op
import sqlalchemy as sa

revision = '0030'
down_revision = '0029'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('patient', sa.Column('doctor_id', sa.String(length=36), nullable=True), schema='patients')
    op.add_column('patient', sa.Column('nurse_id', sa.String(length=36), nullable=True), schema='patients')
    op.create_index(op.f('ix_patients_patient_doctor_id'), 'patient', ['doctor_id'], unique=False, schema='patients')
    op.create_index(op.f('ix_patients_patient_nurse_id'), 'patient', ['nurse_id'], unique=False, schema='patients')


def downgrade() -> None:
    op.drop_index(op.f('ix_patients_patient_nurse_id'), table_name='patient', schema='patients')
    op.drop_index(op.f('ix_patients_patient_doctor_id'), table_name='patient', schema='patients')
    op.drop_column('patient', 'nurse_id', schema='patients')
    op.drop_column('patient', 'doctor_id', schema='patients')

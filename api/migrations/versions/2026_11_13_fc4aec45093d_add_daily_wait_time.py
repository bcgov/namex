"""empty message

Revision ID: fc4aec45093d
Revises: 472b3fcc1288
Create Date: 2026-11-13 11:41:21.825992

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'fc4aec45093d'
down_revision = '472b3fcc1288'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'daily_waiting_time',
        sa.Column('business_date', sa.Date(), nullable=False),
        sa.Column('regular_wait_time', sa.Integer(), nullable=True),
        sa.Column('priority_wait_time', sa.Integer(), nullable=True),
        sa.Column('calculated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('business_date')
    )


def downgrade():
    op.drop_table('daily_waiting_time')

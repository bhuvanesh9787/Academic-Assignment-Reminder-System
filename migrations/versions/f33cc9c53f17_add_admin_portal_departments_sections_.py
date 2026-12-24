"""add admin portal departments sections and student join requests

Revision ID: f33cc9c53f17
Revises: 0922898de1db
Create Date: 2026-12-17 15:09:31.960136

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f33cc9c53f17'
down_revision = '0922898de1db'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'departments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('code', sa.String(length=20), nullable=False),
        sa.Column('description', sa.String(length=255), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
    )
    with op.batch_alter_table('departments', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_departments_code'), ['code'], unique=True)
        batch_op.create_index(batch_op.f('ix_departments_is_active'), ['is_active'], unique=False)

    op.create_table(
        'sections',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('department_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=50), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('department_id', 'name', name='uq_section_department_name'),
    )
    with op.batch_alter_table('sections', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_sections_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_sections_is_active'), ['is_active'], unique=False)

    op.create_table(
        'admin_audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=80), nullable=False),
        sa.Column('target_type', sa.String(length=50), nullable=False),
        sa.Column('target_id', sa.Integer(), nullable=True),
        sa.Column('details', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('admin_audit_logs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_admin_audit_logs_action'), ['action'], unique=False)
        batch_op.create_index(batch_op.f('ix_admin_audit_logs_actor_id'), ['actor_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_admin_audit_logs_created_at'), ['created_at'], unique=False)

    op.create_table(
        'staff_department_assignments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('staff_id', sa.Integer(), nullable=False),
        sa.Column('department_id', sa.Integer(), nullable=False),
        sa.Column('assigned_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['assigned_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['staff_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('staff_id', 'department_id', name='uq_staff_department'),
    )
    with op.batch_alter_table('staff_department_assignments', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_staff_department_assignments_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_staff_department_assignments_staff_id'), ['staff_id'], unique=False)

    op.create_table(
        'staff_section_assignments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('staff_id', sa.Integer(), nullable=False),
        sa.Column('department_id', sa.Integer(), nullable=False),
        sa.Column('section_id', sa.Integer(), nullable=False),
        sa.Column('assigned_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['assigned_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['sections.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['staff_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('staff_id', 'section_id', name='uq_staff_section'),
    )
    with op.batch_alter_table('staff_section_assignments', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_staff_section_assignments_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_staff_section_assignments_section_id'), ['section_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_staff_section_assignments_staff_id'), ['staff_id'], unique=False)

    op.create_table(
        'student_join_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('student_id', sa.Integer(), nullable=False),
        sa.Column('department_id', sa.Integer(), nullable=False),
        sa.Column('section_id', sa.Integer(), nullable=False),
        sa.Column('register_number', sa.String(length=64), nullable=False),
        sa.Column('year_of_study', sa.Integer(), nullable=False),
        sa.Column('status', sa.Enum('pending', 'approved', 'rejected', name='join_request_status_enum'), nullable=False),
        sa.Column('reviewed_by_id', sa.Integer(), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(), nullable=True),
        sa.Column('rejection_reason', sa.String(length=500), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['reviewed_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['section_id'], ['sections.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('student_join_requests', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_student_join_requests_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_join_requests_register_number'), ['register_number'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_join_requests_reviewed_by_id'), ['reviewed_by_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_join_requests_section_id'), ['section_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_join_requests_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_join_requests_student_id'), ['student_id'], unique=False)

    op.create_table(
        'student_approval_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('join_request_id', sa.Integer(), nullable=False),
        sa.Column('student_id', sa.Integer(), nullable=False),
        sa.Column('staff_id', sa.Integer(), nullable=True),
        sa.Column('department_id', sa.Integer(), nullable=False),
        sa.Column('section_id', sa.Integer(), nullable=False),
        sa.Column('decision', sa.Enum('approved', 'rejected', name='approval_decision_enum'), nullable=False),
        sa.Column('reason', sa.String(length=500), nullable=True),
        sa.Column('decided_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['join_request_id'], ['student_join_requests.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['section_id'], ['sections.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['staff_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('student_approval_logs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_student_approval_logs_decided_at'), ['decided_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_approval_logs_decision'), ['decision'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_approval_logs_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_approval_logs_join_request_id'), ['join_request_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_approval_logs_section_id'), ['section_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_approval_logs_staff_id'), ['staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_student_approval_logs_student_id'), ['student_id'], unique=False)

    with op.batch_alter_table('assignments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('department_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('section_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_assignments_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_assignments_section_id'), ['section_id'], unique=False)
        batch_op.create_foreign_key('fk_assignments_section_id', 'sections', ['section_id'], ['id'], ondelete='SET NULL')
        batch_op.create_foreign_key('fk_assignments_department_id', 'departments', ['department_id'], ['id'], ondelete='SET NULL')

    with op.batch_alter_table('submissions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('pdf_filename', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('pdf_path', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column('pdf_size_bytes', sa.Integer(), nullable=True))

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('department_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('section_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('year_of_study', sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column(
                'approval_status',
                sa.Enum('pending', 'approved', 'rejected', name='user_approval_status_enum'),
                nullable=False,
                server_default='approved',
            )
        )
        batch_op.add_column(
            sa.Column('is_suspended', sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.alter_column(
            'role',
            existing_type=sa.Enum('student', 'staff', 'hod', name='user_role_enum'),
            type_=sa.Enum('student', 'staff', 'hod', 'admin', name='user_role_enum'),
            existing_nullable=False,
        )
        batch_op.create_index(batch_op.f('ix_users_approval_status'), ['approval_status'], unique=False)
        batch_op.create_index(batch_op.f('ix_users_department_id'), ['department_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_users_section_id'), ['section_id'], unique=False)
        batch_op.create_foreign_key('fk_users_section_id', 'sections', ['section_id'], ['id'], ondelete='SET NULL')
        batch_op.create_foreign_key('fk_users_department_id', 'departments', ['department_id'], ['id'], ondelete='SET NULL')


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_constraint('fk_users_department_id', type_='foreignkey')
        batch_op.drop_constraint('fk_users_section_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_users_section_id'))
        batch_op.drop_index(batch_op.f('ix_users_department_id'))
        batch_op.drop_index(batch_op.f('ix_users_approval_status'))
        batch_op.alter_column(
            'role',
            existing_type=sa.Enum('student', 'staff', 'hod', 'admin', name='user_role_enum'),
            type_=sa.Enum('student', 'staff', 'hod', name='user_role_enum'),
            existing_nullable=False,
        )
        batch_op.drop_column('is_suspended')
        batch_op.drop_column('approval_status')
        batch_op.drop_column('year_of_study')
        batch_op.drop_column('section_id')
        batch_op.drop_column('department_id')

    with op.batch_alter_table('submissions', schema=None) as batch_op:
        batch_op.drop_column('pdf_size_bytes')
        batch_op.drop_column('pdf_path')
        batch_op.drop_column('pdf_filename')

    with op.batch_alter_table('assignments', schema=None) as batch_op:
        batch_op.drop_constraint('fk_assignments_department_id', type_='foreignkey')
        batch_op.drop_constraint('fk_assignments_section_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_assignments_section_id'))
        batch_op.drop_index(batch_op.f('ix_assignments_department_id'))
        batch_op.drop_column('section_id')
        batch_op.drop_column('department_id')

    op.drop_table('student_approval_logs')
    op.drop_table('student_join_requests')
    op.drop_table('staff_section_assignments')
    op.drop_table('staff_department_assignments')
    op.drop_table('admin_audit_logs')
    op.drop_table('sections')
    op.drop_table('departments')

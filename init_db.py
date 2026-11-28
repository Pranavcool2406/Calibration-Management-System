"""
init_db.py
Run once to initialise the database, create all tables,
seed permissions, the SuperAdmin group, and the default SuperAdmin user.

Usage:
    python init_db.py
"""

from app import create_app, db
# from app.models import User, Group, Permission
from datetime import datetime
from app.models import User, Group, Permission, Instrument, CalibrationRecord

# ── All system permissions ────────────────────────────────────────────────────
ALL_PERMISSIONS = [
    # Dashboard
    {'name': 'view_dashboard',      'display_name': 'View Dashboard',           'module': 'dashboard'},
    # SRC Inward
    {'name': 'view_src_inward',     'display_name': 'View SRC Inward',          'module': 'src'},
    {'name': 'create_src_inward',   'display_name': 'Create SRC Inward',        'module': 'src'},
    {'name': 'edit_src_inward',     'display_name': 'Edit SRC Inward',          'module': 'src'},
    {'name': 'view_src_track',      'display_name': 'View SRC Track',           'module': 'src_track'},
    {'name': 'create_src_track',    'display_name': 'Create SRC Track',         'module': 'src_track'},
    {'name': 'edit_src_track',      'display_name': 'Edit SRC Track',           'module': 'src_track'},
    {'name': 'delete_src_track',    'display_name': 'Delete SRC Track',         'module': 'src_track'},
    {'name': 'download_src_track',  'display_name': 'Download SRC Track',       'module': 'src_track'},
    # Calibration
    {'name': 'view_calibration',    'display_name': 'View Calibration',         'module': 'calibration'},
    {'name': 'enter_calibration',   'display_name': 'Enter Calibration Values', 'module': 'calibration'},
    {'name': 'submit_calibration',  'display_name': 'Submit Calibration',       'module': 'calibration'},
    # Approvals
    {'name': 'view_approvals',      'display_name': 'View Approvals',           'module': 'approvals'},
    {'name': 'approve_calibration', 'display_name': 'Approve Calibration',      'module': 'approvals'},
    {'name': 'reject_calibration',  'display_name': 'Reject Calibration',       'module': 'approvals'},
    # Instruments
    {'name': 'view_instruments',    'display_name': 'View Instruments',         'module': 'instruments'},
    {'name': 'manage_instruments',  'display_name': 'Manage Instruments',       'module': 'instruments'},
    # Master Sheet
    {'name': 'view_master_sheet',   'display_name': 'View Master Sheet',        'module': 'master'},
    {'name': 'edit_master_sheet',   'display_name': 'Edit Master Sheet',        'module': 'master'},
    {'name': 'view_master_track',      'display_name': 'View Master Track',      'module': 'master_track'},
    {'name': 'create_master_track',    'display_name': 'Create Master Track',    'module': 'master_track'},
    {'name': 'edit_master_track',      'display_name': 'Edit Master Track',      'module': 'master_track'},
    {'name': 'delete_master_track',    'display_name': 'Delete Master Track',    'module': 'master_track'},
    {'name': 'download_master_track',  'display_name': 'Download Master Track',  'module': 'master_track'},
    # Reports
    {'name': 'view_reports',        'display_name': 'View Reports',             'module': 'reports'},
    {'name': 'download_reports',    'display_name': 'Download Reports',         'module': 'reports'},
    {'name': 'generate_certificate','display_name': 'Generate Certificate',     'module': 'reports'},
    # Delivery Challan
    {'name': 'view_delivery_challan',     'display_name': 'View Delivery Challan',     'module': 'delivery'},
    {'name': 'create_delivery_challan',   'display_name': 'Create Delivery Challan',   'module': 'delivery'},
    {'name': 'download_delivery_challan', 'display_name': 'Download Delivery Challan', 'module': 'delivery'},
    # Users & Groups
    {'name': 'view_users',          'display_name': 'View Users',               'module': 'admin'},
    {'name': 'manage_users',        'display_name': 'Manage Users',             'module': 'admin'},
    {'name': 'view_groups',         'display_name': 'View Groups',              'module': 'admin'},
    {'name': 'manage_groups',       'display_name': 'Manage Groups',            'module': 'admin'},
    # Settings
    {'name': 'view_settings',       'display_name': 'View Settings',            'module': 'settings'},
    {'name': 'manage_settings',     'display_name': 'Manage Settings',          'module': 'settings'},
]


def seed_permissions(app):
    with app.app_context():
        created = 0
        for perm_data in ALL_PERMISSIONS:
            exists = Permission.query.filter_by(name=perm_data['name']).first()
            if not exists:
                p = Permission(**perm_data)
                db.session.add(p)
                created += 1
        db.session.commit()
        print(f"✅ Permissions: {created} created, {len(ALL_PERMISSIONS) - created} already existed.")


def seed_superadmin_group(app):
    with app.app_context():
        group = Group.query.filter_by(name='SuperAdmin').first()
        if not group:
            group = Group(
                name='SuperAdmin',
                description='Super Administrator group with all system privileges.',
                is_active=True,
            )
            db.session.add(group)
            db.session.commit()
            print("✅ Group 'SuperAdmin' created.")
        else:
            print("ℹ️  Group 'SuperAdmin' already exists.")

        # Assign ALL permissions to SuperAdmin group
        all_perms = Permission.query.all()
        group.permissions = all_perms
        db.session.commit()
        print(f"✅ All {len(all_perms)} permissions assigned to SuperAdmin group.")
        return group


def seed_superadmin_user(app):
    with app.app_context():
        group = Group.query.filter_by(name='SuperAdmin').first()
        user  = User.query.filter_by(username='SuperAdmin').first()

        if not user:
            user = User(
                username      = 'SuperAdmin',
                email         = 'superadmin@globalcalibration.in',
                full_name     = 'Super Administrator',
                group_id      = group.id if group else None,
                is_active     = True,
                is_superadmin = True,
                created_at    = datetime.utcnow(),
            )
            user.set_password('Admin@123')
            db.session.add(user)
            db.session.commit()
            print("✅ Default user 'SuperAdmin' created with password 'Admin@123'.")
        else:
            print("ℹ️  User 'SuperAdmin' already exists.")


def init_db():
    app = create_app()
    with app.app_context():
        print("🔄 Creating all database tables...")
        db.create_all()
        print("✅ Tables created successfully.")

    seed_permissions(app)
    seed_superadmin_group(app)
    seed_superadmin_user(app)

    print("\n" + "="*50)
    print("🎉 Database initialised successfully!")
    print("="*50)
    print("  DB      : GMS (PostgreSQL)")
    print("  User    : SuperAdmin")
    print("  Password: Admin@123")
    print("  Group   : SuperAdmin (all access)")
    print("="*50)


if __name__ == '__main__':
    init_db()

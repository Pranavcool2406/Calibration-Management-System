from app import create_app, db
from init_db import seed_permissions, seed_superadmin_group, seed_superadmin_user


def reset_database():
    app = create_app()
    with app.app_context():
        print('Dropping all CMS database tables...')
        db.drop_all()
        db.session.commit()
        print('Creating fresh CMS database tables...')
        db.create_all()
        db.session.commit()

    seed_permissions(app)
    seed_superadmin_group(app)
    seed_superadmin_user(app)

    print('')
    print('Database reset complete.')
    print('Login: SuperAdmin')
    print('Password: Admin@123')


if __name__ == '__main__':
    reset_database()

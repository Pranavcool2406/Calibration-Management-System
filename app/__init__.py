from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from dotenv import load_dotenv
import os
from urllib.parse import quote_plus
from sqlalchemy import text

load_dotenv()

db = SQLAlchemy()
login_manager = LoginManager()


def _ensure_runtime_schema(app):
    """Additive patch columns for portable/client DBs. Existing data and flows stay intact."""
    additions = {
        'master_tracks': {
            'engineer_name': 'VARCHAR(120)',
            'receiver_name': 'VARCHAR(120)',
            'instrument_condition': 'VARCHAR(80)',
        },
        'users': {
            'active_session_token': 'VARCHAR(128)',
            'force_password_reset': 'BOOLEAN DEFAULT FALSE',
        },
        'nabl_tracks': {
            'non_nabl_cert_no': 'VARCHAR(120)',
            'status': "VARCHAR(30) DEFAULT 'AVAILABLE'",
            'nabl_issue_date': 'TIMESTAMP',
            'sr_no': 'INTEGER',
            'location': 'VARCHAR(120)',
            'allocated_to': 'INTEGER',
            'allocated_by': 'INTEGER',
            'allocated_at': 'TIMESTAMP',
            'used_at': 'TIMESTAMP',
            'last_modified_by': 'INTEGER',
        },
        'src_tracks': {
            'outward_no': 'VARCHAR(20)',
            'challan_type': "VARCHAR(30) DEFAULT 'Returnable'",
            'client_company_address': 'TEXT',
            'recipient_company_name': 'VARCHAR(200)',
            'recipient_company_address': 'TEXT',
            'source_instrument_id': 'INTEGER',
        },
        'instruments': {
            'customer_address': 'TEXT',
        },
        'master_tracks': {
            'master_trace_no': 'VARCHAR(20)',
            'challan_type': "VARCHAR(30) DEFAULT 'Returnable'",
        },
    }
    with app.app_context():
        try:
            db.create_all()
            db.session.commit()
        except Exception:
            db.session.rollback()

        # Preserve existing pipe-delimited Master Trace values as durable rows.
        try:
            from app.models import MasterInstrument, MasterTrack, MasterTrackInstrument
            for track in MasterTrack.query.order_by(MasterTrack.id.asc()).all():
                if track.instrument_rows:
                    continue
                names = (track.master_instrument_name or '').split(' | ')
                assets = (track.hnc_code or '').split(' | ')
                for index, name in enumerate(names, start=1):
                    name = name.strip()
                    if not name:
                        continue
                    master = MasterInstrument.query.filter_by(instrument_name=name).first()
                    db.session.add(MasterTrackInstrument(
                        master_track_id=track.id,
                        master_instrument_id=master.id if master else None,
                        instrument_name=name,
                        asset_code=assets[index - 1].strip() if index - 1 < len(assets) else None,
                        sort_order=index,
                    ))
            db.session.commit()
        except Exception:
            db.session.rollback()

        engine_name = db.engine.dialect.name
        for table, columns in additions.items():
            for column, ddl_type in columns.items():
                try:
                    if engine_name == 'postgresql':
                        db.session.execute(text(f'ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {ddl_type}'))
                    else:
                        existing = [row[1] for row in db.session.execute(text(f'PRAGMA table_info({table})')).fetchall()]
                        if column not in existing:
                            db.session.execute(text(f'ALTER TABLE {table} ADD COLUMN {column} {ddl_type}'))
                    db.session.commit()
                except Exception:
                    db.session.rollback()

        try:
            db.session.execute(text(
                "UPDATE src_tracks SET recipient_company_name = client_company_name "
                "WHERE recipient_company_name IS NULL OR recipient_company_name = ''"
            ))
            db.session.commit()
        except Exception:
            db.session.rollback()

        # Keep outward numbers durable and unique across concurrent creators.
        # Existing rows receive numbers once, in id order; deleted numbers are
        # never reused because the counter is advanced past all assigned rows.
        try:
            from app.models import AppSetting, SrcTrack
            db.session.execute(text(
                'CREATE UNIQUE INDEX IF NOT EXISTS uq_src_tracks_outward_no '
                'ON src_tracks (outward_no)'
            ))
            rows = SrcTrack.query.order_by(SrcTrack.id.asc()).all()
            used = {row.outward_no for row in rows if row.outward_no}
            next_number = 1
            for row in rows:
                if not row.challan_type:
                    row.challan_type = 'Returnable'
                if row.outward_no:
                    continue
                while f'TP{next_number:03d}' in used:
                    next_number += 1
                row.outward_no = f'TP{next_number:03d}'
                used.add(row.outward_no)
                next_number += 1
            highest = max(
                [int(value[2:]) for value in used if value.startswith('TP') and value[2:].isdigit()] or [0]
            )
            setting = AppSetting.query.get('outward_next_number')
            if not setting:
                setting = AppSetting(key='outward_next_number')
                db.session.add(setting)
            try:
                configured = int(setting.value or 0)
            except (TypeError, ValueError):
                configured = 0
            setting.value = str(max(configured, highest + 1, 1))
            db.session.commit()
        except Exception:
            db.session.rollback()

        # Assign durable Master Trace numbers to existing records once and
        # keep the next value ahead of all assigned numbers.
        try:
            from app.models import AppSetting, MasterTrack
            db.session.execute(text(
                'CREATE UNIQUE INDEX IF NOT EXISTS uq_master_tracks_trace_no '
                'ON master_tracks (master_trace_no)'
            ))
            rows = MasterTrack.query.order_by(MasterTrack.id.asc()).all()
            used = {row.master_trace_no for row in rows if row.master_trace_no}
            next_number = 1
            for row in rows:
                if not row.challan_type:
                    row.challan_type = 'Returnable'
                if row.master_trace_no:
                    continue
                while f'M{next_number:04d}' in used:
                    next_number += 1
                row.master_trace_no = f'M{next_number:04d}'
                used.add(row.master_trace_no)
                next_number += 1
            highest = max(
                [int(value[1:]) for value in used if value.startswith('M') and value[1:].isdigit()] or [0]
            )
            setting = AppSetting.query.get('master_trace_next_number')
            if not setting:
                setting = AppSetting(key='master_trace_next_number')
                db.session.add(setting)
            try:
                configured = int(setting.value or 0)
            except (TypeError, ValueError):
                configured = 0
            setting.value = str(max(configured, highest + 1, 1))
            db.session.commit()
        except Exception:
            db.session.rollback()


def create_app():
    app = Flask(__name__)

    # ── Config ──────────────────────────────────────────────
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'gcr-cms-secret')
    
    # Get database config with defaults
    db_user = os.getenv('DB_USER', 'GMS')
    db_password = os.getenv('DB_PASSWORD', 'GMS@123')
    db_host = os.getenv('DB_HOST', 'localhost')
    db_port = os.getenv('DB_PORT', '5432')
    db_name = os.getenv('DB_NAME', 'GMS')
    
    # URL-encode password (handles special chars like @)
    encoded_password = quote_plus(db_password)
    
    # Build URI
    app.config['SQLALCHEMY_DATABASE_URI'] = (
        f"postgresql://{db_user}:{encoded_password}@{db_host}:{db_port}/{db_name}"
    )
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true'

    # ── Extensions ───────────────────────────────────────────
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please login to access this page.'
    login_manager.login_message_category = 'info'

    # ── Blueprints ───────────────────────────────────────────
    from app.auth import auth_bp
    from app.dashboard import dashboard_bp
    from app.src import src_bp
    from app.groups import groups_bp
    from app.users import users_bp
    from app.master import master_bp
    from app.calibration import calibration_bp
    from app.reports import reports_bp
    from app.settings import settings_bp
    from app.delivery import delivery_bp
    from app.src_track import src_track_bp
    from app.master_track import master_track_bp
    from app.nabl_track import nabl_track_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(src_bp)
    app.register_blueprint(master_bp)
    app.register_blueprint(groups_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(calibration_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(delivery_bp)
    app.register_blueprint(src_track_bp)
    app.register_blueprint(master_track_bp)
    app.register_blueprint(nabl_track_bp)

    # Ensure the custom templates folder exists (safe to call after imports)
    from app.reports import ensure_upload_folder
    ensure_upload_folder()
    _ensure_runtime_schema(app)

    @app.before_request
    def enforce_active_user_session():
        from flask import flash, redirect, request, session, url_for
        from flask_login import current_user, logout_user

        if not current_user.is_authenticated:
            return None
        if request.endpoint in ('auth.login', 'auth.logout', 'static') or request.endpoint is None:
            return None
        if current_user.active_session_token and session.get('active_session_token') != current_user.active_session_token:
            logout_user()
            session.pop('active_session_token', None)
            flash('Your session was closed because this user logged in somewhere else.', 'warning')
            return redirect(url_for('auth.login'))
        if request.endpoint == 'auth.reset_password':
            return None
        if current_user.force_password_reset:
            flash('Please reset your password before continuing.', 'warning')
            return redirect(url_for('auth.reset_password'))
        return None

    @app.after_request
    def keep_html_pages_renderable(response):
        if response.mimetype == 'text/html':
            response.headers.pop('Content-Disposition', None)
            response.headers['Content-Type'] = 'text/html; charset=utf-8'
            response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
            response.headers.setdefault('X-Content-Type-Options', 'nosniff')
            response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
            response.headers.setdefault('Cache-Control', 'no-store, max-age=0')
        return response

    return app

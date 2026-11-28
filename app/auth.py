from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, login_required, current_user
from app.models import User
from app import db
from datetime import datetime
import secrets

auth_bp = Blueprint('auth', __name__)
MAX_LOGIN_FIELD_LENGTH = 15
MIN_PASSWORD_LENGTH = 6
MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCK_SECONDS = 300


def _valid_password(password):
    if not password or len(password) < MIN_PASSWORD_LENGTH:
        return 'Password must be at least 6 characters.'
    if len(password) > MAX_LOGIN_FIELD_LENGTH:
        return 'Password must be 15 characters or less.'
    if password.strip() != password:
        return 'Password cannot start or end with spaces.'
    return None

@auth_bp.route('/', methods=['GET', 'POST'])
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))

    error = None
    if request.method == 'POST':
        locked_until = float(session.get('login_locked_until') or 0)
        now_ts = datetime.utcnow().timestamp()
        if locked_until and locked_until > now_ts:
            wait_minutes = max(1, int((locked_until - now_ts + 59) // 60))
            return render_template('login.html', error=f'Too many failed attempts. Try again in {wait_minutes} minute(s).')

        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        remember = request.form.get('remember') == 'on'

        if len(username) > MAX_LOGIN_FIELD_LENGTH or len(password) > MAX_LOGIN_FIELD_LENGTH:
            user = None
        else:
            user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            if not user.is_active:
                error = 'Your account has been deactivated. Contact administrator.'
            else:
                active_session_token = secrets.token_urlsafe(32)
                user.active_session_token = active_session_token
                user.last_login = datetime.utcnow()
                db.session.commit()
                login_user(user, remember=remember)
                session['active_session_token'] = active_session_token
                session['show_login_animation'] = True
                session.pop('login_failures', None)
                session.pop('login_locked_until', None)
                next_page = request.args.get('next')
                return redirect(url_for('auth.reset_password') if user.force_password_reset else (next_page or url_for('dashboard.index')))
        else:
            failures = int(session.get('login_failures') or 0) + 1
            session['login_failures'] = failures
            if failures >= MAX_LOGIN_ATTEMPTS:
                session['login_locked_until'] = datetime.utcnow().timestamp() + LOGIN_LOCK_SECONDS
                session['login_failures'] = 0
            error = 'Invalid username or password.'

    return render_template('login.html', error=error)

@auth_bp.route('/logout')
@login_required
def logout():
    if current_user.active_session_token == session.get('active_session_token'):
        current_user.active_session_token = None
        db.session.commit()
    logout_user()
    session.pop('active_session_token', None)
    flash('You have been logged out successfully.', 'success')
    return redirect(url_for('auth.login'))


@auth_bp.route('/reset-password', methods=['GET', 'POST'])
@login_required
def reset_password():
    error = None
    if request.method == 'POST':
        current_password = request.form.get('current_password', '')
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')
        if not current_user.check_password(current_password):
            error = 'Current password is incorrect.'
        elif new_password != confirm_password:
            error = 'New password and confirm password do not match.'
        elif current_password == new_password:
            error = 'New password must be different from the current password.'
        else:
            error = _valid_password(new_password)
        if not error:
            current_user.set_password(new_password)
            current_user.force_password_reset = False
            db.session.commit()
            flash('Password reset successfully.', 'success')
            return redirect(url_for('dashboard.index'))
    return render_template('reset_password.html', error=error, forced=current_user.force_password_reset)

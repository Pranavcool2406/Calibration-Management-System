from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import User, Group
from app import db
from functools import wraps

users_bp = Blueprint('users', __name__, url_prefix='/users')
MAX_LOGIN_FIELD_LENGTH = 15


def require_permission(perm):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not current_user.has_permission(perm):
                flash('Access denied.', 'error')
                return redirect(url_for('dashboard.index'))
            return f(*args, **kwargs)
        return decorated
    return decorator


@users_bp.route('/')
@login_required
@require_permission('view_users')
def index():
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template('users/index.html', users=users)


@users_bp.route('/create', methods=['GET', 'POST'])
@login_required
@require_permission('manage_users')
def create():
    groups = Group.query.filter_by(is_active=True).order_by(Group.name).all()

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip() or None
        full_name = request.form.get('full_name', '').strip()
        password = request.form.get('password', '')
        group_id = request.form.get('group_id') or None

        errors = []
        if not username:
            errors.append('Username is required.')
        elif len(username) > MAX_LOGIN_FIELD_LENGTH:
            errors.append('Username must be 15 characters or less.')
        if not password or len(password) < 6:
            errors.append('Password must be at least 6 characters.')
        elif len(password) > MAX_LOGIN_FIELD_LENGTH:
            errors.append('Password must be 15 characters or less.')
        if User.query.filter_by(username=username).first():
            errors.append(f'Username "{username}" is already taken.')
        if email and User.query.filter_by(email=email).first():
            errors.append('Email is already registered.')

        if errors:
            for e in errors:
                flash(e, 'error')
            return render_template('users/create.html', groups=groups)

        user = User(
            username=username,
            email=email,
            full_name=full_name,
            group_id=int(group_id) if group_id else None,
            is_active=True,
            force_password_reset=True,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash(f'User "{username}" created successfully.', 'success')
        return redirect(url_for('users.index'))

    return render_template('users/create.html', groups=groups)


@users_bp.route('/<int:user_id>/edit', methods=['GET', 'POST'])
@login_required
@require_permission('manage_users')
def edit(user_id):
    user = User.query.get_or_404(user_id)
    groups = Group.query.filter_by(is_active=True).order_by(Group.name).all()

    if request.method == 'POST':
        user.username = request.form.get('username', '').strip()
        user.email = request.form.get('email', '').strip() or None
        user.full_name = request.form.get('full_name', '').strip()
        user.group_id = int(request.form.get('group_id')) if request.form.get('group_id') else None

        if not user.username:
            flash('Username is required.', 'error')
            return render_template('users/edit.html', user=user, groups=groups)
        if len(user.username) > MAX_LOGIN_FIELD_LENGTH:
            flash('Username must be 15 characters or less.', 'error')
            return render_template('users/edit.html', user=user, groups=groups)

        new_password = request.form.get('password', '')
        if new_password:
            if len(new_password) < 6:
                flash('Password must be at least 6 characters.', 'error')
                return render_template('users/edit.html', user=user, groups=groups)
            if len(new_password) > MAX_LOGIN_FIELD_LENGTH:
                flash('Password must be 15 characters or less.', 'error')
                return render_template('users/edit.html', user=user, groups=groups)
            user.set_password(new_password)
            user.force_password_reset = True
            user.active_session_token = None

        # Check unique username (excluding self)
        existing = User.query.filter_by(username=user.username).first()
        if existing and existing.id != user.id:
            flash('Username already taken.', 'error')
            return render_template('users/edit.html', user=user, groups=groups)

        db.session.commit()
        flash('User updated successfully.', 'success')
        return redirect(url_for('users.index'))

    return render_template('users/edit.html', user=user, groups=groups)


@users_bp.route('/<int:user_id>/toggle', methods=['POST'])
@login_required
@require_permission('manage_users')
def toggle(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        return jsonify({'error': 'Cannot deactivate your own account.'}), 400
    user.is_active = not user.is_active
    db.session.commit()
    return jsonify({'success': True, 'is_active': user.is_active})


@users_bp.route('/<int:user_id>/delete', methods=['POST'])
@login_required
@require_permission('manage_users')
def delete(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash('Cannot delete your own account.', 'error')
        return redirect(url_for('users.index'))
    if user.username == 'SuperAdmin':
        flash('Cannot delete SuperAdmin user.', 'error')
        return redirect(url_for('users.index'))
    db.session.delete(user)
    db.session.commit()
    flash(f'User "{user.username}" deleted.', 'success')
    return redirect(url_for('users.index'))

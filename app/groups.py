

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import Group, Permission
from app import db
from functools import wraps

groups_bp = Blueprint('groups', __name__, url_prefix='/groups')


def require_permission(perm):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not current_user.has_permission(perm):
                flash('Access denied. You do not have permission for this action.', 'error')
                return redirect(url_for('dashboard.index'))
            return f(*args, **kwargs)
        return decorated
    return decorator


@groups_bp.route('/')
@login_required
@require_permission('view_groups')
def index():
    groups = Group.query.order_by(Group.created_at.desc()).all()
    return render_template('groups/index.html', groups=groups)


@groups_bp.route('/create', methods=['GET', 'POST'])
@login_required
@require_permission('manage_groups')
def create():
    permissions = Permission.query.order_by(Permission.module, Permission.display_name).all()

    # Group permissions by module
    modules = {}
    for p in permissions:
        modules.setdefault(p.module, []).append(p)

    if request.method == 'POST':
        name        = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        perm_ids    = request.form.getlist('permissions')

        if not name:
            flash('Group name is required.', 'error')
            return render_template('groups/create.html', modules=modules)

        if Group.query.filter_by(name=name).first():
            flash(f'Group "{name}" already exists.', 'error')
            return render_template('groups/create.html', modules=modules)

        group = Group(name=name, description=description)
        selected_perms = Permission.query.filter(Permission.id.in_(perm_ids)).all()
        group.permissions = selected_perms

        db.session.add(group)
        db.session.commit()
        flash(f'Group "{name}" created successfully.', 'success')
        return redirect(url_for('groups.index'))

    return render_template('groups/create.html', modules=modules)


@groups_bp.route('/<int:group_id>/edit', methods=['GET', 'POST'])
@login_required
@require_permission('manage_groups')
def edit(group_id):
    group = Group.query.get_or_404(group_id)
    permissions = Permission.query.order_by(Permission.module, Permission.display_name).all()

    modules = {}
    for p in permissions:
        modules.setdefault(p.module, []).append(p)

    group_perm_ids = [p.id for p in group.permissions]

    if request.method == 'POST':
        name        = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        perm_ids    = request.form.getlist('permissions')

        if not name:
            flash('Group name is required.', 'error')
            return render_template('groups/edit.html', group=group, modules=modules, group_perm_ids=group_perm_ids)

        existing = Group.query.filter_by(name=name).first()
        if existing and existing.id != group_id:
            flash(f'Group "{name}" already exists.', 'error')
            return render_template('groups/edit.html', group=group, modules=modules, group_perm_ids=group_perm_ids)

        group.name        = name
        group.description = description
        group.permissions = Permission.query.filter(Permission.id.in_(perm_ids)).all()

        db.session.commit()
        flash(f'Group "{name}" updated successfully.', 'success')
        return redirect(url_for('groups.index'))

    return render_template('groups/edit.html', group=group, modules=modules, group_perm_ids=group_perm_ids)


@groups_bp.route('/<int:group_id>/toggle', methods=['POST'])
@login_required
@require_permission('manage_groups')
def toggle(group_id):
    group = Group.query.get_or_404(group_id)
    if group.name == 'SuperAdmin':
        return jsonify({'error': 'Cannot deactivate SuperAdmin group.'}), 400
    group.is_active = not group.is_active
    db.session.commit()
    status = 'activated' if group.is_active else 'deactivated'
    return jsonify({'success': True, 'status': status, 'is_active': group.is_active})


@groups_bp.route('/<int:group_id>/delete', methods=['POST'])
@login_required
@require_permission('manage_groups')
def delete(group_id):
    group = Group.query.get_or_404(group_id)
    if group.name == 'SuperAdmin':
        flash('Cannot delete the SuperAdmin group.', 'error')
        return redirect(url_for('groups.index'))
    if group.users:
        flash(f'Cannot delete "{group.name}" — it has {len(group.users)} assigned user(s). Reassign users first.', 'error')
        return redirect(url_for('groups.index'))
    db.session.delete(group)
    db.session.commit()
    flash(f'Group "{group.name}" deleted.', 'success')
    return redirect(url_for('groups.index'))
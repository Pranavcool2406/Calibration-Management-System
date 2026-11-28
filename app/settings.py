from datetime import datetime
from functools import wraps
from pathlib import Path
import re

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from openpyxl import load_workbook

from app import db
from app.models import AppSetting, WorkInstruction


settings_bp = Blueprint('settings', __name__, url_prefix='/settings')

ROOT_DIR = Path(__file__).resolve().parent.parent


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


def _clean(text):
    return re.sub(r'\s+', ' ', str(text or '').strip())


def _infer_instrument_type(document_name):
    text = _clean(document_name)
    text = re.sub(r'^(Calib\.?|Calibration)\s+(Procedure|Method)\s+(For|of)\s+', '', text, flags=re.I)
    text = re.sub(r'^Work\s+Instruction\s+for\s+', '', text, flags=re.I)
    text = re.sub(r'\s+by\s+.+$', '', text, flags=re.I)
    return text[:200] or 'General'


def import_work_instructions(file_stream):
    wb = load_workbook(file_stream, data_only=True)
    ws = wb[wb.sheetnames[0]]
    imported = 0
    for row in ws.iter_rows(values_only=True):
        values = [_clean(value) for value in row]
        doc_index = next((index for index, value in enumerate(values) if value.startswith('GCPL/WI')), None)
        if doc_index is None:
            continue
        doc_no = values[doc_index]
        document_name = values[doc_index - 1] if doc_index > 0 else ''
        instrument_type = _infer_instrument_type(document_name)
        existing = WorkInstruction.query.filter_by(doc_no=doc_no).first()
        if not existing:
            existing = WorkInstruction(doc_no=doc_no)
            db.session.add(existing)
        existing.document_name = document_name
        existing.instrument_type = instrument_type
        existing.is_active = True
        imported += 1
    db.session.commit()
    return imported


def find_root_work_instruction_excel():
    patterns = ('*Doc*WI*.xlsx', '*WI*.xlsx', '*Doc*List*.xlsx', '*Instruction*.xlsx')
    for pattern in patterns:
        for path in ROOT_DIR.glob(pattern):
            if not path.name.startswith('~$'):
                return path
    return None


def auto_import_work_instructions_if_empty():
    if WorkInstruction.query.first():
        return 0, None
    path = find_root_work_instruction_excel()
    if not path:
        return 0, None
    with path.open('rb') as file_stream:
        return import_work_instructions(file_stream), path.name


@settings_bp.route('/', methods=['GET', 'POST'])
@login_required
@require_permission('manage_settings')
def index():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'numbering':
            for key in ('non_nabl_prefix', 'non_nabl_next_number', 'unit_options', 'cc_number'):
                AppSetting.set_value(key, request.form.get(key, '').strip())
            db.session.commit()
            flash('Non-NABL and unit settings saved.', 'success')
        elif action == 'work_instructions':
            upload = request.files.get('work_instruction_file')
            if not upload or not upload.filename.lower().endswith('.xlsx'):
                flash('Select a valid .xlsx internal document list.', 'error')
            else:
                try:
                    count = import_work_instructions(upload)
                    flash(f'Imported {count} Work Instruction document numbers.', 'success')
                except Exception as exc:
                    db.session.rollback()
                    flash(f'Work Instruction import failed: {exc}', 'error')
        elif action == 'work_instruction_add':
            doc_no = request.form.get('doc_no', '').strip()
            instrument_type = request.form.get('instrument_type', '').strip() or 'General'
            document_name = request.form.get('document_name', '').strip()
            if not doc_no:
                flash('Work Instruction Doc No. is required.', 'error')
            else:
                existing = WorkInstruction.query.filter_by(doc_no=doc_no).first()
                if existing:
                    flash('This Work Instruction Doc No. already exists. Edit the existing row.', 'error')
                else:
                    db.session.add(WorkInstruction(
                        doc_no=doc_no,
                        instrument_type=instrument_type,
                        document_name=document_name,
                        is_active=True,
                    ))
                    db.session.commit()
                    flash('Work Instruction added.', 'success')
        elif action == 'work_instruction_update':
            item = WorkInstruction.query.get(request.form.get('id'))
            if not item:
                flash('Work Instruction record not found.', 'error')
            else:
                item.doc_no = request.form.get('doc_no', '').strip()
                item.instrument_type = request.form.get('instrument_type', '').strip() or 'General'
                item.document_name = request.form.get('document_name', '').strip()
                item.updated_at = datetime.utcnow()
                db.session.commit()
                flash('Work Instruction updated.', 'success')
        elif action == 'work_instruction_delete':
            item = WorkInstruction.query.get(request.form.get('id'))
            if item:
                item.is_active = False
                item.updated_at = datetime.utcnow()
                db.session.commit()
                flash('Work Instruction removed from active list.', 'success')
        return redirect(url_for('settings.index'))

    auto_count, auto_file = auto_import_work_instructions_if_empty()
    if auto_count:
        flash(f'Auto-imported {auto_count} Work Instruction numbers from {auto_file}.', 'success')

    values = {
        'src_prefix': AppSetting.get_value('src_prefix', ''),
        'src_next_number': AppSetting.get_value('src_next_number', '850'),
        'job_prefix': AppSetting.get_value('job_prefix', ''),
        'job_next_number': AppSetting.get_value('job_next_number', '1'),
        'src_serial_prefix': AppSetting.get_value('src_serial_prefix', AppSetting.get_value('src_prefix', '')),
        'src_starting_number': AppSetting.get_value('src_starting_number', AppSetting.get_value('src_next_number', '850')),
        'nabl_prefix': AppSetting.get_value('nabl_prefix', 'NABL-2026-'),
        'nabl_next_number': AppSetting.get_value('nabl_next_number', '1'),
        'non_nabl_prefix': AppSetting.get_value('non_nabl_prefix', 'NCAL-'),
        'non_nabl_next_number': AppSetting.get_value('non_nabl_next_number', '1'),
        'unit_options': AppSetting.get_value('unit_options', 'Bar,kg/cm2,MPa,psi,Pa,kPa,mmWC'),
        'cc_number': AppSetting.get_value('cc_number', 'CC-3640'),
        'certificate_prefix': AppSetting.get_value('certificate_prefix', 'GCPL/CERT/'),
        'certificate_next_number': AppSetting.get_value('certificate_next_number', '1'),
        'ulr_prefix': AppSetting.get_value('ulr_prefix', 'ULR/'),
        'ulr_next_number': AppSetting.get_value('ulr_next_number', '1'),
    }
    instructions = WorkInstruction.query.filter_by(is_active=True).order_by(
        WorkInstruction.instrument_type,
        WorkInstruction.doc_no,
    ).all()
    return render_template('settings/index.html', settings=values,
                           instructions=instructions,
                           root_wi_file=find_root_work_instruction_excel(),
                           now=datetime.utcnow())

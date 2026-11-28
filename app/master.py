from flask import Blueprint, render_template, request, redirect, url_for, flash, send_from_directory
from flask_login import login_required, current_user
from app import db
from app.models import MasterInstrument
from datetime import datetime
from functools import wraps
import os

from app.xlsx_import import read_xlsx_rows, parse_date, parse_boolean
from app.instrument_master_mapping import (
    load_mapping, mapping_rows, normalize_mapping_name, save_mapping, split_master_names,
)

master_bp = Blueprint('master', __name__, url_prefix='/master')

CUSTOMER_MASTER_HEADERS = ['Customer Name', 'Customer Code', 'Instrument Name', 'Instrument ID', 'Serial Number', 'Manufacturer', 'Model', 'Range', 'Least Count', 'Unit', 'Location', 'Department', 'Calibration Frequency', 'Acceptance Criteria', 'WI Number', 'Remarks']
TRACEABLE_MASTER_HEADERS = ['Sno.', 'Instrument Name', 'ID', 'Traceable Through Cert. No.', 'Calib. Due Date']

MASTER_HEADERS = [
    'Instrument No', 'Instrument Name', 'Make', 'Model', 'Asset Code',
    'Serial No', 'Certificate No', 'Calibrated By', 'Calibration Date',
    'Due Date', 'Discipline', 'Status', 'Measurement Range', 'Resolution',
    'Accuracy', 'Unit', 'Expanded Uncertainty', 'Active', 'Remarks'
]


def _clean_header(value):
    return ' '.join(str(value or '').replace('\n', ' ').split()).strip().lower().rstrip(':')


def _master_header_index(rows):
    known = {
        tuple(_clean_header(item) for item in CUSTOMER_MASTER_HEADERS): CUSTOMER_MASTER_HEADERS,
        tuple(_clean_header(item) for item in TRACEABLE_MASTER_HEADERS): TRACEABLE_MASTER_HEADERS,
        tuple(_clean_header(item) for item in MASTER_HEADERS): MASTER_HEADERS,
    }
    for index, row in enumerate(rows[:80]):
        cleaned = [_clean_header(value) for value in row]
        non_empty = [value for value in cleaned if value]
        if not non_empty:
            continue
        for expected, canonical in known.items():
            if all(item in cleaned for item in expected):
                positions = [cleaned.index(item) for item in expected]
                normalized_row = [row[position] if position < len(row) else '' for position in positions]
                rows[index] = normalized_row
                for following in rows[index + 1:]:
                    following[:] = [following[position] if position < len(following) else '' for position in positions]
                return index, canonical
        if {'instrument name', 'id', 'traceable through cert. no.', 'calib. due date'}.issubset(set(cleaned)):
            positions = []
            for item in TRACEABLE_MASTER_HEADERS:
                key = _clean_header(item)
                if key in cleaned:
                    positions.append(cleaned.index(key))
                elif key == 'sno.' and 'sno' in cleaned:
                    positions.append(cleaned.index('sno'))
                else:
                    positions.append(-1)
            rows[index] = [row[position] if position >= 0 and position < len(row) else '' for position in positions]
            for following in rows[index + 1:]:
                following[:] = [following[position] if position >= 0 and position < len(following) else '' for position in positions]
            return index, TRACEABLE_MASTER_HEADERS
    raise ValueError('Master header row not found. Upload the master sheet with Instrument Name, ID, Certificate No., and Due Date columns.')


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


@master_bp.route('/')
@login_required
@require_permission('view_master_sheet')
def index():
    instruments = MasterInstrument.query.order_by(MasterInstrument.instrument_no).all()
    return render_template('master/index.html', instruments=instruments, now=datetime.utcnow())


@master_bp.route('/instrument-to-master')
@login_required
@require_permission('view_master_sheet')
def instrument_to_master():
    query = request.args.get('q', '').strip()
    rows = mapping_rows()
    if query:
        key = normalize_mapping_name(query)
        rows = [row for row in rows if key in normalize_mapping_name(row.get('instrument_name'))]
    return render_template('master/instrument_to_master.html', rows=rows, query=query,
                           mapping_count=len(mapping_rows()))


@master_bp.route('/instrument-to-master/import', methods=['POST'])
@login_required
@require_permission('edit_master_sheet')
def import_instrument_to_master():
    upload = request.files.get('mapping_file')
    if not upload or not upload.filename.lower().endswith('.xlsx'):
        flash('Select a valid Calibration_Master_Export.xlsx file.', 'error')
        return redirect(url_for('master.instrument_to_master'))
    try:
        rows = read_xlsx_rows(upload.stream, sheet_name='Calibration Data')
        header_index = next(
            (index for index, row in enumerate(rows[:80])
             if {'instrument name', 'master used for calibration'}.issubset(
                 {_clean_header(value) for value in row}
             )),
            None,
        )
        if header_index is None:
            raise ValueError('Calibration Data must contain Instrument Name and Master Used for Calibration columns.')
        headers = [_clean_header(value) for value in rows[header_index]]
        instrument_index = headers.index('instrument name')
        master_index = headers.index('master used for calibration')
        master_id_index = headers.index('master id') if 'master id' in headers else None
        mapping = {}
        for row in rows[header_index + 1:]:
            instrument_name = ' '.join(str(row[instrument_index] if instrument_index < len(row) else '').split()).strip()
            master_value = row[master_index] if master_index < len(row) else ''
            expected_count = None
            if master_id_index is not None:
                expected_count = len(split_master_names(row[master_id_index] if master_id_index < len(row) else ''))
            master_names = split_master_names(master_value, expected_count=expected_count)
            if not instrument_name or not master_names:
                continue
            key = normalize_mapping_name(instrument_name)
            entry = mapping.setdefault(key, {'instrument_name': instrument_name, 'master_names': []})
            for master_name in master_names:
                if normalize_mapping_name(master_name) not in {
                    normalize_mapping_name(existing) for existing in entry['master_names']
                }:
                    entry['master_names'].append(master_name)
        if not mapping:
            raise ValueError('No instrument-to-master mappings were found in Calibration Data.')
        save_mapping(mapping)
        flash(f'Instrument-to-master mapping refreshed: {len(mapping)} instruments.', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('master.instrument_to_master'))


@master_bp.route('/create', methods=['GET', 'POST'])
@login_required
@require_permission('edit_master_sheet')
def create():
    if request.method == 'POST':
        instrument = MasterInstrument(
            instrument_no=request.form.get('instrument_no'),
            instrument_name=request.form.get('instrument_name'),
            make=request.form.get('make'),
            model=request.form.get('model'),
            asset_code=request.form.get('asset_code'),
            certificate_no=request.form.get('certificate_no'),
            calibrated_by=request.form.get('calibrated_by'),
            remarks=request.form.get('remarks'),
            discipline=request.form.get('discipline'),
            serial_no=request.form.get('serial_no'),
            status=request.form.get('status', 'NABL'),
            suggested_due_date=datetime.strptime(request.form.get('suggested_due_date'), '%Y-%m-%d') if request.form.get('suggested_due_date') else None,
            calibration_date=datetime.strptime(request.form.get('calibration_date'), '%Y-%m-%d') if request.form.get('calibration_date') else None,
            measurement_range=request.form.get('measurement_range'),
            resolution=request.form.get('resolution'),
            accuracy=request.form.get('accuracy'),
            unit=request.form.get('unit'),
            expanded_uncertainty=float(request.form.get('expanded_uncertainty')) if request.form.get('expanded_uncertainty') else None,
            is_active=request.form.get('is_active') == 'on',
        )
        db.session.add(instrument)
        db.session.commit()
        flash('Master instrument added.', 'success')
        return redirect(url_for('master.index'))
    return render_template('master/form.html', instrument=None)


@master_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@require_permission('edit_master_sheet')
def edit(id):
    instrument = MasterInstrument.query.get_or_404(id)
    if request.method == 'POST':
        instrument.instrument_no = request.form.get('instrument_no')
        instrument.instrument_name = request.form.get('instrument_name')
        instrument.make = request.form.get('make')
        instrument.model = request.form.get('model')
        instrument.asset_code = request.form.get('asset_code')
        instrument.certificate_no = request.form.get('certificate_no')
        instrument.calibrated_by = request.form.get('calibrated_by')
        instrument.remarks = request.form.get('remarks')
        instrument.discipline = request.form.get('discipline')
        instrument.serial_no = request.form.get('serial_no')
        instrument.status = request.form.get('status')
        instrument.measurement_range = request.form.get('measurement_range')
        instrument.resolution = request.form.get('resolution')
        instrument.accuracy = request.form.get('accuracy')
        instrument.unit = request.form.get('unit')
        instrument.expanded_uncertainty = float(request.form.get('expanded_uncertainty')) if request.form.get('expanded_uncertainty') else None
        instrument.calibration_date = datetime.strptime(request.form.get('calibration_date'), '%Y-%m-%d') if request.form.get('calibration_date') else None
        instrument.suggested_due_date = datetime.strptime(request.form.get('suggested_due_date'), '%Y-%m-%d') if request.form.get('suggested_due_date') else None
        instrument.is_active = request.form.get('is_active') == 'on'
        if request.form.get('suggested_due_date'):
            instrument.suggested_due_date = datetime.strptime(request.form.get('suggested_due_date'), '%Y-%m-%d')
        db.session.commit()
        flash('Master instrument updated.', 'success')
        return redirect(url_for('master.index'))
    return render_template('master/form.html', instrument=instrument)


@master_bp.route('/bulk-upload', methods=['GET', 'POST'])
@login_required
@require_permission('edit_master_sheet')
def bulk_upload():
    if request.method == 'POST':
        upload = request.files.get('master_file')
        if not upload or not upload.filename.lower().endswith('.xlsx'):
            flash('Select a valid .xlsx master upload file.', 'error')
            return redirect(url_for('master.bulk_upload'))
        try:
            rows = read_xlsx_rows(upload.stream)
            header_index, upload_headers = _master_header_index(rows)
            parsed, errors = [], []
            for row_number, row in enumerate(rows[header_index + 1:], start=header_index + 2):
                row += [''] * (len(upload_headers) - len(row))
                values = dict(zip(upload_headers, row[:len(upload_headers)]))
                if not any(str(value).strip() for value in values.values()):
                    continue
                if str(values['Remarks']).strip() == 'Delete this example row before upload':
                    continue
                try:
                    if upload_headers == CUSTOMER_MASTER_HEADERS:
                        required = ['Instrument Name', 'Instrument ID', 'Serial Number']
                    elif upload_headers == TRACEABLE_MASTER_HEADERS:
                        required = ['Instrument Name', 'ID']
                    else:
                        required = ['Instrument No', 'Instrument Name', 'Asset Code', 'Certificate No', 'Discipline', 'Due Date']
                    missing = [field for field in required if not str(values.get(field, '')).strip()]
                    if missing:
                        raise ValueError('Missing required fields: ' + ', '.join(missing))
                    uncertainty = values.get('Expanded Uncertainty', '')
                    if upload_headers == CUSTOMER_MASTER_HEADERS:
                        parsed.append({
                            'instrument_no': str(values['Instrument ID']).strip(),
                            'instrument_name': str(values['Instrument Name']).strip(),
                            'make': str(values['Manufacturer']).strip(),
                            'model': str(values['Model']).strip(),
                            'asset_code': str(values['Instrument ID']).strip(),
                            'serial_no': str(values['Serial Number']).strip(),
                            'certificate_no': '',
                            'calibrated_by': '',
                            'calibration_date': None,
                            'suggested_due_date': None,
                            'discipline': 'General',
                            'status': 'NABL',
                            'measurement_range': str(values['Range']).strip(),
                            'resolution': str(values['Least Count']).strip(),
                            'accuracy': str(values['Acceptance Criteria']).strip(),
                            'unit': str(values['Unit']).strip(),
                            'expanded_uncertainty': None,
                            'is_active': True,
                            'remarks': str(values['Remarks']).strip(),
                            'customer_name': str(values['Customer Name']).strip(),
                            'customer_code': str(values['Customer Code']).strip(),
                            'location': str(values['Location']).strip(),
                            'department': str(values['Department']).strip(),
                            'calibration_frequency': str(values['Calibration Frequency']).strip(),
                            'acceptance_criteria': str(values['Acceptance Criteria']).strip(),
                            'wi_number': str(values['WI Number']).strip(),
                        })
                        continue
                    if upload_headers == TRACEABLE_MASTER_HEADERS:
                        parsed.append({
                            'instrument_no': str(values['ID']).strip(),
                            'instrument_name': str(values['Instrument Name']).strip(),
                            'make': '',
                            'model': '',
                            'asset_code': str(values['ID']).strip(),
                            'serial_no': '',
                            'certificate_no': str(values['Traceable Through Cert. No.']).strip(),
                            'calibrated_by': '',
                            'calibration_date': None,
                            'suggested_due_date': parse_date(values['Calib. Due Date'], 'Calib. Due Date') if str(values['Calib. Due Date']).strip() else None,
                            'discipline': 'General',
                            'status': 'NABL',
                            'measurement_range': '',
                            'resolution': '',
                            'accuracy': '',
                            'unit': '',
                            'expanded_uncertainty': None,
                            'is_active': True,
                            'remarks': '',
                        })
                        continue
                    parsed.append({
                        'instrument_no': str(values['Instrument No']).strip(),
                        'instrument_name': str(values['Instrument Name']).strip(),
                        'make': str(values['Make']).strip(), 'model': str(values['Model']).strip(),
                        'asset_code': str(values['Asset Code']).strip(),
                        'serial_no': str(values['Serial No']).strip(),
                        'certificate_no': str(values['Certificate No']).strip(),
                        'calibrated_by': str(values['Calibrated By']).strip(),
                        'calibration_date': parse_date(values['Calibration Date'], 'Calibration Date'),
                        'suggested_due_date': parse_date(values['Due Date'], 'Due Date'),
                        'discipline': str(values['Discipline']).strip(),
                        'status': str(values['Status']).strip() or 'NABL',
                        'measurement_range': str(values['Measurement Range']).strip(),
                        'resolution': str(values['Resolution']).strip(),
                        'accuracy': str(values['Accuracy']).strip(), 'unit': str(values['Unit']).strip(),
                        'expanded_uncertainty': float(uncertainty) if str(uncertainty).strip() else None,
                        'is_active': parse_boolean(values['Active']),
                        'remarks': str(values['Remarks']).strip(),
                    })
                except (ValueError, TypeError) as exc:
                    errors.append(f'Row {row_number}: {exc}')
            if errors:
                raise ValueError(' | '.join(errors[:12]))
            if not parsed:
                raise ValueError('No master instrument rows were found. Delete the example row and add your data.')
            duplicate_numbers = {item['instrument_no'] for item in parsed if sum(1 for row in parsed if row['instrument_no'] == item['instrument_no']) > 1}
            if duplicate_numbers:
                raise ValueError('Duplicate Instrument No in upload: ' + ', '.join(sorted(duplicate_numbers)))
            created = updated = 0
            for values in parsed:
                instrument = MasterInstrument.query.filter_by(instrument_no=values['instrument_no']).first()
                if instrument:
                    updated += 1
                else:
                    instrument = MasterInstrument(instrument_no=values['instrument_no'])
                    db.session.add(instrument)
                    created += 1
                for field, value in values.items():
                    setattr(instrument, field, value)
            db.session.commit()
            flash(f'Master upload complete: {created} created, {updated} updated.', 'success')
            return redirect(url_for('master.index'))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
    return render_template('master/bulk_upload.html')


@master_bp.route('/bulk-template')
@login_required
@require_permission('edit_master_sheet')
def bulk_template():
    from io import BytesIO
    from flask import send_file
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = 'Master Upload'
    ws.append(CUSTOMER_MASTER_HEADERS)
    ws.append(['Example Customer', 'CUST-001', 'Digital Indicator', 'DI-001', 'SN-001', 'Example Make', 'DI-100', '0 to 100', '0.1', 'Unit', 'Lab', 'QA', '12 Months', '+/- 0.5', 'GCPL/WI/005M011', 'Delete this example row before upload'])
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name='Master_Instrument_Bulk_Upload.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@master_bp.route('/<int:id>/delete', methods=['POST'])
@login_required
@require_permission('edit_master_sheet')
def delete(id):
    instrument = MasterInstrument.query.get_or_404(id)
    db.session.delete(instrument)
    db.session.commit()
    flash('Instrument deleted.', 'success')
    return redirect(url_for('master.index'))

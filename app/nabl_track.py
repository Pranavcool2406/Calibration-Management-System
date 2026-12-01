import re
from datetime import date, datetime
from pathlib import Path

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from openpyxl import load_workbook
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app import db
from app.models import AppSetting, Instrument, NablTrack, User


nabl_track_bp = Blueprint('nabl_track', __name__, url_prefix='/nabl-track')
ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_WORKBOOK = ROOT_DIR / 'NABL FORMAT FOR SOFTWARE ONLY.xlsx'
BULK_RANGE_MAX = 1000


def nabl_number_for(src_no, job_no):
    """Match the supplied NABL sheet formula: SRC No. + Job."""
    src = str(src_no or '').strip()
    job = str(job_no or '').strip().upper()
    return f'{src}{job}' if src and job else ''


def _normalise_header(value):
    return re.sub(r'[^a-z0-9]+', '', str(value or '').strip().lower())


def _as_datetime(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    text = str(value or '').strip()
    for fmt in ('%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y', '%Y-%m-%d', '%m/%d/%Y'):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _find_sheet_headers(workbook):
    required = {'month'}
    for sheet in workbook.worksheets:
        for row_number, row in enumerate(sheet.iter_rows(min_row=1, max_row=12, values_only=True), start=1):
            headers = {_normalise_header(value): index for index, value in enumerate(row)}
            has_company = 'company' in headers or 'companyname' in headers
            has_person = 'person' in headers or 'personname' in headers
            if required.issubset(headers) and has_company and has_person and ({'nablno', 'nonnablno'} & set(headers)):
                return sheet, row_number, headers
    raise ValueError('Could not find SRC No and NABL NO columns in the workbook.')


def import_nabl_sheet(file_object, filename='NABL FORMAT FOR SOFTWARE ONLY.xlsx'):
    """Import the NABL register without changing the supplied workbook."""
    workbook = load_workbook(file_object, data_only=True, read_only=True)
    sheet, header_row, headers = _find_sheet_headers(workbook)
    field_names = {
        'month': 'month', 'company': 'company', 'companyname': 'company',
        'person': 'person', 'personname': 'person', 'location': 'location',
        'workdoneby': 'work_done_by', 'srcno': 'src_no', 'job': 'job_no',
        'srno': 'sr_no', 'nablno': 'nabl_no', 'ulrno': 'ulr_no',
        'ulrnumber': 'ulr_no', 'srcdate': 'src_date',
        'nablissuedate': 'nabl_issue_date', 'nonnablcertno': 'non_nabl_cert_no',
        'nonnablno': 'non_nabl_cert_no', 'status': 'status',
    }
    imported = 0
    for row in sheet.iter_rows(min_row=header_row + 1, values_only=True):
        values = {field_names[key]: row[index] for key, index in headers.items() if key in field_names and index < len(row)}
        raw_nabl_no = str(values.get('nabl_no') or '').strip().upper()
        non_nabl_no = str(values.get('non_nabl_cert_no') or '').strip()
        src_no = str(values.get('src_no') or '').strip()
        job_no = str(values.get('job_no') or '').strip().upper()
        if raw_nabl_no:
            suffix_match = re.match(r'^(.*?)([A-Z])$', raw_nabl_no)
            if suffix_match and not src_no:
                src_no, job_no = suffix_match.group(1), suffix_match.group(2)
        if not src_no and not job_no and not non_nabl_no:
            continue
        nabl_no = raw_nabl_no or nabl_number_for(src_no, job_no) or f'NONNABL-{non_nabl_no}'
        if not nabl_no:
            continue
        record = NablTrack.query.filter_by(nabl_no=nabl_no).first()
        if not record:
            record = NablTrack(nabl_no=nabl_no, src_no=src_no, job_no=job_no)
            db.session.add(record)
        record.month = str(values.get('month') or '').strip() or record.month
        record.company = str(values.get('company') or '').strip() or record.company
        record.person = str(values.get('person') or '').strip() or record.person
        record.work_done_by = str(values.get('work_done_by') or '').strip() or record.work_done_by
        record.src_no = src_no or record.src_no
        record.job_no = job_no or record.job_no
        record.ulr_no = str(values.get('ulr_no') or '').strip() or record.ulr_no
        record.non_nabl_cert_no = str(values.get('non_nabl_cert_no') or '').strip() or record.non_nabl_cert_no
        record.src_date = _as_datetime(values.get('src_date')) or record.src_date
        record.nabl_issue_date = _as_datetime(values.get('nabl_issue_date')) or record.nabl_issue_date
        try:
            record.sr_no = int(str(values.get('sr_no') or '').strip()) if str(values.get('sr_no') or '').strip() else record.sr_no
        except ValueError:
            raise ValueError(f'SRNO must be numeric for {nabl_no}.')
        record.location = str(values.get('location') or '').strip() or record.location
        record.status = str(values.get('status') or '').strip().upper() or record.status or 'AVAILABLE'
        record.source_filename = filename
        imported += 1
    db.session.commit()
    return imported


def ensure_nabl_track_entry(instrument, user_id=None):
    """Keep a newly-created NABL SRC visible in the separate register."""
    nabl_no = nabl_number_for(instrument.src_no, instrument.job_no)
    if not nabl_no:
        return None
    record = NablTrack.query.filter_by(nabl_no=nabl_no).first()
    if not record:
        record = NablTrack(nabl_no=nabl_no, src_no=instrument.src_no or '', job_no=instrument.job_no or '')
        db.session.add(record)
    record.company = record.company or instrument.customer_name
    record.src_no = instrument.src_no or record.src_no
    record.job_no = instrument.job_no or record.job_no
    record.src_date = record.src_date or instrument.src_date
    record.status = record.status or 'AVAILABLE'
    if record.instrument_id is None and record.status in {'ALLOCATED', 'RESERVED'}:
        record.status = 'RESERVED'
    record.last_modified_by = user_id or record.last_modified_by
    record.instrument_id = instrument.id
    record.created_by = record.created_by or user_id
    return record


def allocated_nabl_for_user(company_name, user, expected_nabl_no=None):
    names = {str(value or '').strip().casefold() for value in (user.full_name, user.username)}
    used_tracking_numbers = {
        str(value or '').strip().casefold()
        for (value,) in Instrument.query.with_entities(Instrument.nabl_tracking_no).filter(
            Instrument.nabl_tracking_no.isnot(None)
        ).all()
    }
    query = NablTrack.query.filter(
        NablTrack.status.in_(['AVAILABLE', 'ALLOCATED', 'RESERVED']),
        NablTrack.nabl_no.notlike('NONNABL-%'),
        # A record may retain AVAILABLE status after it has been linked to
        # an SRC. The instrument link is the authoritative consumed marker.
        NablTrack.instrument_id.is_(None),
        NablTrack.used_at.is_(None),
    )
    candidates = query.with_for_update().order_by(NablTrack.sr_no.asc().nullslast(), NablTrack.id.asc()).all()
    for record in candidates:
        if expected_nabl_no and str(record.nabl_no or '').strip().casefold() != str(expected_nabl_no).strip().casefold():
            continue
        if str(record.nabl_no or '').strip().casefold() in used_tracking_numbers:
            continue
        if record.company and company_name and record.company.strip().casefold() != company_name.strip().casefold():
            continue
        if record.allocated_to == user.id or (record.person or '').strip().casefold() in names:
            if record.status == 'AVAILABLE' and record.person:
                record.status = 'ALLOCATED'
            return record
    return None


def _can_view():
    return current_user.is_superadmin or current_user.has_permission('view_src_inward')


def _series_settings():
    return {
        'certificate_prefix': AppSetting.get_value('certificate_prefix', 'GCPL/CERT/'),
        'certificate_next_number': AppSetting.get_value('certificate_next_number', '1'),
        'ulr_prefix': AppSetting.get_value('ulr_prefix', 'ULR/'),
        'ulr_next_number': AppSetting.get_value('ulr_next_number', '1'),
    }


def _is_admin():
    return current_user.is_superadmin or current_user.has_permission('manage_settings')


def _number_type(record):
    return 'NON-NABL' if (record.non_nabl_cert_no or '').strip() and str(record.nabl_no or '').startswith('NONNABL-') else 'NABL'


def _parse_form_date(value):
    return _as_datetime(value) if value else None


def _range_values(start, end, kind):
    """Generate one validated inclusive range for the bulk allocator."""
    start = str(start or '').strip().upper()
    end = str(end or '').strip().upper()
    if not start and not end:
        return []
    if not start or not end:
        raise ValueError(f'{kind} range requires both start and end values.')

    if kind == 'NABL':
        start_match = re.fullmatch(r'(\d+)([A-Z])', start)
        end_match = re.fullmatch(r'(\d+)([A-Z])', end)
        if not start_match or not end_match or len(start_match.group(2)) != 1 or len(end_match.group(2)) != 1:
            raise ValueError('NABL range must use the format 2511A to 2516F.')
        start_number, end_number = int(start_match.group(1)), int(end_match.group(1))
        start_suffix, end_suffix = ord(start_match.group(2)), ord(end_match.group(2))
        start_key = (start_number, start_suffix)
        end_key = (end_number, end_suffix)
        if start_key > end_key:
            raise ValueError('NABL range start must be less than or equal to the end.')
        total = (end_number - start_number) * 26 + end_suffix - start_suffix + 1
        if total > BULK_RANGE_MAX:
            raise ValueError(f'NABL range cannot exceed {BULK_RANGE_MAX} numbers.')
        return [f'{number}{chr(suffix)}'
                for number in range(start_number, end_number + 1)
                for suffix in range(65, 91)
                if (number, suffix) >= start_key and (number, suffix) <= end_key]

    if kind == 'NON-NABL':
        if not re.fullmatch(r'\d+', start) or not re.fullmatch(r'\d+', end):
            raise ValueError('NON-NABL range must contain numeric values only.')
        start_number, end_number = int(start), int(end)
        if start_number > end_number:
            raise ValueError('NON-NABL range start must be less than or equal to the end.')
        total = end_number - start_number + 1
        if total > BULK_RANGE_MAX:
            raise ValueError(f'NON-NABL range cannot exceed {BULK_RANGE_MAX} numbers.')
        width = max(len(start), len(end))
        return [str(number).zfill(width) for number in range(start_number, end_number + 1)]

    if kind == 'ULR':
        start_match = re.fullmatch(r'(.*?)(\d+)([A-Z])', start)
        end_match = re.fullmatch(r'(.*?)(\d+)([A-Z])', end)
        if not start_match or not end_match:
            raise ValueError('ULR range must have a fixed prefix, numeric portion, and suffix.')
        if (start_match.group(1), start_match.group(3)) != (end_match.group(1), end_match.group(3)):
            raise ValueError('ULR range prefix and suffix must remain unchanged.')
        start_digits, end_digits = start_match.group(2), end_match.group(2)
        if len(start_digits) != len(end_digits):
            raise ValueError('ULR range numeric portions must have the same width.')
        start_number, end_number = int(start_digits), int(end_digits)
        if start_number > end_number:
            raise ValueError('ULR range start must be less than or equal to the end.')
        total = end_number - start_number + 1
        if total > BULK_RANGE_MAX:
            raise ValueError(f'ULR range cannot exceed {BULK_RANGE_MAX} numbers.')
        prefix, suffix = start_match.group(1), start_match.group(3)
        return [f'{prefix}{number:0{len(start_digits)}d}{suffix}' for number in range(start_number, end_number + 1)]

    raise ValueError('Unsupported bulk range type.')


@nabl_track_bp.route('/')
@login_required
def index():
    if not _can_view():
        flash('You do not have permission to view NABL Track.', 'error')
        return redirect(url_for('dashboard.index'))
    imported = 0
    if not NablTrack.query.first() and DEFAULT_WORKBOOK.exists():
        try:
            with DEFAULT_WORKBOOK.open('rb') as workbook_file:
                imported = import_nabl_sheet(workbook_file, DEFAULT_WORKBOOK.name)
        except Exception as exc:
            db.session.rollback()
            flash(f'NABL workbook import could not be completed: {exc}', 'error')
    query = NablTrack.query
    search = request.args.get('q', '').strip()
    if search:
        term = f'%{search}%'
        query = query.filter(
            or_(NablTrack.nabl_no.ilike(term), NablTrack.src_no.ilike(term),
                NablTrack.job_no.ilike(term), NablTrack.company.ilike(term),
                NablTrack.ulr_no.ilike(term))
        )
    records = query.order_by(NablTrack.src_no.desc(), NablTrack.job_no.asc(), NablTrack.id.asc()).all()
    return render_template(
        'nabl_track/index.html',
        records=records,
        search=search,
        imported=imported,
        workbook_name=DEFAULT_WORKBOOK.name,
        numbering_rule='NABL No. = SRC No. + Job No.',
        series=_series_settings(),
    )


@nabl_track_bp.route('/sheet')
@login_required
def sheet():
    if not _can_view():
        flash('You do not have permission to view NABL Sheet.', 'error')
        return redirect(url_for('dashboard.index'))
    query = NablTrack.query
    search = request.args.get('q', '').strip()
    status = request.args.get('status', '').strip().upper()
    company = request.args.get('company', '').strip()
    month = request.args.get('month', '').strip()
    if search:
        term = f'%{search}%'
        query = query.filter(or_(NablTrack.company.ilike(term), NablTrack.person.ilike(term), NablTrack.nabl_no.ilike(term), NablTrack.ulr_no.ilike(term), NablTrack.non_nabl_cert_no.ilike(term)))
    if status:
        query = query.filter(NablTrack.status == status)
    if company:
        query = query.filter(NablTrack.company == company)
    if month:
        query = query.filter(NablTrack.month == month)
    records = query.order_by(NablTrack.nabl_issue_date.desc().nullslast(), NablTrack.id.asc()).all()
    edit_record = NablTrack.query.get(request.args.get('edit', type=int)) if request.args.get('edit') else None
    users = User.query.filter_by(is_active=True).order_by(User.full_name.asc(), User.username.asc()).all()
    companies = sorted({record.company for record in NablTrack.query if record.company})
    months = sorted({record.month for record in NablTrack.query if record.month})
    return render_template('nabl_track/sheet.html', records=records, users=users, companies=companies,
                           months=months, search=search, status=status, company=company,
                           month=month, edit_record=edit_record)


@nabl_track_bp.route('/sheet/save', methods=['POST'])
@login_required
def save_sheet_record():
    if not _is_admin():
        flash('Only authorized administrators can edit the NABL Sheet.', 'error')
        return redirect(url_for('nabl_track.sheet'))
    record_id = request.form.get('id', type=int)
    record = NablTrack.query.get(record_id) if record_id else NablTrack()
    if record_id and not record:
        flash('NABL Sheet record was not found.', 'error')
        return redirect(url_for('nabl_track.sheet'))
    if record and record.status == 'USED':
        flash('Used NABL records cannot be reassigned or edited.', 'error')
        return redirect(url_for('nabl_track.sheet'))
    nabl_no = (request.form.get('nabl_no') or '').strip().upper()
    non_nabl_no = (request.form.get('non_nabl_cert_no') or '').strip()
    if not nabl_no and not non_nabl_no:
        flash('Enter a NABL NO or NON NABL NO.', 'error')
        return redirect(url_for('nabl_track.sheet'))
    if not nabl_no:
        nabl_no = f'NONNABL-{non_nabl_no}'
    duplicate = NablTrack.query.filter(NablTrack.nabl_no == nabl_no, NablTrack.id != (record.id if record else None)).first()
    if duplicate:
        flash(f'Number {nabl_no} is already present in the sheet.', 'error')
        return redirect(url_for('nabl_track.sheet'))
    if non_nabl_no:
        duplicate = NablTrack.query.filter(NablTrack.non_nabl_cert_no == non_nabl_no, NablTrack.id != (record.id if record else None)).first()
        if duplicate:
            flash(f'NON NABL NO {non_nabl_no} is already present in the sheet.', 'error')
            return redirect(url_for('nabl_track.sheet'))
    if request.form.get('ulr_no'):
        duplicate = NablTrack.query.filter(NablTrack.ulr_no == request.form.get('ulr_no').strip(), NablTrack.id != (record.id if record else None)).first()
        if duplicate:
            flash(f'ULR Number {request.form.get("ulr_no").strip()} is already present in the sheet.', 'error')
            return redirect(url_for('nabl_track.sheet'))
    record.month = (request.form.get('month') or '').strip()
    record.company = (request.form.get('company') or '').strip()
    record.person = (request.form.get('person') or '').strip()
    record.location = (request.form.get('location') or '').strip()
    record.nabl_no = nabl_no
    record.non_nabl_cert_no = non_nabl_no
    record.ulr_no = (request.form.get('ulr_no') or '').strip()
    record.src_no = (request.form.get('src_no') or '').strip()
    record.job_no = (request.form.get('job_no') or '').strip().upper()
    if not record.src_no and nabl_no and not nabl_no.startswith('NONNABL-'):
        match = re.match(r'^(.*?)([A-Z])$', nabl_no)
        record.src_no = match.group(1) if match else nabl_no
        record.job_no = match.group(2) if match else record.job_no
    try:
        record.sr_no = int(request.form.get('sr_no')) if request.form.get('sr_no') else None
    except ValueError:
        flash('SRNO must be numeric.', 'error')
        return redirect(url_for('nabl_track.sheet'))
    record.nabl_issue_date = _parse_form_date(request.form.get('nabl_issue_date'))
    record.src_date = _parse_form_date(request.form.get('src_date'))
    record.status = (request.form.get('status') or record.status or 'AVAILABLE').upper()
    record.last_modified_by = current_user.id
    if not record.id:
        record.created_by = current_user.id
        db.session.add(record)
    db.session.commit()
    flash('NABL Sheet record saved.', 'success')
    return redirect(url_for('nabl_track.sheet'))


def _bulk_range_create(company, person, location, user, form):
    if form.get('range_preview_ready') != '1':
        flash('Generate and review the range preview before saving.', 'error')
        return redirect(url_for('nabl_track.sheet', bulk='1'))
    errors = []
    try:
        nabl_values = _range_values(form.get('range_nabl_start'), form.get('range_nabl_end'), 'NABL')
        non_nabl_values = _range_values(form.get('range_non_nabl_start'), form.get('range_non_nabl_end'), 'NON-NABL')
        ulr_values = _range_values(form.get('range_ulr_start'), form.get('range_ulr_end'), 'ULR')
    except ValueError as exc:
        flash(str(exc), 'error')
        return redirect(url_for('nabl_track.sheet', bulk='1'))

    if nabl_values and non_nabl_values:
        errors.append('Use a NABL range or a NON-NABL range, not both in the same operation.')
    if not nabl_values and not non_nabl_values:
        errors.append('Provide a NABL or NON-NABL range.')
    if ulr_values and not (nabl_values or non_nabl_values):
        errors.append('ULR-only ranges cannot be stored without a NABL or NON-NABL number.')
    row_count = max(len(nabl_values), len(non_nabl_values), len(ulr_values))
    if len(ulr_values) > row_count:
        errors.append('ULR range contains unmatched entries.')

    existing_nabl = {str(value[0]).strip().upper() for value in db.session.query(NablTrack.nabl_no).all() if value[0]}
    existing_non_nabl = {str(value[0]).strip().casefold() for value in db.session.query(NablTrack.non_nabl_cert_no).all() if value[0]}
    existing_ulr = {str(value[0]).strip().casefold() for value in db.session.query(NablTrack.ulr_no).all() if value[0]}
    seen_nabl, seen_non_nabl, seen_ulr = set(), set(), set()
    issue_date = _parse_form_date(form.get('range_issue_date'))
    src_date = _parse_form_date(form.get('range_src_date'))
    if form.get('range_issue_date') and not issue_date:
        errors.append('Invalid NABL Issue Date.')
    if form.get('range_src_date') and not src_date:
        errors.append('Invalid SRC Date.')
    records = []
    for index in range(row_count):
        row_number = index + 1
        nabl_no = nabl_values[index] if index < len(nabl_values) else ''
        non_nabl_no = non_nabl_values[index] if index < len(non_nabl_values) else ''
        ulr_no = ulr_values[index] if index < len(ulr_values) else ''
        if not nabl_no and not non_nabl_no:
            errors.append(f'Generated row {row_number}: ULR has no matching NABL or NON-NABL number.')
            continue
        if nabl_no and nabl_no in seen_nabl or nabl_no and nabl_no in existing_nabl:
            errors.append(f'Generated row {row_number}: duplicate NABL NO {nabl_no}.')
        if non_nabl_no and non_nabl_no.casefold() in seen_non_nabl or non_nabl_no and non_nabl_no.casefold() in existing_non_nabl:
            errors.append(f'Generated row {row_number}: duplicate NON NABL NO {non_nabl_no}.')
        if ulr_no and ulr_no.casefold() in seen_ulr or ulr_no and ulr_no.casefold() in existing_ulr:
            errors.append(f'Generated row {row_number}: duplicate ULR Number {ulr_no}.')
        if nabl_no and non_nabl_no:
            errors.append(f'Generated row {row_number}: cannot contain both NABL and NON-NABL numbers.')
        seen_nabl.add(nabl_no) if nabl_no else None
        seen_non_nabl.add(non_nabl_no.casefold()) if non_nabl_no else None
        seen_ulr.add(ulr_no.casefold()) if ulr_no else None
        src_no = ''
        job_no = ''
        if nabl_no:
            match = re.fullmatch(r'(\d+)([A-Z])', nabl_no)
            src_no = match.group(1) if match else nabl_no
            job_no = match.group(2) if match else ''
        records.append(NablTrack(
            month=(form.get('range_month') or '').strip(), company=company, person=person, location=location,
            nabl_no=nabl_no or f'NONNABL-{non_nabl_no}', non_nabl_cert_no=non_nabl_no, ulr_no=ulr_no,
            src_no=src_no, job_no=job_no, sr_no=index + 1, nabl_issue_date=issue_date, src_date=src_date,
            status='ALLOCATED', allocated_to=user.id, allocated_by=current_user.id,
            allocated_at=datetime.utcnow(), created_by=current_user.id, last_modified_by=current_user.id,
        ))
    if errors:
        for message in errors:
            flash(message, 'error')
        return redirect(url_for('nabl_track.sheet', bulk='1'))
    try:
        db.session.add_all(records)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash('Range operation failed because a number already exists. No records were saved.', 'error')
        return redirect(url_for('nabl_track.sheet', bulk='1'))
    except Exception:
        db.session.rollback()
        flash('Range operation failed. No records were saved. Please review the entered ranges and try again.', 'error')
        return redirect(url_for('nabl_track.sheet', bulk='1'))
    flash(f'{len(records)} range number(s) created and allocated successfully.', 'success')
    return redirect(url_for('nabl_track.sheet'))


@nabl_track_bp.route('/sheet/bulk-create-allocate', methods=['POST'])
@login_required
def bulk_create_allocate():
    """Create and allocate a set of NABL Sheet rows atomically."""
    if not _is_admin():
        flash('Only authorized administrators can create and allocate NABL numbers.', 'error')
        return redirect(url_for('nabl_track.sheet'))

    company = (request.form.get('bulk_company') or '').strip()
    person = (request.form.get('bulk_person') or '').strip()
    location = (request.form.get('bulk_location') or '').strip()
    user_id = request.form.get('bulk_allocated_to', type=int)
    user = User.query.filter_by(id=user_id, is_active=True).first() if user_id else None
    errors = []
    if not company:
        errors.append('Select a company.')
    if not person:
        errors.append('Enter the person name.')
    if not user:
        errors.append('Select an active user.')

    if request.form.get('bulk_mode') == 'range' and not errors:
        return _bulk_range_create(company, person, location, user, request.form)

    fields = {
        key: request.form.getlist(f'bulk_{key}[]')
        for key in ('nabl_issue_date', 'sr_no', 'month', 'company', 'person', 'location',
                    'nabl_no', 'ulr_no', 'non_nabl_cert_no', 'src_date')
    }
    row_count = max((len(values) for values in fields.values()), default=0)
    if not row_count:
        errors.append('Add at least one number row.')

    existing_nabl = {str(value[0]).strip().upper() for value in db.session.query(NablTrack.nabl_no).all() if value[0]}
    existing_non_nabl = {str(value[0]).strip().casefold() for value in db.session.query(NablTrack.non_nabl_cert_no).all() if value[0]}
    existing_ulr = {str(value[0]).strip().casefold() for value in db.session.query(NablTrack.ulr_no).all() if value[0]}
    submitted_nabl = set()
    submitted_non_nabl = set()
    submitted_ulr = set()
    records = []

    for index in range(row_count):
        row_number = index + 1
        value = lambda key: (fields[key][index] if index < len(fields[key]) else '').strip()
        nabl_no = value('nabl_no').upper()
        non_nabl_no = value('non_nabl_cert_no')
        ulr_no = value('ulr_no')
        row_company = value('company') or company
        row_person = value('person') or person
        row_location = value('location') or location
        if row_company.casefold() != company.casefold():
            errors.append(f'Row {row_number}: company must match the selected bulk company.')
        if row_person.casefold() != person.casefold():
            errors.append(f'Row {row_number}: person must match the selected bulk user.')
        if not nabl_no and not non_nabl_no:
            errors.append(f'Row {row_number}: enter a NABL NO or NON NABL NO.')
            continue
        if nabl_no and nabl_no.startswith('NONNABL-'):
            errors.append(f'Row {row_number}: enter the NON NABL NO in its own field.')
            continue
        if nabl_no and nabl_no in submitted_nabl:
            errors.append(f'Row {row_number}: duplicate NABL NO in this bulk submission.')
        if nabl_no and nabl_no in existing_nabl:
            errors.append(f'Row {row_number}: NABL NO {nabl_no} already exists.')
        if non_nabl_no and non_nabl_no.casefold() in submitted_non_nabl:
            errors.append(f'Row {row_number}: duplicate NON NABL NO in this bulk submission.')
        if non_nabl_no and non_nabl_no.casefold() in existing_non_nabl:
            errors.append(f'Row {row_number}: NON NABL NO {non_nabl_no} already exists.')
        if ulr_no and ulr_no.casefold() in submitted_ulr:
            errors.append(f'Row {row_number}: duplicate ULR Number in this bulk submission.')
        if ulr_no and ulr_no.casefold() in existing_ulr:
            errors.append(f'Row {row_number}: ULR Number {ulr_no} already exists.')
        if nabl_no and non_nabl_no:
            errors.append(f'Row {row_number}: enter only one of NABL NO or NON NABL NO.')
        try:
            sr_no = int(value('sr_no')) if value('sr_no') else None
            if sr_no is not None and sr_no < 1:
                raise ValueError
        except ValueError:
            errors.append(f'Row {row_number}: SRNO must be a positive number.')
            sr_no = None
        nabl_issue_date = _parse_form_date(value('nabl_issue_date')) if value('nabl_issue_date') else None
        src_date = _parse_form_date(value('src_date')) if value('src_date') else None
        if value('nabl_issue_date') and not nabl_issue_date:
            errors.append(f'Row {row_number}: invalid NABL Issue Date.')
        if value('src_date') and not src_date:
            errors.append(f'Row {row_number}: invalid SRC Date.')
        final_nabl_no = nabl_no or f'NONNABL-{non_nabl_no}'
        src_no = ''
        job_no = ''
        if nabl_no:
            match = re.match(r'^(.*?)([A-Z])$', nabl_no)
            src_no = match.group(1) if match else nabl_no
            job_no = match.group(2) if match else ''
        submitted_nabl.add(nabl_no) if nabl_no else None
        submitted_non_nabl.add(non_nabl_no.casefold()) if non_nabl_no else None
        submitted_ulr.add(ulr_no.casefold()) if ulr_no else None
        records.append(NablTrack(
            month=value('month'), company=row_company, person=row_person, location=row_location,
            nabl_no=final_nabl_no, non_nabl_cert_no=non_nabl_no, ulr_no=ulr_no,
            src_no=src_no, job_no=job_no, sr_no=sr_no,
            nabl_issue_date=nabl_issue_date, src_date=src_date,
            status='ALLOCATED', allocated_to=user.id, allocated_by=current_user.id,
            allocated_at=datetime.utcnow(), created_by=current_user.id,
            last_modified_by=current_user.id,
        ))

    if errors:
        for message in errors:
            flash(message, 'error')
        return redirect(url_for('nabl_track.sheet', bulk='1'))

    try:
        db.session.add_all(records)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash('Bulk operation failed because a number already exists. No records were saved.', 'error')
        return redirect(url_for('nabl_track.sheet', bulk='1'))
    flash(f'{len(records)} number(s) created and allocated successfully.', 'success')
    return redirect(url_for('nabl_track.sheet'))


@nabl_track_bp.route('/sheet/allocate', methods=['POST'])
@login_required
def allocate_sheet_record():
    if not _is_admin():
        flash('Only authorized administrators can allocate NABL numbers.', 'error')
        return redirect(url_for('nabl_track.sheet'))
    record = NablTrack.query.get_or_404(request.form.get('record_id', type=int))
    if (record.status or 'AVAILABLE') != 'AVAILABLE':
        flash('Only available numbers can be allocated.', 'error')
        return redirect(url_for('nabl_track.sheet'))
    record.company = (request.form.get('company') or record.company or '').strip()
    record.person = (request.form.get('person') or record.person or '').strip()
    record.location = (request.form.get('location') or record.location or '').strip()
    record.allocated_to = request.form.get('allocated_to', type=int) or None
    record.allocated_by = current_user.id
    record.allocated_at = datetime.utcnow()
    record.last_modified_by = current_user.id
    record.status = 'ALLOCATED'
    db.session.commit()
    flash(f'{record.nabl_no} allocated successfully.', 'success')
    return redirect(url_for('nabl_track.sheet'))


@nabl_track_bp.route('/import', methods=['POST'])
@login_required
def import_sheet():
    if not (current_user.is_superadmin or current_user.has_permission('manage_settings')):
        flash('You do not have permission to import the NABL sheet.', 'error')
        return redirect(url_for('nabl_track.index'))
    upload = request.files.get('nabl_file')
    if not upload or not upload.filename:
        flash('Choose the NABL workbook before importing.', 'error')
        return redirect(url_for('nabl_track.index'))
    try:
        imported = import_nabl_sheet(upload.stream, upload.filename)
        flash(f'NABL Track imported successfully: {imported} rows processed.', 'success')
    except Exception as exc:
        db.session.rollback()
        flash(f'NABL workbook import failed: {exc}', 'error')
    return redirect(url_for('nabl_track.index'))


@nabl_track_bp.route('/series', methods=['POST'])
@login_required
def save_series():
    if not (current_user.is_superadmin or current_user.has_permission('manage_settings')):
        flash('You do not have permission to change NABL series settings.', 'error')
        return redirect(url_for('nabl_track.index'))
    for key in ('certificate_prefix', 'certificate_next_number', 'ulr_prefix', 'ulr_next_number'):
        AppSetting.set_value(key, request.form.get(key, '').strip())
    db.session.commit()
    flash('Certificate and ULR series settings saved.', 'success')
    return redirect(url_for('nabl_track.index'))

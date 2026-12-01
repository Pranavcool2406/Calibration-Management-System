from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from io import BytesIO
import os
import subprocess
from flask import Response, send_file
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from app import db
from app.models import AppSetting, CalibrationRecord, Instrument, NablTrack, SrcTrack
try:
    from app.nabl_track import allocated_nabl_for_user, ensure_nabl_track_entry, nabl_number_for
except ImportError:
    # Keep the SRC patch installable on clients that have not installed NABL Track yet.
    def nabl_number_for(src_no, job_no):
        src = str(src_no or '').strip()
        job = str(job_no or '').strip().upper()
        return f'{src}{job}' if src and job else ''

    def ensure_nabl_track_entry(instrument, user_id=None):
        return None

    def allocated_nabl_for_user(company_name, user, expected_nabl_no=None):
        return None
from datetime import datetime, timedelta
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.pdfgen import canvas

src_bp = Blueprint('src', __name__, url_prefix='/src')


def _src_query_for_user():
    if current_user.is_superadmin or current_user.has_permission('manage_users'):
        return Instrument.query
    return Instrument.query.filter_by(created_by=current_user.id)


def _src_filters_from_request():
    return {
        'start_date': request.args.get('start_date', '').strip(), 'end_date': request.args.get('end_date', '').strip(),
        'src_no': request.args.get('src_no', '').strip(), 'job_no': request.args.get('job_no', '').strip(),
        'customer_name': request.args.get('customer_name', '').strip(), 'vendor_name': request.args.get('vendor_name', '').strip(),
        'accreditation_type': request.args.get('accreditation_type', '').strip(), 'po_number': request.args.get('po_number', '').strip(),
        'asset_code': request.args.get('asset_code', '').strip(), 'instrument_name': request.args.get('instrument_name', '').strip(),
        'calibration_location': request.args.get('calibration_location', '').strip(), 'status': request.args.get('status', '').strip(),
    }


def _apply_src_filters(query, filters):
    if filters['start_date']:
        query = query.filter(Instrument.src_date >= datetime.strptime(filters['start_date'], '%Y-%m-%d'))
    if filters['end_date']:
        query = query.filter(Instrument.src_date < datetime.strptime(filters['end_date'], '%Y-%m-%d') + timedelta(days=1))
    for key, column in [('src_no', Instrument.src_no), ('job_no', Instrument.job_no), ('customer_name', Instrument.customer_name),
                        ('vendor_name', Instrument.vendor_name), ('po_number', Instrument.po_number), ('asset_code', Instrument.asset_code),
                        ('instrument_name', Instrument.instrument_name), ('calibration_location', Instrument.calibration_location)]:
        if filters[key]:
            query = query.filter(column.ilike(f"%{filters[key]}%"))
    if filters['accreditation_type']:
        query = query.filter(Instrument.accreditation_type == filters['accreditation_type'])
    if filters['status']:
        query = query.filter(Instrument.status == filters['status'])
    return query


def _barcode_payload(instrument):
    src_date = instrument.src_date.strftime('%Y-%m-%d') if instrument.src_date else ''
    barcode_no = f"BC-{instrument.id:06d}-{(instrument.src_no or '').replace(' ', '')}-{(instrument.job_no or '').replace(' ', '')}"
    payload = '|'.join([
        f"BC:{barcode_no}",
        f"DATE:{src_date}",
        f"SRC:{instrument.src_no or ''}",
        f"JOB:{instrument.job_no or ''}",
    ])
    return barcode_no, payload


_CODE128_PATTERNS = [
    '212222','222122','222221','121223','121322','131222','122213','122312','132212','221213',
    '221312','231212','112232','122132','122231','113222','123122','123221','223211','221132',
    '221231','213212','223112','312131','311222','321122','321221','312212','322112','322211',
    '212123','212321','232121','111323','131123','131321','112313','132113','132311','211313',
    '231113','231311','112133','112331','132131','113123','113321','133121','313121','211331',
    '231131','213113','213311','213131','311123','311321','331121','312113','312311','332111',
    '314111','221411','431111','111224','111422','121124','121421','141122','141221','112214',
    '112412','122114','122411','142112','142211','241211','221114','413111','241112','134111',
    '111242','121142','121241','114212','124112','124211','411212','421112','421211','212141',
    '214121','412121','111143','111341','131141','114113','114311','411113','411311','113141',
    '114131','311141','411131','211412','211214','211232','2331112'
]


def _code128b_svg(value, height=62, module=1):
    text = ''.join(ch if 32 <= ord(ch) <= 126 else '?' for ch in str(value or ''))
    codes = [104] + [ord(ch) - 32 for ch in text]
    checksum = codes[0]
    for index, code in enumerate(codes[1:], start=1):
        checksum += code * index
    codes.append(checksum % 103)
    codes.append(106)
    quiet = module * 10
    x = quiet
    bars = []
    for code in codes:
        pattern = _CODE128_PATTERNS[code]
        for pos, width_char in enumerate(pattern):
            width = int(width_char) * module
            if pos % 2 == 0:
                bars.append(f'<rect x="{x}" y="0" width="{width}" height="{height}"/>')
            x += width
    total_width = x + quiet
    return f'<svg class="barcode-svg" xmlns="http://www.w3.org/2000/svg" width="{total_width}" height="{height}" viewBox="0 0 {total_width} {height}" role="img" aria-label="Barcode"><rect width="100%" height="100%" fill="#fff"/>' + ''.join(bars) + '</svg>'


def _draw_code128b_pdf(c, value, x, y, max_width, height):
    """Draw one compact Code 128-B barcode inside the physical label width."""
    text = ''.join(ch if 32 <= ord(ch) <= 126 else '?' for ch in str(value or ''))
    codes = [104] + [ord(ch) - 32 for ch in text]
    checksum = codes[0]
    for index, code in enumerate(codes[1:], start=1):
        checksum += code * index
    codes.extend([checksum % 103, 106])
    total_modules = sum(sum(int(ch) for ch in _CODE128_PATTERNS[code]) for code in codes)
    module = min(0.11 * mm, max_width / (total_modules + 20))
    quiet = 10 * module
    total_width = quiet * 2 + total_modules * module
    x += max(0, (max_width - total_width) / 2)
    for code in codes:
        for pos, width_char in enumerate(_CODE128_PATTERNS[code]):
            bar_width = int(width_char) * module
            if pos % 2 == 0:
                c.rect(x, y, bar_width, height, fill=1, stroke=0)
            x += bar_width


def _tspl_value(value, limit=40):
    return str(value or '-').replace('"', "'").replace('\r', ' ').replace('\n', ' ')[:limit]


def _tspl_sticker(instrument, barcode_no):
    """Build one 50 x 25 mm TSPL job for a TSC TE244 at 203 dpi."""
    src_date = instrument.src_date.strftime('%d-%m-%Y') if instrument.src_date else '-'
    return '\n'.join([
        'SIZE 50 mm,25 mm',
        'GAP 2 mm,0 mm',
        'DIRECTION 1',
        'REFERENCE 0,0',
        'CLS',
        'TEXT 8,7,"0",0,1,1,"GLOBAL CALIBRATION"',
        f'TEXT 278,7,"0",0,1,1,"{_tspl_value(instrument.instrument_name, 17)}"',
        f'BARCODE 8,34,"128",62,1,0,2,2,"{_tspl_value(barcode_no, 32)}"',
        f'TEXT 8,106,"0",0,1,1,"SRC Date: {_tspl_value(src_date, 10)}"',
        f'TEXT 8,128,"0",0,1,1,"SRC: {_tspl_value(instrument.src_no, 12)}  Job: {_tspl_value(instrument.job_no, 8)}"',
        f'TEXT 8,150,"0",0,1,1,"Asset: {_tspl_value(instrument.asset_code, 22)}"',
        f'TEXT 145,180,"0",0,1,1,"{_tspl_value(instrument.src_no, 12)} / {_tspl_value(instrument.job_no, 8)}"',
        'PRINT 1,1',
        '',
    ])


def _unit_options():
    raw = AppSetting.get_value('unit_options', 'Bar,kg/cm2,MPa,psi,Pa,kPa,mmWC')
    options = [item.strip() for item in raw.split(',') if item.strip()]
    return options or ['Bar', 'kg/cm2', 'MPa', 'psi', 'Pa', 'kPa', 'mmWC']


def _number(prefix, next_value, width=4):
    try:
        value = max(int(next_value), 1)
    except (TypeError, ValueError):
        value = 1
    return f"{prefix}{value:0{width}d}", value


def _next_tracking_number(accreditation_type, src_no=None, job_no=None):
    is_nabl = (accreditation_type or 'NABL').strip().upper() == 'NABL'
    if is_nabl and src_no and job_no:
        return nabl_number_for(src_no, job_no), None
    prefix_key = 'nabl_prefix' if is_nabl else 'non_nabl_prefix'
    next_key = 'nabl_next_number' if is_nabl else 'non_nabl_next_number'
    prefix = AppSetting.get_value(prefix_key, 'NABL-2026-' if is_nabl else 'NCAL-')
    width = 3 if is_nabl else 5
    number, _ = _number(prefix, AppSetting.get_value(next_key, '1'), width)
    return number, next_key


def _next_src_for_company(company_name, accreditation_type='NABL', generated_tracking_no=None):
    company = (company_name or '').strip()
    configured = AppSetting.get_value('src_next_number', AppSetting.get_value('src_starting_number', '850'))
    try:
        configured_value = max(int(configured), 1)
    except (TypeError, ValueError):
        configured_value = 1
    # SRC numbers follow the entry sequence. Keep the current number only
    # while consecutive entries belong to the same company; a company change
    # always starts the next SRC number, even if that company appeared earlier.
    rows = Instrument.query.order_by(Instrument.id.desc()).all()
    latest = rows[0] if rows else None
    latest_src = str(latest.src_no or '').strip() if latest else ''
    if latest and company and (latest.customer_name or '').strip().casefold() == company.casefold() \
            and latest_src.isdigit() and int(latest_src) == configured_value - 1:
        return latest.src_no, False

    prefix = AppSetting.get_value('src_prefix', '')
    next_no, _ = _number(prefix, configured_value, 1)
    return next_no, True


def _next_job_number():
    prefix = AppSetting.get_value('job_prefix', '')
    try:
        value = max(int(AppSetting.get_value('job_next_number', '1')), 1)
    except (TypeError, ValueError):
        value = 1
    letters = ''
    while value:
        value, rem = divmod(value - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{prefix}{letters or 'A'}"


def _job_number_for_customer(company_name):
    company = (company_name or '').strip()
    latest = Instrument.query.order_by(Instrument.id.desc()).first()
    if not latest or not company or (latest.customer_name or '').strip().casefold() != company.casefold():
        return 'A'

    current = (latest.job_no or '').strip().upper()
    if not current.isalpha():
        return 'A'

    value = 0
    for letter in current:
        value = value * 26 + (ord(letter) - ord('A') + 1)
    value += 1
    letters = ''
    while value:
        value, remainder = divmod(value - 1, 26)
        letters = chr(ord('A') + remainder) + letters
    return letters or 'A'


def _next_job_letter(current):
    value = 0
    for letter in str(current or 'A').strip().upper():
        if not letter.isalpha():
            return 'A'
        value = value * 26 + (ord(letter) - ord('A') + 1)
    value += 1
    letters = ''
    while value:
        value, remainder = divmod(value - 1, 26)
        letters = chr(ord('A') + remainder) + letters
    return letters or 'A'


def _tracking_key_exists(tracking_no):
    key = str(tracking_no or '').strip()
    if Instrument.query.filter_by(nabl_tracking_no=key).first():
        return True
    record = NablTrack.query.filter_by(nabl_no=key).first()
    return bool(record and (record.instrument_id is not None or record.used_at is not None or record.status == 'USED'))


def _next_available_src_job(src_no, job_no, is_new_src, accreditation_type):
    if (accreditation_type or 'NABL').strip().upper() != 'NABL':
        return src_no, job_no
    candidate_src, candidate_job = str(src_no or '').strip(), str(job_no or '').strip().upper()
    for _ in range(1000):
        tracking_no = nabl_number_for(candidate_src, candidate_job)
        if not _tracking_key_exists(tracking_no):
            return candidate_src, candidate_job
        if is_new_src and candidate_src.isdigit():
            candidate_src = str(int(candidate_src) + 1)
            candidate_job = 'A'
        else:
            candidate_job = _next_job_letter(candidate_job)
    raise ValueError('No available SRC and Job number could be generated.')


def _advance_src_cursor(src_no):
    if not str(src_no or '').strip().isdigit():
        return
    current = AppSetting.get_value('src_next_number', '1')
    try:
        current_value = int(current)
    except (TypeError, ValueError):
        current_value = 1
    AppSetting.set_value('src_next_number', str(max(current_value, int(str(src_no).strip()) + 1)))


def _bump_number(key):
    current = AppSetting.get_value(key, '1')
    try:
        current = int(current)
    except (TypeError, ValueError):
        current = 1
    AppSetting.set_value(key, current + 1)


@src_bp.route('/')
@login_required
def index():
    if not current_user.has_permission('view_src_inward'):
        flash('You do not have permission to view SRC Inward.', 'error')
        return redirect(url_for('dashboard.index'))
    
    query = _src_query_for_user()
    filters = _src_filters_from_request()
    query = _apply_src_filters(query, filters)
    page = request.args.get('page', 1, type=int)
    pagination = query.order_by(Instrument.created_at.desc(), Instrument.id.desc()).paginate(
        page=page, per_page=15, error_out=False
    )
    instruments = pagination.items
    
    return render_template('src/index.html', instruments=instruments, filters=filters, pagination=pagination)


@src_bp.route('/download-pdf')
@login_required
def download_pdf():
    if not current_user.has_permission('view_src_inward'):
        flash('You do not have permission to download SRC.', 'error')
        return redirect(url_for('dashboard.index'))
    filters = _src_filters_from_request()
    instruments = _apply_src_filters(_src_query_for_user(), filters).order_by(Instrument.created_at.desc()).all()
    output = BytesIO()
    page_w, page_h = landscape(A4)
    pdf = canvas.Canvas(output, pagesize=(page_w, page_h))
    pdf.setTitle('SRC Inward Register')
    columns = [('SRC No.', 46), ('Job No.', 40), ('Customer', 92), ('Agency', 82), ('NABL / PO', 70), ('Asset Code', 78), ('Instrument', 100), ('INST LOC', 72), ('Status', 58), ('Date', 55)]
    margin, row_h = 24, 23
    def page_header():
        pdf.setFont('Helvetica-Bold', 15); pdf.drawString(margin, page_h - 28, 'SRC Inward Register')
        pdf.setFont('Helvetica', 7); applied = ', '.join(f'{key}: {value}' for key, value in filters.items() if value)
        pdf.drawString(margin, page_h - 41, f'Applied filters: {applied or "All records"}')
        y = page_h - 62; x = margin; total = sum(width for _, width in columns)
        pdf.setFillColor(colors.HexColor('#17365D')); pdf.rect(margin, y - row_h + 4, total, row_h, fill=1, stroke=0)
        pdf.setFillColor(colors.white); pdf.setFont('Helvetica-Bold', 7)
        for label, width in columns: pdf.drawString(x + 3, y - 10, label); x += width
        pdf.setFillColor(colors.black); return y - row_h + 4
    def lines(value, width):
        words, result, line = str(value or '-').split(), [], ''
        for word in words:
            candidate = f'{line} {word}'.strip()
            if line and pdf.stringWidth(candidate, 'Helvetica', 6.8) > width - 6: result.append(line); line = word
            else: line = candidate
        result.append(line or '-'); return result[:2]
    y = page_header(); pdf.setFont('Helvetica', 6.8)
    for inst in instruments:
        if y < 35:
            pdf.drawRightString(page_w - margin, 18, f'Page {pdf.getPageNumber()}'); pdf.showPage(); y = page_header(); pdf.setFont('Helvetica', 6.8)
        pdf.setStrokeColor(colors.HexColor('#D8DEE8')); pdf.line(margin, y, margin + sum(width for _, width in columns), y)
        values = [inst.src_no, inst.job_no, inst.customer_name, inst.vendor_name, f'{inst.accreditation_type or "NABL"} / {inst.po_number or "-"}', inst.asset_code, inst.instrument_name, inst.instrument_location or inst.calibration_location or '-', inst.status.replace('_', ' '), inst.created_at.strftime('%d/%m/%Y') if inst.created_at else '-']
        x = margin
        for (_, width), value in zip(columns, values):
            for line_index, line in enumerate(lines(value, width)): pdf.drawString(x + 3, y - 10 - line_index * 8, line)
            x += width
        y -= row_h
    pdf.drawRightString(page_w - margin, 18, f'Page {pdf.getPageNumber()}'); pdf.save(); output.seek(0)
    return send_file(output, as_attachment=True, download_name='SRC_Inward_Filtered.pdf', mimetype='application/pdf')


@src_bp.route('/number-preview')
@login_required
def number_preview():
    if not current_user.has_permission('create_src_inward'):
        return jsonify({'error': 'Access denied'}), 403
    company_name = request.args.get('customer_name', '').strip()
    if not company_name:
        return jsonify({'src_no': '', 'job_no': '', 'src_reused': False})
    src_no, reused = _next_src_for_company(
        company_name,
        request.args.get('accreditation_type', 'NABL'),
    )
    job_no = _job_number_for_customer(company_name)
    src_no, job_no = _next_available_src_job(
        src_no, job_no, reused, request.args.get('accreditation_type', 'NABL'),
    )
    return jsonify({'src_no': src_no, 'job_no': job_no, 'src_reused': reused})


@src_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new():
    if not current_user.has_permission('create_src_inward'):
        flash('You do not have permission to create SRC Inward.', 'error')
        return redirect(url_for('dashboard.index'))
    
    if request.method == 'POST':
        accreditation_type = request.form.get('accreditation_type') or 'NABL'
        allocation = None
        tracking_key = None
        src_no, is_new_src = _next_src_for_company(
            request.form.get('customer_name'), accreditation_type, None,
        )
        # Generate the job number on the server so an old/stale preview
        # cannot save an incorrect value after the company changes.
        job_no = _job_number_for_customer(request.form.get('customer_name'))
        tracking_no, tracking_key = _next_tracking_number(accreditation_type, src_no, job_no)
        if accreditation_type.strip().upper() == 'NABL':
            allocation = allocated_nabl_for_user(
                request.form.get('customer_name'), current_user, expected_nabl_no=tracking_no,
            )
            if allocation:
                tracking_no = allocation.nabl_no
                tracking_key = None
            else:
                src_no, job_no = _next_available_src_job(src_no, job_no, is_new_src, accreditation_type)
                tracking_no, tracking_key = _next_tracking_number(accreditation_type, src_no, job_no)
        # A tracking number is unique across SRC records. Check before the
        # insert so a stale allocation or retry becomes a validation message,
        # rather than an unhandled database error.
        existing_tracking = Instrument.query.filter_by(nabl_tracking_no=tracking_no).first()
        if existing_tracking:
            flash(
                f'Tracking number {tracking_no} is already used. Please select an available number and try again.',
                'error',
            )
            return render_template('src/form.html', instrument=None,
                                   next_src_no='', next_job_no='',
                                   unit_options=_unit_options())

        # Create new instrument from form
        instrument = Instrument(
            src_no=src_no,
            job_no=job_no,
            customer_name=request.form.get('customer_name'),
            customer_address=request.form.get('customer_address'),
            vendor_name=request.form.get('vendor_name'),
            nabl_tracking_no=tracking_no,
            accreditation_type=accreditation_type,
            po_number=request.form.get('po_number'),
            asset_code=request.form.get('asset_code'),
            division=request.form.get('division'),
            inst_condition=request.form.get('inst_condition', 'OK'),
            calibration_location=request.form.get('calibration_location') or 'In Lab',
            instrument_location=request.form.get('instrument_location'),
            least_count=request.form.get('least_count') or request.form.get('resolution'),
            pressure_unit=request.form.get('pressure_unit'),
            instrument_name=request.form.get('instrument_name'),
            make=request.form.get('make'),
            model=request.form.get('model'),
            serial_no=request.form.get('serial_no'),
            inst_range=request.form.get('inst_range'),
            resolution=request.form.get('resolution'),
            accuracy=request.form.get('accuracy'),
            discipline=request.form.get('discipline'),
            src_date=datetime.strptime(request.form.get('src_date'), '%Y-%m-%d') if request.form.get('src_date') else datetime.utcnow(),
            receipt_date=datetime.strptime(request.form.get('receipt_date'), '%Y-%m-%d') if request.form.get('receipt_date') else (datetime.strptime(request.form.get('src_date'), '%Y-%m-%d') if request.form.get('src_date') else datetime.utcnow()),
            status='PENDING_CAL',
            created_by=current_user.id
        )
        try:
            db.session.add(instrument)
            db.session.flush()
            if instrument.accreditation_type.strip().upper() == 'NABL':
                ensure_nabl_track_entry(instrument, current_user.id)
            if is_new_src:
                _advance_src_cursor(src_no)
            if is_new_src:
                AppSetting.set_value('job_next_number', '1')
            _bump_number('job_next_number')
            if tracking_key:
                _bump_number(tracking_key)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash(
                f'Tracking number {tracking_no} is already used. Please select an available number and try again.',
                'error',
            )
            return render_template('src/form.html', instrument=None,
                                   next_src_no='', next_job_no='',
                                   unit_options=_unit_options())
        flash('SRC Inward created successfully.', 'success')
        return redirect(url_for('src.index'))
    
    # GET: show form
    return render_template('src/form.html', instrument=None,
                           next_src_no='', next_job_no='',
                           unit_options=_unit_options())


@src_bp.route('/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit(id):
    instrument = Instrument.query.get_or_404(id)
    
    # Permission: only creator or admin can edit
    if not (current_user.is_superadmin or current_user.has_permission('edit_src_inward') and instrument.created_by == current_user.id):
        flash('You cannot edit this entry.', 'error')
        return redirect(url_for('src.index'))
    
    if request.method == 'POST':
        previous_customer = (instrument.customer_name or '').strip().casefold()
        updated_customer = (request.form.get('customer_name') or '').strip()
        company_received_new_src = False
        # Update editable fields (customer data only, not template locked fields)
        if updated_customer.casefold() != previous_customer:
            instrument.src_no, company_received_new_src = _next_src_for_company(
                updated_customer, request.form.get('accreditation_type') or instrument.accreditation_type
            )
            instrument.job_no = _job_number_for_customer(updated_customer)
        else:
            instrument.src_no = request.form.get('src_no')
            instrument.job_no = request.form.get('job_no')
        instrument.customer_name = updated_customer
        instrument.customer_address = request.form.get('customer_address')
        instrument.vendor_name = request.form.get('vendor_name')
        instrument.accreditation_type = request.form.get('accreditation_type') or 'NABL'
        instrument.po_number = request.form.get('po_number')
        instrument.asset_code = request.form.get('asset_code')
        instrument.division = request.form.get('division')
        instrument.inst_condition = request.form.get('inst_condition')
        instrument.calibration_location = request.form.get('calibration_location') or 'In Lab'
        instrument.instrument_location = request.form.get('instrument_location')
        instrument.least_count = request.form.get('least_count') or request.form.get('resolution')
        instrument.pressure_unit = request.form.get('pressure_unit')
        # Template fields are locked – only update if admin overrides
        if current_user.is_superadmin:
            instrument.instrument_name = request.form.get('instrument_name')
            instrument.make = request.form.get('make')
            instrument.model = request.form.get('model')
            instrument.serial_no = request.form.get('serial_no')
            instrument.inst_range = request.form.get('inst_range')
            instrument.resolution = request.form.get('resolution')
            instrument.least_count = request.form.get('least_count') or instrument.resolution
            instrument.accuracy = request.form.get('accuracy')
            instrument.discipline = request.form.get('discipline')
        
        if company_received_new_src:
            _bump_number('src_next_number')
        db.session.commit()
        flash('Instrument updated.', 'success')
        return redirect(url_for('src.index'))
    
    return render_template('src/form.html', instrument=instrument,
                           next_src_no='', next_job_no='',
                           unit_options=_unit_options())


@src_bp.route('/barcode/<int:id>')
@login_required
def barcode(id):
    instrument = Instrument.query.get_or_404(id)
    if not current_user.has_permission('view_src_inward'):
        flash('You do not have permission to view barcode.', 'error')
        return redirect(url_for('src.index'))
    if not (current_user.is_superadmin or current_user.has_permission('manage_users') or instrument.created_by == current_user.id):
        flash('Permission denied.', 'error')
        return redirect(url_for('src.index'))
    barcode_no, payload = _barcode_payload(instrument)
    barcode_svg = _code128b_svg(payload)
    return render_template('src/barcode.html', instrument=instrument, barcode_no=barcode_no,
                           barcode_payload=payload, barcode_svg=barcode_svg)


@src_bp.route('/barcode/<int:id>/print')
@login_required
def barcode_print(id):
    instrument = Instrument.query.get_or_404(id)
    if not current_user.has_permission('view_src_inward'):
        flash('You do not have permission to print barcode.', 'error')
        return redirect(url_for('src.index'))
    if not (current_user.is_superadmin or current_user.has_permission('manage_users') or instrument.created_by == current_user.id):
        flash('Permission denied.', 'error')
        return redirect(url_for('src.index'))

    barcode_no, payload = _barcode_payload(instrument)
    output = BytesIO()
    label_width, label_height = 50 * mm, 25 * mm
    pdf = canvas.Canvas(output, pagesize=(label_width, label_height))
    pdf.setTitle(f'SRC Sticker {barcode_no}')
    pdf.setLineWidth(0.35)
    pdf.rect(1.1 * mm, 1.1 * mm, label_width - 2.2 * mm, label_height - 2.2 * mm)
    pdf.setFont('Helvetica-Bold', 5.8)
    pdf.drawString(2.2 * mm, 22.3 * mm, 'GLOBAL CALIBRATION')
    pdf.setFont('Helvetica', 5.0)
    pdf.drawRightString(47.8 * mm, 22.3 * mm, (instrument.instrument_name or 'Instrument')[:25])
    _draw_code128b_pdf(pdf, payload, 2.2 * mm, 15.0 * mm, 45.6 * mm, 5.8 * mm)
    pdf.setFont('Helvetica-Bold', 4.8)
    pdf.drawCentredString(25 * mm, 14.2 * mm, barcode_no)
    pdf.setFont('Helvetica', 4.8)
    details = [
        f"SRC Date: {instrument.src_date.strftime('%d-%m-%Y') if instrument.src_date else '-'}",
        f"SRC: {instrument.src_no or '-'}   Job: {instrument.job_no or '-'}",
        f"Asset: {(instrument.asset_code or '-')[:24]}",
    ]
    for index, line in enumerate(details):
        pdf.drawString(2.2 * mm, (11.8 - index * 2.6) * mm, line)
    pdf.setFont('Helvetica-Bold', 4.6)
    pdf.drawCentredString(25 * mm, 2.5 * mm, f"{instrument.src_no or '-'} / {instrument.job_no or '-'}")
    pdf.showPage()
    pdf.save()
    output.seek(0)
    return send_file(output, mimetype='application/pdf', as_attachment=False,
                     download_name=f'SRC_Sticker_{barcode_no}.pdf')


@src_bp.route('/barcode/<int:id>/print-tsc')
@login_required
def barcode_print_tsc(id):
    instrument = Instrument.query.get_or_404(id)
    if not current_user.has_permission('view_src_inward'):
        flash('You do not have permission to print barcode.', 'error')
        return redirect(url_for('src.index'))
    if not (current_user.is_superadmin or current_user.has_permission('manage_users') or instrument.created_by == current_user.id):
        flash('Permission denied.', 'error')
        return redirect(url_for('src.index'))

    printer = os.environ.get('TSC_PRINTER') or AppSetting.get_value('sticker_printer_name', '')
    if not printer:
        try:
            detected = subprocess.run(['lpstat', '-d'], capture_output=True, text=True, check=True).stdout.strip()
            if ':' in detected:
                printer = detected.split(':', 1)[1].strip()
        except (FileNotFoundError, subprocess.CalledProcessError):
            printer = ''
    if not printer:
        flash('No CUPS printer found. Set TSC_PRINTER to the TSC TE244 printer queue name.', 'error')
        return redirect(url_for('src.barcode', id=id))

    barcode_no, _ = _barcode_payload(instrument)
    try:
        subprocess.run(
            ['lp', '-d', printer, '-o', 'raw'],
            input=_tspl_sticker(instrument, barcode_no).encode('ascii', 'replace'),
            check=True,
            capture_output=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        flash(f'Could not send the sticker to printer queue "{printer}".', 'error')
        return redirect(url_for('src.barcode', id=id))
    flash(f'One sticker sent to {printer}.', 'success')
    return redirect(url_for('src.barcode', id=id))


@src_bp.route('/barcode/<int:id>/tspl')
@login_required
def barcode_tspl(id):
    instrument = Instrument.query.get_or_404(id)
    if not current_user.has_permission('view_src_inward'):
        return Response('Permission denied.', status=403, mimetype='text/plain')
    if not (current_user.is_superadmin or current_user.has_permission('manage_users') or instrument.created_by == current_user.id):
        return Response('Permission denied.', status=403, mimetype='text/plain')
    barcode_no, _ = _barcode_payload(instrument)
    return Response(_tspl_sticker(instrument, barcode_no), mimetype='text/plain')

@src_bp.route('/delete/<int:id>')
@login_required
def delete(id):
    instrument = Instrument.query.get_or_404(id)
    if not (current_user.is_superadmin or instrument.created_by == current_user.id):
        flash('Permission denied.', 'error')
        return redirect(url_for('src.index'))
    try:
        # Clear nullable tracking links before removing the parent instrument.
        for track in NablTrack.query.filter_by(instrument_id=instrument.id).all():
            track.instrument_id = None
        for outward in SrcTrack.query.filter_by(source_instrument_id=instrument.id).all():
            outward.source_instrument_id = None
        calibration = CalibrationRecord.query.filter_by(instrument_id=instrument.id).first()
        if calibration:
            db.session.delete(calibration)
        db.session.delete(instrument)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        flash('Instrument could not be deleted because it is still referenced by another record.', 'error')
        return redirect(url_for('src.index'))
    flash('Instrument deleted.', 'success')
    return redirect(url_for('src.index'))



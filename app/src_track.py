from datetime import datetime
from io import BytesIO

from flask import Blueprint, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app import db
from app.delivery import _draw_header, _draw_wrapped, _wrapped_lines
from app.models import AppSetting, Instrument, SrcTrack
from app.src import _code128b_svg


src_track_bp = Blueprint('src_track', __name__, url_prefix='/src-track')


def _allowed(permission):
    return current_user.is_superadmin or current_user.has_permission(permission)


def _parse_date(value):
    return datetime.strptime(value, '%Y-%m-%d') if value else None


def _fmt_date(value):
    return value.strftime('%d-%m-%Y') if value else ''


def _barcode_payload(track):
    barcode_no = track.barcode_no or f"OUT-{track.id:06d}-{(track.src_no or '').replace(' ', '')}-{(track.job_no or '').replace(' ', '')}"
    payload = '|'.join([
        f"BC:{barcode_no}",
        f"SRC:{track.src_no or ''}",
        f"JOB:{track.job_no or ''}",
        f"INST:{track.instrument_name or ''}",
        f"CLIENT:{track.client_company_name or ''}",
        f"STATUS:{'RECEIVED' if track.is_received else 'OUT'}",
    ])
    return barcode_no, payload


def _next_outward_no():
    """Allocate a persistent outward number while holding the counter row lock."""
    setting = AppSetting.query.filter_by(key='outward_next_number').with_for_update().first()
    if not setting:
        setting = AppSetting(key='outward_next_number', value='1')
        db.session.add(setting)
        db.session.flush()
    try:
        number = max(int(setting.value or 1), 1)
    except (TypeError, ValueError):
        number = 1
    outward_no = f'TP{number:03d}'
    setting.value = str(number + 1)
    return outward_no


def _active_outward_keys():
    return {
        (track.src_no or '', track.job_no or '', track.asset_serial_no or '')
        for track in SrcTrack.query.filter_by(is_received=False).all()
    }


def _source_instrument_for_values(src_no, job_no, asset_serial_no):
    """Return only an exact SRC instrument match; never match by company/name alone."""
    candidates = Instrument.query.filter_by(src_no=(src_no or '').strip(), job_no=(job_no or '').strip()).all()
    identifier = (asset_serial_no or '').strip().casefold()
    if identifier:
        candidates = [instrument for instrument in candidates if identifier in {
            (instrument.asset_code or '').strip().casefold(),
            (instrument.serial_no or '').strip().casefold(),
        }]
    return candidates[0] if len(candidates) == 1 else None


def _source_instrument_for_track(track):
    if track.source_instrument_id:
        source = db.session.get(Instrument, track.source_instrument_id)
        if source:
            return source
    return _source_instrument_for_values(track.src_no, track.job_no, track.asset_serial_no)


def _client_values(track):
    source = _source_instrument_for_track(track)
    if source:
        return source.customer_name or '', source.customer_address or ''
    return track.client_company_name or '', track.client_company_address or ''


def _set_fields(track, form):
    track.month = (form.get('month') or '').strip()
    track.src_no = (form.get('src_no') or '').strip()
    track.job_no = (form.get('job_no') or '').strip()
    track.instrument_name = (form.get('instrument_name') or '').strip()
    track.instrument_range = (form.get('instrument_range') or '').strip()
    track.asset_serial_no = (form.get('asset_serial_no') or '').strip()
    track.recipient_company_name = (form.get('recipient_company_name') or form.get('client_company_name') or track.recipient_company_name or '').strip()
    track.recipient_company_address = (form.get('recipient_company_address') or track.recipient_company_address or '').strip()
    try:
        track.instrument_qty = int(form.get('instrument_qty') or 1)
    except ValueError:
        track.instrument_qty = 1
    track.purpose = (form.get('purpose') or 'Calib').strip()
    track.dispatch_date_to_gc = _parse_date(form.get('dispatch_date_to_gc'))
    track.dispatch_date_to_client = _parse_date(form.get('dispatch_date_to_client'))
    track.engineer_name = (form.get('engineer_name') or '').strip()
    track.challan_type = (form.get('challan_type') or 'Returnable').strip()
    if not track.src_no or not track.instrument_name or not track.recipient_company_name:
        raise ValueError('SRC No, Instrument Name, and M/s recipient name are required.')


@src_track_bp.route('/')
@login_required
def index():
    if not _allowed('view_src_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('dashboard.index'))
    query = SrcTrack.query
    filters = {
        'q': request.args.get('q', '').strip(),
        'status': request.args.get('status', '').strip(),
        'month': request.args.get('month', '').strip(),
    }
    if filters['q']:
        like = f"%{filters['q']}%"
        query = query.filter(
            SrcTrack.src_no.ilike(like)
            | SrcTrack.job_no.ilike(like)
            | SrcTrack.instrument_name.ilike(like)
            | SrcTrack.asset_serial_no.ilike(like)
            | SrcTrack.client_company_name.ilike(like)
            | SrcTrack.engineer_name.ilike(like)
        )
    if filters['status'] == 'received':
        query = query.filter_by(is_received=True)
    elif filters['status'] == 'out':
        query = query.filter_by(is_received=False)
    if filters['month']:
        query = query.filter(SrcTrack.month.ilike(filters['month']))
    tracks = query.order_by(SrcTrack.created_at.desc(), SrcTrack.id.desc()).all()
    for track in tracks:
        track.display_client_name, track.display_client_address = _client_values(track)
        track.display_recipient_name = track.recipient_company_name or track.client_company_name or '-'
        track.display_recipient_address = track.recipient_company_address or '-'
    active_keys = _active_outward_keys()
    third_party_instruments = [
        instrument for instrument in Instrument.query
        .filter(Instrument.calibration_location.ilike('Third Party'))
        .order_by(Instrument.created_at.desc(), Instrument.id.desc()).all()
        if (instrument.src_no or '', instrument.job_no or '', instrument.asset_code or instrument.serial_no or '') not in active_keys
    ]
    return render_template('src_track/index.html', tracks=tracks, filters=filters,
                           third_party_instruments=third_party_instruments)


@src_track_bp.route('/from-instruments', methods=['POST'])
@login_required
def create_from_instruments():
    if not _allowed('create_src_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('src_track.index'))
    selected_ids = []
    for value in request.form.getlist('instrument_ids'):
        try:
            selected_ids.append(int(value))
        except (TypeError, ValueError):
            continue
    if not selected_ids:
        flash('Select at least one Third Party instrument.', 'error')
        return redirect(url_for('src_track.index'))
    outward_company = (request.form.get('outward_company') or '').strip()
    outward_address = (request.form.get('outward_address') or '').strip()
    if not outward_company or not outward_address:
        flash('Company name and company address are required for Outward.', 'error')
        return redirect(url_for('src_track.index'))
    active_keys = _active_outward_keys()
    created = 0
    for instrument in Instrument.query.filter(Instrument.id.in_(selected_ids)).all():
        asset_serial = instrument.asset_code or instrument.serial_no or ''
        key = (instrument.src_no or '', instrument.job_no or '', asset_serial)
        if key in active_keys:
            continue
        track = SrcTrack(
            month=instrument.src_date.strftime('%b-%Y') if instrument.src_date else '',
            src_no=instrument.src_no or '',
            job_no=instrument.job_no or '',
            instrument_name=instrument.instrument_name or '',
            instrument_range=instrument.inst_range or '',
            asset_serial_no=asset_serial,
            client_company_name=instrument.customer_name or '',
            client_company_address=instrument.customer_address or '',
            recipient_company_name=outward_company,
            recipient_company_address=outward_address,
            source_instrument_id=instrument.id,
            instrument_qty=1,
            purpose='Calib',
            dispatch_date_to_client=datetime.utcnow(),
            created_by=current_user.id,
            outward_no=_next_outward_no(),
            challan_type='Returnable',
        )
        db.session.add(track)
        db.session.flush()
        track.barcode_no, _ = _barcode_payload(track)
        active_keys.add(key)
        created += 1
    if created:
        db.session.commit()
        flash(f'{created} Third Party instrument(s) added to Outward.', 'success')
    else:
        db.session.rollback()
        flash('Selected instruments are already Outward.', 'info')
    return redirect(url_for('src_track.index'))


@src_track_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new():
    if not _allowed('create_src_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('src_track.index'))
    if request.method == 'POST':
        track = SrcTrack(created_by=current_user.id)
        try:
            _set_fields(track, request.form)
            source = _source_instrument_for_values(track.src_no, track.job_no, track.asset_serial_no)
            if not source:
                raise ValueError('A unique SRC instrument match is required to load Client details.')
            track.source_instrument_id = source.id
            track.client_company_name = source.customer_name or ''
            track.client_company_address = source.customer_address or ''
            track.outward_no = _next_outward_no()
            track.challan_type = (request.form.get('challan_type') or 'Returnable').strip()
            db.session.add(track)
            db.session.flush()
            barcode_no, _ = _barcode_payload(track)
            track.barcode_no = barcode_no
            db.session.commit()
            flash('SRC Track inquiry saved.', 'success')
            return redirect(url_for('src_track.index'))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
    return render_template('src_track/form.html', track=None, client_name='', client_address='')


@src_track_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit(id):
    if not _allowed('edit_src_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('src_track.index'))
    track = SrcTrack.query.get_or_404(id)
    if request.method == 'POST':
        try:
            _set_fields(track, request.form)
            source = _source_instrument_for_track(track)
            if source:
                track.source_instrument_id = source.id
                track.client_company_name = source.customer_name or ''
                track.client_company_address = source.customer_address or ''
            db.session.commit()
            flash('SRC Track updated.', 'success')
            return redirect(url_for('src_track.index'))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
    client_name, client_address = _client_values(track) if track else ('', '')
    return render_template('src_track/form.html', track=track, client_name=client_name, client_address=client_address)


@src_track_bp.route('/<int:id>/received', methods=['POST'])
@login_required
def mark_received(id):
    if not _allowed('edit_src_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('src_track.index'))
    track = SrcTrack.query.get_or_404(id)
    track.is_received = True
    track.received_date = datetime.utcnow()
    db.session.commit()
    flash('Instrument marked as received.', 'success')
    return redirect(url_for('src_track.index'))


@src_track_bp.route('/<int:id>/delete', methods=['POST'])
@login_required
def delete(id):
    if not _allowed('delete_src_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('src_track.index'))
    track = SrcTrack.query.get_or_404(id)
    db.session.delete(track)
    db.session.commit()
    flash('SRC Track record deleted.', 'success')
    return redirect(url_for('src_track.index'))


@src_track_bp.route('/<int:id>/barcode')
@login_required
def barcode(id):
    if not _allowed('view_src_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('src_track.index'))
    track = SrcTrack.query.get_or_404(id)
    barcode_no, payload = _barcode_payload(track)
    return render_template('src_track/barcode.html', track=track, barcode_no=barcode_no,
                           barcode_payload=payload, barcode_svg=_code128b_svg(payload))


@src_track_bp.route('/<int:id>/pdf')
@login_required
def download_pdf(id):
    if not _allowed('download_src_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('src_track.index'))
    track = SrcTrack.query.get_or_404(id)
    client_name, client_address = _client_values(track)
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    pdf.setTitle(f'Outward {track.src_no} {track.job_no}')
    fields = [
        ('SRC No.', track.src_no), ('Job No.', track.job_no),
        ('Instrument', track.instrument_name), ('Range', track.instrument_range or '-'),
        ('Asset / Serial', track.asset_serial_no or '-'),
        ('Client', client_name or '-'), ('Purpose', track.purpose or '-'),
        ('Client Address', client_address or '-'),
        ('Dispatch Date', _fmt_date(track.dispatch_date_to_client) or '-'),
        ('Engineer', track.engineer_name or '-'),
        ('Status', 'Received' if track.is_received else 'Out'),
    ]

    # Keep the Outward PDF on the Delivery Challan's branded page system while
    # rendering its own compact, dynamic details table.
    left = 14 * mm
    right = width - 14 * mm
    label_width = 28 * mm
    value_width = (right - left - 2 * label_width) / 2
    cell_padding = 4 * mm
    value_cell_width = value_width - 2 * cell_padding
    label_cell_width = label_width - 2 * cell_padding
    pairs = [fields[index:index + 2] for index in range(0, len(fields), 2)]

    def row_height(pair):
        line_counts = [
            len(_wrapped_lines(label, label_cell_width, 'Helvetica-Bold', 8.5))
            for label, _ in pair
        ] + [
            len(_wrapped_lines(str(value or '-'), value_cell_width, 'Helvetica', 8.5))
            for _, value in pair
        ]
        return max(10 * mm, max(line_counts) * 8.5 + 8)

    section_title_height = 9 * mm
    footer_reserved = 24 * mm
    row_heights = [row_height(pair) for pair in pairs]
    available = (height - 12 * mm - 40 * mm) - section_title_height - footer_reserved
    page_pairs = []
    current = []
    current_height = 0
    for pair, pair_height in zip(pairs, row_heights):
        if current and current_height + pair_height > available:
            page_pairs.append(current)
            current = []
            current_height = 0
        current.append((pair, pair_height))
        current_height += pair_height
    if current or not page_pairs:
        page_pairs.append(current)

    for page_no, page_rows in enumerate(page_pairs, start=1):
        header_data = type('OutwardHeader', (), {
            'challan_type': track.challan_type or 'Returnable',
        })()
        _, _, _, header_bottom = _draw_header(
            pdf, header_data, page_no, len(page_pairs),
            document_title='INSTRUMENT OUTWARD', show_challan_type=True,
            outward_no=track.outward_no or f'TP{track.id:03d}',
        )
        table_width = right - left
        split_x = left + table_width * 0.65
        info_bottom = header_bottom - 25 * mm
        pdf.setLineWidth(0.8)
        pdf.line(split_x, header_bottom, split_x, info_bottom)
        pdf.line(left, info_bottom, right, info_bottom)
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(left + 6 * mm, header_bottom - 9 * mm, 'M/s.')
        _draw_wrapped(pdf, track.recipient_company_name or track.client_company_name or '-', left + 18 * mm, header_bottom - 9 * mm,
                      split_x - left - 22 * mm, 'Helvetica-Bold', 9.5, 11, 2)
        _draw_wrapped(pdf, track.recipient_company_address or '-', left + 18 * mm, header_bottom - 17 * mm,
                      split_x - left - 22 * mm, 'Helvetica', 8.5, 10, 2)
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(split_x + 4 * mm, header_bottom - 8 * mm, 'Outward No.')
        pdf.setFont('Helvetica-Bold', 12)
        pdf.drawString(split_x + 31 * mm, header_bottom - 8 * mm, track.outward_no or f'TP{track.id:03d}')
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(split_x + 4 * mm, header_bottom - 16 * mm, 'Date :')
        pdf.setFont('Helvetica', 10)
        pdf.drawString(split_x + 31 * mm, header_bottom - 16 * mm, _fmt_date(track.dispatch_date_to_client) or '-')
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(split_x + 4 * mm, header_bottom - 24 * mm, 'Purpose :')
        pdf.setFont('Helvetica', 9)
        pdf.drawString(split_x + 31 * mm, header_bottom - 24 * mm, track.purpose or '-')

        table_top = info_bottom
        table_bottom = table_top - section_title_height - sum(height for _, height in page_rows)
        columns = (
            left,
            left + label_width,
            left + label_width + value_width,
            left + 2 * label_width + value_width,
            right,
        )

        pdf.setLineWidth(0.6)
        # The header already draws the shared top border at table_top. Draw
        # the table sides and bottom once so the join is not double-thick.
        pdf.line(left, table_bottom, left, table_top)
        pdf.line(right, table_bottom, right, table_top)
        pdf.line(left, table_bottom, right, table_bottom)
        title_bottom = table_top - section_title_height
        for x in columns[1:-1]:
            pdf.line(x, table_bottom, x, title_bottom)
        pdf.line(left, title_bottom, right, title_bottom)
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawCentredString(width / 2, table_top - 6.2 * mm, 'INSTRUMENT DETAILS')

        y = title_bottom
        for pair, pair_height in page_rows:
            next_y = y - pair_height
            pdf.line(left, next_y, right, next_y)
            for index, (label, value) in enumerate(pair):
                label_x = columns[index * 2] + cell_padding
                value_x = columns[index * 2 + 1] + cell_padding
                label_lines = _wrapped_lines(label, label_cell_width, 'Helvetica-Bold', 8.5)
                value_lines = _wrapped_lines(str(value or '-'), value_cell_width, 'Helvetica', 8.5)
                line_count = max(len(label_lines), len(value_lines))
                start_y = y - (pair_height - line_count * 8.5) / 2 - 8.5
                _draw_wrapped(pdf, f'{label}:', label_x, start_y, label_cell_width, 'Helvetica-Bold', 8.5, 8.5, len(label_lines))
                _draw_wrapped(pdf, str(value or '-'), value_x, start_y, value_cell_width, 'Helvetica', 8.5, 8.5, len(value_lines))
            y = next_y

        pdf.setLineWidth(1.1)
        pdf.setFont('Helvetica', 8)
        pdf.setFillColorRGB(0.35, 0.4, 0.48)
        pdf.drawString(left, 18 * mm, f'Generated from Outward record #{track.id}')
        pdf.drawRightString(right, 18 * mm, f'Page {page_no} of {len(page_pairs)}')
        pdf.setFillColorRGB(0, 0, 0)
        pdf.showPage()

    pdf.save()
    output.seek(0)
    safe = ''.join(ch if ch.isalnum() or ch in ('-', '_') else '_' for ch in (track.src_no or str(track.id)))
    return send_file(output, as_attachment=False, download_name=f'Outward_{safe}.pdf', mimetype='application/pdf')


@src_track_bp.route('/download-excel')
@login_required
def download_excel():
    if not _allowed('download_src_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('src_track.index'))
    tracks = SrcTrack.query.order_by(SrcTrack.created_at.desc(), SrcTrack.id.desc()).all()
    headers = [
        'Sr. No', 'Month', 'SRC No', 'Job No', 'Instrument Name', 'Instrument Range',
        'Asset Code/Serial No.', 'Client Company Name', 'Instrument Qty.',
        'Purpose (Calib/Repair/Sale)', 'Instrument Dispatch Date (To GCV)',
        'Instrument Received Date (From GCV)', 'Instrument Dispatch Date (To Client)',
        'Engineer Name', 'Status', 'Barcode No.'
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = 'SRC Track'
    ws.append(headers)
    for index, track in enumerate(tracks, start=1):
        ws.append([
            index, track.month, track.src_no, track.job_no, track.instrument_name,
            track.instrument_range, track.asset_serial_no, track.client_company_name,
            track.instrument_qty, track.purpose, _fmt_date(track.dispatch_date_to_gc),
            _fmt_date(track.received_date), _fmt_date(track.dispatch_date_to_client),
            track.engineer_name, 'Received' if track.is_received else 'Out', track.barcode_no,
        ])
    fill = PatternFill('solid', fgColor='17365D')
    font = Font(color='FFFFFF', bold=True)
    thin = Side(style='thin', color='B7C9DD')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for row in ws.iter_rows():
        for cell in row:
            cell.border = border
            cell.alignment = Alignment(vertical='center', wrap_text=True)
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    widths = [8, 10, 14, 12, 26, 18, 22, 28, 12, 20, 20, 20, 20, 18, 12, 24]
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(1, idx).column_letter].width = width
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name='SRC_Track_Register.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

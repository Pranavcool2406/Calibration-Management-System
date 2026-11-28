from datetime import datetime
from io import BytesIO
import os

from flask import Blueprint, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app import db
from app.delivery import _draw_header, _draw_wrapped, _wrapped_lines
from app.models import AppSetting, MasterInstrument, MasterTrack, MasterTrackInstrument
from app.src import _code128b_svg


master_track_bp = Blueprint('master_track', __name__, url_prefix='/master-track')


def _allowed(permission):
    return current_user.is_superadmin or current_user.has_permission(permission)


def _parse_date(value):
    return datetime.strptime(value, '%Y-%m-%d') if value else None


def _fmt_date(value):
    return value.strftime('%d-%m-%Y') if value else ''


def _barcode_payload(track):
    barcode_no = track.barcode_no or f"MASTER-{track.id:06d}"
    payload = '|'.join([
        f"BC:{barcode_no}",
        f"MASTER:{track.master_instrument_name or ''}",
        f"HNC:{track.hnc_code or ''}",
        f"LOCATION:{track.location_company_name or ''}",
        f"ENGINEER:{track.engineer_name or ''}",
        f"RECEIVER:{track.receiver_name or ''}",
        f"CONDITION:{track.instrument_condition or ''}",
        f"STATUS:{'RECEIVED' if track.is_received else 'OUT'}",
    ])
    return barcode_no, payload


def _next_master_trace_no():
    setting = AppSetting.query.filter_by(key='master_trace_next_number').with_for_update().first()
    if not setting:
        setting = AppSetting(key='master_trace_next_number', value='1')
        db.session.add(setting)
        db.session.flush()
    try:
        number = max(int(setting.value or 1), 1)
    except (TypeError, ValueError):
        number = 1
    master_trace_no = f'M{number:04d}'
    setting.value = str(number + 1)
    return master_trace_no


def _master_detail_fields(track):
    rows = list(track.instrument_rows or [])
    if not rows:
        names = (track.master_instrument_name or '').split(' | ')
        assets = (track.hnc_code or '').split(' | ')
        rows = [
            type('LegacyMasterRow', (), {
                'instrument_name': name.strip(),
                'asset_code': assets[index].strip() if index < len(assets) else '',
            })
            for index, name in enumerate(names) if name.strip()
        ]
    instrument_fields = []
    for index, row in enumerate(rows, start=1):
        instrument_fields.extend([
            (f'Master Instrument {index}', row.instrument_name or '-'),
            (f'Asset Code {index}', row.asset_code or '-'),
        ])
    return instrument_fields + [
        ('Out / Dispatch Date', _fmt_date(track.instrument_out_date) or '-'),
        ('Location / Company', track.location_company_name or '-'),
        ('Engineer Name', track.engineer_name or '-'),
        ('Received Date', _fmt_date(track.received_date) or '-'),
        ('Receiver Name', track.receiver_name or '-'),
        ('Instrument Condition', track.instrument_condition or '-'),
        ('Remarks', track.remarks or '-'),
        ('Status', 'Received' if track.is_received else 'Out'),
        ('Barcode No.', track.barcode_no or '-'),
    ]


def _draw_master_detail_pdf(track):
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    left = 14 * mm
    right = width - 14 * mm
    label_width = 28 * mm
    value_width = (right - left - 2 * label_width) / 2
    cell_padding = 4 * mm
    value_cell_width = value_width - 2 * cell_padding
    label_cell_width = label_width - 2 * cell_padding
    pairs = [
        _master_detail_fields(track)[index:index + 2]
        for index in range(0, len(_master_detail_fields(track)), 2)
    ]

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
    pages = []
    current = []
    current_height = 0
    for pair, pair_height in zip(pairs, row_heights):
        if current and current_height + pair_height > available:
            pages.append(current)
            current = []
            current_height = 0
        current.append((pair, pair_height))
        current_height += pair_height
    if current or not pages:
        pages.append(current)

    for page_no, page_rows in enumerate(pages, start=1):
        header_data = type('MasterHeader', (), {
            'challan_type': track.challan_type or 'Returnable',
        })()
        _, _, _, table_top = _draw_header(
            pdf, header_data, page_no, len(pages),
            document_title='MASTER TRACE', show_challan_type=True,
        )
        split_x = left + (right - left) * 0.65
        info_bottom = table_top - 25 * mm
        pdf.setLineWidth(0.8)
        pdf.line(split_x, table_top, split_x, info_bottom)
        pdf.line(left, info_bottom, right, info_bottom)
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(left + 6 * mm, table_top - 9 * mm, 'M/s.')
        _draw_wrapped(pdf, track.location_company_name or '-', left + 18 * mm, table_top - 9 * mm,
                      split_x - left - 22 * mm, 'Helvetica-Bold', 9.5, 11, 2)
        _draw_wrapped(pdf, '-', left + 18 * mm, table_top - 17 * mm,
                      split_x - left - 22 * mm, 'Helvetica', 8.5, 10, 2)
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(split_x + 4 * mm, table_top - 8 * mm, 'Master Trace No.')
        pdf.setFont('Helvetica-Bold', 12)
        pdf.drawString(split_x + 37 * mm, table_top - 8 * mm, track.master_trace_no or 'M0000')
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(split_x + 4 * mm, table_top - 16 * mm, 'Date :')
        pdf.setFont('Helvetica', 10)
        pdf.drawString(split_x + 37 * mm, table_top - 16 * mm, _fmt_date(track.instrument_out_date) or '-')
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(split_x + 4 * mm, table_top - 24 * mm, 'Purpose :')
        pdf.setFont('Helvetica', 9)
        pdf.drawString(split_x + 37 * mm, table_top - 24 * mm, 'Master Trace')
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
        pdf.line(left, table_bottom, left, table_top)
        pdf.line(right, table_bottom, right, table_top)
        pdf.line(left, table_bottom, right, table_bottom)
        title_bottom = table_top - section_title_height
        for x in columns[1:-1]:
            pdf.line(x, table_bottom, x, title_bottom)
        pdf.line(left, title_bottom, right, title_bottom)
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawCentredString(width / 2, table_top - 6.2 * mm, 'MASTER TRACE DETAILS')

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

        pdf.setFont('Helvetica', 8)
        pdf.setFillColorRGB(0.35, 0.4, 0.48)
        pdf.drawString(left, 18 * mm, 'Generated from Master Trace register')
        pdf.drawRightString(right, 18 * mm, f'Page {page_no} of {len(pages)}')
        pdf.setFillColorRGB(0, 0, 0)
        pdf.showPage()
    pdf.save()
    output.seek(0)
    return output


def _draw_master_register_pdf(tracks):
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    left = 14 * mm
    right = width - 14 * mm
    columns = [7, 17, 15, 14, 20, 14, 24, 15, 15, 15, 15, 11]
    columns = [value * mm for value in columns]
    headings = ['Sr.', 'Master Trace No.', 'Type', 'Out Date', 'Master Instrument', 'Asset Code', 'Location / Company', 'Engineer', 'Received', 'Receiver', 'Condition', 'Status']
    rows = []
    for index, track in enumerate(tracks, start=1):
        rows.append([
            str(index), track.master_trace_no or 'M0000', track.challan_type or 'Returnable',
            _fmt_date(track.instrument_out_date) or '-', track.master_instrument_name or '-',
            track.hnc_code or '-', track.location_company_name or '-', track.engineer_name or '-',
            _fmt_date(track.received_date) or '-', track.receiver_name or '-', track.instrument_condition or '-',
            'Received' if track.is_received else 'Out',
        ])
    font_size = 6.4
    leading = 7.2
    header_height = 13 * mm
    padding = 2.2 * mm
    usable_width = right - left
    x_positions = [left]
    for column_width in columns:
        x_positions.append(x_positions[-1] + column_width)
    # Keep the shared outer boundaries exact even if rounding differs by a fraction.
    x_positions[-1] = right

    def row_height(values):
        return max(8 * mm, max(
            len(_wrapped_lines(str(value), max(x_positions[i + 1] - x_positions[i] - 2 * padding, 5 * mm), 'Helvetica', font_size))
            for i, value in enumerate(values)
        ) * leading + 2 * padding)

    pages = []
    current = []
    current_height = 0
    available = height - 12 * mm - 40 * mm - 18 * mm - header_height
    for row in rows:
        height_needed = row_height(row)
        if current and current_height + height_needed > available:
            pages.append(current)
            current = []
            current_height = 0
        current.append((row, height_needed))
        current_height += height_needed
    if current or not pages:
        pages.append(current)

    for page_no, page_rows in enumerate(pages, start=1):
        header_data = type('MasterHeader', (), {'challan_type': None})()
        _, _, _, table_top = _draw_header(
            pdf, header_data, page_no, len(pages),
            document_title='MASTER TRACE', show_challan_type=False,
        )
        table_bottom = table_top - header_height - sum(height for _, height in page_rows)
        pdf.setLineWidth(0.6)
        pdf.line(left, table_bottom, left, table_top)
        pdf.line(right, table_bottom, right, table_top)
        pdf.line(left, table_top, right, table_top)
        pdf.line(left, table_top - header_height, right, table_top - header_height)
        for x in x_positions[1:-1]:
            pdf.line(x, table_bottom, x, table_top)
        pdf.setFont('Helvetica-Bold', font_size)
        for index, heading in enumerate(headings):
            _draw_wrapped(pdf, heading, x_positions[index] + padding, table_top - padding - leading, x_positions[index + 1] - x_positions[index] - 2 * padding, 'Helvetica-Bold', font_size, leading)

        y = table_top - header_height
        for values, item_height in page_rows:
            next_y = y - item_height
            pdf.line(left, next_y, right, next_y)
            for index, value in enumerate(values):
                cell_width = x_positions[index + 1] - x_positions[index] - 2 * padding
                lines = _wrapped_lines(str(value), cell_width, 'Helvetica', font_size)
                start_y = y - (item_height - len(lines) * leading) / 2 - leading
                _draw_wrapped(pdf, str(value), x_positions[index] + padding, start_y, cell_width, 'Helvetica', font_size, leading, len(lines))
            y = next_y
        pdf.setFont('Helvetica', 8)
        pdf.setFillColorRGB(0.35, 0.4, 0.48)
        pdf.drawString(left, 18 * mm, 'Generated from Master Trace register')
        pdf.drawRightString(right, 18 * mm, f'Page {page_no} of {len(pages)}')
        pdf.setFillColorRGB(0, 0, 0)
        pdf.showPage()
    pdf.save()
    output.seek(0)
    return output


def _set_fields(track, form):
    track.instrument_out_date = _parse_date(form.get('instrument_out_date'))
    selected_values = form.getlist('master_instrument_name')
    manual_names = form.getlist('manual_master_instrument_name')
    selected_names = []
    submitted_rows = []
    seen_rows = set()
    asset_values = form.getlist('hnc_code')
    for index, value in enumerate(selected_values):
        value = (value or '').strip()
        selected_master_id = None
        if value == '__manual__':
            value = (manual_names[index] if index < len(manual_names) else '').strip()
            if not value:
                raise ValueError(f'Manual Master Instrument Name is required for row {index + 1}.')
        else:
            master = MasterInstrument.query.filter_by(instrument_name=value).first() if value else None
            selected_master_id = master.id if master else None
        if value:
            selected_names.append(value)
            asset_code = (asset_values[index] if index < len(asset_values) else '').strip()
            row_key = (value.casefold(), asset_code.casefold())
            if row_key in seen_rows:
                raise ValueError(f'Duplicate master instrument row {index + 1}.')
            seen_rows.add(row_key)
            submitted_rows.append((value, asset_code, selected_master_id))
    selected_names = list(dict.fromkeys(selected_names))
    if not selected_names:
        selected_names = [(form.get('existing_master_instrument_name') or form.get('master_instrument_name') or '').strip()]
    track.master_instrument_name = ' | '.join(dict.fromkeys(selected_names))
    asset_codes = [row[1] for row in submitted_rows if row[1]]
    track.hnc_code = ' | '.join(asset_codes)
    track.location_company_name = (form.get('location_company_name') or '').strip()
    track.engineer_name = (form.get('engineer_name') or track.engineer_name or '').strip()
    track.remarks = (form.get('remarks') or '').strip()
    track.challan_type = (form.get('challan_type') or 'Returnable').strip()
    if not track.master_instrument_name:
        raise ValueError('Master Instrument Name is required.')
    track._submitted_instrument_rows = submitted_rows or [
        (track.master_instrument_name, track.hnc_code or '', None)
    ]


def _replace_instrument_rows(track, rows):
    track.instrument_rows.clear()
    for index, (name, asset_code, master_id) in enumerate(rows, start=1):
        track.instrument_rows.append(MasterTrackInstrument(
            instrument_name=name,
            asset_code=asset_code or None,
            master_instrument_id=master_id,
            sort_order=index,
        ))


@master_track_bp.route('/')
@login_required
def index():
    if not _allowed('view_master_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('dashboard.index'))
    query = MasterTrack.query
    filters = {
        'q': request.args.get('q', '').strip(),
        'status': request.args.get('status', '').strip(),
    }
    if filters['q']:
        like = f"%{filters['q']}%"
        query = query.filter(
            MasterTrack.master_instrument_name.ilike(like)
            | MasterTrack.hnc_code.ilike(like)
            | MasterTrack.location_company_name.ilike(like)
            | MasterTrack.engineer_name.ilike(like)
            | MasterTrack.receiver_name.ilike(like)
            | MasterTrack.instrument_condition.ilike(like)
            | MasterTrack.remarks.ilike(like)
        )
    if filters['status'] == 'received':
        query = query.filter_by(is_received=True)
    elif filters['status'] == 'out':
        query = query.filter_by(is_received=False)
    tracks = query.order_by(MasterTrack.created_at.desc(), MasterTrack.id.desc()).all()
    return render_template('master_track/index.html', tracks=tracks, filters=filters)


@master_track_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new():
    if not _allowed('create_master_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('master_track.index'))
    if request.method == 'POST':
        track = MasterTrack(created_by=current_user.id)
        try:
            _set_fields(track, request.form)
            track.master_trace_no = _next_master_trace_no()
            db.session.add(track)
            db.session.flush()
            _replace_instrument_rows(track, track._submitted_instrument_rows)
            barcode_no, _ = _barcode_payload(track)
            track.barcode_no = barcode_no
            db.session.commit()
            flash('Master Trace record saved.', 'success')
            return redirect(url_for('master_track.index'))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
    masters = MasterInstrument.query.order_by(MasterInstrument.instrument_name.asc(), MasterInstrument.id.asc()).all()
    return render_template('master_track/form.html', track=None, masters=masters)


@master_track_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit(id):
    if not _allowed('edit_master_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('master_track.index'))
    track = MasterTrack.query.get_or_404(id)
    if request.method == 'POST':
        try:
            _set_fields(track, request.form)
            _replace_instrument_rows(track, track._submitted_instrument_rows)
            db.session.commit()
            flash('Master Trace updated.', 'success')
            return redirect(url_for('master_track.index'))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
    masters = MasterInstrument.query.order_by(MasterInstrument.instrument_name.asc(), MasterInstrument.id.asc()).all()
    return render_template('master_track/form.html', track=track, masters=masters)


@master_track_bp.route('/<int:id>/received', methods=['POST'])
@login_required
def mark_received(id):
    if not _allowed('edit_master_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('master_track.index'))
    track = MasterTrack.query.get_or_404(id)
    track.engineer_name = (request.form.get('engineer_name') or track.engineer_name or '').strip()
    track.receiver_name = (request.form.get('receiver_name') or '').strip()
    track.instrument_condition = (request.form.get('instrument_condition') or '').strip()
    if not track.receiver_name:
        flash('Receiver name is required to mark master instrument as received.', 'error')
        return redirect(url_for('master_track.index'))
    track.is_received = True
    track.received_date = datetime.utcnow()
    db.session.commit()
    flash('Master instrument marked as received.', 'success')
    return redirect(url_for('master_track.index'))


@master_track_bp.route('/<int:id>/delete', methods=['POST'])
@login_required
def delete(id):
    if not _allowed('delete_master_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('master_track.index'))
    track = MasterTrack.query.get_or_404(id)
    db.session.delete(track)
    db.session.commit()
    flash('Master Trace record deleted.', 'success')
    return redirect(url_for('master_track.index'))


@master_track_bp.route('/<int:id>/barcode')
@login_required
def barcode(id):
    if not _allowed('view_master_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('master_track.index'))
    track = MasterTrack.query.get_or_404(id)
    barcode_no, payload = _barcode_payload(track)
    return render_template('master_track/barcode.html', track=track, barcode_no=barcode_no,
                           barcode_payload=payload, barcode_svg=_code128b_svg(payload))


@master_track_bp.route('/<int:id>/pdf')
@login_required
def download_record_pdf(id):
    if not _allowed('download_master_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('master_track.index'))
    track = MasterTrack.query.get_or_404(id)
    output = _draw_master_detail_pdf(track)
    safe = track.barcode_no or f'Master_Trace_{track.id}'
    return send_file(output, as_attachment=False, download_name=f'{safe}.pdf', mimetype='application/pdf')


@master_track_bp.route('/download-excel')
@login_required
def download_excel():
    if not _allowed('download_master_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('master_track.index'))
    tracks = MasterTrack.query.order_by(MasterTrack.created_at.desc(), MasterTrack.id.desc()).all()
    headers = [
        'Sr. No.', 'Instrument Out Date / Dispatch Date', 'Master Instrument Name',
        'Asset Code', 'Location (Company Name)', 'Instrument Received Date',
        'Engineer Name', 'Receiver Name', 'Instrument Condition', 'Remarks', 'Status', 'Barcode No.'
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = 'Master Trace'
    ws.append(headers)
    for index, track in enumerate(tracks, start=1):
        ws.append([
            index, _fmt_date(track.instrument_out_date), track.master_instrument_name,
            track.hnc_code, track.location_company_name, _fmt_date(track.received_date),
            track.engineer_name, track.receiver_name, track.instrument_condition,
            track.remarks, 'Received' if track.is_received else 'Out', track.barcode_no,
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
    widths = [9, 22, 30, 18, 28, 22, 18, 18, 18, 20, 12, 24]
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(1, idx).column_letter].width = width
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name='Master_Trace_Register.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@master_track_bp.route('/download-pdf')
@login_required
def download_pdf():
    if not _allowed('download_master_track'):
        flash('Access denied.', 'error')
        return redirect(url_for('master_track.index'))
    tracks = MasterTrack.query.order_by(MasterTrack.created_at.desc(), MasterTrack.id.desc()).all()
    output = _draw_master_register_pdf(tracks)
    return send_file(output, as_attachment=True, download_name='Master_Trace_Register.pdf', mimetype='application/pdf')

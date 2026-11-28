from datetime import datetime
from io import BytesIO
import os
import re
import textwrap

from flask import Blueprint, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from app import db
from app.models import AppSetting, DeliveryChallan, DeliveryChallanItem, Instrument


delivery_bp = Blueprint('delivery', __name__, url_prefix='/delivery-challan')


def _require_permission(permission):
    if current_user.is_superadmin or current_user.has_permission(permission):
        return True
    flash('Access denied.', 'error')
    return False


def _next_challan_no():
    prefix = AppSetting.get_value('dc_prefix', '')
    try:
        next_no = int(AppSetting.get_value('dc_next_number', '1557'))
    except (TypeError, ValueError):
        next_no = 1557
    return f'{prefix}{next_no}', next_no


def _bump_challan_no(current_number):
    try:
        next_no = int(AppSetting.get_value('dc_next_number', '1557'))
    except (TypeError, ValueError):
        next_no = 1557
    if current_number >= next_no:
        AppSetting.set_value('dc_next_number', current_number + 1)


def _parse_date(value):
    if not value:
        return datetime.utcnow()
    return datetime.strptime(value, '%Y-%m-%d')


def _usable_serial(value):
    value = (value or '').strip()
    return value if value and value.casefold() not in {'-', '--', '---', '----', 'n/a', 'na'} else ''


def _display_particulars(value):
    """Hide an old empty Asset/Serial prefix without changing real item text."""
    text = str(value or '').strip()
    text = re.sub(r'\s*\|\s*\.\s*$', '', text)
    text = re.sub(r'Asset/Serial:\s*(?:[-–—]+|n/?a|null|none)\s*(?:\|\s*)?', '', text, flags=re.I)
    name_only = re.match(r'^Asset/Serial:\s*([^|]+)$', text, flags=re.I)
    if name_only and not re.search(r'\d', name_only.group(1)):
        return name_only.group(1).strip()
    return text.strip(' |')


def _collect_items(form):
    particulars = form.getlist('particulars[]')
    asset_serials = form.getlist('asset_serial[]')
    instrument_ids = form.getlist('instrument_id[]')
    quantities = form.getlist('quantity[]')
    remarks = form.getlist('remarks[]')
    items = []
    for index, particular in enumerate(particulars, start=1):
        particular = (particular or '').strip()
        asset_serial = asset_serials[index - 1].strip() if index - 1 < len(asset_serials) else ''
        asset_serial = _usable_serial(asset_serial)
        instrument_id = instrument_ids[index - 1].strip() if index - 1 < len(instrument_ids) else ''
        quantity = quantities[index - 1].strip() if index - 1 < len(quantities) else ''
        remark = remarks[index - 1].strip() if index - 1 < len(remarks) else ''
        instrument = Instrument.query.get(int(instrument_id)) if instrument_id.isdigit() else None
        instrument_text = ''
        if instrument:
            instrument_text = instrument.instrument_name or ''
            # All Instruments resolves challans by serial number. When a real
            # serial exists, always persist it ahead of the asset code.
            asset_serial = _usable_serial(instrument.serial_no) or asset_serial
            if not asset_serial and _usable_serial(instrument.asset_code):
                if (instrument.asset_code or '').strip().casefold() != (instrument.instrument_name or '').strip().casefold():
                    asset_serial = instrument.asset_code
        parts = []
        if asset_serial:
            parts.append(f'Asset/Serial: {asset_serial}')
        if instrument_text:
            parts.append(f'Instrument: {instrument_text}')
        if particular:
            parts.append(particular)
        combined_particular = ' | '.join(parts)
        if not combined_particular and not quantity and not remark:
            continue
        if not combined_particular:
            raise ValueError(f'Row {index}: Item particulars are required.')
        items.append({
            'sr_no': len(items) + 1,
            'particulars': combined_particular,
            'quantity': quantity,
            'remarks': remark,
        })
    if not items:
        raise ValueError('Add at least one challan item.')
    return items


@delivery_bp.route('/')
@login_required
def index():
    if not _require_permission('view_delivery_challan'):
        return redirect(url_for('dashboard.index'))
    query = DeliveryChallan.query
    filters = {
        'challan_no': request.args.get('challan_no', '').strip(),
        'customer_name': request.args.get('customer_name', '').strip(),
        'start_date': request.args.get('start_date', '').strip(),
        'end_date': request.args.get('end_date', '').strip(),
    }
    if filters['challan_no']:
        query = query.filter(DeliveryChallan.challan_no.ilike(f"%{filters['challan_no']}%"))
    if filters['customer_name']:
        query = query.filter(DeliveryChallan.customer_name.ilike(f"%{filters['customer_name']}%"))
    if filters['start_date']:
        query = query.filter(DeliveryChallan.challan_date >= _parse_date(filters['start_date']))
    if filters['end_date']:
        query = query.filter(DeliveryChallan.challan_date < _parse_date(filters['end_date']).replace(hour=23, minute=59, second=59))
    page = max(request.args.get('page', 1, type=int), 1)
    ordered_query = query.order_by(DeliveryChallan.challan_date.desc(), DeliveryChallan.id.desc())
    pagination = ordered_query.paginate(page=page, per_page=10, error_out=False)
    if pagination.pages and page > pagination.pages:
        pagination = ordered_query.paginate(page=pagination.pages, per_page=10, error_out=False)
    return render_template(
        'delivery/index.html',
        challans=pagination.items,
        filters=filters,
        pagination=pagination,
    )


@delivery_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new():
    if not _require_permission('create_delivery_challan'):
        return redirect(url_for('delivery.index'))
    if request.method == 'POST':
        try:
            items = _collect_items(request.form)
            challan_no = (request.form.get('challan_no') or '').strip()
            generated_no, number_value = _next_challan_no()
            if not challan_no:
                challan_no = generated_no
            if DeliveryChallan.query.filter_by(challan_no=challan_no).first():
                raise ValueError('Challan No. already exists.')
            challan = DeliveryChallan(
                challan_no=challan_no,
                challan_date=_parse_date(request.form.get('challan_date')),
                customer_name=(request.form.get('customer_name') or '').strip(),
                customer_address=(request.form.get('customer_address') or '').strip(),
                purpose=(request.form.get('purpose') or '').strip(),
                challan_type=request.form.get('challan_type') or 'Returnable',
                receiver_name=(request.form.get('receiver_name') or '').strip(),
                prepared_by=(request.form.get('prepared_by') or '').strip(),
                issued_by=(request.form.get('issued_by') or '').strip(),
                notes=(request.form.get('notes') or '').strip(),
                created_by=current_user.id,
            )
            if not challan.customer_name:
                raise ValueError('M/s customer name is required.')
            db.session.add(challan)
            db.session.flush()
            for item in items:
                db.session.add(DeliveryChallanItem(challan_id=challan.id, **item))
            if challan_no == generated_no:
                _bump_challan_no(number_value)
            db.session.commit()
            flash('Delivery Challan generated successfully.', 'success')
            return redirect(url_for('delivery.view', id=challan.id))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
    challan_no, _ = _next_challan_no()
    src_instruments = Instrument.query.order_by(Instrument.created_at.desc()).limit(500).all()
    return render_template('delivery/form.html', challan=None, is_edit=False, challan_no=challan_no,
                           today=datetime.utcnow().strftime('%Y-%m-%d'), src_instruments=src_instruments)


@delivery_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit(id):
    if not _require_permission('create_delivery_challan'):
        return redirect(url_for('delivery.index'))
    challan = DeliveryChallan.query.get_or_404(id)
    if request.method == 'POST':
        try:
            items = _collect_items(request.form)
            challan.challan_no = (request.form.get('challan_no') or '').strip()
            challan.challan_date = _parse_date(request.form.get('challan_date'))
            challan.customer_name = (request.form.get('customer_name') or '').strip()
            challan.customer_address = (request.form.get('customer_address') or '').strip()
            challan.purpose = (request.form.get('purpose') or '').strip()
            challan.challan_type = request.form.get('challan_type') or 'Returnable'
            challan.receiver_name = (request.form.get('receiver_name') or '').strip()
            challan.prepared_by = (request.form.get('prepared_by') or '').strip()
            challan.issued_by = (request.form.get('issued_by') or '').strip()
            challan.notes = (request.form.get('notes') or '').strip()
            if not challan.customer_name:
                raise ValueError('M/s customer name is required.')
            DeliveryChallanItem.query.filter_by(challan_id=challan.id).delete(synchronize_session=False)
            for item in items:
                db.session.add(DeliveryChallanItem(challan_id=challan.id, **item))
            db.session.commit()
            flash('Delivery Challan updated successfully.', 'success')
            return redirect(url_for('delivery.view', id=challan.id))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
    src_instruments = Instrument.query.order_by(Instrument.created_at.desc()).limit(500).all()
    return render_template('delivery/form.html', challan=challan, is_edit=True,
                           challan_no=challan.challan_no,
                           today=challan.challan_date.strftime('%Y-%m-%d') if challan.challan_date else '',
                           src_instruments=src_instruments)


@delivery_bp.route('/<int:id>')
@login_required
def view(id):
    if not _require_permission('view_delivery_challan'):
        return redirect(url_for('dashboard.index'))
    challan = DeliveryChallan.query.get_or_404(id)
    return render_template('delivery/view.html', challan=challan)


@delivery_bp.route('/<int:id>/pdf')
@login_required
def download_pdf(id):
    if not _require_permission('download_delivery_challan'):
        return redirect(url_for('delivery.index'))
    challan = DeliveryChallan.query.get_or_404(id)
    pdf_bytes = _build_challan_pdf(challan)
    safe = ''.join(ch if ch.isalnum() or ch in ('-', '_') else '_' for ch in challan.challan_no)
    return send_file(
        BytesIO(pdf_bytes),
        as_attachment=False,
        download_name=f'Delivery_Challan_{safe}.pdf',
        mimetype='application/pdf',
    )


def _draw_wrapped(c, text, x, y, width, font='Helvetica', size=9, leading=11, max_lines=4):
    c.setFont(font, size)
    lines = _wrapped_lines(text, width, font, size)
    for line in lines[:max_lines]:
        c.drawString(x, y, line)
        y -= leading
    return y


def _wrapped_lines(text, width, font='Helvetica', size=9):
    lines = []
    for paragraph in str(text or '').splitlines() or ['']:
        current = ''
        for word in paragraph.split():
            candidate = f'{current} {word}'.strip()
            if current and stringWidth(candidate, font, size) > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        lines.append(current)
    return lines or ['']


def _checkbox(c, x, y, checked=False):
    c.rect(x, y, 5 * mm, 5 * mm)
    if checked:
        c.setLineWidth(1.4)
        c.line(x + 1 * mm, y + 2.5 * mm, x + 2.3 * mm, y + 1 * mm)
        c.line(x + 2.3 * mm, y + 1 * mm, x + 4.4 * mm, y + 4 * mm)
        c.setLineWidth(0.8)


def _draw_header(
    c, challan, page_no, total_pages, document_title='CHALLAN', show_challan_type=True,
    logo_width=24 * mm, logo_height=24 * mm, logo_x_offset=6 * mm, logo_y_offset=27 * mm,
    outward_no=None,
):
    width, height = A4
    left = 14 * mm
    right = width - 14 * mm
    top = height - 12 * mm
    c.setLineWidth(1.1)
    c.rect(left, 12 * mm, right - left, top - 12 * mm)

    logo_path = os.path.join(os.path.dirname(__file__), 'static', 'gc-logo-base.png')
    if os.path.exists(logo_path):
        c.drawImage(
            logo_path,
            left + logo_x_offset,
            top - logo_y_offset,
            width=logo_width,
            height=logo_height,
            preserveAspectRatio=True,
            mask='auto',
        )

    c.setFont('Helvetica-Bold', 19)
    c.drawCentredString(width / 2, top - 10 * mm, 'GLOBAL CALIBRATION PVT. LTD.')
    c.setFont('Helvetica-Bold', 7.5)
    c.drawCentredString(width / 2, top - 17 * mm, 'Address 1: 149 & 150, FF, Ashoka Plaza Software Corporate Park, Survey No. 32/2,')
    c.drawCentredString(width / 2, top - 21 * mm, 'Nagar Road, Viman Nagar Pune - 411014')
    c.drawCentredString(width / 2, top - 25 * mm, 'Address 2 : Plot No E-69, MIDC Ranjangaon, Tal-Shirur, Pune-412220.')
    c.drawCentredString(width / 2, top - 30 * mm, 'Mob : +918830477668 | E-mail : gcpune@globalcalibration.com')

    title_box_width = 29 * mm
    title_font_size = 12 if document_title == 'CHALLAN' else min(
        12,
        (title_box_width - 4 * mm) / stringWidth(document_title, 'Helvetica-Bold', 1),
    )
    c.setFillColor(colors.HexColor('#25316D'))
    c.rect(right - 5 * mm - title_box_width, top - 14 * mm, title_box_width, 9 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont('Helvetica-Bold', title_font_size)
    c.drawCentredString(right - 5 * mm - title_box_width / 2, top - 11.2 * mm, document_title)
    c.setFillColor(colors.black)

    if show_challan_type:
        c.setFont('Helvetica', 10)
        c.drawString(right - 34 * mm, top - 24 * mm, 'Returnable')
        _checkbox(c, right - 9 * mm, top - 26 * mm, challan.challan_type == 'Returnable')
        c.drawString(right - 34 * mm, top - 34 * mm, 'Non Returnable')
        _checkbox(c, right - 9 * mm, top - 36 * mm, challan.challan_type == 'Non Returnable')

    if outward_no:
        c.setFont('Helvetica', 9)
        c.drawRightString(right - 5 * mm, top - 18.5 * mm, f'Outward No.: {outward_no}')

    header_bottom = top - 40 * mm
    c.line(left, header_bottom, right, header_bottom)
    return left, right, top, header_bottom


def _build_challan_pdf(challan):
    output = BytesIO()
    c = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    items = list(challan.items)
    left = 14 * mm
    right = width - 14 * mm
    table_bottom = 83 * mm
    table_header_height = 12 * mm
    table_width = right - left
    col_sr = left + table_width * 0.08
    col_item = col_sr + table_width * 0.60
    col_qty = col_item + table_width * 0.12
    cell_padding = 4 * mm
    cell_widths = (
        col_item - col_sr - 2 * cell_padding,
        col_qty - col_item - 2 * cell_padding,
        right - col_qty - 2 * cell_padding,
    )

    def _item_row_height(item):
        text_values = (
            _display_particulars(item.particulars),
            item.quantity,
            item.remarks,
        )
        line_count = max(
            len(_wrapped_lines(value, cell_widths[index], size=8.2))
            for index, value in enumerate(text_values)
        )
        # Keep one-line rows compact while allowing wrapped content to grow.
        return max(8 * mm, line_count * 8.2 + 8)

    usable_height = (height - 12 * mm - 40 * mm - 25 * mm) - table_header_height - table_bottom
    pages = []
    current_page = []
    current_height = 0
    for item in items:
        row_height = _item_row_height(item)
        if current_page and current_height + row_height > usable_height:
            pages.append(current_page)
            current_page = []
            current_height = 0
        current_page.append(item)
        current_height += row_height
    if current_page or not pages:
        pages.append(current_page)

    for page_no, page_items in enumerate(pages, start=1):
        left, right, top, header_bottom = _draw_header(c, challan, page_no, len(pages))
        split_x = col_item
        info_bottom = header_bottom - 25 * mm
        c.line(split_x, header_bottom, split_x, info_bottom)
        c.line(left, info_bottom, right, info_bottom)

        c.setFont('Helvetica-Bold', 11)
        c.drawString(left + 6 * mm, header_bottom - 9 * mm, 'M/s.')
        _draw_wrapped(c, challan.customer_name, left + 18 * mm, header_bottom - 9 * mm, split_x - left - 22 * mm, 'Helvetica-Bold', 10, 12, 1)
        _draw_wrapped(c, challan.customer_address, left + 18 * mm, header_bottom - 17 * mm, split_x - left - 22 * mm, 'Helvetica', 8.5, 10, 2)

        c.setFont('Helvetica-Bold', 10)
        c.drawString(split_x + 4 * mm, header_bottom - 8 * mm, 'Challan No.')
        c.setFont('Helvetica-Bold', 13)
        c.drawString(split_x + 31 * mm, header_bottom - 8 * mm, challan.challan_no)
        c.setFont('Helvetica-Bold', 10)
        c.drawString(split_x + 4 * mm, header_bottom - 16 * mm, 'Date :')
        c.setFont('Helvetica', 10)
        c.drawString(split_x + 31 * mm, header_bottom - 16 * mm, challan.challan_date.strftime('%d-%m-%Y'))
        c.setFont('Helvetica-Bold', 10)
        c.drawString(split_x + 4 * mm, header_bottom - 24 * mm, 'Purpose :')
        c.setFont('Helvetica', 9)
        c.drawString(split_x + 31 * mm, header_bottom - 24 * mm, challan.purpose or '')

        table_top = info_bottom
        c.setLineWidth(0.6)
        c.line(left, table_top - 12 * mm, right, table_top - 12 * mm)
        row_heights = [_item_row_height(item) for item in page_items]
        row_bottom = table_top - table_header_height - sum(row_heights)
        for x in (col_sr, col_item, col_qty):
            c.line(x, table_top, x, row_bottom)
        c.line(left, row_bottom, right, row_bottom)

        c.setFont('Helvetica-Bold', 10)
        c.drawCentredString(left + (col_sr - left) / 2, table_top - 4.5 * mm, 'Sr.')
        c.drawCentredString(left + (col_sr - left) / 2, table_top - 9 * mm, 'No.')
        c.drawCentredString((col_sr + col_item) / 2, table_top - 7.1 * mm, "Item's Particulars")
        c.drawCentredString((col_item + col_qty) / 2, table_top - 7.1 * mm, 'Quantity')
        c.drawCentredString((col_qty + right) / 2, table_top - 7.1 * mm, 'Remarks')

        y = table_top - table_header_height
        for item, row_h in zip(page_items, row_heights):
            next_y = y - row_h
            c.line(left, next_y, right, next_y)
            line_values = (
                _display_particulars(item.particulars),
                item.quantity,
                item.remarks,
            )
            line_counts = [
                len(_wrapped_lines(value, cell_widths[index], size=8.2))
                for index, value in enumerate(line_values)
            ]
            text_height = max(line_counts) * 8.2
            start_y = y - (row_h - text_height) / 2 - 8.2
            c.setFont('Helvetica', 9)
            c.drawCentredString(left + (col_sr - left) / 2, y - row_h / 2 - 3, str(item.sr_no))
            _draw_wrapped(c, line_values[0], col_sr + cell_padding, start_y, cell_widths[0], 'Helvetica', 8.2, 8.2, line_counts[0])
            for line_index, line in enumerate(_wrapped_lines(line_values[1], cell_widths[1], 'Helvetica', 8.2)):
                c.drawCentredString((col_item + col_qty) / 2, start_y - line_index * 8.2, line)
            _draw_wrapped(c, line_values[2], col_qty + cell_padding, start_y, cell_widths[2], 'Helvetica', 8.2, 8.2, line_counts[2])
            y = next_y

        c.setLineWidth(1.1)
        c.setFont('Helvetica-Bold', 8.5)
        c.drawString(left + 5 * mm, table_bottom - 7 * mm, 'If any discrepancy regarding above materials must be notify with in 24 working hours from the date of challan.')
        c.drawString(left + 5 * mm, table_bottom - 12 * mm, "Received the above item's in satisfactory condition.")
        c.line(left, table_bottom - 17 * mm, right, table_bottom - 17 * mm)

        c.setFont('Helvetica-Bold', 14)
        c.drawRightString(right - 12 * mm, table_bottom - 32 * mm, 'For Global Calibration Pvt. Ltd.')
        c.setFont('Helvetica-Bold', 10)
        c.drawString(left + 12 * mm, 24 * mm, "Receiver's Name & sign.")
        c.drawCentredString(width / 2, 24 * mm, 'Prepared by')
        c.drawCentredString(right - 45 * mm, 28 * mm, 'Checked & issued by')
        c.drawCentredString(right - 45 * mm, 23 * mm, '(Customer Care Cell)')
        c.setFont('Helvetica', 8)
        c.drawRightString(right - 4 * mm, 16 * mm, f'Page {page_no} of {len(pages)}')
        c.showPage()

    c.save()
    return output.getvalue()

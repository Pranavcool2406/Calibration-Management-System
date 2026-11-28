# from flask import Blueprint, render_template, request, redirect, url_for, flash, send_file, current_app
# from flask_login import login_required, current_user
# from app.models import Instrument, CalibrationRecord
# import pdfkit
# import tempfile
import subprocess
# import os
import re
import tempfile
import shutil
# from datetime import datetime
# from functools import wraps

# reports_bp = Blueprint('reports', __name__, url_prefix='/reports')

# # ---------- wkhtmltopdf config ----------
# WKHTMLTOPDF_PATH = r'C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe'
# config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH) if os.path.exists(WKHTMLTOPDF_PATH) else None

# # ---------- Upload folder for custom templates ----------
# UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'templates', 'reports', 'custom')
# ALLOWED_EXTENSIONS = {'html'}

# def allowed_file(filename):
#     return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# def ensure_upload_folder():
#     """Create the custom templates folder if it doesn't exist."""
#     os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# # ---------- Permission decorator ----------
# def require_permission(perm):
#     def decorator(f):
#         @wraps(f)
#         def decorated(*args, **kwargs):
#             if not current_user.has_permission(perm):
#                 flash('Access denied.', 'error')
#                 return redirect(url_for('dashboard.index'))
#             return f(*args, **kwargs)
#         return decorated
#     return decorator

# # ---------- Routes ----------
# @reports_bp.route('/')
# @login_required
# @require_permission('view_reports')
# def index():
#     instruments = Instrument.query.filter_by(status='APPROVED').order_by(Instrument.created_at.desc()).all()
#     return render_template('reports/index.html', instruments=instruments)


# @reports_bp.route('/download/<int:instrument_id>')
# @login_required
# @require_permission('download_reports')
# def download_pdf(instrument_id):
#     instrument = Instrument.query.get_or_404(instrument_id)
#     if instrument.status != 'APPROVED':
#         flash('Certificate not approved yet.', 'error')
#         return redirect(url_for('reports.index'))

#     record = instrument.calibration_record
#     if not record:
#         flash('No calibration data found.', 'error')
#         return redirect(url_for('reports.index'))

#     # Choose template: custom if exists, else default
#     ensure_upload_folder()
#     custom_template = os.path.join(UPLOAD_FOLDER, 'custom_certificate.html')
#     if os.path.exists(custom_template):
#         template_name = 'reports/custom/custom_certificate.html'
#     else:
#         template_name = 'reports/certificate_template.html'

#     rendered_html = render_template(template_name,
#                                     instrument=instrument,
#                                     record=record,
#                                     now=datetime.utcnow())

#     # Generate PDF
#     with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp_file:
#         pdf_path = tmp_file.name

#     options = {
#         'page-size': 'A4',
#         'margin-top': '15mm',
#         'margin-right': '15mm',
#         'margin-bottom': '15mm',
#         'margin-left': '15mm',
#         'encoding': 'UTF-8',
#         'enable-local-file-access': None
#     }

#     if config:
#         pdfkit.from_string(rendered_html, pdf_path, options=options, configuration=config)
#     else:
#         pdfkit.from_string(rendered_html, pdf_path, options=options)

#     filename = f"Calibration_Certificate_{instrument.src_no}_{instrument.instrument_name}.pdf"
#     return send_file(pdf_path, as_attachment=True, download_name=filename, mimetype='application/pdf')


# @reports_bp.route('/upload-format', methods=['GET', 'POST'])
# @login_required
# @require_permission('manage_settings')
# def upload_format():
#     ensure_upload_folder()
#     if request.method == 'POST':
#         if 'template_file' not in request.files:
#             flash('No file selected', 'error')
#             return redirect(url_for('reports.upload_format'))
#         file = request.files['template_file']
#         if file.filename == '':
#             flash('No file selected', 'error')
#             return redirect(url_for('reports.upload_format'))
#         if file and allowed_file(file.filename):
#             filepath = os.path.join(UPLOAD_FOLDER, 'custom_certificate.html')
#             file.save(filepath)
#             flash('Report format uploaded successfully!', 'success')
#         else:
#             flash('Only .html files allowed', 'error')
#         return redirect(url_for('reports.upload_format'))

#     custom_exists = os.path.exists(os.path.join(UPLOAD_FOLDER, 'custom_certificate.html'))
#     return render_template('reports/upload_format.html', custom_exists=custom_exists)


# @reports_bp.route('/reset-format')
# @login_required
# @require_permission('manage_settings')
# def reset_format():
#     custom_file = os.path.join(UPLOAD_FOLDER, 'custom_certificate.html')
#     if os.path.exists(custom_file):
#         os.remove(custom_file)
#         flash('Reset to default certificate template.', 'success')
#     return redirect(url_for('reports.upload_format'))





from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, send_file, current_app)
from flask_login import login_required, current_user
from io import BytesIO
from datetime import datetime
from functools import wraps
import os
from datetime import date
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.drawing.image import Image as ExcelImage
from copy import copy
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
 
# ── xhtml2pdf import (graceful fallback) ─────────────────────────────────────
try:
    from xhtml2pdf import pisa
    XHTML2PDF_AVAILABLE = True
except ImportError:
    XHTML2PDF_AVAILABLE = False
 
reports_bp = Blueprint('reports', __name__, url_prefix='/reports')
 
# ── Custom template upload folder ─────────────────────────────────────────────
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'templates', 'reports', 'custom')
ALLOWED_EXTENSIONS = {'html', 'xlsx'}
EXCEL_TEMPLATE = os.path.join(UPLOAD_FOLDER, 'calibration_template.xlsx')
REFERENCE_ACCREDITATION = 'CC-3640'
REFERENCE_AUTHORIZED_BY = 'Nageshwar Sharma'
REFERENCE_ISSUE_DATE = '04/07/23'

XLSX_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
ET.register_namespace('', XLSX_NS)
 
 
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
 
 
def ensure_upload_folder():
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
 
 
# ── Permission decorator ──────────────────────────────────────────────────────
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
 
 
# ── PDF helper ────────────────────────────────────────────────────────────────
def _html_to_pdf(html_string):
    """
    Convert an HTML string to PDF bytes using xhtml2pdf (pisa).
    Returns (pdf_bytes, error_string | None).
    """
    pdf_buffer = BytesIO()
    result = pisa.CreatePDF(
        src=html_string,
        dest=pdf_buffer,
        encoding='utf-8',
    )
    if result.err:
        return None, f"xhtml2pdf error code {result.err}"
    pdf_buffer.seek(0)
    return pdf_buffer.getvalue(), None
 
 


def _safe_template_stem(instrument):
    name = instrument.instrument_name or 'calibration_template'
    return ''.join(ch if ch.isalnum() else '_' for ch in name.lower()).strip('_')


def _match_key(value):
    import re
    text = str(value or '').lower()
    text = text.replace('gauage', 'guage').replace('gauge', 'guage')
    return re.sub(r'[^a-z0-9]+', '', text)


def _column_key(value, fallback):
    import re
    key = re.sub(r'[^a-z0-9]+', '_', str(value or '').strip().lower()).strip('_')
    return key or f'column_{fallback}'


def _metadata_key(value):
    return re.sub(r'[^a-z0-9]+', '', str(value or '').strip().lower())


def _configured_cc_number():
    """Read the configurable CC number while preserving the existing default."""
    try:
        from .models import AppSetting
        value = AppSetting.get_value('cc_number', REFERENCE_ACCREDITATION)
    except Exception:
        value = REFERENCE_ACCREDITATION
    return str(value or REFERENCE_ACCREDITATION).strip() or REFERENCE_ACCREDITATION


def _set_metadata_in_workbook(wb, instrument, record):
    """Fill common certificate fields in the selected instrument workbook."""
    metadata = {
        'certificateno': record.certificate_no or '',
        'srcno': instrument.src_no or '',
        'jobno': instrument.job_no or '',
        'ulrno': record.ulr_no or '',
        'customer': instrument.customer_name or instrument.vendor_name or '',
        'instrumentname': instrument.instrument_name or '',
        'assetcode': instrument.asset_code or '',
        'serialno': instrument.serial_no or '',
        'make': instrument.make or '',
        'model': instrument.model or '',
        'range': instrument.inst_range or '',
        'accuracy': instrument.accuracy or '',
        'leastcountresolution': instrument.least_count or instrument.resolution or '',
        'calibrationdate': _fmt_date(record.date_of_calibration),
        'duedate': _fmt_date(record.suggested_due_date),
        'srcdate': _fmt_date(instrument.src_date),
        'receiptdate': _fmt_date(instrument.receipt_date),
        'certificateissuedate': _fmt_date(record.date_of_certificate_issue),
        'condition': instrument.inst_condition or 'OK',
        'calibrationlocation': record.calibration_location or instrument.calibration_location or '',
        'procedure': record.procedure_std or '',
        'discipline': instrument.discipline or '',
        'group': instrument.discipline or '',
        'temperature': record.env_temperature or '',
        'humidity': record.humidity or '',
    }
    aliases = {
        'certificateno': ('certificateno', 'certificatenumber'),
        'srcno': ('srcno', 'srcnumber', 'servicereceiptcertificate'),
        'jobno': ('jobno', 'jobnumber'),
        'ulrno': ('ulrno', 'ulrnumber'),
        'customer': ('customer', 'customername', 'company'),
        'instrumentname': ('instrumentname',),
        'assetcode': ('assetcode', 'hnccode', 'id'),
        'serialno': ('serialno', 'serialnumber', 'instrumentsrno'),
        'make': ('make',),
        'model': ('model',),
        'range': ('range', 'measurementrange'),
        'accuracy': ('accuracy',),
        'leastcountresolution': ('leastcountresolution', 'leastcount', 'resolution'),
        'calibrationdate': ('calibrationdate', 'caldate'),
        'duedate': ('duedate', 'nextcalibrationdate', 'calibrationduedate'),
        'srcdate': ('srcdate',),
        'receiptdate': ('instreceiptdate', 'receiptdate'),
        'certificateissuedate': ('dateofcertificateissue', 'certificateissuedate'),
        'condition': ('instconditionatrecipt', 'instconditionatreceipt', 'conditionatreceipt'),
        'calibrationlocation': ('calibrationcarriedoutat',),
        'procedure': ('procedurestd', 'calibrationprocedurenoisstd'),
        'discipline': ('discipline',),
        'group': ('group',),
        'temperature': ('temperature',),
        'humidity': ('humidity',),
    }
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                label = _metadata_key(cell.value)
                if not label:
                    continue
                field = next(
                    (key for key, names in aliases.items()
                     if any(label == name or label.startswith(name) for name in names)),
                    None,
                )
                if cell.row > 21:
                    continue
                # Fixed-format certificate workbooks have merged value cells.
                # Let the exact layout writer below own these fields; otherwise
                # the generic scan can write a duplicate value beside the label.
                if field in metadata and field in {
                    'certificateno', 'srcno', 'jobno', 'ulrno', 'instrumentname',
                    'customer', 'procedure',
                    'assetcode', 'serialno', 'make', 'model', 'range', 'accuracy',
                    'leastcountresolution', 'calibrationdate', 'srcdate', 'duedate',
                    'receiptdate', 'certificateissuedate', 'condition',
                    'calibrationlocation', 'discipline', 'group', 'temperature',
                    'humidity',
                }:
                    continue
                value = metadata.get(field, '') if field else ''
                if not field or value in (None, ''):
                    continue
                for target_col in range(cell.column + 1, ws.max_column + 1):
                    target = ws.cell(cell.row, target_col)
                    if target.__class__.__name__ != 'MergedCell':
                        target.value = value
                        break
        _fill_fixed_certificate_fields(ws, instrument, record)


def _writable_cell(ws, row, column):
    cell = ws.cell(row, column)
    if cell.__class__.__name__ != 'MergedCell':
        return cell
    for merged in ws.merged_cells.ranges:
        if merged.min_row <= row <= merged.max_row and merged.min_col <= column <= merged.max_col:
            return ws.cell(merged.min_row, merged.min_col)
    return cell


def _fill_fixed_certificate_fields(ws, instrument, record):
    """Fill the fixed merged cells used by the supplied certificate format."""
    if not ws.max_row or not ws.max_column:
        return
    fixed_values = {
        'certificateno': record.certificate_no or '',
        'srcno': instrument.src_no or '',
        'jobno': instrument.job_no or '',
        'pageno': '01 of 01',
        'srcdate': _fmt_date(instrument.src_date),
        'ulrno': record.ulr_no or instrument.nabl_tracking_no or '',
        'dateofcalibration': _fmt_date(record.date_of_calibration),
        'instreceiptdate': _fmt_date(instrument.receipt_date),
        'dateofcertificateissue': _fmt_date(record.date_of_certificate_issue),
        'suggduedtofcalib': _fmt_date(record.suggested_due_date),
        'instconditionatrecipt': instrument.inst_condition or 'OK',
        'instrumentname': instrument.instrument_name or '',
        'make': instrument.make or '',
        'range': instrument.inst_range or '',
        'instrumentsrno': instrument.serial_no or '',
        'model': instrument.model or '',
        'lcresolution': instrument.least_count or instrument.resolution or '',
        'id': instrument.asset_code or '',
        'location': instrument.instrument_location or instrument.calibration_location or '',
        'accuracy': instrument.accuracy or '',
        'temperature': record.env_temperature or '',
        'humidity': record.humidity or '',
        'discipline': instrument.discipline or '',
        'group': instrument.discipline or '',
    }
    fixed_offsets = {
        'certificateno': 2, 'srcno': 2, 'jobno': 2, 'pageno': 2, 'ulrno': 2,
        'srcdate': 3,
        'dateofcalibration': 3, 'instreceiptdate': 3, 'dateofcertificateissue': 3,
        'suggduedtofcalib': 3, 'instconditionatrecipt': 3,
        'instrumentname': 3, 'make': 2, 'range': 2, 'instrumentsrno': 3,
        'model': 2, 'lcresolution': 2, 'id': 3, 'location': 2, 'accuracy': 2,
        'temperature': 2, 'humidity': 2, 'discipline': 1, 'group': 1,
    }
    for row in ws.iter_rows():
        for cell in row:
            label = _metadata_key(cell.value)
            if cell.row <= 21 and label in fixed_values and label in fixed_offsets:
                _writable_cell(ws, cell.row, cell.column + fixed_offsets[label]).value = fixed_values[label]
            elif cell.row <= 21 and label == 'calibrationcarriedoutat':
                _writable_cell(ws, cell.row + 1, cell.column).value = record.calibration_location or instrument.calibration_location or ''
            elif cell.row <= 21 and label == 'calibrationprocedurenoisstd':
                _writable_cell(ws, cell.row + 1, cell.column).value = record.procedure_std or ''

    # Customer Details is a merged block in the supplied certificate layout.
    # Keep its value inside that block instead of writing beside the label and
    # overwriting the adjacent SRC/date fields.
    customer_text = str(instrument.customer_name or instrument.vendor_name or '').strip()
    customer_written = False
    if customer_text:
        for row in ws.iter_rows():
            for cell in row:
                if _metadata_key(cell.value).startswith('customerdetails'):
                    target = _writable_cell(ws, cell.row, cell.column)
                    target.value = f'Customer Details :\n{customer_text}'
                    target.alignment = Alignment(horizontal='left', vertical='top', wrap_text=True, shrink_to_fit=False)
                    customer_written = True
                    break
            else:
                continue
            break
    if customer_text and not customer_written and ws.max_row >= 12 and ws.max_column >= 8:
        target = _writable_cell(ws, 12, 2)
        target.value = f'Customer Details :\n{customer_text}'
        target.alignment = Alignment(horizontal='left', vertical='top', wrap_text=True, shrink_to_fit=False)

    # Long values such as customer names and procedure references must remain
    # inside their merged cells rather than spilling into neighboring sections.
    for row in ws.iter_rows():
        for cell in row:
            if cell.__class__.__name__ == 'MergedCell' or cell.value in (None, ''):
                continue
            if cell.row <= 21 and cell.column not in {2, 3, 9, 14}:
                current = cell.alignment
                cell.alignment = Alignment(
                    horizontal=current.horizontal or 'left',
                    vertical=current.vertical or 'center',
                    text_rotation=current.text_rotation,
                    wrap_text=False,
                    shrink_to_fit=True,
                    indent=current.indent,
                )
    # The supplied reference workbook carries SRC Date in the value cell next
    # to the customer block rather than beside a text label.
    if ws['L12'].value is not None:
        _writable_cell(ws, 12, 9).value = 'SRC Date'
        _writable_cell(ws, 12, 12).value = _fmt_date(instrument.src_date)
    _fill_master_traceability(ws, record.master_traceability or [])


def _master_date(value):
    if not value:
        return ''
    if isinstance(value, (datetime, date)):
        return value.strftime('%d/%m/%Y')
    try:
        return datetime.fromisoformat(str(value)).strftime('%d/%m/%Y')
    except ValueError:
        return str(value).replace('//', '/')


def _fill_master_traceability(ws, masters):
    if not masters:
        return
    header_row = None
    header_columns = {}
    for row_number in range(1, ws.max_row + 1):
        values = {_metadata_key(ws.cell(row_number, col).value): col for col in range(1, ws.max_column + 1) if ws.cell(row_number, col).value}
        if any('traceablethroughcert' in key for key in values) and any('calibduedate' in key for key in values):
            header_row = row_number
            header_columns['instrument'] = next((col for key, col in values.items() if key == 'instrumentname'), None)
            header_columns['certificate'] = next((col for key, col in values.items() if 'traceablethroughcert' in key), None)
            header_columns['due'] = next((col for key, col in values.items() if 'calibduedate' in key), None)
            header_columns['serial'] = next((col for key, col in values.items() if key in {'sno', 'srno'}), None)
            break
    if not header_row or not header_columns.get('instrument'):
        return
    for index, master in enumerate(masters, start=1):
        row = header_row + index
        if header_columns.get('serial'):
            _writable_cell(ws, row, header_columns['serial']).value = index
        _writable_cell(ws, row, header_columns['instrument']).value = master.get('instrument_name', '')
        if header_columns.get('certificate'):
            _writable_cell(ws, row, header_columns['certificate']).value = master.get('certificate_number', '')
        if header_columns.get('due'):
            _writable_cell(ws, row, header_columns['due']).value = _master_date(master.get('due_date'))


def _ensure_workbook_header_logo(wb):
    """Add the company logo to the first sheet when the uploaded format lacks one."""
    logo_path = _static_path('gc-logo-base.png') or _static_path('gc-logo.png')
    if not logo_path or not wb.worksheets:
        return
    sheet = wb.worksheets[0]
    if getattr(sheet, '_images', None):
        return
    try:
        image = ExcelImage(logo_path)
        image.width = 72
        image.height = 72
        sheet.add_image(image, 'A1')
    except Exception:
        return


def _add_workbook_image(ws, filename, anchor, width, height):
    path = _asset_path(filename)
    if not path:
        return
    try:
        image = ExcelImage(path)
        image.width = width
        image.height = height
        image.anchor = anchor
        ws.add_image(image)
    except Exception:
        return


def _apply_reference_header_footer(ws, instrument, record):
    """Apply the supplied GCPL header/footer frame to the reference workbook."""
    if ws.max_column < 18:
        return

    def normalized(value):
        return re.sub(r'[^a-z0-9]+', '', str(value or '').lower())

    footer_label_row = None
    calibrated_col = 2
    authorized_col = 15
    for row in range(1, ws.max_row + 1):
        for cell in ws[row]:
            value = normalized(cell.value)
            if value == 'calibratedby':
                footer_label_row = row
                calibrated_col = cell.column
            elif value in {'authorisedby', 'authorizedby'}:
                authorized_col = cell.column
        if footer_label_row is not None:
            break
    if footer_label_row is None:
        return

    footer_name_row = footer_label_row + 1
    footer_bottom_row = next(
        (row for row in range(footer_name_row + 1, ws.max_row + 1)
         if any(normalized(cell.value).startswith('formatno') for cell in ws[row])),
        footer_name_row + 1,
    )

    # Remove header/footer images supplied by an older template before placing
    # the reference assets. Body images such as watermarks remain untouched.
    kept_images = []
    for image in getattr(ws, '_images', []):
        anchor = getattr(image, 'anchor', None)
        from_cell = getattr(anchor, '_from', None)
        if from_cell is not None and (from_cell.row <= 7 or from_cell.row >= footer_label_row - 1):
            continue
        kept_images.append(image)
    ws._images = kept_images

    blue = '0B3F9C'
    # The supplied banner already contains the title, address, and contacts.
    # Clear any previous cell-based copy so it cannot print underneath it.
    for row, column in ((2, 8), (4, 8), (6, 8)):
        _writable_cell(ws, row, column).value = None
    _writable_cell(ws, 7, 17).value = _configured_cc_number()
    # The reference workbook leaves several default-height spacer rows before
    # the title. Keep the header assets clear while reclaiming that unused gap.
    for row in range(4, 9):
        ws.row_dimensions[row].height = 14.5
    _add_workbook_image(ws, 'template_gc_logo.png', 'B1', 104, 93)
    _add_workbook_image(ws, 'reference_header.png', 'E1', 560, 125)
    _add_workbook_image(ws, 'template_nabl_logo.png', 'Q1', 76, 85)

    calibrated_by = getattr(getattr(record, 'approved_by_user', None), 'full_name', None)
    if calibrated_by:
        _writable_cell(ws, footer_name_row, calibrated_col).value = calibrated_by
    authorized_cell = _writable_cell(ws, footer_name_row, authorized_col)
    authorized_cell.value = REFERENCE_AUTHORIZED_BY
    bottom_range = next((item for item in ws.merged_cells.ranges
                         if item.min_row == footer_bottom_row and item.min_col <= 2), None)
    if bottom_range:
        ws.unmerge_cells(str(bottom_range))
    for merged in ('B{0}:F{0}', 'J{0}:M{0}', 'P{0}:R{0}'):
        target_range = merged.format(footer_bottom_row)
        if target_range not in {str(item) for item in ws.merged_cells.ranges}:
            ws.merge_cells(target_range)
    _writable_cell(ws, footer_bottom_row, 2).value = 'Format No.: GC/FM/023'
    _writable_cell(ws, footer_bottom_row, 10).value = 'Issue No.: 03'
    _writable_cell(ws, footer_bottom_row, 16).value = f'Issue Date: {REFERENCE_ISSUE_DATE}'
    for row, column in ((footer_name_row, calibrated_col), (footer_name_row, authorized_col),
                        (footer_bottom_row, 2), (footer_bottom_row, 10), (footer_bottom_row, 16)):
        target = _writable_cell(ws, row, column)
        target.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)


def _record_columns(record):
    columns = []
    for index, column in enumerate(record.dynamic_parameters or [], start=1):
        item = dict(column)
        item.setdefault('parameter_name', item.get('name') or f'Column {index}')
        item.setdefault('key', _column_key(item['parameter_name'], index))
        item.setdefault('display_order', index)
        columns.append(item)
    return sorted(columns, key=lambda item: item.get('display_order', 0))


def _parameter_template_for(instrument):
    from .models import CalibrationParameterTemplate
    key = _match_key(instrument.instrument_name)
    active_templates = CalibrationParameterTemplate.query.filter_by(is_active=True).all()
    for template in active_templates:
        candidates = [template.instrument_type] + (template.aliases or [])
        if any(_match_key(candidate) == key for candidate in candidates):
            return template
    for template in active_templates:
        if instrument.discipline and _match_key(template.discipline) != _match_key(instrument.discipline):
            continue
        candidates = [template.instrument_type] + (template.aliases or [])
        if any(_match_key(candidate) == key or key in _match_key(candidate) or _match_key(candidate) in key
               for candidate in candidates):
            return template
    return None


def _excel_template_for(instrument):
    ensure_upload_folder()
    parameter_template = _parameter_template_for(instrument)
    candidates = []
    if instrument.certificate_template_filename:
        certificate_name = os.path.basename(instrument.certificate_template_filename)
        candidates.extend([
            os.path.join(UPLOAD_FOLDER, certificate_name),
            os.path.join(os.path.dirname(__file__), 'templates', 'reports', 'custom', certificate_name),
            instrument.certificate_template_filename,
        ])
    stem = _safe_template_stem(instrument)
    if 'vernier' in _match_key(getattr(instrument, 'instrument_name', '')):
        candidates.append(os.path.join(UPLOAD_FOLDER, 'digital_vernier_caliper.xlsx'))
    candidates.extend([
        os.path.join(UPLOAD_FOLDER, f'{stem}.xlsx'),
    ])
    if parameter_template and parameter_template.filename:
        candidates.append(os.path.join(UPLOAD_FOLDER, parameter_template.filename))
    found = next((path for path in candidates if os.path.exists(path)), None)
    if not found:
        raise RuntimeError('Upload an Excel calibration format for this instrument before report generation.')
    return found


def _apply_report_page_setup(wb):
    for sheet in wb.worksheets:
        try:
            sheet.sheet_properties.pageSetUpPr.fitToPage = True
            sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
            sheet.page_setup.fitToWidth = 1
            sheet.page_setup.fitToHeight = 0
            sheet.page_margins.left = 0.2
            sheet.page_margins.right = 0.2
            sheet.page_margins.top = 0.25
            sheet.page_margins.bottom = 0.25
            sheet.page_setup.orientation = 'portrait'
        except Exception:
            continue
    return wb


def _render_certificate(instrument, record):
    """Pick custom template if uploaded, otherwise use built-in default."""
    ensure_upload_folder()
    custom_path = os.path.join(UPLOAD_FOLDER, 'custom_certificate.html')
    template_name = (
        'reports/custom/custom_certificate.html'
        if os.path.exists(custom_path)
        else 'reports/certificate_template.html'
    )
    return render_template(
        template_name,
        instrument=instrument,
        record=record,
        columns=[column for column in _record_columns(record) if not _is_result_column_name(column.get('parameter_name'))],
        now=datetime.utcnow(),
    )


def _cell_text(value):
    if value is None:
        return ''
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f'{value:.6f}'.rstrip('0').rstrip('.')
    return re.sub(r'\s+', ' ', str(value).strip())


def _sheet_rows_with_merged_values(ws):
    merged_lookup = {}
    for merged_range in ws.merged_cells.ranges:
        top_value = ws.cell(merged_range.min_row, merged_range.min_col).value
        for row in range(merged_range.min_row, merged_range.max_row + 1):
            for col in range(merged_range.min_col, merged_range.max_col + 1):
                merged_lookup[(row, col)] = top_value
    rows = []
    for row in ws.iter_rows():
        rows.append([merged_lookup.get((cell.row, cell.column), cell.value) for cell in row])
    return rows


def _looks_like_result_header(row):
    text = ' '.join(_cell_text(value).lower() for value in row if _cell_text(value))
    has_serial = bool(re.search(r'\b(?:s|sr|sl|serial)\s*\.?\s*(?:no|number)?\.?\b|\bsno\.?\b', text))
    has_uuc = bool(re.search(r'\b(?:uuc|duc|unit\s+under\s+calibration)\b', text))
    has_standard = bool(re.search(r'\b(?:std|standard|master)\s*(?:value|reading)?\b', text))
    has_result_field = bool(re.search(r'\b(?:error|deviation|uncert|result|remark|pass\s*/?\s*fail)\b', text))
    return has_serial and has_uuc and has_standard and has_result_field


def _combine_excel_header_rows(rows, header_index):
    header_rows = [rows[header_index]]
    if header_index + 1 < len(rows):
        next_values = [_cell_text(value) for value in rows[header_index + 1]]
        keyword_hits = sum(1 for value in next_values if re.search(r'\b(M1|M2|M3|Obs|Reading|Trial)\b', value, re.I))
        numeric_hits = sum(1 for value in next_values if re.fullmatch(r'-?\d+(\.\d+)?', value))
        if keyword_hits and numeric_hits < 2:
            header_rows.append(rows[header_index + 1])

    headers = []
    seen = set()
    max_len = max(len(row) for row in header_rows)
    for col_index in range(max_len):
        parts = []
        for row in header_rows:
            value = _cell_text(row[col_index] if col_index < len(row) else '')
            if value and value not in parts:
                parts.append(value)
        name = ' '.join(parts).strip()
        if not name:
            continue
        if headers and headers[-1].get('name') == name:
            continue
        key = _column_key(name, col_index + 1)
        base = key
        suffix = 2
        while key in seen:
            key = f'{base}_{suffix}'
            suffix += 1
        seen.add(key)
        headers.append({'name': name, 'key': key, 'col': col_index + 1})
    return headers


def _find_result_table(ws, expected_names=None):
    rows = _sheet_rows_with_merged_values(ws)
    for row_index, row in enumerate(rows, start=1):
        if not _looks_like_result_header(row):
            continue
        headers = _combine_excel_header_rows(rows, row_index - 1)
        return row_index, headers

    expected = [re.sub(r'[^a-z0-9]+', ' ', _cell_text(value).lower()).strip() for value in (expected_names or [])]
    expected = [value for value in expected if value]
    best_index = None
    best_score = -1
    keywords = ('uuc', 'duc', 'standard', 'std value', 'nominal', 'unit', 'result',
                'error', 'deviation', 'm1', 'm2', 'm3', 'observed', 'reading', 'remarks')
    for index, row in enumerate(rows[:160]):
        values = [_cell_text(value) for value in row if _cell_text(value)]
        if len(values) < 2:
            continue
        text = ' '.join(values).lower()
        if re.search(r'parameter\s*-\s*\d+', text) and len(set(values)) <= 2:
            continue
        score = sum(1 for keyword in keywords if keyword in text) + min(len(values), 10)
        if expected:
            score += sum(8 for name in expected if name in text)
        if ('std value' in text or 'standard value' in text or 'standard' in text or 'master' in text) and ('error' in text or 'deviation' in text):
            score += 30
        if 'remarks' in text:
            score += 10
        if 'uncert' in text and 'set-1' in text:
            score -= 30
        if score > best_score:
            best_index = index
            best_score = score
    if best_index is not None:
        headers = _combine_excel_header_rows(rows, best_index)
        if headers:
            return best_index + 1, headers
    return None, []


def _copy_row_style(ws, source_row, target_row):
    for col in range(1, ws.max_column + 1):
        src = ws.cell(source_row, col)
        dst = ws.cell(target_row, col)
        if src.has_style:
            dst._style = copy(src._style)
        if src.number_format:
            dst.number_format = src.number_format
        if src.alignment:
            dst.alignment = copy(src.alignment)
        if src.font:
            dst.font = copy(src.font)
        if src.fill:
            dst.fill = copy(src.fill)
        if src.border:
            dst.border = copy(src.border)


def _build_filled_workbook(instrument, record):
    """Fill entered readings into the original uploaded workbook table, preserving logo, styles, and page setup."""
    template_path = _excel_template_for(instrument)
    wb = load_workbook(template_path)
    _set_metadata_in_workbook(wb, instrument, record)
    for sheet in wb.worksheets:
        _apply_reference_header_footer(sheet, instrument, record)
    columns = _record_columns(record)
    ws = None
    header_row = None
    headers = []
    for candidate_ws in wb.worksheets:
        expected_names = [column.get('parameter_name') for column in columns]
        candidate_header_row, candidate_headers = _find_result_table(candidate_ws, expected_names)
        if candidate_header_row and candidate_headers:
            ws = candidate_ws
            wb.active = wb.worksheets.index(candidate_ws)
            header_row = candidate_header_row
            headers = candidate_headers
            break
    if not header_row or not headers:
        raise RuntimeError('Could not find result table in uploaded Excel format.')

    header_by_key = {item['key']: item for item in headers}
    row_start = header_row + 1
    readings = record.readings or []
    for offset, reading in enumerate(readings):
        row_no = row_start + offset
        if row_no > ws.max_row:
            ws.insert_rows(row_no)
            _copy_row_style(ws, row_no - 1, row_no)
        for column in columns:
            header = header_by_key.get(column.get('key'))
            if not header:
                continue
            ws.cell(row_no, header['col'], reading.get(column.get('key'), ''))

    return _apply_report_page_setup(wb)


def _build_template_excel(instrument, record):
    output = BytesIO()
    wb = _build_filled_workbook(instrument, record)
    wb.save(output)
    output.seek(0)
    return output


def _excel_pdf_with_com(xlsx_path, pdf_path):
    try:
        import win32com.client
    except Exception as exc:
        return False, f'Microsoft Excel COM not available: {exc}'

    excel = None
    workbook = None
    try:
        excel = win32com.client.DispatchEx('Excel.Application')
        excel.Visible = False
        excel.DisplayAlerts = False
        workbook = excel.Workbooks.Open(str(xlsx_path))
        for sheet in workbook.Worksheets:
            try:
                sheet.PageSetup.Zoom = False
                sheet.PageSetup.FitToPagesWide = 1
                sheet.PageSetup.FitToPagesTall = False
                sheet.PageSetup.LeftMargin = excel.InchesToPoints(0.2)
                sheet.PageSetup.RightMargin = excel.InchesToPoints(0.2)
                sheet.PageSetup.TopMargin = excel.InchesToPoints(0.25)
                sheet.PageSetup.BottomMargin = excel.InchesToPoints(0.25)
                sheet.PageSetup.Orientation = 1
            except Exception:
                continue
        workbook.ExportAsFixedFormat(0, str(pdf_path))
        return True, None
    except Exception as exc:
        return False, str(exc)
    finally:
        try:
            if workbook is not None:
                workbook.Close(False)
        except Exception:
            pass
        try:
            if excel is not None:
                excel.Quit()
        except Exception:
            pass


def _excel_pdf_with_libreoffice(xlsx_path, pdf_path):
    candidates = [
        shutil.which('soffice'),
        shutil.which('libreoffice'),
        r'C:\Program Files\LibreOffice\program\soffice.exe',
        r'C:\Program Files (x86)\LibreOffice\program\soffice.exe',
    ]
    soffice = next((item for item in candidates if item and os.path.exists(item)), None)
    if not soffice:
        return False, 'LibreOffice not available'
    out_dir = os.path.dirname(str(pdf_path))
    result = subprocess.run(
        [soffice, '--headless', '--convert-to', 'pdf', '--outdir', out_dir, str(xlsx_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=120,
    )
    generated = os.path.join(out_dir, os.path.splitext(os.path.basename(str(xlsx_path)))[0] + '.pdf')
    if result.returncode == 0 and os.path.exists(generated):
        if generated != str(pdf_path):
            os.replace(generated, str(pdf_path))
        return True, None
    return False, (result.stderr or result.stdout or 'LibreOffice PDF export failed')


def _build_template_pdf(instrument, record):
    with tempfile.TemporaryDirectory() as tmp:
        xlsx_path = os.path.join(tmp, 'filled_certificate.xlsx')
        pdf_path = os.path.join(tmp, 'filled_certificate.pdf')
        wb = _build_filled_workbook(instrument, record)
        wb.save(xlsx_path)

        ok, error = _excel_pdf_with_com(xlsx_path, pdf_path)
        if not ok:
            ok, error = _excel_pdf_with_libreoffice(xlsx_path, pdf_path)
        if not ok:
            raise RuntimeError(
                'Excel-style PDF export needs Microsoft Excel or LibreOffice installed. '
                f'Last error: {error}'
            )
        with open(pdf_path, 'rb') as handle:
            return handle.read()


def _fmt_date(value):
    if not value:
        return ''
    if isinstance(value, (datetime, date)):
        return value.strftime('%d/%m/%Y')
    return str(value)


def _first_value(*values):
    for value in values:
        if value not in (None, ''):
            return value
    return ''


def _draw_text(c, text, x, y, size=8, bold=False, color=colors.black, align='left'):
    c.setFillColor(color)
    c.setFont('Helvetica-Bold' if bold else 'Helvetica', size)
    text = str(text or '')
    if align == 'center':
        c.drawCentredString(x, y, text)
    elif align == 'right':
        c.drawRightString(x, y, text)
    else:
        c.drawString(x, y, text)
    c.setFillColor(colors.black)


def _wrap_lines(text, max_chars):
    words = str(text or '').replace('\r', '').split()
    if not words:
        return ['']
    lines, line = [], ''
    for word in words:
        candidate = f'{line} {word}'.strip()
        if len(candidate) <= max_chars:
            line = candidate
        else:
            lines.append(line)
            line = word
    lines.append(line)
    return lines


def _draw_wrapped_text(c, text, x, y, width, size=8, bold=False, leading=None, max_lines=3):
    leading = leading or size + 2
    max_chars = max(int(width / (size * 0.48)), 8)
    for line in _wrap_lines(text, max_chars)[:max_lines]:
        _draw_text(c, line, x, y, size=size, bold=bold)
        y -= leading
    return y


def _line(c, x1, y1, x2, y2, width=0.8):
    c.setLineWidth(width)
    c.line(x1, y1, x2, y2)


def _rect(c, x, y, w, h, width=0.8):
    c.setLineWidth(width)
    c.rect(x, y, w, h)


def _asset_path(filename):
    path = os.path.join(os.path.dirname(__file__), 'static', 'cert_assets', filename)
    return path if os.path.exists(path) else ''


def _static_path(filename):
    path = os.path.join(os.path.dirname(__file__), 'static', filename)
    return path if os.path.exists(path) else ''


def _draw_image_if_exists(c, path, x, y, w, h, preserve=True, mask='auto'):
    if path and os.path.exists(path):
        try:
            c.drawImage(ImageReader(path), x, y, width=w, height=h, preserveAspectRatio=preserve, mask=mask)
            return True
        except Exception:
            return False
    return False


def _draw_cell(c, x, y, w, h, label='', value='', label_w=None, size=8, value_bold=False,
               center=False, max_lines=2):
    _rect(c, x, y, w, h)
    if center:
        _draw_text(c, value or label, x + w / 2, y + h / 2 - size / 3, size=size, bold=value_bold, align='center')
        return
    label_w = label_w if label_w is not None else min(84, w * 0.42)
    text_y = y + h - 11 if h >= 22 else y + h - 7
    if label:
        _draw_text(c, label, x + 3, text_y, size=size, bold=False)
    _draw_wrapped_text(c, value, x + label_w, text_y, max(w - label_w - 4, 10), size=size,
                       bold=value_bold, max_lines=max_lines)


def _is_result_column_name(name):
    normalized = re.sub(r'[^a-z0-9]+', '', str(name or '').lower())
    return 'result' in normalized or 'passfail' in normalized or normalized in {'pass', 'fail'}


def _result_columns(record):
    columns = [column for column in _record_columns(record) if not _is_result_column_name(column.get('parameter_name'))]
    if columns:
        return columns
    return [
        {'key': 'uuc', 'parameter_name': 'UUC'},
        {'key': 'm1', 'parameter_name': 'M1'},
        {'key': 'm2', 'parameter_name': 'M2'},
        {'key': 'm3', 'parameter_name': 'M3'},
        {'key': 'mean', 'parameter_name': 'Mean'},
        {'key': 'deviation', 'parameter_name': 'Deviation'},
        {'key': 'uncertainty', 'parameter_name': 'Uncertainty'},
    ]


def _parameter_title(instrument, record):
    columns_text = ' '.join(str(col.get('parameter_name', '')) for col in _result_columns(record)).lower()
    inst_name = (instrument.instrument_name or '').lower()
    if 'temperature' in inst_name or 'c)' in columns_text:
        return 'Parameter - 1:  Temperature'
    if 'pressure' in inst_name:
        return 'Parameter - 1:  Pressure'
    if 'dimension' in columns_text or 'mm' in columns_text:
        return 'Parameter - 1:  Dimension'
    return f"Parameter - 1:  {instrument.instrument_name or 'Calibration'}"


def _build_gc_certificate_pdf(instrument, record):
    output = BytesIO()
    page_size = A4
    c = canvas.Canvas(output, pagesize=page_size)
    page_w, page_h = page_size
    left, right = 50, page_w - 50
    top = page_h - 44
    c.setTitle(f"Calibration Certificate {instrument.src_no}")

    _draw_image_if_exists(c, _asset_path('template_gc_logo.png') or _static_path('gc-logo-base.png'), left + 2, top - 71, 78, 71)
    _draw_image_if_exists(c, _asset_path('reference_header.png'), left + 72, top - 101, 420, 94)
    _draw_image_if_exists(c, _asset_path('template_nabl_logo.png'), right - 60, top - 76, 68, 75)
    _draw_text(c, _configured_cc_number() if (instrument.accreditation_type or 'NABL') == 'NABL' else '', right - 38, top - 78, size=8, align='center')
    _draw_text(c, 'Calibration Certificate', page_w / 2, top - 108, size=14, bold=True, align='center')

    y_top = top - 116
    x0, x1, x2, x3, x4 = left, left + 232, left + 326, left + 430, right
    row_h = 30
    _draw_cell(c, x0, y_top - row_h, x1 - x0, row_h, 'Certificate No.:', record.certificate_no or f'GCPL/{instrument.src_no}/{instrument.job_no}', label_w=118, size=8)
    _draw_cell(c, x1, y_top - row_h, x2 - x1, row_h, 'SRC No.:', instrument.src_no, label_w=48, size=8)
    _draw_cell(c, x2, y_top - row_h, x3 - x2, row_h, 'Job No.:', instrument.job_no, label_w=52, size=8)
    _draw_cell(c, x3, y_top - row_h, x4 - x3, row_h, 'Page No.', '01 of 01', label_w=64, size=8)
    _draw_cell(c, x0, y_top - row_h * 2, x1 - x0, row_h, 'ULR No.:', record.ulr_no or instrument.nabl_tracking_no or '', label_w=108, size=8)
    _rect(c, x1, y_top - row_h * 2, x4 - x1, row_h)

    y = y_top - row_h * 2
    detail_h = 56
    _rect(c, x0, y - detail_h, x1 - x0, detail_h)
    _draw_text(c, 'Customer Details :', x0 + 3, y - 10, size=8, bold=True)
    _draw_wrapped_text(c, f"M/s {instrument.customer_name or instrument.vendor_name or ''}", x0 + 3, y - 22, x1 - x0 - 8, size=8, bold=True, max_lines=1)
    _draw_wrapped_text(c, getattr(instrument, 'division', '') or getattr(instrument, 'vendor_name', '') or '', x0 + 3, y - 34, x1 - x0 - 8, size=8, max_lines=2)
    mid = x1 + (x4 - x1) / 2
    _draw_cell(c, x1, y - detail_h / 3, mid - x1, detail_h / 3, 'SRC Date', _fmt_date(instrument.src_date), label_w=90, size=8)
    _draw_cell(c, mid, y - detail_h / 3, x4 - mid, detail_h / 3, 'Inst. Receipt Date', _fmt_date(instrument.receipt_date), label_w=98, size=8)
    _draw_cell(c, x1, y - 2 * detail_h / 3, mid - x1, detail_h / 3, 'Date of Calibration', _fmt_date(record.date_of_calibration), label_w=90, size=8)
    _draw_cell(c, mid, y - 2 * detail_h / 3, x4 - mid, detail_h / 3, 'Date of Certificate Issue', _fmt_date(record.date_of_certificate_issue), label_w=98, size=8)
    _draw_cell(c, x1, y - detail_h, mid - x1, detail_h / 3, 'Sugg. Due Dt. Of Calib.', _fmt_date(record.suggested_due_date), label_w=90, size=8)
    _draw_cell(c, mid, y - detail_h, x4 - mid, detail_h / 3, 'Inst. Condition at Recipt', instrument.inst_condition or 'OK', label_w=98, size=8)

    y -= detail_h
    _draw_cell(c, x0, y - 17, x4 - x0, 17, value='INSTRUMENT DETAILS', center=True, size=9, value_bold=True)
    y -= 17
    inst_h = 66
    a, b = left + 232, left + 396
    _draw_cell(c, x0, y - inst_h / 3, a - x0, inst_h / 3, 'Instrument Name:', instrument.instrument_name, label_w=94, size=8)
    _draw_cell(c, a, y - inst_h / 3, b - a, inst_h / 3, 'Make:', instrument.make or '---', label_w=60, size=8)
    _draw_cell(c, b, y - inst_h / 3, x4 - b, inst_h / 3, 'Range:', instrument.inst_range or '', label_w=66, size=8)
    _draw_cell(c, x0, y - 2 * inst_h / 3, a - x0, inst_h / 3, 'Instrument Sr. No.:', instrument.serial_no or '---', label_w=94, size=8)
    _draw_cell(c, a, y - 2 * inst_h / 3, b - a, inst_h / 3, 'Model:', instrument.model or '---', label_w=60, size=8)
    _draw_cell(c, b, y - 2 * inst_h / 3, x4 - b, inst_h / 3, 'L.C/Resolution:', _first_value(instrument.least_count, instrument.resolution), label_w=66, size=8)
    _draw_cell(c, x0, y - inst_h, a - x0, inst_h / 3, 'I.D:', instrument.asset_code or '', label_w=94, size=8)
    _draw_cell(c, a, y - inst_h, b - a, inst_h / 3, 'Location:', instrument.instrument_location or instrument.calibration_location or '', label_w=60, size=8)
    _draw_cell(c, b, y - inst_h, x4 - b, inst_h / 3, 'Accuracy:', instrument.accuracy or 'Not Mentioned', label_w=66, size=8)

    y -= inst_h
    env_h = 48
    _rect(c, x0, y - env_h, x4 - x0, env_h)
    env_w = 34
    _line(c, x0 + env_w, y, x0 + env_w, y - env_h)
    for offset, text in enumerate(['Env.', 'Conditio', 'n']):
        _draw_text(c, text, x0 + env_w / 2, y - 14 - offset * 12, size=8, align='center')
    _draw_text(c, 'Temperature:', x0 + env_w + 8, y - 16, size=8)
    _draw_text(c, record.env_temperature or '25+ 4 °C', x0 + env_w + 72, y - 16, size=8)
    _draw_text(c, 'Humidity :', x0 + env_w + 8, y - 38, size=8)
    _draw_text(c, record.humidity or '30-75% RH', x0 + env_w + 72, y - 38, size=8)
    _line(c, left + 164, y, left + 164, y - env_h)
    _draw_text(c, 'Calibration', left + 198, y - 14, size=8, align='center')
    _draw_text(c, 'Carried Out At', left + 198, y - 27, size=8, align='center')
    _draw_text(c, record.calibration_location or instrument.calibration_location or 'On Site', left + 198, y - 42, size=8, align='center')
    _line(c, left + 232, y, left + 232, y - env_h)
    _draw_text(c, 'CalibrationProcedure No./ IS Std.', left + 310, y - 16, size=8, align='center')
    _line(c, left + 232, y - env_h / 2, b, y - env_h / 2)
    _draw_text(c, record.procedure_std or '', left + 310, y - 39, size=8, align='center')
    _line(c, b, y, b, y - env_h)
    _draw_text(c, 'Discipline:', b + 6, y - 18, size=8)
    _draw_text(c, instrument.discipline or '', b + 76, y - 18, size=8)
    _draw_text(c, 'Group:', b + 6, y - 40, size=8)
    _draw_text(c, 'Temperature' if (instrument.discipline or '').lower() == 'thermal' else (instrument.discipline or ''), b + 76, y - 40, size=8)

    y -= env_h
    _draw_cell(c, x0, y - 16, x4 - x0, 16,
               value='THE EQUIPMENT USED FOR CALIBRATION IS/ARE TRACEABLE TO NATIONAL/INTERNATIONAL STANDARDS AS PER FOLLOWING DETAILS:',
               center=True, size=7.2, value_bold=True)
    y -= 16
    masters = record.master_traceability or []
    master_rows = max(len(masters), 1)
    header_h, mrow_h = 18, 20
    table_h = header_h + master_rows * mrow_h
    mcols = [x0, x0 + 34, x0 + 232, x0 + 296, x0 + 464, x4]
    _rect(c, x0, y - table_h, x4 - x0, table_h)
    for cx in mcols[1:-1]:
        _line(c, cx, y, cx, y - table_h)
    _line(c, x0, y - header_h, x4, y - header_h)
    for i, title in enumerate(['Sno.', 'Instrument Name', 'ID', 'Traceable Through Cert. No.', 'Calib. Due Date']):
        _draw_text(c, title, (mcols[i] + mcols[i + 1]) / 2, y - 12, size=8, bold=True, align='center')
    for idx in range(master_rows):
        row_y = y - header_h - idx * mrow_h
        if idx:
            _line(c, x0, row_y, x4, row_y)
        master = masters[idx] if idx < len(masters) else {}
        _draw_text(c, str(idx + 1), (mcols[0] + mcols[1]) / 2, row_y - 13, size=8, align='center')
        _draw_wrapped_text(c, master.get('instrument_name', ''), mcols[1] + 4, row_y - 8, mcols[2] - mcols[1] - 8, size=7.5, max_lines=2)
        _draw_wrapped_text(c, master.get('instrument_id', ''), mcols[2] + 4, row_y - 8, mcols[3] - mcols[2] - 8, size=7.5, max_lines=2)
        _draw_wrapped_text(c, master.get('certificate_number', ''), mcols[3] + 4, row_y - 8, mcols[4] - mcols[3] - 8, size=7.5, max_lines=2)
        _draw_text(c, _fmt_date(master.get('due_date', '')), (mcols[4] + mcols[5]) / 2, row_y - 13, size=7.5, align='center')
    y -= table_h

    _draw_cell(c, x0, y - 20, x4 - x0, 20, value='CALIBRATION RESULTS', center=True, size=9, value_bold=True)
    y -= 20
    _draw_cell(c, x0, y - 24, x4 - x0, 24, value=_parameter_title(instrument, record), center=False, size=8, value_bold=True, label_w=3)
    y -= 24

    columns = _result_columns(record)[:8]
    readings = record.readings or []
    header_h = 30
    row_h = 16
    visible_rows = max(1, min(len(readings), 8))
    result_h = header_h + visible_rows * row_h
    widths = [max(42, (x4 - x0) / len(columns))] * len(columns)
    if len(columns) > 1:
        widths[0] = 56
        remaining = x4 - x0 - widths[0]
        for i in range(1, len(columns)):
            widths[i] = remaining / (len(columns) - 1)
    col_x = [x0]
    for w in widths:
        col_x.append(col_x[-1] + w)
    _rect(c, x0, y - result_h, x4 - x0, result_h)
    for cx in col_x[1:-1]:
        _line(c, cx, y, cx, y - result_h)
    _line(c, x0, y - header_h, x4, y - header_h)
    for i, col in enumerate(columns):
        _draw_wrapped_text(c, col.get('parameter_name') or col.get('name'), col_x[i] + 3, y - 10,
                           widths[i] - 6, size=7.2, bold=True, max_lines=3)
    for ridx in range(visible_rows):
        row_y = y - header_h - ridx * row_h
        if ridx:
            _line(c, x0, row_y, x4, row_y)
        reading = readings[ridx] if ridx < len(readings) else {}
        for cidx, col in enumerate(columns):
            _draw_text(c, reading.get(col.get('key'), ''), (col_x[cidx] + col_x[cidx + 1]) / 2, row_y - 11, size=7.2, align='center')
    y -= result_h

    remarks_h = 162
    _rect(c, x0, y - remarks_h, x4 - x0, remarks_h)
    _draw_image_if_exists(c, _asset_path('reference_0_Image6.png'), page_w / 2 - 65, y - 122, 130, 110)
    _draw_text(c, 'Remarks :', x0 + 3, y - 11, size=8, bold=True)
    remarks = [
        "1. UUC - Indicates 'Unit Under Calibration'. This Certificate refers only to the particular item submitted for the calibration. Calibration is performed for Scientific and research work only.",
        "2. The uncertainty of measurement at 95% (k=2) confidence level is as indicated in cal. certificate. The results reported in this Certificate are Valid at the time of and under the stipulated conditions of measurement.",
        "3. The Reported values are average of five set of reading. The Liability of calibration is limited/ equivalent to the calibration cost of instrument paid by the company.",
        "4. This Certificate shall not be reproduced, except in full unless written permission for the publication of an approved abstract has been obtained from the Director of GCPL.",
        "5. GCPL is responsible for authenticity of calibration data, traceability and content of the calibration certificate issued to the customer but Global Calibration shall not be responsible for any change in calibration date and performance specification on account of malfunctioning of the standard/Instrument due to any damage caused to it after handing over it to customer or his authorised representative & Certificate has been issued.",
    ]
    ry = y - 25
    for text in remarks:
        for line in _wrap_lines(text, 126):
            _draw_text(c, line, x0 + 3, ry, size=7.2)
            ry -= 10
    y -= remarks_h

    sign_h = 34
    scols = [x0, x0 + 94, x0 + 160, x0 + 340, x0 + 442, x4]
    _rect(c, x0, y - sign_h, x4 - x0, sign_h)
    for cx in scols[1:-1]:
        _line(c, cx, y, cx, y - sign_h)
    _draw_text(c, 'Calibrated By', (scols[0] + scols[1]) / 2, y - 10, size=8, align='center')
    _draw_text(c, f"( {record.approved_by_user.full_name if record.approved_by_user else ''} )", (scols[0] + scols[1]) / 2, y - 27, size=8, align='center')
    _draw_text(c, '* End of Certificate *', (scols[2] + scols[3]) / 2, y - 20, size=9, bold=True, align='center')
    _draw_text(c, 'Authorised By', (scols[3] + scols[4]) / 2, y - 10, size=8, align='center')
    _draw_text(c, REFERENCE_AUTHORIZED_BY, (scols[3] + scols[4]) / 2, y - 27, size=8, align='center')
    y -= sign_h
    _draw_text(c, 'Format No. : GC/FM/023', x0 + 40, y - 14, size=8, align='center')
    _draw_text(c, 'Issue No.: 03', page_w / 2, y - 14, size=8, align='center')
    _draw_text(c, f'Issue Date : {REFERENCE_ISSUE_DATE}', right - 76, y - 14, size=8, align='center')

    c.showPage()
    c.save()
    output.seek(0)
    return output.getvalue()
 
 
# ── Routes ────────────────────────────────────────────────────────────────────
 
@reports_bp.route('/')
@login_required
@require_permission('view_reports')
def index():
    from .models import Instrument
    instruments = (
        Instrument.query
        .filter_by(status='APPROVED')
        .order_by(Instrument.created_at.desc())
        .all()
    )
    return render_template('reports/index.html',
                           instruments=instruments,
                           pdf_ok=XHTML2PDF_AVAILABLE)
 
 
@reports_bp.route('/preview/<int:instrument_id>')
@login_required
@require_permission('view_reports')
def preview(instrument_id):
    """Render certificate HTML in the browser (no PDF conversion)."""
    from .models import Instrument
    instrument = Instrument.query.get_or_404(instrument_id)
    if instrument.status != 'APPROVED':
        flash('Certificate not approved yet.', 'error')
        return redirect(url_for('reports.index'))
    record = instrument.calibration_record
    if not record:
        flash('No calibration data found.', 'error')
        return redirect(url_for('reports.index'))
    return _render_certificate(instrument, record)
 
 
@reports_bp.route('/download/<int:instrument_id>')
@login_required
@require_permission('download_reports')
def download_pdf(instrument_id):
    from .models import Instrument
    instrument = Instrument.query.get_or_404(instrument_id)
 
    if instrument.status != 'APPROVED':
        flash('This instrument has not been approved yet.', 'error')
        return redirect(url_for('reports.index'))

    record = instrument.calibration_record
    if not record:
        flash('No calibration data found for this instrument.', 'error')
        return redirect(url_for('reports.index'))

    try:
        template_path = _excel_template_for(instrument)
    except Exception:
        template_path = None

    if template_path:
        try:
            pdf_bytes = _build_template_pdf(instrument, record)
            safe = f"Cert_{instrument.src_no}_{instrument.instrument_name}".replace(' ', '_').replace('/', '-')
            return send_file(BytesIO(pdf_bytes), as_attachment=False,
                             download_name=f"{safe}.pdf", mimetype='application/pdf')
        except Exception as excel_exc:
            current_app.logger.exception('Reference Excel PDF generation failed')
            flash(f'Reference report PDF generation failed: {excel_exc}', 'error')
            return redirect(url_for('reports.index'))

    layout_exc = None
    try:
        pdf_bytes = _build_gc_certificate_pdf(instrument, record)
        safe = f"Cert_{instrument.src_no}_{instrument.instrument_name}".replace(' ', '_').replace('/', '-')
        return send_file(BytesIO(pdf_bytes), as_attachment=False,
                         download_name=f"{safe}.pdf", mimetype='application/pdf')
    except Exception as custom_exc:
        current_app.logger.exception('Global certificate PDF generation failed')
        layout_exc = custom_exc
        if not XHTML2PDF_AVAILABLE:
            flash(f'PDF generation failed: {layout_exc}', 'error')
            return redirect(url_for('reports.index'))
        try:
            html_string = _render_certificate(instrument, record)
            pdf_bytes, error = _html_to_pdf(html_string)
            if error:
                current_app.logger.error(f"PDF generation error: {error}")
                flash(f'PDF generation failed: {error}', 'error')
                return redirect(url_for('reports.index'))
            safe = f"Cert_{instrument.src_no}_{instrument.instrument_name}".replace(' ', '_').replace('/', '-')
            return send_file(BytesIO(pdf_bytes), as_attachment=False,
                             download_name=f"{safe}.pdf", mimetype='application/pdf')
        except Exception as exc:
            current_app.logger.exception('PDF generation failed')
            flash(f'PDF generation failed: {layout_exc}', 'error')
            return redirect(url_for('reports.index'))


@reports_bp.route('/download-excel/<int:instrument_id>')
@login_required
@require_permission('download_reports')
def download_excel(instrument_id):
    from .models import Instrument
    instrument = Instrument.query.get_or_404(instrument_id)
    if instrument.status != 'APPROVED' or not instrument.calibration_record:
        flash('Only approved calibration records can generate reports.', 'error')
        return redirect(url_for('reports.index'))
    try:
        output = _build_template_excel(instrument, instrument.calibration_record)
        safe = f"{instrument.instrument_name}_{instrument.src_no}_{instrument.asset_code}".replace('/', '-').replace(' ', '_')
        return send_file(output, as_attachment=True, download_name=f'{safe}.xlsx',
                         mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    except Exception as exc:
        current_app.logger.exception('Excel report generation failed')
        flash(f'Excel report generation failed: {exc}', 'error')
        return redirect(url_for('reports.index'))
 
@reports_bp.route('/upload-format', methods=['GET', 'POST'])
@login_required
@require_permission('manage_settings')
def upload_format():
    ensure_upload_folder()
 
    if request.method == 'POST':
        file = request.files.get('template_file')
        if not file or file.filename == '':
            flash('No file selected.', 'error')
            return redirect(url_for('reports.upload_format'))
        if file and allowed_file(file.filename):
            extension = file.filename.rsplit('.', 1)[1].lower()
            destination = EXCEL_TEMPLATE if extension == 'xlsx' else os.path.join(UPLOAD_FOLDER, 'custom_certificate.html')
            file.save(destination)
            flash(f'{extension.upper()} report format uploaded successfully!', 'success')
        else:
            flash('Only .xlsx or .html files are allowed.', 'error')
        return redirect(url_for('reports.upload_format'))
 
    custom_exists = os.path.exists(os.path.join(UPLOAD_FOLDER, 'custom_certificate.html'))
    excel_exists = os.path.exists(EXCEL_TEMPLATE)
    return render_template('reports/upload_format.html',
                           custom_exists=custom_exists,
                           excel_exists=excel_exists,
                           pdf_ok=XHTML2PDF_AVAILABLE)
 
 
@reports_bp.route('/reset-format', methods=['POST'])
@login_required
@require_permission('manage_settings')
def reset_format():
    custom_file = os.path.join(UPLOAD_FOLDER, 'custom_certificate.html')
    removed = False
    for custom_file in (custom_file, EXCEL_TEMPLATE):
        if os.path.exists(custom_file):
            os.remove(custom_file)
            removed = True
    if removed:
        flash('Reset to default GCR template.', 'success')
    else:
        flash('No custom template to reset.', 'info')
    return redirect(url_for('reports.upload_format'))

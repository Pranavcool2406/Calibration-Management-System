from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import AppSetting, Instrument, CalibrationRecord, MasterInstrument, CalibrationParameterTemplate, WorkInstruction, NablTrack
from app.instrument_master_mapping import mapped_master_names, normalize_mapping_name
from app.xlsx_import import read_first_sheet_rows, parse_boolean
from datetime import datetime, timedelta
from functools import wraps
from math import sqrt
from io import BytesIO
from openpyxl import load_workbook
from zipfile import ZipFile
import re
import os

calibration_bp = Blueprint('calibration', __name__, url_prefix='/calibration')
TEMPLATE_UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'templates', 'reports', 'custom')

DISCIPLINE_ENV_DEFAULTS = {
    'pressure': ('23 +/- 2 deg C', '50 +/- 10% RH'),
    'mechanical': ('23 +/- 2 deg C', '50 +/- 10% RH'),
    'thermal': ('23 +/- 2 deg C', '50 +/- 10% RH'),
    'electro_technical': ('23 +/- 2 deg C', '50 +/- 10% RH'),
    'electrotechnical': ('23 +/- 2 deg C', '50 +/- 10% RH'),
    'general': ('23 +/- 2 deg C', '50 +/- 10% RH'),
}


def _discipline_env_defaults(instrument):
    key = _normalize_header(instrument.discipline or 'general')
    return DISCIPLINE_ENV_DEFAULTS.get(key, DISCIPLINE_ENV_DEFAULTS['general'])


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


def _float(value, field_name):
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{field_name} must be a number.')


def _first_float(value):
    match = re.search(r'-?\d+(?:\.\d+)?', str(value or ''))
    return float(match.group(0)) if match else None


def _tidy_number(value, places):
    text = f'{value:.{places}f}'.rstrip('0').rstrip('.')
    return text or '0'


def _calculate_pressure_reading(uuc, m1, m2, m3, master_uncertainty,
                                resolution, acceptance_limit):
    mean = (((m1 + m3) / 2.0) + m2) / 2.0
    deviation = uuc - mean
    repeatability = abs(m3 - m1)
    hysteresis = abs(m2 - m1)
    standard_uncertainty = sqrt(
        (master_uncertainty / 2.0) ** 2
        + (resolution / sqrt(12.0)) ** 2
        + (repeatability / sqrt(3.0)) ** 2
        + (hysteresis / sqrt(3.0)) ** 2
    )
    expanded_uncertainty = 2.0 * standard_uncertainty
    result = 'REVIEW' if acceptance_limit is None else (
        'PASS' if abs(deviation) + expanded_uncertainty <= acceptance_limit else 'FAIL'
    )
    return {
        'uuc': uuc, 'm1': m1, 'm2': m2, 'm3': m3,
        'mean': round(mean, 6), 'deviation': round(deviation, 6),
        'repeatability': round(repeatability, 6),
        'hysteresis': round(hysteresis, 6),
        'uncertainty': round(expanded_uncertainty, 6), 'result': result,
    }


def _normalize_header(value):
    return str(value or '').strip().lower().replace(' ', '_').replace('-', '_')


def _column_key(value, fallback):
    key = re.sub(r'[^a-z0-9]+', '_', str(value or '').strip().lower()).strip('_')
    return key or f'column_{fallback}'


def _unit_options():
    raw = AppSetting.get_value('unit_options', 'Bar,kg/cm2,MPa,psi,Pa,kPa,mmWC')
    options = [item.strip() for item in raw.split(',') if item.strip()]
    return options or ['Bar', 'kg/cm2', 'MPa', 'psi', 'Pa', 'kPa', 'mmWC']


def _series_number(prefix_key, next_key, default_prefix, width=4):
    prefix = AppSetting.get_value(prefix_key, default_prefix)
    # Certificate and ULR series settings contain the complete identifier.
    # Do not append an automatic zero-padded suffix such as 0001.
    return str(prefix or '').strip()


def _bump_series(next_key):
    try:
        number = max(int(AppSetting.get_value(next_key, '1')), 1)
    except (TypeError, ValueError):
        number = 1
    AppSetting.set_value(next_key, number + 1)


def _nabl_track_for(instrument):
    # The current SRC + Job pair is the authoritative NABL key. This avoids
    # reusing a stale tracking value after an instrument is corrected.
    nabl_no = f'{(instrument.src_no or "").strip()}{(instrument.job_no or "").strip().upper()}'
    if nabl_no:
        record = NablTrack.query.filter_by(nabl_no=nabl_no).first()
        if record:
            return record
    tracking_no = (instrument.nabl_tracking_no or '').strip().upper()
    if tracking_no:
        fallback = NablTrack.query.filter_by(nabl_no=tracking_no).first()
        if fallback and str(fallback.src_no or '').strip() == str(instrument.src_no or '').strip() and \
                str(fallback.job_no or '').strip().upper() == str(instrument.job_no or '').strip().upper():
            return fallback
    return None


def _nabl_allocation_is_valid(track, instrument, user):
    """Require the existing NABL row to be allocated before approval."""
    if not track or not str(track.nabl_no or '').strip() or str(track.nabl_no).upper().startswith('NONNABL-'):
        return False
    if not str(track.ulr_no or '').strip():
        return False
    if not track.company or not instrument.customer_name:
        return False
    if track.company.strip().casefold() != instrument.customer_name.strip().casefold():
        return False
    if str(track.status or '').strip().upper() not in {'ALLOCATED', 'RESERVED'}:
        return False
    return track.allocated_to == user.id


def _nabl_certificate_number(instrument, track):
    current_nabl_no = f'{(instrument.src_no or "").strip()}{(instrument.job_no or "").strip().upper()}'
    nabl_no = (track.nabl_no if track and track.nabl_no else current_nabl_no).strip()
    if not nabl_no:
        return ''
    source_date = (track.src_date if track else None) or instrument.src_date or datetime.utcnow()
    month_value = ((track.month if track else '') or '').strip()
    month_number = None
    year_number = None
    numeric_match = re.search(r'(?<!\d)(\d{1,2})[\s/-]*(\d{2,4})(?!\d)', month_value)
    if numeric_match and 1 <= int(numeric_match.group(1)) <= 12:
        month_number = int(numeric_match.group(1))
        year_number = int(numeric_match.group(2))
        if year_number < 100:
            year_number += 2000
    else:
        named_match = re.search(r'([A-Za-z]+)[\s/-]*(\d{4})', month_value)
        if named_match:
            try:
                month_number = datetime.strptime(named_match.group(1)[:3], '%b').month
                year_number = int(named_match.group(2))
            except ValueError:
                month_number = None
    if month_number is None or year_number is None:
        month_number = source_date.month
        year_number = source_date.year
    return f'GCPL/{nabl_no}/{month_number:02d}/{year_number % 100:02d}'


def _next_nabl_ulr():
    """Advance the numeric body of the latest NABL ULR, preserving its format."""
    candidates = [
        track.ulr_no for track in NablTrack.query.filter(NablTrack.ulr_no.isnot(None)).all()
    ]
    candidates.extend(
        record.ulr_no for record in CalibrationRecord.query.filter(CalibrationRecord.ulr_no.isnot(None)).all()
    )
    candidates.append(_series_number('ulr_prefix', 'ulr_next_number', 'ULR/'))
    best = None
    for value in candidates:
        text = str(value or '').strip()
        match = re.match(r'^(.*?)(\d+)([A-Za-z])$', text)
        if not match:
            continue
        number = int(match.group(2))
        if best is None or number > best[0]:
            best = (number, match.group(1), match.group(2), match.group(3))
    if best is None:
        return str(candidates[-1] or '').strip()
    number, prefix, digits, suffix = best
    return f'{prefix}{number + 1:0{len(digits)}d}{suffix}'


def _find_wi_number(rows):
    for row in rows:
        for value in row:
            match = re.search(r'GCPL/WI/[A-Za-z0-9./_-]+', str(value or ''), re.I)
            if match:
                return match.group(0)
    return ''


def _cell_text(value):
    if value is None:
        return ''
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f'{value:.6f}'.rstrip('0').rstrip('.')
    return re.sub(r'\s+', ' ', str(value).strip())


def _workbook_rows_with_merged_values(workbook):
    all_rows = []
    for ws in workbook.worksheets:
        merged_lookup = {}
        for merged_range in ws.merged_cells.ranges:
            top_value = ws.cell(merged_range.min_row, merged_range.min_col).value
            for row in range(merged_range.min_row, merged_range.max_row + 1):
                for col in range(merged_range.min_col, merged_range.max_col + 1):
                    merged_lookup[(row, col)] = top_value
        for row in ws.iter_rows():
            all_rows.append([
                merged_lookup.get((cell.row, cell.column), cell.value)
                for cell in row
            ])
    return all_rows


def _is_auto_column(name):
    text = _match_key(name)
    auto_tokens = ('sno', 'serialno', 'error', 'deviation', 'mean', 'average', 'repeatability',
                   'hysteresis', 'uncert', 'result', 'passfail')
    return any(token == text or token in text for token in auto_tokens)


def _is_result_column(name):
    text = _match_key(name)
    return 'result' in text or 'passfail' in text


def _combine_header_rows(rows, header_index):
    header_rows = [rows[header_index]]
    if header_index + 1 < len(rows):
        next_values = [_cell_text(value) for value in rows[header_index + 1]]
        keyword_hits = sum(1 for value in next_values if re.search(r'\b(M1|M2|M3|Obs|Reading|Trial)\b', value, re.I))
        numeric_hits = sum(1 for value in next_values if re.fullmatch(r'-?\d+(\.\d+)?', value))
        if keyword_hits and numeric_hits < 2:
            header_rows.append(rows[header_index + 1])

    columns = []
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
        if columns and columns[-1].get('parameter_name') == name:
            continue
        key = _column_key(name, col_index + 1)
        base = key
        suffix = 2
        while key in seen:
            key = f'{base}_{suffix}'
            suffix += 1
        seen.add(key)
        unit_match = re.search(r'\(([^)]{1,30})\)', name)
        columns.append({
            'key': key,
            'parameter_name': name,
            'unit': unit_match.group(1) if unit_match else '',
            'acceptance_limit': '',
            'display_order': len(columns) + 1,
            'required': not _is_auto_column(name),
            'readonly': _is_auto_column(name),
            'default_values': [],
            '_source_col': col_index,
        })

    for data_row in rows[header_index + 1:]:
        if not columns:
            break
        row_values = []
        non_empty = 0
        for column in columns:
            value = _cell_text(data_row[column['_source_col']] if column['_source_col'] < len(data_row) else '')
            row_values.append(value)
            if value:
                non_empty += 1
        row_text = ' '.join(row_values)
        if non_empty == 0:
            break
        if re.search(r'\b(remarks|note|signature|calibrated by|approved by|end of)\b', row_text, re.I):
            break
        if non_empty < 2 and not re.fullmatch(r'\d+', row_values[0] or ''):
            break
        for column, value in zip(columns, row_values):
            column['default_values'].append(value)

    for column in columns:
        column.pop('_source_col', None)

    if columns and not any('result' in _match_key(column.get('parameter_name')) or 'passfail' in _match_key(column.get('parameter_name')) for column in columns):
        row_count = max((len(column.get('default_values') or []) for column in columns), default=0)
        columns.append({
            'key': 'result_pass_fail',
            'parameter_name': 'Result (Pass/Fail)',
            'unit': '',
            'acceptance_limit': '',
            'display_order': len(columns) + 1,
            'required': False,
            'readonly': True,
            'default_values': ['PASS'] * row_count,
        })
    return columns


def _row_text(row):
    return ' '.join(_cell_text(value) for value in row if _cell_text(value)).lower()


def _looks_like_result_header(row):
    text = _row_text(row)
    has_serial = bool(re.search(r'\bs\.?\s*no\.?\b|\bsno\.?\b', text))
    has_uuc = 'uuc' in text or 'duc' in text
    has_standard = 'std value' in text or 'standard value' in text or 'master value' in text
    has_result_field = any(token in text for token in ('error', 'deviation', 'uncert', 'result', 'remark'))
    return has_serial and has_uuc and has_standard and has_result_field


def _extract_excel_columns(rows):
    for index, row in enumerate(rows[:160]):
        if _looks_like_result_header(row):
            columns = _combine_header_rows(rows, index)
            if columns:
                return columns

    best_index = None
    best_score = -1
    keywords = ('uuc', 'duc', 'standard', 'std value', 'nominal', 'unit', 'result',
                'error', 'deviation', 'm1', 'm2', 'm3', 'observed', 'reading', 'remarks')
    for index, row in enumerate(rows[:160]):
        values = [str(value).strip() for value in row if str(value or '').strip()]
        if len(values) < 2:
            continue
        text = ' '.join(values).lower()
        if re.search(r'parameter\s*-\s*\d+', text) and len(set(values)) <= 2:
            continue
        score = sum(1 for keyword in keywords if keyword in text) + min(len(values), 10)
        if ('std value' in text or 'standard value' in text) and ('error' in text or 'deviation' in text):
            score += 30
        if 'remarks' in text:
            score += 10
        if 'uncert' in text and 'set-1' in text:
            score -= 30
        if score > best_score:
            best_index = index
            best_score = score
    if best_index is None:
        raise ValueError('Could not detect a calibration table header row in the uploaded Excel format.')
    columns = _combine_header_rows(rows, best_index)
    if not columns:
        raise ValueError('No usable columns were found in the uploaded Excel calibration format.')
    return columns


def _match_key(value):
    text = str(value or '').lower()
    text = text.replace('gauage', 'guage')
    text = text.replace('gauge', 'guage')
    text = re.sub(r'\([^)]*\)', ' ', text)
    text = re.sub(r'\b(done|sample|certificate|calibration|format)\b', ' ', text)
    text = re.sub(r'^[a-z]*\d+[a-z]*[-_ ]*', ' ', text)
    return re.sub(r'[^a-z0-9]+', '', text)


def _instrument_name_from_filename(filename):
    name = filename.rsplit('/', 1)[-1]
    name = re.sub(r'\.xlsx$', '', name, flags=re.I)
    name = re.sub(r'^[A-Za-z]*\d+[A-Za-z]*[-_ ]*', '', name)
    name = re.sub(r'[-_ ]*Done$', '', name, flags=re.I)
    name = re.sub(r'\([^)]*\)', '', name)
    return re.sub(r'\s+', ' ', name).strip() or filename


def _extract_certificate_parameters(file_stream):
    wb = load_workbook(file_stream, data_only=True)
    rows = _workbook_rows_with_merged_values(wb)
    discipline = ''
    for row in rows:
        values = [str(value).strip() if value is not None else '' for value in row]
        for index, value in enumerate(values):
            if value.lower() == 'discipline' and index + 1 < len(values):
                discipline = values[index + 1]
    return discipline, _find_wi_number(rows), _extract_excel_columns(rows)


def _parse_parameter_template(upload):
    data = upload.stream.read()
    try:
        discipline, wi_number, extracted = _extract_certificate_parameters(BytesIO(data))
        if extracted:
            return discipline, wi_number, extracted
    except Exception:
        pass
    rows = read_first_sheet_rows(BytesIO(data))
    rows = [row for row in rows if any(str(value).strip() for value in row)]
    if len(rows) < 2:
        raise ValueError('Parameter template must include a header row and at least one parameter row.')
    headers = [_normalize_header(value) for value in rows[0]]
    aliases = {
        'parameter_name': ('parameter_name', 'parameter', 'name', 'parametername'),
        'unit': ('unit', 'units'),
        'acceptance_limit': ('acceptance_limit', 'acceptance_limits', 'limit', 'limits'),
        'display_order': ('display_order', 'order', 'sequence', 'sr_no', 'sr'),
        'required': ('required', 'mandatory', 'is_required'),
    }
    indexes = {}
    for target, names in aliases.items():
        for name in names:
            if name in headers:
                indexes[target] = headers.index(name)
                break
    if 'parameter_name' not in indexes:
        raise ValueError('Template must include Parameter Name column.')
    parameters = []
    for row_number, row in enumerate(rows[1:], start=2):
        row += [''] * (len(headers) - len(row))
        name = str(row[indexes['parameter_name']]).strip()
        if not name:
            continue
        order_text = str(row[indexes.get('display_order', -1)]).strip() if 'display_order' in indexes else ''
        parameters.append({
            'key': _column_key(name, len(parameters) + 1),
            'parameter_name': name,
            'unit': str(row[indexes.get('unit', -1)]).strip() if 'unit' in indexes else '',
            'acceptance_limit': str(row[indexes.get('acceptance_limit', -1)]).strip() if 'acceptance_limit' in indexes else '',
            'display_order': int(float(order_text)) if order_text.replace('.', '', 1).isdigit() else len(parameters) + 1,
            'required': parse_boolean(row[indexes['required']], default=True) if 'required' in indexes else True,
        })
    if not parameters:
        raise ValueError('No calibration parameters were found in the template.')
    return '', '', sorted(parameters, key=lambda item: item['display_order'])


def _save_template_file(filename, data):
    os.makedirs(TEMPLATE_UPLOAD_FOLDER, exist_ok=True)
    safe_filename = os.path.basename(filename)
    with open(os.path.join(TEMPLATE_UPLOAD_FOLDER, safe_filename), 'wb') as target:
        target.write(data)
    return safe_filename


def _template_for(instrument):
    exact = CalibrationParameterTemplate.query.filter_by(
        discipline=instrument.discipline or '',
        instrument_type=instrument.instrument_name or '',
        is_active=True,
    ).first()
    if exact:
        return exact
    key = _match_key(instrument.instrument_name)
    for template in CalibrationParameterTemplate.query.filter_by(is_active=True).all():
        if instrument.discipline and _match_key(template.discipline) != _match_key(instrument.discipline):
            continue
        candidates = [template.instrument_type] + (template.aliases or [])
        if any(_match_key(candidate) == key or key in _match_key(candidate) or _match_key(candidate) in key
               for candidate in candidates):
            return template
    return None


def _work_instructions_for(instrument):
    key = _match_key(instrument.instrument_name)
    instructions = WorkInstruction.query.filter_by(is_active=True).order_by(WorkInstruction.doc_no).all()
    matched = []
    for item in instructions:
        values = (_match_key(item.instrument_type), _match_key(item.document_name))
        if key and any(value and (value in key or key in value) for value in values):
            matched.append(item)
    return matched or instructions[:25]


def _master_match_score(instrument, master):
    """Score only reliable instrument/master compatibility signals."""
    inst_name = _match_key(instrument.instrument_name)
    master_name = _match_key(master.instrument_name)
    if 'stopwatch' in inst_name and master_name in {'timeintervalmeter', 'timerintervalmeter'}:
        return 1000
    if inst_name and master_name and inst_name == master_name:
        return 900

    # Asset and serial equality are stronger than descriptive-name similarity.
    if instrument.asset_code and master.asset_code and _match_key(instrument.asset_code) == _match_key(master.asset_code):
        return 850
    if instrument.serial_no and master.serial_no and _match_key(instrument.serial_no) == _match_key(master.serial_no):
        return 840

    generic_tokens = {'digital', 'meter', 'instrument', 'device', 'standard', 'unit'}
    inst_tokens = {
        token for token in re.findall(r'[a-z0-9]+', str(instrument.instrument_name or '').lower())
        if len(token) > 2 and token not in generic_tokens
    }
    master_tokens = {
        token for token in re.findall(r'[a-z0-9]+', str(master.instrument_name or '').lower())
        if len(token) > 2 and token not in generic_tokens
    }
    shared_tokens = inst_tokens & master_tokens
    if not shared_tokens:
        return 0

    score = 300 + min(len(shared_tokens) * 60, 180)
    if instrument.make and master.make and _match_key(instrument.make) == _match_key(master.make):
        score += 50
    if instrument.model and master.model and _match_key(instrument.model) == _match_key(master.model):
        score += 50
    if instrument.discipline and master.discipline and _match_key(instrument.discipline) == _match_key(master.discipline):
        score += 40
    if instrument.pressure_unit and master.unit and _match_key(instrument.pressure_unit) == _match_key(master.unit):
        score += 20
    if instrument.inst_range and master.measurement_range:
        inst_range = _match_key(instrument.inst_range)
        master_range = _match_key(master.measurement_range)
        if inst_range and master_range and (inst_range == master_range or inst_range in master_range or master_range in inst_range):
            score += 30
    return score


def _best_master_for_instrument(instrument, masters, calibration_date=None):
    """Return one unambiguous compatible master, otherwise require selection."""
    eligible = []
    for master in masters:
        if not master.is_active:
            continue
        if calibration_date and (
            not master.suggested_due_date or master.suggested_due_date.date() < calibration_date.date()
        ):
            continue
        eligible.append(master)
    scored = [(_master_match_score(instrument, master), master) for master in eligible]
    scored = [(score, master) for score, master in scored if score > 0]
    if not scored:
        return None
    highest_score = max(score for score, _ in scored)
    best = [master for score, master in scored if score == highest_score]
    if len(best) != 1:
        return None
    return best[0]


def _mapped_masters_for_instrument(instrument, masters, calibration_date=None):
    """Resolve every exact mapped master while preserving due-date rules."""
    mapped_names = mapped_master_names(instrument.instrument_name)
    if mapped_names is None:
        return None
    resolved = []
    for mapped_name in mapped_names:
        candidates = [master for master in masters
                      if normalize_mapping_name(master.instrument_name) == normalize_mapping_name(mapped_name)
                      and master.is_active
                      and (not calibration_date or (
                          master.suggested_due_date and
                          master.suggested_due_date.date() >= calibration_date.date()
                      ))]
        if len(candidates) != 1:
            continue
        if candidates[0].id not in {master.id for master in resolved}:
            resolved.append(candidates[0])
    return resolved


def _default_wi_number(instrument, parameter_template):
    if parameter_template and parameter_template.wi_number:
        return parameter_template.wi_number
    matched = _work_instructions_for(instrument)
    return matched[0].doc_no if matched else ''


def _template_columns(parameter_template, record):
    columns = record.dynamic_parameters or (parameter_template.parameters if parameter_template else [])
    normalized = []
    for index, column in enumerate(columns or [], start=1):
        item = dict(column)
        item.setdefault('parameter_name', item.get('name') or f'Column {index}')
        item.setdefault('key', _column_key(item['parameter_name'], index))
        item.setdefault('display_order', index)
        item.setdefault('required', not _is_auto_column(item['parameter_name']))
        item.setdefault('readonly', _is_auto_column(item['parameter_name']))
        item.setdefault('default_values', [])
        if any(token in _match_key(item.get('parameter_name')) for token in ('remark', 'note')):
            item['required'] = False
        normalized.append(item)
    return sorted(normalized, key=lambda item: item.get('display_order', 0))


def _default_reading_rows(columns):
    row_count = max((len(column.get('default_values') or []) for column in columns), default=0)
    if row_count <= 0:
        return [{}]
    rows = []
    for row_index in range(row_count):
        row = {}
        for column in columns:
            defaults = column.get('default_values') or []
            row[column['key']] = defaults[row_index] if row_index < len(defaults) else ''
        rows.append(row)
    return rows



def _read_template_rows(form, columns, accuracy_limit=None):
    rows = []
    column_values = {column['key']: form.getlist(f"reading_{column['key']}[]") for column in columns}
    row_count = max((len(values) for values in column_values.values()), default=0)
    result_keys = [column['key'] for column in columns if _is_result_column(column.get('parameter_name'))]
    error_keys = [
        column['key'] for column in columns
        if any(token in _match_key(column.get('parameter_name')) for token in ('error', 'deviation'))
    ]
    limit_keys = [
        column['key'] for column in columns
        if any(token in _match_key(column.get('parameter_name')) for token in ('acceptance', 'tolerance', 'limit'))
    ]
    sno_keys = [
        column['key'] for column in columns
        if _match_key(column.get('parameter_name')) in ('sno', 'serialno')
    ]
    for index in range(row_count):
        row = {}
        for column in columns:
            values = column_values[column['key']]
            row[column['key']] = values[index].strip() if index < len(values) else ''
        if any(value for value in row.values()):
            for key in sno_keys:
                row[key] = str(len(rows) + 1)
            for key in result_keys:
                if not row.get(key):
                    row_limit = next((_first_float(row.get(limit_key)) for limit_key in limit_keys if _first_float(row.get(limit_key)) is not None), None)
                    effective_limit = row_limit if row_limit is not None else accuracy_limit
                    row_error = next((_first_float(row.get(error_key)) for error_key in error_keys if _first_float(row.get(error_key)) is not None), None)
                    row[key] = 'FAIL' if effective_limit is not None and row_error is not None and abs(row_error) > abs(effective_limit) else 'PASS'
            rows.append(row)
    return rows


def _calculate_template_rows(rows, columns, accuracy_limit=None):
    """Persist the same derived calibration values shown by the form JavaScript."""
    def first(row, tests):
        for column in columns:
            name = _match_key(column.get('parameter_name'))
            key = str(column.get('key') or '').lower()
            if any(test(name) or test(key) for test in tests):
                return column.get('key')
        return None

    def number(value):
        return _first_float(value)

    for row in rows:
        uuc_key = first(row, [lambda name: 'uuc' in name, lambda name: 'duc' in name])
        std_key = first(row, [lambda name: 'std' in name, lambda name: 'standard' in name, lambda name: 'master' in name])
        error_key = first(row, [lambda name: 'error' in name, lambda name: 'deviation' in name])
        limit_key = first(row, [lambda name: 'acceptance' in name, lambda name: 'tolerance' in name, lambda name: 'limit' in name])
        result_key = first(row, [lambda name: 'result' in name, lambda name: 'passfail' in name, lambda name: 'pass' in name and 'fail' in name])
        m1_key = first(row, [lambda name: 'm1' in name or 'set1' in name])
        m2_key = first(row, [lambda name: 'm2' in name or 'set2' in name])
        m3_key = first(row, [lambda name: 'm3' in name or 'set3' in name])
        mean_key = first(row, [lambda name: 'mean' in name, lambda name: 'average' in name])
        repeatability_key = first(row, [lambda name: 'repeatability' in name])
        hysteresis_key = first(row, [lambda name: 'hysteresis' in name])

        uuc = number(row.get(uuc_key)) if uuc_key else None
        standard = number(row.get(std_key)) if std_key else None
        error = None
        if uuc is not None and standard is not None:
            error = uuc - standard
            if error_key:
                row[error_key] = _tidy_number(error, 3)

        if result_key:
            limit = number(row.get(limit_key)) if limit_key else accuracy_limit
            if error is not None and limit is not None:
                row[result_key] = 'PASS' if abs(error) <= abs(limit) else 'FAIL'
            elif not row.get(result_key):
                row[result_key] = 'PASS'

        a = number(row.get(m1_key)) if m1_key else None
        b = number(row.get(m2_key)) if m2_key else None
        c = number(row.get(m3_key)) if m3_key else None
        if a is not None and b is not None and c is not None:
            if mean_key:
                row[mean_key] = _tidy_number((((a + c) / 2.0) + b) / 2.0, 4)
            if repeatability_key:
                row[repeatability_key] = _tidy_number(abs(c - a), 4)
            if hysteresis_key:
                row[hysteresis_key] = _tidy_number(abs(b - a), 4)
    return rows


# ==================== CALIBRATION ENGINEER ====================
@calibration_bp.route('/')
@login_required
@require_permission('view_calibration')
def index():
    """List instruments pending calibration or rejected (for calibration engineer)"""
    if current_user.has_permission('enter_calibration'):
        query = Instrument.query.outerjoin(CalibrationRecord).filter(
            (Instrument.status.in_(['PENDING_CAL', 'REJECTED']))
            | (CalibrationRecord.is_draft.is_(True))
        ).order_by(Instrument.created_at.desc(), Instrument.id.desc())
        page = request.args.get('page', 1, type=int)
        pagination = query.paginate(page=page, per_page=15, error_out=False)
        instruments = pagination.items
    else:
        instruments = []
        pagination = None
    return render_template('calibration/index.html', instruments=instruments, pagination=pagination)


@calibration_bp.route('/history')
@login_required
@require_permission('view_calibration')
def history():
    """Read-only recent calibration submissions."""
    instruments = (
        Instrument.query
        .join(CalibrationRecord)
        .filter(Instrument.status.in_(['CAL_DONE', 'APPROVED']))
        .order_by(CalibrationRecord.updated_at.desc().nullslast(), CalibrationRecord.created_at.desc())
        .limit(200)
        .all()
    )
    return render_template('calibration/history.html', instruments=instruments)


@calibration_bp.route('/view/<int:instrument_id>')
@login_required
@require_permission('view_calibration')
def view_record(instrument_id):
    """Read-only calibration detail for history screens."""
    instrument = Instrument.query.get_or_404(instrument_id)
    record = instrument.calibration_record
    if not record:
        flash('No calibration data found.', 'error')
        return redirect(url_for('calibration.history'))
    return render_template('calibration/view_record.html', instrument=instrument, record=record)


@calibration_bp.route('/enter/<int:instrument_id>', methods=['GET', 'POST'])
@login_required
@require_permission('enter_calibration')
def enter(instrument_id):
    instrument = Instrument.query.get_or_404(instrument_id)
    if instrument.status not in ['PENDING_CAL', 'REJECTED', 'CAL_DONE', 'APPROVED']:
        flash('This instrument is not ready for calibration entry.', 'error')
        return redirect(url_for('calibration.index'))
    if instrument.status in ['CAL_DONE', 'APPROVED'] and not (
        current_user.is_superadmin or current_user.has_permission('approve_calibration')
    ):
        flash('Only authorized users can edit submitted calibration records.', 'error')
        return redirect(url_for('calibration.index'))

    record = CalibrationRecord.query.filter_by(instrument_id=instrument.id).first()
    if not record:
        record = CalibrationRecord(instrument_id=instrument.id)
        db.session.add(record)

    masters = MasterInstrument.query.filter_by(is_active=True).all()
    masters = sorted(
        masters,
        key=lambda master: (
            -_master_match_score(instrument, master),
            master.asset_code or master.instrument_no or master.instrument_name or '',
        )
    )
    if instrument.pressure_unit and (not record.pressure_unit or _match_key(record.pressure_unit) == 'bar'):
        record.pressure_unit = instrument.pressure_unit
    mapped_masters = _mapped_masters_for_instrument(instrument, masters, record.date_of_calibration)
    fallback_master = _best_master_for_instrument(instrument, masters, record.date_of_calibration)
    preferred_masters = mapped_masters if mapped_masters is not None else (
        [fallback_master] if fallback_master else []
    )
    # An existing selection may be deliberate. Automatic matching only fills
    # an empty master slot and never silently replaces operator/history data.
    if preferred_masters and not record.master_instrument_ids:
        record.master_instrument_ids = [master.id for master in preferred_masters]

    parameter_template = _template_for(instrument)
    env_defaults = _discipline_env_defaults(instrument)
    if record.dynamic_parameters is None:
        record.dynamic_parameters = []
    if parameter_template:
        template_keys = [item.get('key') for item in (parameter_template.parameters or [])]
        record_keys = [item.get('key') for item in (record.dynamic_parameters or [])]
        if not record.dynamic_parameters or (record.is_draft and template_keys != record_keys):
            record.dynamic_parameters = parameter_template.parameters or []
            record.readings = []
    template_columns = _template_columns(parameter_template, record)
    if template_columns and not record.readings:
        record.readings = _default_reading_rows(template_columns)
    if not record.procedure_std:
        record.procedure_std = _default_wi_number(instrument, parameter_template)

    if request.method == 'POST':
        action = request.form.get('action', 'submit')
        # Environmental & dates
        default_temp, default_humidity = _discipline_env_defaults(instrument)
        record.env_temperature = request.form.get('env_temperature') or default_temp
        record.humidity = request.form.get('humidity') or default_humidity
        record.calibration_location = request.form.get('calibration_location') or instrument.calibration_location
        record.procedure_std = request.form.get('procedure_std') or _default_wi_number(instrument, parameter_template)
        record.date_of_calibration = datetime.strptime(request.form.get('date_of_calibration'), '%Y-%m-%d') if request.form.get('date_of_calibration') else None
        record.date_of_certificate_issue = None
        record.suggested_due_date = (
            record.date_of_calibration + timedelta(days=364)
            if record.date_of_calibration else None
        )

        try:
            master_ids = [int(value) for value in request.form.getlist('master_ids') if value]
            if len(master_ids) != len(set(master_ids)):
                raise ValueError('The same master cannot be selected twice.')
            selected_masters = MasterInstrument.query.filter(MasterInstrument.id.in_(master_ids)).all()
            if action != 'draft' and not selected_masters:
                raise ValueError('Select at least one traceable master.')
            if len(selected_masters) > 10:
                raise ValueError('Maximum 10 master traceability records are allowed.')
            if any(not m.is_active or not m.suggested_due_date or
                   (record.date_of_calibration and m.suggested_due_date.date() < record.date_of_calibration.date())
                   for m in selected_masters):
                raise ValueError('A selected master is inactive, missing due date, or overdue on the calibration date.')
            if action != 'draft' and not template_columns:
                raise ValueError('Upload and activate an Excel calibration format for this instrument before calibration.')
            readings = _read_template_rows(request.form, template_columns, _first_float(instrument.accuracy))
            readings = _calculate_template_rows(
                readings,
                template_columns,
                _first_float(instrument.accuracy),
            )
            if action != 'draft' and not readings:
                raise ValueError('Enter at least one calibration reading from the uploaded Excel format.')
            record.readings = readings
            record.master_instrument_ids = master_ids
            record.master_traceability = [{
                'instrument_name': master.instrument_name,
                'instrument_id': master.asset_code or master.instrument_no,
                'certificate_number': master.certificate_no,
                'calibration_date': master.calibration_date.strftime('%Y-%m-%d') if master.calibration_date else '',
                'due_date': master.suggested_due_date.strftime('%Y-%m-%d') if master.suggested_due_date else '',
                'nabl_information': master.status,
            } for master in selected_masters]
            record.calibration_method = 'EXCEL_TEMPLATE'
            record.pressure_unit = request.form.get('pressure_unit') or instrument.pressure_unit or (_unit_options()[0] if _unit_options() else '')
            record.acceptance_limit_mode = request.form.get('acceptance_limit_mode') or record.acceptance_limit_mode
            record.acceptance_limit = None
            record.calculation_resolution = None
            record.dynamic_parameters = template_columns
            record.is_draft = action == 'draft'
            record.remarks = request.form.get('remarks')
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
            return render_template('calibration/enter.html', instrument=instrument,
                                   record=record, masters=masters,
                                   parameter_template=parameter_template,
                                   env_defaults=env_defaults,
                                   template_columns=template_columns,
                                   unit_options=_unit_options(),
                                   work_instructions=_work_instructions_for(instrument))

        instrument.status = 'PENDING_CAL' if action == 'draft' else 'CAL_DONE'
        db.session.commit()
        flash('Calibration draft saved.' if action == 'draft' else 'Calibration data saved and submitted for approval.', 'success')
        return redirect(url_for('calibration.index'))

    return render_template('calibration/enter.html', instrument=instrument,
                           record=record, masters=masters,
                           parameter_template=parameter_template,
                           env_defaults=env_defaults,
                           template_columns=template_columns,
                           unit_options=_unit_options(),
                           work_instructions=_work_instructions_for(instrument))


# ==================== ADMIN APPROVALS ====================
@calibration_bp.route('/approvals')
@login_required
@require_permission('view_approvals')
def approvals():
    """List all instruments with status 'CAL_DONE' for admin review"""
    instruments = Instrument.query.filter_by(status='CAL_DONE').order_by(Instrument.created_at).all()
    return render_template('calibration/approvals.html', instruments=instruments)


@calibration_bp.route('/approvals/history')
@login_required
@require_permission('view_approvals')
def approvals_history():
    """Read-only approval/rejection history."""
    instruments = (
        Instrument.query
        .join(CalibrationRecord)
        .filter(Instrument.status.in_(['APPROVED', 'REJECTED']))
        .order_by(CalibrationRecord.approved_at.desc().nullslast(), CalibrationRecord.updated_at.desc().nullslast(), CalibrationRecord.created_at.desc())
        .limit(300)
        .all()
    )
    return render_template('calibration/approvals_history.html', instruments=instruments)


@calibration_bp.route('/review/<int:instrument_id>', methods=['GET', 'POST'])
@login_required
@require_permission('approve_calibration')
def review(instrument_id):
    instrument = Instrument.query.get_or_404(instrument_id)
    if instrument.status != 'CAL_DONE':
        flash('This instrument is not pending approval.', 'error')
        return redirect(url_for('calibration.approvals'))

    record = instrument.calibration_record
    if not record:
        flash('No calibration data found.', 'error')
        return redirect(url_for('calibration.approvals'))

    nabl_track = _nabl_track_for(instrument)

    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'approve':
            if (instrument.accreditation_type or 'NABL').strip().upper() == 'NABL':
                # Lock the allocation row and validate it before changing approval state.
                locked_track = (
                    NablTrack.query
                    .filter_by(id=nabl_track.id if nabl_track else None)
                    .with_for_update()
                    .first()
                ) if nabl_track else None
                if not _nabl_allocation_is_valid(locked_track, instrument, current_user):
                    flash('Number not allocated. Please contact Admin and try again.', 'error')
                    return redirect(url_for('calibration.review', instrument_id=instrument.id))
                nabl_track = locked_track
            result_keys = [
                column.get('key') for column in (record.dynamic_parameters or [])
                if _is_result_column(column.get('parameter_name'))
            ]
            if any(str(reading.get(key, '')).strip().upper() == 'FAIL'
                   for reading in (record.readings or []) for key in result_keys):
                flash('Calibration contains failed points and cannot be approved.', 'error')
                return redirect(url_for('calibration.review', instrument_id=instrument.id))
            if not request.form.get('certificate_no'):
                flash('Certificate number is required for approval.', 'error')
                return redirect(url_for('calibration.review', instrument_id=instrument.id))
            instrument.status = 'APPROVED'
            record.approved_by = current_user.id
            record.approved_at = datetime.utcnow()
            record.date_of_certificate_issue = record.approved_at
            if (instrument.accreditation_type or 'NABL').strip().upper() == 'NABL':
                record.certificate_no = _nabl_certificate_number(instrument, nabl_track)
                record.ulr_no = nabl_track.ulr_no
                nabl_track.status = 'USED'
                nabl_track.used_at = datetime.utcnow()
                nabl_track.instrument_id = instrument.id
            else:
                record.certificate_no = request.form.get('certificate_no') or _series_number('certificate_prefix', 'certificate_next_number', 'GCPL/CERT/')
                record.ulr_no = request.form.get('ulr_no') or _series_number('ulr_prefix', 'ulr_next_number', 'ULR/')
                _bump_series('certificate_next_number')
                _bump_series('ulr_next_number')
            flash(f'Calibration approved. Certificate No: {record.certificate_no}', 'success')
        elif action == 'reject':
            rejection_note = (request.form.get('rejection_note') or '').strip()
            if not rejection_note:
                flash('A rejection reason is required.', 'error')
                return redirect(url_for('calibration.review', instrument_id=instrument.id))
            instrument.status = 'REJECTED'
            record.rejection_note = rejection_note
            flash('Calibration rejected. Instrument returned to calibration engineer.', 'warning')
        db.session.commit()
        return redirect(url_for('calibration.approvals'))

    return render_template('calibration/review.html', instrument=instrument, record=record,
                           next_certificate_no=_nabl_certificate_number(instrument, nabl_track) or _series_number('certificate_prefix', 'certificate_next_number', 'GCPL/CERT/'),
                           next_ulr_no=(nabl_track.ulr_no if nabl_track and nabl_track.ulr_no else _next_nabl_ulr()))


@calibration_bp.route('/parameter-templates', methods=['GET', 'POST'])
@login_required
@require_permission('manage_settings')
def parameter_templates():
    if request.method == 'POST':
        upload = request.files.get('parameter_file')
        discipline = request.form.get('discipline', '').strip()
        instrument_type = request.form.get('instrument_type', '').strip()
        if not upload or not upload.filename.lower().endswith('.xlsx'):
            flash('Select a valid .xlsx parameter template.', 'error')
            return redirect(url_for('calibration.parameter_templates'))
        try:
            extracted_discipline, wi_number, parameters = _parse_parameter_template(upload)
            if not instrument_type:
                instrument_type = _instrument_name_from_filename(upload.filename)
            if not discipline and extracted_discipline:
                discipline = extracted_discipline
            if not discipline:
                discipline = 'General'
            if not instrument_type:
                raise ValueError('Instrument Type could not be determined from the upload.')
            template = CalibrationParameterTemplate.query.filter_by(
                discipline=discipline,
                instrument_type=instrument_type,
            ).first()
            if not template:
                template = CalibrationParameterTemplate(
                    discipline=discipline,
                    instrument_type=instrument_type,
                    created_by=current_user.id,
                )
                db.session.add(template)
            upload.stream.seek(0)
            safe_filename = _save_template_file(upload.filename, upload.stream.read())
            template.filename = safe_filename
            template.wi_number = wi_number
            template.aliases = list({instrument_type, _instrument_name_from_filename(upload.filename)})
            template.parameters = parameters
            template.is_active = True
            template_key = _match_key(instrument_type)
            for inst in Instrument.query.filter(Instrument.status.in_(['PENDING_CAL', 'REJECTED'])).all():
                if _match_key(inst.instrument_name) == template_key and inst.calibration_record:
                    inst.calibration_record.dynamic_parameters = parameters
                    inst.calibration_record.readings = []
            db.session.commit()
            flash(f'Parameter template saved with {len(parameters)} parameters.', 'success')
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
        return redirect(url_for('calibration.parameter_templates'))

    templates = CalibrationParameterTemplate.query.order_by(
        CalibrationParameterTemplate.discipline,
        CalibrationParameterTemplate.instrument_type,
    ).all()
    return render_template('calibration/parameter_templates.html', templates=templates)


@calibration_bp.route('/parameter-templates/import-zip', methods=['POST'])
@login_required
@require_permission('manage_settings')
def import_parameter_zip():
    upload = request.files.get('certificate_zip')
    if not upload or not upload.filename.lower().endswith('.zip'):
        flash('Select a valid sample certificate .zip file.', 'error')
        return redirect(url_for('calibration.parameter_templates'))
    created = updated = skipped = 0
    try:
        with ZipFile(upload.stream) as archive:
            for name in archive.namelist():
                if not name.lower().endswith('.xlsx') or name.endswith('/'):
                    continue
                file_data = archive.read(name)
                discipline, wi_number, parameters = _extract_certificate_parameters(BytesIO(file_data))
                if not parameters:
                    skipped += 1
                    continue
                instrument_type = _instrument_name_from_filename(name)
                template = CalibrationParameterTemplate.query.filter_by(
                    discipline=discipline or 'General',
                    instrument_type=instrument_type,
                ).first()
                if template:
                    updated += 1
                else:
                    template = CalibrationParameterTemplate(
                        discipline=discipline or 'General',
                        instrument_type=instrument_type,
                        created_by=current_user.id,
                    )
                    db.session.add(template)
                    created += 1
                template.filename = _save_template_file(name.rsplit('/', 1)[-1], file_data)
                template.wi_number = wi_number
                template.aliases = list({instrument_type, _instrument_name_from_filename(name.rsplit('/', 1)[-1])})
                template.parameters = parameters
                template.is_active = True
        db.session.commit()
        flash(f'Imported certificate parameters: {created} created, {updated} updated, {skipped} skipped.', 'success')
    except Exception as exc:
        db.session.rollback()
        flash(f'Certificate ZIP import failed: {exc}', 'error')
    return redirect(url_for('calibration.parameter_templates'))

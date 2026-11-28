from datetime import datetime, timedelta
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


MAIN_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PACKAGE_REL_NS = 'http://schemas.openxmlformats.org/package/2006/relationships'


def _column_index(reference):
    letters = ''.join(char for char in reference if char.isalpha())
    result = 0
    for char in letters:
        result = result * 26 + ord(char.upper()) - 64
    return result - 1


def _shared_strings(archive):
    try:
        root = ET.fromstring(archive.read('xl/sharedStrings.xml'))
    except KeyError:
        return []
    return [''.join(node.text or '' for node in item.iter(f'{{{MAIN_NS}}}t'))
            for item in root.findall(f'{{{MAIN_NS}}}si')]


def _sheet_path(archive, requested_name=None):
    workbook = ET.fromstring(archive.read('xl/workbook.xml'))
    relationships = ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
    targets = {item.get('Id'): item.get('Target') for item in relationships}
    first_target = None
    for sheet in workbook.find(f'{{{MAIN_NS}}}sheets'):
        target = targets[sheet.get(f'{{{REL_NS}}}id')]
        target = target.lstrip('/')
        target = target if target.startswith('xl/') else 'xl/' + target
        if first_target is None:
            first_target = target
        if requested_name is None or sheet.get('name') == requested_name:
            return target
    if requested_name == 'Master Upload' and first_target:
        return first_target
    raise ValueError(f'Worksheet "{requested_name}" was not found.')


def read_xlsx_rows(file_stream, sheet_name='Master Upload'):
    try:
        data = file_stream.read()
        with ZipFile(BytesIO(data)) as archive:
            strings = _shared_strings(archive)
            root = ET.fromstring(archive.read(_sheet_path(archive, sheet_name)))
    except (BadZipFile, KeyError, ET.ParseError) as exc:
        raise ValueError('The uploaded file is not a valid .xlsx workbook.') from exc

    rows = []
    for row_node in root.iter(f'{{{MAIN_NS}}}row'):
        values = []
        for cell in row_node.findall(f'{{{MAIN_NS}}}c'):
            index = _column_index(cell.get('r', 'A1'))
            while len(values) <= index:
                values.append('')
            cell_type = cell.get('t')
            value_node = cell.find(f'{{{MAIN_NS}}}v')
            inline_node = cell.find(f'{{{MAIN_NS}}}is')
            if cell_type == 'inlineStr' and inline_node is not None:
                value = ''.join(node.text or '' for node in inline_node.iter(f'{{{MAIN_NS}}}t'))
            elif value_node is None:
                value = ''
            elif cell_type == 's':
                value = strings[int(value_node.text)]
            elif cell_type == 'b':
                value = value_node.text == '1'
            else:
                value = value_node.text or ''
            values[index] = value
        rows.append(values)
    return rows


def read_first_sheet_rows(file_stream):
    return read_xlsx_rows(file_stream, sheet_name=None)


def parse_date(value, field_name):
    if value in (None, ''):
        return None
    text = str(value).strip()
    try:
        if text.replace('.', '', 1).isdigit():
            return datetime(1899, 12, 30) + timedelta(days=float(text))
        return datetime.strptime(text[:10], '%Y-%m-%d')
    except ValueError as exc:
        raise ValueError(f'{field_name} must use YYYY-MM-DD format.') from exc


def parse_boolean(value, default=True):
    if value in (None, ''):
        return default
    text = str(value).strip().lower()
    if text in ('yes', 'y', 'true', '1', 'active'):
        return True
    if text in ('no', 'n', 'false', '0', 'inactive'):
        return False
    raise ValueError('Active must be Yes or No.')

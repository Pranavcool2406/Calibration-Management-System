import json
import os
import re

from flask import current_app


def normalize_mapping_name(value):
    return ' '.join(str(value or '').replace('\r', ' ').replace('\n', ' ').split()).strip().casefold()


def split_master_names(value, expected_count=None):
    names = []
    raw_value = str(value or '').replace('\r', ' ')
    semicolon_parts = [item for item in raw_value.split(';') if item.strip()]
    if expected_count and len(semicolon_parts) == 1:
        line_parts = [item for item in raw_value.split('\n') if item.strip()]
        parts = line_parts if len(line_parts) == expected_count else semicolon_parts
    else:
        parts = semicolon_parts
    for item in parts:
        item = ' '.join(item.split()).strip()
        if item and normalize_mapping_name(item) not in {normalize_mapping_name(name) for name in names}:
            names.append(item)
    return names


def mapping_path():
    os.makedirs(current_app.instance_path, exist_ok=True)
    return os.path.join(current_app.instance_path, 'instrument_master_mapping.json')


def load_mapping():
    try:
        with open(mapping_path(), 'r', encoding='utf-8') as handle:
            data = json.load(handle)
    except (FileNotFoundError, OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_mapping(mapping):
    path = mapping_path()
    temporary = f'{path}.tmp'
    with open(temporary, 'w', encoding='utf-8') as handle:
        json.dump(mapping, handle, ensure_ascii=False, indent=2)
    os.replace(temporary, path)


def mapped_master_names(instrument_name):
    """Return mapped names, or None when the instrument has no mapping."""
    entry = load_mapping().get(normalize_mapping_name(instrument_name))
    if not entry:
        return None
    return list(entry.get('master_names') or [])


def mapping_rows(mapping=None):
    mapping = mapping if mapping is not None else load_mapping()
    return sorted(mapping.values(), key=lambda item: normalize_mapping_name(item.get('instrument_name')))

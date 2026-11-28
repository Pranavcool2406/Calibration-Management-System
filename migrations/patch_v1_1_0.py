from sqlalchemy import text

from app import create_app, db


STATEMENTS = [
    "CREATE TABLE IF NOT EXISTS calibration_parameter_templates (id SERIAL PRIMARY KEY, discipline VARCHAR(80) NOT NULL, instrument_type VARCHAR(120) NOT NULL, filename VARCHAR(255), wi_number VARCHAR(120), aliases JSON, parameters JSON, is_active BOOLEAN DEFAULT TRUE, created_by INTEGER, created_at TIMESTAMP, updated_at TIMESTAMP)",
    "CREATE TABLE IF NOT EXISTS work_instructions (id SERIAL PRIMARY KEY, instrument_type VARCHAR(200) NOT NULL, document_name VARCHAR(300), doc_no VARCHAR(100) NOT NULL, discipline VARCHAR(80), is_active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP, updated_at TIMESTAMP)",
    "ALTER TABLE instruments ADD COLUMN IF NOT EXISTS instrument_location VARCHAR(120)",
    "ALTER TABLE instruments ADD COLUMN IF NOT EXISTS least_count VARCHAR(100)",
    "ALTER TABLE instruments ADD COLUMN IF NOT EXISTS pressure_unit VARCHAR(30)",
    "ALTER TABLE instruments ADD COLUMN IF NOT EXISTS nabl_tracking_no VARCHAR(80)",
    "ALTER TABLE instruments ADD COLUMN IF NOT EXISTS certificate_template_filename VARCHAR(255)",
    "UPDATE instruments SET least_count = resolution WHERE least_count IS NULL AND resolution IS NOT NULL",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS customer_name VARCHAR(200)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS customer_code VARCHAR(80)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS location VARCHAR(120)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS department VARCHAR(120)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS calibration_frequency VARCHAR(80)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS acceptance_criteria VARCHAR(200)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS wi_number VARCHAR(100)",
    "ALTER TABLE calibration_parameter_templates ADD COLUMN IF NOT EXISTS wi_number VARCHAR(120)",
    "INSERT INTO app_settings (key, value) VALUES ('unit_options', 'Bar,kg/cm2,MPa,psi,Pa,kPa,mmWC') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('certificate_prefix', 'GCPL/CERT/') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('certificate_next_number', '1') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('ulr_prefix', 'ULR/') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('ulr_next_number', '1') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('src_serial_prefix', 'SRC-') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('src_starting_number', '1') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('nabl_prefix', 'NABL-2026-') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('nabl_next_number', '1') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('non_nabl_prefix', 'NCAL-') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('non_nabl_next_number', '1') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('schema_version', '1.1.0') ON CONFLICT (key) DO UPDATE SET value='1.1.0'",
]


def upgrade():
    app = create_app()
    with app.app_context():
        for statement in STATEMENTS:
            db.session.execute(text(statement))
        db.session.commit()
        print('Patch v1.1.0 migration complete.')


if __name__ == '__main__':
    upgrade()

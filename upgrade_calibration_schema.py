"""Add pressure-gauge calibration and master traceability fields to an existing database."""

from sqlalchemy import text

from app import create_app, db


STATEMENTS = [
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS measurement_range VARCHAR(100)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS resolution VARCHAR(50)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS accuracy VARCHAR(50)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS unit VARCHAR(30)",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS expanded_uncertainty DOUBLE PRECISION",
    "ALTER TABLE master_instruments ADD COLUMN IF NOT EXISTS calibration_date TIMESTAMP",
    "ALTER TABLE instruments ADD COLUMN IF NOT EXISTS vendor_name VARCHAR(200)",
    "ALTER TABLE instruments ADD COLUMN IF NOT EXISTS accreditation_type VARCHAR(20) DEFAULT 'NABL'",
    "ALTER TABLE instruments ADD COLUMN IF NOT EXISTS po_number VARCHAR(100)",
    "ALTER TABLE instruments ADD COLUMN IF NOT EXISTS calibration_location VARCHAR(30) DEFAULT 'In Lab'",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS master_instrument_ids JSON",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS master_traceability JSON",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS calibration_method VARCHAR(50) DEFAULT 'PRESSURE_GAUGE'",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS pressure_unit VARCHAR(30) DEFAULT 'bar'",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS acceptance_limit_mode VARCHAR(30) DEFAULT 'Custom'",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS acceptance_limit DOUBLE PRECISION",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS calculation_resolution DOUBLE PRECISION",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS dynamic_parameters JSON",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS is_draft BOOLEAN DEFAULT FALSE",
    "ALTER TABLE calibration_records ADD COLUMN IF NOT EXISTS remarks TEXT",
    """
    CREATE TABLE IF NOT EXISTS calibration_parameter_templates (
        id SERIAL PRIMARY KEY,
        discipline VARCHAR(80) NOT NULL,
        instrument_type VARCHAR(120) NOT NULL,
        filename VARCHAR(255),
        aliases JSON,
        parameters JSON,
        is_active BOOLEAN DEFAULT TRUE,
        created_by INTEGER REFERENCES users(id),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT uq_cal_param_template_type UNIQUE (discipline, instrument_type)
    )
    """,
    "ALTER TABLE calibration_parameter_templates ADD COLUMN IF NOT EXISTS aliases JSON",
    """
    CREATE TABLE IF NOT EXISTS work_instructions (
        id SERIAL PRIMARY KEY,
        instrument_type VARCHAR(200) NOT NULL,
        document_name VARCHAR(300),
        doc_no VARCHAR(100) NOT NULL,
        discipline VARCHAR(80),
        is_active BOOLEAN DEFAULT TRUE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_settings (
        key VARCHAR(80) PRIMARY KEY,
        value VARCHAR(255),
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "INSERT INTO app_settings (key, value) VALUES ('src_prefix', 'SRC') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('src_next_number', '1') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('job_prefix', 'JOB') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('job_next_number', '1') ON CONFLICT (key) DO NOTHING",
    """
    CREATE TABLE IF NOT EXISTS delivery_challans (
        id SERIAL PRIMARY KEY,
        challan_no VARCHAR(50) UNIQUE NOT NULL,
        challan_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        customer_name VARCHAR(200) NOT NULL,
        customer_address TEXT,
        purpose VARCHAR(200),
        challan_type VARCHAR(30) DEFAULT 'Returnable',
        receiver_name VARCHAR(120),
        prepared_by VARCHAR(120),
        issued_by VARCHAR(120),
        notes TEXT,
        created_by INTEGER REFERENCES users(id),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS delivery_challan_items (
        id SERIAL PRIMARY KEY,
        challan_id INTEGER NOT NULL REFERENCES delivery_challans(id) ON DELETE CASCADE,
        sr_no INTEGER NOT NULL,
        particulars TEXT NOT NULL,
        quantity VARCHAR(50),
        remarks TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_delivery_challans_challan_date ON delivery_challans (challan_date)",
    "CREATE INDEX IF NOT EXISTS ix_delivery_challans_customer_name ON delivery_challans (customer_name)",
    "INSERT INTO app_settings (key, value) VALUES ('dc_prefix', '') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO app_settings (key, value) VALUES ('dc_next_number', '1557') ON CONFLICT (key) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('view_delivery_challan', 'View Delivery Challan', 'delivery') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('create_delivery_challan', 'Create Delivery Challan', 'delivery') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('download_delivery_challan', 'Download Delivery Challan', 'delivery') ON CONFLICT (name) DO NOTHING",
    """
    CREATE TABLE IF NOT EXISTS src_tracks (
        id SERIAL PRIMARY KEY,
        month VARCHAR(20),
        src_no VARCHAR(50) NOT NULL,
        job_no VARCHAR(50),
        instrument_name VARCHAR(200) NOT NULL,
        instrument_range VARCHAR(200),
        asset_serial_no VARCHAR(120),
        client_company_name VARCHAR(200) NOT NULL,
        instrument_qty INTEGER DEFAULT 1,
        purpose VARCHAR(80) DEFAULT 'Calib',
        dispatch_date_to_gc TIMESTAMP,
        dispatch_date_to_client TIMESTAMP,
        engineer_name VARCHAR(120),
        is_received BOOLEAN DEFAULT FALSE,
        received_date TIMESTAMP,
        barcode_no VARCHAR(100) UNIQUE,
        created_by INTEGER REFERENCES users(id),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_src_tracks_src_no ON src_tracks (src_no)",
    "CREATE INDEX IF NOT EXISTS ix_src_tracks_client_company_name ON src_tracks (client_company_name)",
    "CREATE INDEX IF NOT EXISTS ix_src_tracks_is_received ON src_tracks (is_received)",
    "INSERT INTO permissions (name, display_name, module) VALUES ('view_src_track', 'View SRC Track', 'src_track') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('create_src_track', 'Create SRC Track', 'src_track') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('edit_src_track', 'Edit SRC Track', 'src_track') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('delete_src_track', 'Delete SRC Track', 'src_track') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('download_src_track', 'Download SRC Track', 'src_track') ON CONFLICT (name) DO NOTHING",
    """
    CREATE TABLE IF NOT EXISTS master_tracks (
        id SERIAL PRIMARY KEY,
        instrument_out_date TIMESTAMP,
        master_instrument_name VARCHAR(200) NOT NULL,
        hnc_code VARCHAR(100),
        location_company_name VARCHAR(200),
        is_received BOOLEAN DEFAULT FALSE,
        received_date TIMESTAMP,
        remarks VARCHAR(200),
        barcode_no VARCHAR(100) UNIQUE,
        created_by INTEGER REFERENCES users(id),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_master_tracks_master_instrument_name ON master_tracks (master_instrument_name)",
    "CREATE INDEX IF NOT EXISTS ix_master_tracks_location_company_name ON master_tracks (location_company_name)",
    "CREATE INDEX IF NOT EXISTS ix_master_tracks_is_received ON master_tracks (is_received)",
    "INSERT INTO permissions (name, display_name, module) VALUES ('view_master_track', 'View Master Track', 'master_track') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('create_master_track', 'Create Master Track', 'master_track') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('edit_master_track', 'Edit Master Track', 'master_track') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('delete_master_track', 'Delete Master Track', 'master_track') ON CONFLICT (name) DO NOTHING",
    "INSERT INTO permissions (name, display_name, module) VALUES ('download_master_track', 'Download Master Track', 'master_track') ON CONFLICT (name) DO NOTHING",
]


def upgrade():
    app = create_app()
    with app.app_context():
        for statement in STATEMENTS:
            db.session.execute(text(statement))
        db.session.execute(text("""
            INSERT INTO group_permissions (group_id, permission_id)
            SELECT groups.id, permissions.id
            FROM groups CROSS JOIN permissions
            WHERE groups.name = 'SuperAdmin'
              AND permissions.name IN (
                'view_delivery_challan', 'create_delivery_challan', 'download_delivery_challan',
                'view_src_track', 'create_src_track', 'edit_src_track', 'delete_src_track', 'download_src_track',
                'view_master_track', 'create_master_track', 'edit_master_track', 'delete_master_track', 'download_master_track'
              )
            ON CONFLICT DO NOTHING
        """))
        db.session.commit()
        try:
            from app.settings import auto_import_work_instructions_if_empty
            imported, filename = auto_import_work_instructions_if_empty()
            if imported:
                print(f"Imported {imported} Work Instruction numbers from {filename}.")
        except Exception as exc:
            db.session.rollback()
            print(f"Work Instruction auto-import skipped: {exc}")
        print("Calibration schema upgrade complete.")


if __name__ == "__main__":
    upgrade()

from app import db, login_manager
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from sqlalchemy.orm import relationship


# ── Association table: Group ↔ Permissions ───────────────────────────────────
group_permissions = db.Table(
    'group_permissions',
    db.Column('group_id', db.Integer, db.ForeignKey('groups.id'), primary_key=True),
    db.Column('permission_id', db.Integer, db.ForeignKey('permissions.id'), primary_key=True),
)


class Permission(db.Model):
    __tablename__ = 'permissions'

    id          = db.Column(db.Integer, primary_key=True)
    name        = db.Column(db.String(80), unique=True, nullable=False)   # e.g. 'manage_users'
    display_name = db.Column(db.String(120), nullable=False)              # e.g. 'Manage Users'
    module      = db.Column(db.String(80), nullable=False)                # e.g. 'admin'
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Permission {self.name}>'


class Group(db.Model):
    __tablename__ = 'groups'

    id          = db.Column(db.Integer, primary_key=True)
    name        = db.Column(db.String(80), unique=True, nullable=False)
    description = db.Column(db.String(255))
    is_active   = db.Column(db.Boolean, default=True)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at  = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    permissions = db.relationship('Permission', secondary=group_permissions, backref='groups', lazy='subquery')
    users       = db.relationship('User', backref='group', lazy=True)

    def has_permission(self, permission_name):
        return any(p.name == permission_name for p in self.permissions)

    def __repr__(self):
        return f'<Group {self.name}>'

# model Master Equipment Template

class MasterInstrument(db.Model):
    """Master Sheet – reference instruments (editable only by Admin)"""
    __tablename__ = 'master_instruments'

    id = db.Column(db.Integer, primary_key=True)
    instrument_no = db.Column(db.String(50), unique=True)          # Sequential / GCxxxx
    instrument_name = db.Column(db.String(200), nullable=False)
    make = db.Column(db.String(100))
    model = db.Column(db.String(100))
    asset_code = db.Column(db.String(100))                         # GCP-XXX
    certificate_no = db.Column(db.String(100))
    calibrated_by = db.Column(db.String(200))                      # Lab name
    suggested_due_date = db.Column(db.DateTime)
    remarks = db.Column(db.Text)
    discipline = db.Column(db.String(50))                          # ET Lab, Mech Lab, Thermal Lab, Pressure Lab
    serial_no = db.Column(db.String(100))
    status = db.Column(db.String(30), default='NABL')              # NABL / Non-NABL
    is_active = db.Column(db.Boolean, default=True)
    measurement_range = db.Column(db.String(100))
    resolution = db.Column(db.String(50))
    accuracy = db.Column(db.String(50))
    unit = db.Column(db.String(30))
    expanded_uncertainty = db.Column(db.Float)
    calibration_date = db.Column(db.DateTime)
    customer_name = db.Column(db.String(200))
    customer_code = db.Column(db.String(80))
    location = db.Column(db.String(120))
    department = db.Column(db.String(120))
    calibration_frequency = db.Column(db.String(80))
    acceptance_criteria = db.Column(db.String(200))
    wi_number = db.Column(db.String(100))

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<MasterInstrument {self.instrument_name}>' 

class User(db.Model, UserMixin):
    __tablename__ = 'users'

    id            = db.Column(db.Integer, primary_key=True)
    username      = db.Column(db.String(80), unique=True, nullable=False)
    email         = db.Column(db.String(120), unique=True, nullable=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name     = db.Column(db.String(150))
    group_id      = db.Column(db.Integer, db.ForeignKey('groups.id'), nullable=True)
    is_active     = db.Column(db.Boolean, default=True)
    is_superadmin = db.Column(db.Boolean, default=False)
    active_session_token = db.Column(db.String(128))
    force_password_reset = db.Column(db.Boolean, default=False)
    last_login    = db.Column(db.DateTime)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at    = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def has_permission(self, permission_name):
        if self.is_superadmin:
            return True
        if self.group:
            return self.group.has_permission(permission_name)
        return False

    def get_permissions(self):
        if self.is_superadmin:
            return [p.name for p in Permission.query.all()]
        if self.group:
            return [p.name for p in self.group.permissions]
        return []

    def __repr__(self):
        return f'<User {self.username}>'
# Add to existing models.py

from sqlalchemy.orm import relationship
from datetime import datetime, timedelta

class Instrument(db.Model):
    """SRC Inward – instrument received for calibration"""
    __tablename__ = 'instruments'

    id = db.Column(db.Integer, primary_key=True)
    # SRC / Customer fields
    src_no = db.Column(db.String(50), nullable=False)          # Service Receipt Certificate No.
    job_no = db.Column(db.String(50), nullable=False)
    customer_name = db.Column(db.String(200), nullable=False)
    customer_address = db.Column(db.Text)
    vendor_name = db.Column(db.String(200))
    accreditation_type = db.Column(db.String(20), default='NABL')
    po_number = db.Column(db.String(100))
    asset_code = db.Column(db.String(100), nullable=False)
    division = db.Column(db.String(100))
    inst_condition = db.Column(db.String(50), default='OK')    # OK, Damaged, Partially Working, Not Working
    calibration_location = db.Column(db.String(30), default='In Lab')
    instrument_location = db.Column(db.String(120))
    least_count = db.Column(db.String(100))
    pressure_unit = db.Column(db.String(30))
    nabl_tracking_no = db.Column(db.String(80), unique=True)
    certificate_template_filename = db.Column(db.String(255))

    # Instrument template fields (locked after template selection)
    instrument_name = db.Column(db.String(200), nullable=False)
    make = db.Column(db.String(100))
    model = db.Column(db.String(100))
    serial_no = db.Column(db.String(100))
    inst_range = db.Column(db.String(200))
    resolution = db.Column(db.String(100))
    accuracy = db.Column(db.String(100))
    discipline = db.Column(db.String(50))                      # Electro-Technical, Mechanical, Pressure, Thermal

    # Dates & Status
    src_date = db.Column(db.DateTime, default=datetime.utcnow)
    receipt_date = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(30), default='INWARD')        # INWARD, PENDING_CAL, CAL_DONE, APPROVED, REJECTED
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    # Relationships
    calibration_record = db.relationship('CalibrationRecord', backref='instrument', uselist=False)
    created_by_user = db.relationship('User', foreign_keys=[created_by])

    def __repr__(self):
        return f'<Instrument {self.src_no} - {self.instrument_name}>'


class CalibrationRecord(db.Model):
    """Calibration data entered by Calibration Engineer"""
    __tablename__ = 'calibration_records'

    id = db.Column(db.Integer, primary_key=True)
    instrument_id = db.Column(db.Integer, db.ForeignKey('instruments.id'), nullable=False, unique=True)

    # Environmental conditions
    env_temperature = db.Column(db.String(50))
    humidity = db.Column(db.String(50))
    calibration_location = db.Column(db.String(100))
    procedure_std = db.Column(db.String(200))

    # Dates
    date_of_calibration = db.Column(db.DateTime)
    date_of_certificate_issue = db.Column(db.DateTime)
    suggested_due_date = db.Column(db.DateTime)

    # Readings (JSON field for multiple test points)
    readings = db.Column(db.JSON, default=list)   # list of {nominal, found, error, result}
    master_instrument_ids = db.Column(db.JSON, default=list)
    master_traceability = db.Column(db.JSON, default=list)
    calibration_method = db.Column(db.String(50), default='PRESSURE_GAUGE')
    pressure_unit = db.Column(db.String(30), default='bar')
    acceptance_limit_mode = db.Column(db.String(30), default='Custom')
    acceptance_limit = db.Column(db.Float)
    calculation_resolution = db.Column(db.Float)
    dynamic_parameters = db.Column(db.JSON, default=list)
    is_draft = db.Column(db.Boolean, default=False)
    remarks = db.Column(db.Text)

    # Approval
    approved_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    approved_at = db.Column(db.DateTime)
    rejection_note = db.Column(db.Text)
    certificate_no = db.Column(db.String(50))
    ulr_no = db.Column(db.String(100))

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)
    approved_by_user = db.relationship('User', foreign_keys=[approved_by])

    def __repr__(self):
        return f'<CalibrationRecord instrument_id={self.instrument_id}>'


class DeliveryChallan(db.Model):
    __tablename__ = 'delivery_challans'

    id = db.Column(db.Integer, primary_key=True)
    challan_no = db.Column(db.String(50), unique=True, nullable=False)
    challan_date = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    customer_name = db.Column(db.String(200), nullable=False)
    customer_address = db.Column(db.Text)
    purpose = db.Column(db.String(200))
    challan_type = db.Column(db.String(30), default='Returnable')
    receiver_name = db.Column(db.String(120))
    prepared_by = db.Column(db.String(120))
    issued_by = db.Column(db.String(120))
    notes = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    items = db.relationship(
        'DeliveryChallanItem',
        backref='challan',
        lazy=True,
        cascade='all, delete-orphan',
        order_by='DeliveryChallanItem.sr_no',
    )
    created_by_user = db.relationship('User', foreign_keys=[created_by])

    def __repr__(self):
        return f'<DeliveryChallan {self.challan_no}>'


class DeliveryChallanItem(db.Model):
    __tablename__ = 'delivery_challan_items'

    id = db.Column(db.Integer, primary_key=True)
    challan_id = db.Column(db.Integer, db.ForeignKey('delivery_challans.id'), nullable=False)
    sr_no = db.Column(db.Integer, nullable=False)
    particulars = db.Column(db.Text, nullable=False)
    quantity = db.Column(db.String(50))
    remarks = db.Column(db.Text)

    def __repr__(self):
        return f'<DeliveryChallanItem {self.challan_id}/{self.sr_no}>'


class SrcTrack(db.Model):
    __tablename__ = 'src_tracks'

    id = db.Column(db.Integer, primary_key=True)
    month = db.Column(db.String(20))
    src_no = db.Column(db.String(50), nullable=False)
    job_no = db.Column(db.String(50))
    instrument_name = db.Column(db.String(200), nullable=False)
    instrument_range = db.Column(db.String(200))
    asset_serial_no = db.Column(db.String(120))
    client_company_name = db.Column(db.String(200), nullable=False)
    client_company_address = db.Column(db.Text)
    recipient_company_name = db.Column(db.String(200))
    recipient_company_address = db.Column(db.Text)
    source_instrument_id = db.Column(db.Integer, db.ForeignKey('instruments.id'))
    instrument_qty = db.Column(db.Integer, default=1)
    purpose = db.Column(db.String(80), default='Calib')
    dispatch_date_to_gc = db.Column(db.DateTime)
    dispatch_date_to_client = db.Column(db.DateTime)
    engineer_name = db.Column(db.String(120))
    is_received = db.Column(db.Boolean, default=False)
    received_date = db.Column(db.DateTime)
    barcode_no = db.Column(db.String(100), unique=True)
    outward_no = db.Column(db.String(20), unique=True)
    challan_type = db.Column(db.String(30), default='Returnable')
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    created_by_user = db.relationship('User', foreign_keys=[created_by])
    source_instrument = db.relationship('Instrument', foreign_keys=[source_instrument_id])

    def __repr__(self):
        return f'<SrcTrack {self.src_no}/{self.job_no}>'


class MasterTrack(db.Model):
    __tablename__ = 'master_tracks'

    id = db.Column(db.Integer, primary_key=True)
    master_trace_no = db.Column(db.String(20), unique=True)
    challan_type = db.Column(db.String(30), default='Returnable')
    instrument_out_date = db.Column(db.DateTime)
    master_instrument_name = db.Column(db.String(200), nullable=False)
    hnc_code = db.Column(db.String(100))
    location_company_name = db.Column(db.String(200))
    engineer_name = db.Column(db.String(120))
    receiver_name = db.Column(db.String(120))
    instrument_condition = db.Column(db.String(80))
    is_received = db.Column(db.Boolean, default=False)
    received_date = db.Column(db.DateTime)
    remarks = db.Column(db.String(200))
    barcode_no = db.Column(db.String(100), unique=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    created_by_user = db.relationship('User', foreign_keys=[created_by])
    instrument_rows = db.relationship(
        'MasterTrackInstrument',
        back_populates='master_track',
        cascade='all, delete-orphan',
        order_by='MasterTrackInstrument.sort_order',
    )

    def __repr__(self):
        return f'<MasterTrack {self.master_instrument_name}>'


class MasterTrackInstrument(db.Model):
    __tablename__ = 'master_track_instruments'

    id = db.Column(db.Integer, primary_key=True)
    master_track_id = db.Column(db.Integer, db.ForeignKey('master_tracks.id'), nullable=False, index=True)
    master_instrument_id = db.Column(db.Integer, db.ForeignKey('master_instruments.id'), nullable=True)
    instrument_name = db.Column(db.String(200), nullable=False)
    asset_code = db.Column(db.String(100))
    sort_order = db.Column(db.Integer, nullable=False, default=1)

    master_track = db.relationship('MasterTrack', back_populates='instrument_rows')
    master_instrument = db.relationship('MasterInstrument')


class NablTrack(db.Model):
    """Imported and generated NABL register entries used for NABL numbering."""
    __tablename__ = 'nabl_tracks'

    id = db.Column(db.Integer, primary_key=True)
    month = db.Column(db.String(20))
    company = db.Column(db.String(200))
    person = db.Column(db.String(120))
    work_done_by = db.Column(db.String(120))
    src_no = db.Column(db.String(50), nullable=False)
    job_no = db.Column(db.String(50), nullable=False)
    nabl_no = db.Column(db.String(120), unique=True, nullable=False, index=True)
    ulr_no = db.Column(db.String(120))
    non_nabl_cert_no = db.Column(db.String(120))
    src_date = db.Column(db.DateTime)
    nabl_issue_date = db.Column(db.DateTime)
    sr_no = db.Column(db.Integer)
    location = db.Column(db.String(120))
    status = db.Column(db.String(30), default='AVAILABLE')
    source_filename = db.Column(db.String(255))
    instrument_id = db.Column(db.Integer, db.ForeignKey('instruments.id'), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    allocated_to = db.Column(db.Integer, db.ForeignKey('users.id'))
    allocated_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    allocated_at = db.Column(db.DateTime)
    used_at = db.Column(db.DateTime)
    last_modified_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    instrument = db.relationship('Instrument', foreign_keys=[instrument_id])
    created_by_user = db.relationship('User', foreign_keys=[created_by])
    allocated_to_user = db.relationship('User', foreign_keys=[allocated_to])
    allocated_by_user = db.relationship('User', foreign_keys=[allocated_by])
    last_modified_by_user = db.relationship('User', foreign_keys=[last_modified_by])

    def __repr__(self):
        return f'<NablTrack {self.nabl_no}>'


class CalibrationParameterTemplate(db.Model):
    __tablename__ = 'calibration_parameter_templates'

    id = db.Column(db.Integer, primary_key=True)
    discipline = db.Column(db.String(80), nullable=False)
    instrument_type = db.Column(db.String(120), nullable=False)
    filename = db.Column(db.String(255))
    wi_number = db.Column(db.String(120))
    aliases = db.Column(db.JSON, default=list)
    parameters = db.Column(db.JSON, default=list)
    is_active = db.Column(db.Boolean, default=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('discipline', 'instrument_type', name='uq_cal_param_template_type'),
    )

    def __repr__(self):
        return f'<CalibrationParameterTemplate {self.discipline}/{self.instrument_type}>'


class WorkInstruction(db.Model):
    __tablename__ = 'work_instructions'

    id = db.Column(db.Integer, primary_key=True)
    instrument_type = db.Column(db.String(200), nullable=False)
    document_name = db.Column(db.String(300))
    doc_no = db.Column(db.String(100), nullable=False)
    discipline = db.Column(db.String(80))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<WorkInstruction {self.instrument_type} {self.doc_no}>'


class AppSetting(db.Model):
    __tablename__ = 'app_settings'

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.String(255))
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @classmethod
    def get_value(cls, key, default=''):
        row = cls.query.get(key)
        return row.value if row and row.value is not None else default

    @classmethod
    def set_value(cls, key, value):
        row = cls.query.get(key)
        if not row:
            row = cls(key=key)
            db.session.add(row)
        row.value = str(value)
        return row

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

from flask import Blueprint, render_template, request
from flask_login import login_required, current_user
from app.models import Instrument, CalibrationRecord, SrcTrack, MasterTrack, DeliveryChallan
from datetime import datetime, timedelta

dashboard_bp = Blueprint('dashboard', __name__)


def _delivery_item_matches_instrument(item, instrument, challan):
    """Return true only for an exact, company-scoped item match."""
    def clean(value):
        return ' '.join(str(value or '').casefold().split())

    def usable(value):
        value = clean(value)
        return value if value not in {'', '-', '--', '---', '----', 'n/a', 'na', 'null', 'none'} else ''

    def same_customer(left, right):
        if not left or not right:
            return False
        if left == right:
            return True
        # Delivery Challans may contain the customer's approved short label
        # (for example HAIER) while SRC stores the legal customer name.
        return left.split(' ', 1)[0] == right.split(' ', 1)[0] and len(left.split(' ', 1)[0]) >= 4

    customer = usable(challan.customer_name)
    instrument_customer = usable(instrument.customer_name)
    if not same_customer(customer, instrument_customer):
        return False

    segments = {}
    for segment in (item.particulars or '').split('|'):
        if ':' not in segment:
            continue
        key, value = segment.split(':', 1)
        segments[clean(key).replace(' ', '/')] = usable(value)

    instrument_name = usable(instrument.instrument_name)
    item_name = segments.get('instrument', '')
    if not instrument_name or (item_name and item_name != instrument_name):
        return False

    item_asset = segments.get('asset/serial', '')
    if item_asset:
        identifiers = {
            value for value in (usable(instrument.serial_no), usable(instrument.asset_code)) if value
        }
        if not identifiers or item_asset not in identifiers:
            return False
    else:
        # Without a stored serial/asset snapshot there is not enough reliable
        # identity to expose a challan for the instrument.
        return False

    # Newer/manual item snapshots may include these fields. When present,
    # require exact equality; never infer missing make/model values.
    for key, instrument_value in (('make', instrument.make), ('model', instrument.model)):
        item_value = segments.get(key, '')
        expected_value = usable(instrument_value)
        if item_value and item_value != expected_value:
            return False

    return True


@dashboard_bp.route('/dashboard')
@login_required
def index():
    # Counts by status
    total_instruments = Instrument.query.count()
    pending_cal = Instrument.query.filter_by(status='PENDING_CAL').count()
    calibration_done = Instrument.query.filter_by(status='CAL_DONE').count()
    approved = Instrument.query.filter_by(status='APPROVED').count()
    instruments_out = (
        SrcTrack.query.filter_by(is_received=False).count()
        + MasterTrack.query.filter_by(is_received=False).count()
    )
    on_site_query = Instrument.query.outerjoin(CalibrationRecord).filter(
        (Instrument.calibration_location == 'On Site')
        | (CalibrationRecord.calibration_location == 'On Site')
    )
    on_site_total = on_site_query.count()
    on_site_pending = on_site_query.filter(Instrument.status.in_(['PENDING_CAL', 'REJECTED'])).count()
    on_site_completed = on_site_query.filter(Instrument.status.in_(['CAL_DONE', 'APPROVED'])).count()

    # Recent 5 inwards
    recent_inwards = Instrument.query.order_by(Instrument.created_at.desc()).limit(5).all()

    filters = {
        'q': request.args.get('q', '').strip(),
        'status': request.args.get('status', '').strip(),
        'location': request.args.get('location', '').strip(),
    }
    show_instruments = request.args.get('show_instruments') == '1' or any(filters.values())
    all_instruments = []
    delivery_by_instrument = {}
    pagination = None
    per_page = request.args.get('per_page', 15, type=int)
    if per_page not in (15, 30, 50, 100):
        per_page = 15
    if show_instruments:
        instrument_query = Instrument.query
        if filters['q']:
            like = f"%{filters['q']}%"
            instrument_query = instrument_query.filter(
                (Instrument.instrument_name.ilike(like))
                | (Instrument.asset_code.ilike(like))
                | (Instrument.serial_no.ilike(like))
                | (Instrument.customer_name.ilike(like))
                | (Instrument.model.ilike(like))
                | (Instrument.make.ilike(like))
                | (Instrument.src_no.ilike(like))
                | (Instrument.job_no.ilike(like))
            )
        if filters['status']:
            instrument_query = instrument_query.filter(Instrument.status == filters['status'])
        if filters['location']:
            instrument_query = instrument_query.filter(Instrument.calibration_location == filters['location'])
        pagination = instrument_query.order_by(Instrument.created_at.desc(), Instrument.id.desc()).paginate(
            page=max(request.args.get('page', 1, type=int), 1),
            per_page=per_page,
            error_out=False,
        )
        if pagination.pages and pagination.page > pagination.pages:
            pagination = instrument_query.order_by(Instrument.created_at.desc(), Instrument.id.desc()).paginate(
                page=pagination.pages, per_page=per_page, error_out=False,
            )
        all_instruments = pagination.items

        # Delivery items store a readable instrument snapshot. Resolve the
        # selected instrument before exposing challan number/date in the table.
        challans = DeliveryChallan.query.order_by(DeliveryChallan.challan_date.desc()).all()
        for inst in all_instruments:
            for challan in challans:
                for item in challan.items:
                    if _delivery_item_matches_instrument(item, inst, challan):
                        delivery_by_instrument[inst.id] = challan
                        break
                if inst.id in delivery_by_instrument:
                    break

    # Due within next 90 days (from calibration records)
    today = datetime.utcnow().date()
    due_soon = []
    for rec in CalibrationRecord.query.filter(CalibrationRecord.suggested_due_date.isnot(None)).all():
        if rec.suggested_due_date and (rec.suggested_due_date.date() - today).days <= 90:
            due_soon.append(rec)
    due_soon = due_soon[:5]
    on_site_due = 0
    on_site_overdue = 0
    for rec in CalibrationRecord.query.filter_by(calibration_location='On Site').filter(CalibrationRecord.suggested_due_date.isnot(None)).all():
        days = (rec.suggested_due_date.date() - today).days
        if days < 0:
            on_site_overdue += 1
        elif days <= 90:
            on_site_due += 1

    return render_template('dashboard.html',
        total_instruments=total_instruments,
        pending_cal=pending_cal,
        calibration_done=calibration_done,
        approved=approved,
        instruments_out=instruments_out,
        on_site_total=on_site_total,
        on_site_pending=on_site_pending,
        on_site_completed=on_site_completed,
        on_site_due=on_site_due,
        on_site_overdue=on_site_overdue,
        recent_inwards=recent_inwards,
        all_instruments=all_instruments,
        delivery_by_instrument=delivery_by_instrument,
        show_instruments=show_instruments,
        filters=filters,
        pagination=pagination,
        per_page=per_page,
        due_soon=due_soon,
        welcome_name=current_user.full_name or current_user.username)

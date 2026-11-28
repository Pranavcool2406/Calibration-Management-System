"""Align SRC and job numbering settings for the Linux deployment.

Existing records are preserved. The next SRC is the first unused integer at
or above 850, and the job sequence starts again at A for the next new SRC.
"""

from app import create_app, db
from app.models import AppSetting, Instrument


def main():
    app = create_app()
    with app.app_context():
        used = {str(item.src_no or '').strip() for item in Instrument.query.all()}
        candidate = 850
        while str(candidate) in used:
            candidate += 1

        for key, value in {
            'src_prefix': '',
            'src_starting_number': str(candidate),
            'src_next_number': str(candidate),
            'job_prefix': '',
            'job_next_number': '1',
            'src_serial_prefix': '',
        }.items():
            AppSetting.set_value(key, value)
        db.session.commit()
        print(f'SRC numbering prepared from {candidate}; next job is A.')


if __name__ == '__main__':
    main()

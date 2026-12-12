from datetime import date

import pytest

from hve.clinic.db import BookingError, ClinicDB

MON = date(2026, 12, 14)


def test_slots_follow_weekly_hours():
    db = ClinicDB(MON)
    tue = db.available_slots("dr_sharma", "2026-12-15")
    assert tue[0] == "10:00" and "12:30" in tue and "13:00" not in tue and "17:00" in tue and tue[-1] == "19:30"
    assert db.available_slots("dr_iyer", "2026-12-15") == []      # pediatrician is off on Tuesday
    assert db.available_slots("dr_sharma", "2026-12-20") == []    # Sunday


def test_booking_takes_the_slot_and_normalises_phone():
    db = ClinicDB(MON)
    b = db.book("dr_sharma", "2026-12-15", "18:00", "Rohit Verma", "98450 12345")
    assert b["phone"] == "9845012345"
    assert "18:00" not in db.available_slots("dr_sharma", "2026-12-15")
    with pytest.raises(BookingError) as e:
        db.book("dr_sharma", "2026-12-15", "18:00", "Someone", "9999999999")
    assert e.value.kind == "unavailable"


@pytest.mark.parametrize("args,kind", [
    (("dr_who", "2026-12-15", "18:00", "A", "9845012345"), "invalid"),
    (("dr_sharma", "15-12-2026", "18:00", "A", "9845012345"), "invalid"),
    (("dr_sharma", "2026-12-10", "18:00", "A", "9845012345"), "invalid"),   # past
    (("dr_sharma", "2026-12-15", "18:00", "A", "98450"), "invalid"),        # short phone
    (("dr_sharma", "2026-12-15", "18:15", "A", "9845012345"), "unavailable"),  # not a slot
    (("dr_sharma", "2026-12-15", "14:00", "A", "9845012345"), "unavailable"),  # lunch gap
])
def test_bad_bookings(args, kind):
    with pytest.raises(BookingError) as e:
        ClinicDB(MON).book(*args)
    assert e.value.kind == kind


def test_seed_find_and_cancel():
    db = ClinicDB(MON)
    db.seed([{"doctor_id": "dr_khan", "date": "2026-12-17", "time": "16:30", "patient_name": "Arjun", "phone": "9886077788"}])
    found = db.find_bookings("98860 77788")
    assert len(found) == 1
    db.cancel(found[0]["booking_id"])
    assert db.find_bookings("9886077788") == []
    with pytest.raises(BookingError):
        db.cancel(found[0]["booking_id"])
    snap = db.snapshot()
    assert snap[0]["status"] == "cancelled" and snap[0]["preexisting"] is True

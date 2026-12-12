"""The scenario files are test fixtures too: an expected booking that the clinic could never
make would mark a correct agent as failing."""

from hve.clinic.db import ClinicDB
from hve.sim.scenario import load_personas, load_scenarios


def test_every_expected_outcome_is_achievable(data_dir):
    personas = load_personas(data_dir / "personas")
    for s in load_scenarios(data_dir / "scenarios"):
        assert set(s.personas) <= set(personas), s.id
        db = ClinicDB(s.today)
        db.seed(s.seed_bookings)
        for want in s.expect.get("new_bookings", []):
            free = db.available_slots(want["doctor_id"], want["date"])
            times = want.get("time_any_of") or [want["time"]]
            assert any(t in free for t in times), f"{s.id}: none of {times} is free"
        pre = [b for b in s.seed_bookings]
        for idx in s.expect.get("cancel_seeded", []):
            assert idx < len(pre), s.id

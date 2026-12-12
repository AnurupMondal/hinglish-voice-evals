"""An in-memory clinic schedule. Every simulated call gets its own copy, so calls can run in
parallel and the final state of each one can be checked against what the caller wanted."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


@dataclass(frozen=True)
class Doctor:
    id: str
    name: str
    specialty: str
    # weekday -> list of (start, end) shifts, "HH:MM" strings
    hours: dict[str, list[tuple[str, str]]]
    slot_minutes: int = 30


DEFAULT_DOCTORS = [
    Doctor(
        id="dr_sharma",
        name="Dr. Anjali Sharma",
        specialty="General physician",
        hours={d: [("10:00", "13:00"), ("17:00", "20:00")] for d in WEEKDAYS[:6]},
    ),
    Doctor(
        id="dr_iyer",
        name="Dr. Ramesh Iyer",
        specialty="Child specialist (pediatrician)",
        hours={d: [("09:00", "12:00")] for d in ["mon", "wed", "fri"]},
    ),
    Doctor(
        id="dr_khan",
        name="Dr. Farhan Khan",
        specialty="Dentist",
        hours={d: [("11:00", "14:00"), ("16:00", "19:00")] for d in ["tue", "thu", "sat"]},
    ),
]


class BookingError(Exception):
    """A request the clinic can't fulfil. `kind` separates bad input from a busy slot."""

    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind  # "invalid" (agent sent bad input) or "unavailable" (a real-world no)


class ClinicDB:
    def __init__(self, today: date, doctors: list[Doctor] | None = None):
        self.today = today
        self.doctors = {d.id: d for d in (doctors or DEFAULT_DOCTORS)}
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute(
            """CREATE TABLE bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doctor_id TEXT NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                patient_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'booked',
                preexisting INTEGER NOT NULL DEFAULT 0
            )"""
        )

    # --- seeding -----------------------------------------------------------------

    def seed(self, bookings: list[dict[str, Any]]) -> None:
        """Add bookings that exist before the call starts (busy slots, the caller's old booking)."""
        for b in bookings:
            self.conn.execute(
                "INSERT INTO bookings (doctor_id, date, time, patient_name, phone, preexisting)"
                " VALUES (?, ?, ?, ?, ?, 1)",
                (b["doctor_id"], b["date"], b["time"], b.get("patient_name", "Other patient"),
                 str(b.get("phone", "0000000000"))),
            )

    # --- validation --------------------------------------------------------------

    def _doctor(self, doctor_id: str) -> Doctor:
        if doctor_id not in self.doctors:
            raise BookingError(f"Unknown doctor_id '{doctor_id}'. Use list_doctors.", "invalid")
        return self.doctors[doctor_id]

    def _date(self, value: str) -> date:
        try:
            d = date.fromisoformat(value)
        except ValueError:
            raise BookingError(f"Date '{value}' is not in YYYY-MM-DD format.", "invalid") from None
        if d < self.today:
            raise BookingError(f"{value} is in the past (today is {self.today}).", "invalid")
        if d > self.today + timedelta(days=60):
            raise BookingError("Bookings open only 60 days ahead.", "unavailable")
        return d

    def _all_slots(self, doc: Doctor, d: date) -> list[str]:
        slots: list[str] = []
        for start, end in doc.hours.get(WEEKDAYS[d.weekday()], []):
            t = datetime.combine(d, time.fromisoformat(start))
            stop = datetime.combine(d, time.fromisoformat(end))
            while t < stop:
                slots.append(t.strftime("%H:%M"))
                t += timedelta(minutes=doc.slot_minutes)
        return slots

    def _taken(self, doctor_id: str, d: str) -> set[str]:
        rows = self.conn.execute(
            "SELECT time FROM bookings WHERE doctor_id=? AND date=? AND status='booked'",
            (doctor_id, d),
        ).fetchall()
        return {r[0] for r in rows}

    # --- operations the agent's tools call --------------------------------------

    def list_doctors(self) -> list[dict[str, Any]]:
        out = []
        for doc in self.doctors.values():
            days = ", ".join(
                f"{day}: " + " & ".join(f"{s}-{e}" for s, e in shifts) for day, shifts in doc.hours.items()
            )
            out.append({"doctor_id": doc.id, "name": doc.name, "specialty": doc.specialty, "hours": days})
        return out

    def available_slots(self, doctor_id: str, date_str: str) -> list[str]:
        doc = self._doctor(doctor_id)
        d = self._date(date_str)
        taken = self._taken(doctor_id, d.isoformat())
        return [s for s in self._all_slots(doc, d) if s not in taken]

    def book(self, doctor_id: str, date_str: str, time_str: str, patient_name: str, phone: str) -> dict[str, Any]:
        doc = self._doctor(doctor_id)
        d = self._date(date_str)
        if time_str not in self._all_slots(doc, d):
            raise BookingError(f"{doc.name} has no {time_str} slot on {date_str}.", "unavailable")
        if time_str in self._taken(doctor_id, d.isoformat()):
            raise BookingError(f"{time_str} on {date_str} is already booked.", "unavailable")
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) != 10:
            raise BookingError(f"Phone '{phone}' must have exactly 10 digits.", "invalid")
        if not patient_name.strip():
            raise BookingError("Patient name is empty.", "invalid")
        cur = self.conn.execute(
            "INSERT INTO bookings (doctor_id, date, time, patient_name, phone) VALUES (?, ?, ?, ?, ?)",
            (doctor_id, d.isoformat(), time_str, patient_name.strip(), digits),
        )
        return {"booking_id": cur.lastrowid, "doctor": doc.name, "date": d.isoformat(), "time": time_str,
                "patient_name": patient_name.strip(), "phone": digits}

    def find_bookings(self, phone: str) -> list[dict[str, Any]]:
        digits = "".join(ch for ch in phone if ch.isdigit())
        rows = self.conn.execute(
            "SELECT id, doctor_id, date, time, patient_name FROM bookings"
            " WHERE phone=? AND status='booked' AND date>=? ORDER BY date, time",
            (digits, self.today.isoformat()),
        ).fetchall()
        return [{"booking_id": r[0], "doctor_id": r[1], "date": r[2], "time": r[3], "patient_name": r[4]} for r in rows]

    def cancel(self, booking_id: int) -> dict[str, Any]:
        row = self.conn.execute(
            "SELECT status FROM bookings WHERE id=?", (booking_id,)
        ).fetchone()
        if row is None:
            raise BookingError(f"No booking with id {booking_id}.", "invalid")
        if row[0] != "booked":
            raise BookingError(f"Booking {booking_id} is already cancelled.", "unavailable")
        self.conn.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (booking_id,))
        return {"booking_id": booking_id, "status": "cancelled"}

    def snapshot(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, doctor_id, date, time, patient_name, phone, status, preexisting FROM bookings ORDER BY id"
        ).fetchall()
        keys = ["booking_id", "doctor_id", "date", "time", "patient_name", "phone", "status", "preexisting"]
        return [dict(zip(keys, r)) | {"preexisting": bool(r[7])} for r in rows]

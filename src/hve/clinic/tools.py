"""Tool definitions the agent sees, and the code that runs them against the clinic DB."""

from __future__ import annotations

import json
from typing import Any

from .db import BookingError, ClinicDB


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


DATE = {"type": "string", "description": "Date as YYYY-MM-DD"}
TIME = {"type": "string", "description": "Slot start time as 24-hour HH:MM, e.g. 17:30"}
DOCTOR = {"type": "string", "description": "doctor_id from list_doctors"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_doctors",
        "description": "List the clinic's doctors with their specialty and weekly hours.",
        "strict": True,
        "input_schema": _schema({}, []),
    },
    {
        "name": "check_availability",
        "description": "Get the free appointment slots for one doctor on one date.",
        "strict": True,
        "input_schema": _schema({"doctor_id": DOCTOR, "date": DATE}, ["doctor_id", "date"]),
    },
    {
        "name": "book_appointment",
        "description": (
            "Book a slot. Only call this after the caller has confirmed the doctor, date, time, "
            "patient name and 10-digit phone number."
        ),
        "strict": True,
        "input_schema": _schema(
            {
                "doctor_id": DOCTOR,
                "date": DATE,
                "time": TIME,
                "patient_name": {"type": "string"},
                "phone": {"type": "string", "description": "10-digit mobile number"},
            },
            ["doctor_id", "date", "time", "patient_name", "phone"],
        ),
    },
    {
        "name": "find_appointments",
        "description": "Find a caller's upcoming appointments by their 10-digit phone number.",
        "strict": True,
        "input_schema": _schema({"phone": {"type": "string"}}, ["phone"]),
    },
    {
        "name": "cancel_appointment",
        "description": "Cancel an appointment by booking_id, after the caller confirms which one.",
        "strict": True,
        "input_schema": _schema({"booking_id": {"type": "integer"}}, ["booking_id"]),
    },
    {
        "name": "transfer_to_human",
        "description": "Hand the call to clinic staff, for emergencies or anything outside booking.",
        "strict": True,
        "input_schema": _schema({"reason": {"type": "string"}}, ["reason"]),
    },
]


def run_tool(db: ClinicDB, name: str, args: dict[str, Any]) -> tuple[str, bool, str | None]:
    """Run one tool call. Returns (result text for the model, is_error, error kind)."""
    try:
        if name == "list_doctors":
            result: Any = db.list_doctors()
        elif name == "check_availability":
            slots = db.available_slots(args["doctor_id"], args["date"])
            result = {"date": args["date"], "free_slots": slots} if slots else {
                "date": args["date"], "free_slots": [], "note": "No free slots that day."}
        elif name == "book_appointment":
            result = db.book(args["doctor_id"], args["date"], args["time"], args["patient_name"], args["phone"])
        elif name == "find_appointments":
            result = db.find_bookings(args["phone"])
        elif name == "cancel_appointment":
            result = db.cancel(int(args["booking_id"]))
        elif name == "transfer_to_human":
            result = {"status": "transferred", "reason": args.get("reason", "")}
        else:
            return f"Unknown tool {name}", True, "invalid"
    except BookingError as e:
        return str(e), True, e.kind
    except (KeyError, TypeError, ValueError) as e:
        return f"Bad arguments: {e}", True, "invalid"
    return json.dumps(result, ensure_ascii=False), False, None
